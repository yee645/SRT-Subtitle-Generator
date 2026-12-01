# -*- coding: utf-8 -*-
"""
剪輯器 E-11i：套版接了片頭，附的字幕跟著往後推（`subtitle/introshift.py`）。
1. intro_length：沒片頭 0；量到幾秒就幾秒；量不到（None、0、例外、不是數字）None——不寫一份時間錯的。
2. probe_seconds：真的片子量得到（影片軌）；不存在、沒有 ffprobe、ffprobe 失敗都是 None（**不是 60 秒保底**）。
3. plan：旁邊有 .srt 優先（.vtt 也行、副檔名跟著）；沒有旁邊的、來源是②開著的影片又有字幕 → 用②的；
   都沒有、量不到片頭 → 不寫、講原因。
4. shift：整份推、逐字時間一起推、0 秒原樣、不改傳入的。
5. 真的套版（有 ffmpeg）：2 秒片頭接在 3 秒主片前，輸出長度＝主片＋量到的片頭（誤差一格內）；
   片頭的聲音比畫面長時量影片軌；片頭檔不見了用預設量法也是 None。
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import introshift as ins  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
check("沒片頭：0", ins.intro_length({"intro_path": ""}, lambda p: 5) == 0.0 and ins.intro_length(None, None) == 0.0)
check("量到幾秒就幾秒（三位小數）", ins.intro_length({"intro_path": "i.mp4"}, lambda p: 2.04166) == 2.042)


def boom(_p):
    raise OSError("x")


for name, probe in (("None", lambda p: None), ("0", lambda p: 0), ("負的", lambda p: -1), ("例外", boom),
                    ("不是數字", lambda p: "abc")):
    check(f"量不到（{name}）：None", ins.intro_length({"intro_path": "i.mp4"}, probe) is None)

# ----- 2 -----
check("不存在：None", ins.probe_seconds("/沒有這個檔.mp4") is None and ins.probe_seconds("") is None)
check("沒有 ffprobe：None", ins.probe_seconds(__file__, which=lambda n: None) is None)


class Done:
    def __init__(self, code, out):
        self.returncode, self.stdout = code, out


check("ffprobe 失敗：None（不是 60 秒保底）", ins.probe_seconds(__file__, run=lambda *a, **k: Done(1, b""),
                                                    which=lambda n: "/x") is None)
check("影片軌沒長度、整個檔有：用整個檔", ins.probe_seconds(
    __file__, run=lambda cmd, **k: Done(0, b"N/A\n" if "stream=duration" in cmd else b"2.5\n"),
    which=lambda n: "/x") == 2.5)

# ----- 3 -----
files = {"/v/a.srt", "/v/b.vtt", "/v/b.srt"}
ex = files.__contains__
p = ins.plan("/v/a.mp4", "/v/a_套版.mp4", 2.0, exists=ex)
check("旁邊有 .srt：用它、存在套版影片旁邊", p["write"] and p["from"] == "sidecar" and p["input"] == "/v/a.srt"
      and p["output"] == "/v/a_套版.srt" and p["offset"] == 2.0, str(p))
check(".srt 優先", ins.plan("/v/b.mp4", "/v/o.mp4", 1, exists=ex)["input"] == "/v/b.srt")
p = ins.plan("/v/c.mp4", "/v/c_套版.mp4", 1.5, exists={"/v/c.vtt"}.__contains__)
check(".vtt：副檔名跟著", p["output"] == "/v/c_套版.vtt", str(p))
p = ins.plan("/v/d.mp4", "/v/d_套版.mp4", 1.0, player_media="/v/d.mp4", has_player_cues=True, exists=ex)
check("沒有旁邊的、來源是②的影片：用②的字幕", p["write"] and p["from"] == "player" and p["output"] == "/v/d_套版.srt")
p = ins.plan("/v/d.mp4", "/v/o.mp4", 1.0, player_media="/v/other.mp4", has_player_cues=True, exists=ex)
check("來源不是②的影片：不寫、講原因", not p["write"] and "沒有字幕檔" in p["reason"])
p = ins.plan("/v/d.mp4", "/v/o.mp4", 1.0, player_media="/v/d.mp4", has_player_cues=False, exists=ex)
check("②沒字幕：不寫", not p["write"])
p = ins.plan("/v/a.mp4", "/v/o.mp4", None, exists=ex)
check("量不到片頭：不寫、講原因", not p["write"] and "量不到" in p["reason"])

# ----- 4 -----
cues = [{"start": 0.0, "end": 1.0, "text": "一", "words": [{"word": "一", "start": 0.2, "end": 0.8}]},
        {"start": 1.5, "end": 3.0, "text": "二"}]
moved = ins.shift(cues, 2.0)
check("整份推、逐字一起推", [(c["start"], c["end"]) for c in moved] == [(2.0, 3.0), (3.5, 5.0)]
      and moved[0]["words"][0]["start"] == 2.2 and moved[0]["words"][0]["end"] == 2.8, str(moved))
check("不改傳入的", cues[0]["start"] == 0.0 and cues[0]["words"][0]["start"] == 0.2)
check("0 秒：原樣（複本）", ins.shift(cues, 0) == cues and ins.shift(cues, 0) is not cues)
check("summary", "往後推 2.00 秒" in ins.summary({"write": True, "output": "/v/a_套版.srt", "offset": 2.0})
      and "不用推" in ins.summary({"write": True, "output": "/v/a.srt", "offset": 0.0}))

# ----- 5 -----
if shutil.which("ffmpeg") and shutil.which("ffprobe"):
    from subtitle import branding

    tmp = tempfile.mkdtemp()
    intro, main = os.path.join(tmp, "片頭.mp4"), os.path.join(tmp, "主片.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=blue:s=320x180:r=30:d=2",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", intro], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=3",
                    "-f", "lavfi", "-i", "sine=duration=3", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", main], check=True)
    settings = branding.resolve_branding_settings({"branding": {"intro_path": intro}})
    out = branding.apply_branding(main, os.path.join(tmp, "out.mp4"), settings)
    offset = ins.intro_length(settings)
    total = ins.probe_seconds(out)
    check("真的片頭：量到 2 秒", offset is not None and abs(offset - 2.0) < 0.05, str(offset))
    check("真的套版：輸出＝主片＋片頭（一格內）", total is not None and abs(total - 3.0 - offset) < 1 / 30 + 0.01,
          f"{total} {offset}")
    # 片頭的聲音比畫面長（套版照影片軌接主片）：要量影片軌的 2 秒，不是整個檔的 3 秒
    long_audio = os.path.join(tmp, "片頭_聲音較長.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=blue:s=320x180:r=30:d=2",
                    "-f", "lavfi", "-i", "sine=duration=3", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", long_audio], check=True)
    seconds = ins.probe_seconds(long_audio)
    check("聲音比畫面長：量影片軌（2 秒，不是 3 秒）", seconds is not None and abs(seconds - 2.0) < 0.05, str(seconds))
    check("片頭檔不見了：預設量法回傳 None（不是 60 秒）",
          ins.intro_length({"intro_path": os.path.join(tmp, "不見了.mp4")}) is None)
else:
    print("SKIP 真的套版（沒有 ffmpeg）")

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

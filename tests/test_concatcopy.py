# -*- coding: utf-8 -*-
"""
剪輯器 E-11d3：接片不重新壓縮（`subtitle/concatcopy.py`）。介面在 test_qt_concat_copy.py。
1. signature：讀畫面與聲音的規格；沒有聲音是 None；讀不到、多音軌、有字幕軌、ffprobe 失敗都是 None（不直接接）。
2. compatible：全部一樣才行；尺寸、影格率、編碼、聲音格式不一樣、有的沒聲音、讀不到、只有一支都不行，並講原因。
3. list_text／command：絕對路徑、單引號跳脫；只取畫面與聲音（沒聲音也行）、-c copy、不重新壓縮。
4. concat：真的用 ffmpeg 接（同規格的兩支）——長度＝加總、編碼還是原本的、清單暫存檔刪掉；
   失敗丟 RuntimeError、輸出到一半的檔刪掉、清單照樣刪掉。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import concatcopy as cc  # noqa: E402
from subtitle.media import probe_duration  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


class Done:
    def __init__(self, stdout=b"", returncode=0, stderr=b""):
        self.stdout, self.returncode, self.stderr = stdout, returncode, stderr


def fake(streams, returncode=0):
    return lambda *_a, **_k: Done(json.dumps({"streams": streams}).encode(), returncode)


V = {"codec_type": "video", "codec_name": "h264", "profile": "High", "width": 1920, "height": 1080,
     "pix_fmt": "yuv420p", "r_frame_rate": "30/1", "time_base": "1/15360", "field_order": "progressive"}
A = {"codec_type": "audio", "codec_name": "aac", "profile": "LC", "sample_rate": "48000", "channels": 2,
     "channel_layout": "stereo", "time_base": "1/48000"}

# ----- 1. signature -----
sig = cc.signature("x.mp4", fake([V, A]))
check("畫面＋聲音：兩組規格", sig and sig["video"][0] == "h264" and sig["video"][2:4] == (1920, 1080)
      and sig["audio"][0] == "aac", str(sig))
check("沒有聲音：audio 是 None", cc.signature("x.mp4", fake([V]))["audio"] is None)
check("沒有畫面：None", cc.signature("x.m4a", fake([A])) is None)
check("兩條音軌：None（不直接接）", cc.signature("x.mp4", fake([V, A, A])) is None)
check("有字幕軌：None", cc.signature("x.mkv", fake([V, A, {"codec_type": "subtitle"}])) is None)
check("ffprobe 失敗：None", cc.signature("x.mp4", fake([V, A], returncode=1)) is None)
check("輸出不是 JSON：None", cc.signature("x.mp4", lambda *_a, **_k: Done(b"oops")) is None)


def boom(*_a, **_k):
    raise OSError("找不到 ffprobe")


check("跑不起來：None", cc.signature("x.mp4", boom) is None)

# ----- 2. compatible -----
base = cc.signature("x", fake([V, A]))


def variant(**change):
    v = dict(V)
    a = dict(A)
    for k, val in change.items():
        if k.startswith("a_"):
            a[k[2:]] = val
        else:
            v[k] = val
    return cc.signature("y", fake([v, a]))


check("一模一樣：可以", cc.compatible([base, base, base]) == (True, ""))
for name, other in (("尺寸", variant(width=1280)), ("影格率", variant(r_frame_rate="60/1")),
                    ("編碼", variant(codec_name="hevc")), ("像素格式", variant(pix_fmt="yuv420p10le")),
                    ("time_base", variant(time_base="1/90000"))):
    ok, why = cc.compatible([base, other])
    check(f"畫面{name}不一樣：不行、講畫面規格", not ok and "畫面規格" in why, why)
ok, why = cc.compatible([base, variant(a_sample_rate="44100")])
check("取樣率不一樣：不行、講聲音規格", not ok and "聲音規格" in why, why)
ok, why = cc.compatible([base, cc.signature("z", fake([V]))])
check("有的沒聲音：不行", not ok and "沒有聲音" in why, why)
ok, why = cc.compatible([base, None])
check("讀不到：不行、講原因", not ok and "讀不到" in why, why)
check("只有一支：不行", not cc.compatible([base])[0])
check("吃 generator 也行", cc.compatible(s for s in (base, base))[0])

# ----- 3. 清單與指令 -----
text = cc.list_text(["/a/b.mp4", "/a/it's.mp4"])
check("清單：一行一個、絕對路徑、單引號跳脫", text == "file '/a/b.mp4'\nfile '/a/it'\\''s.mp4'\n", repr(text))
check("相對路徑轉成絕對路徑", cc.list_text(["c.mp4"]) == f"file '{os.path.abspath('c.mp4')}'\n")
cmd = cc.command("/t/l.txt", "/o/out.mp4")


def has(seq, part):
    return any(seq[i:i + len(part)] == part for i in range(len(seq)))


check("指令：concat demuxer、-safe 0、直接複製、只取畫面與聲音（沒聲音也行）、輸出在最後",
      cmd[:2] == ["ffmpeg", "-y"] and has(cmd, ["-f", "concat"]) and has(cmd, ["-safe", "0"])
      and has(cmd, ["-c", "copy"]) and has(cmd, ["-map", "0:a?"]) and has(cmd, ["-map", "0:v"])
      and has(cmd, ["-i", "/t/l.txt"]) and cmd[-1] == "/o/out.mp4", str(cmd))
check("指令：不加 -xerror（AAC 接縫的 DTS 訊息會被當成致命錯誤）", "-xerror" not in cmd)
check("指令：沒有任何重新壓縮的參數", not any(x in cmd for x in ("libx264", "-crf", "-preset", "-b:v")))

# ----- 4. 真的接 -----
if shutil.which("ffmpeg") and shutil.which("ffprobe"):
    work = tempfile.mkdtemp(prefix="concatcopy-")
    try:
        def make(name, seconds, size="320x180", audio=True):
            path = os.path.join(work, name)
            cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=25"]
            if audio:
                cmd += ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000"]
            cmd += ["-t", str(seconds), "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-g", "25"]
            cmd += ["-c:a", "aac", "-shortest", path] if audio else [path]
            subprocess.run(cmd, check=True)
            return path
        a, b = make("一.mp4", 3), make("二's.mp4", 2)
        other = make("直的.mp4", 2, size="180x320")
        mute = make("沒聲音.mp4", 2, audio=False)
        sa, sb = cc.signature(a), cc.signature(b)
        check("真的：同設定的兩支規格一樣", sa is not None and cc.compatible([sa, sb])[0], f"{sa} {sb}")
        check("真的：尺寸不一樣的不行", not cc.compatible([sa, cc.signature(other)])[0])
        check("真的：沒聲音的不行", not cc.compatible([sa, cc.signature(mute)])[0])
        out = os.path.join(work, "接好.mp4")
        cc.concat([a, b], out, expected=probe_duration(a) + probe_duration(b))
        got = probe_duration(out)
        check("真的接：長度＝加總（誤差 0.15 秒內）", abs(got - 5.0) <= 0.15, str(got))
        check("真的接：規格跟原本一樣（沒有重新壓縮成別的）", cc.signature(out) == sa, f"{cc.signature(out)} {sa}")
        check("真的接：清單暫存檔刪掉了", not [n for n in os.listdir(work) if n.startswith(".concat-")],
              str(os.listdir(work)))
        bad = os.path.join(work, "壞的.mp4")
        with open(bad, "wb") as fp:
            fp.write(b"not a video")
        out2 = os.path.join(work, "失敗.mp4")
        try:
            cc.concat([a, bad], out2, expected=probe_duration(a) + 2.0)
            raised = False
        except RuntimeError as exc:
            raised = "直接接失敗" in str(exc)
        check("失敗：丟 RuntimeError（講直接接失敗；不是悄悄只接第一支）", raised)
        check("失敗：沒有留下輸出到一半的檔、清單也刪了", not os.path.exists(out2)
              and not [n for n in os.listdir(work) if n.startswith(".concat-")], str(os.listdir(work)))
        out3 = os.path.join(work, "沒給長度.mp4")
        cc.concat([a, b], out3)
        check("沒給預期長度：不量（照 ffmpeg 的結束碼）", os.path.isfile(out3))
        check("duration：量得到", abs((cc.duration(a) or 0) - probe_duration(a)) < 0.01)
        check("duration：量不到是 None", cc.duration(bad) is None)
    finally:
        shutil.rmtree(work, ignore_errors=True)
else:
    print("SKIP 沒有 ffmpeg：略過真的接")

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

# -*- coding: utf-8 -*-
"""
剪輯器 E-12g：主片音量（主軌每一段的 `volume`；專案的 `volume`）。

1. normalize：0～MAX_MAIN_VOLUME 收下（取到小數兩位）、1 或省略不記；範圍外、不是數字說清楚。
2. 指令：有調才在那段的聲音後面接 volume（沒聲音補靜音的那段不接）；剪點切成好幾段時每段都帶著。
3. 專案：存了再讀回一樣；1 不寫；範圍外、不是數字、沒有主片卻有音量都說清楚；舊專案（沒這個鍵）照舊。
4. 真的輸出：主片的正弦波調 50% → 音量約一半；0% → 無聲；沒調的照原本。
"""
import array
import math
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble, project  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def error_of(fn, *a, **k):
    try:
        fn(*a, **k)
    except Exception as exc:  # noqa: BLE001
        return str(exc)
    return None


def tl(**clip):
    return {"main": [dict({"path": "a.mp4", "in": 0.0, "out": 10.0}, **clip)]}


# ----- 1 -----
check("收下（字串也收）、取到兩位", assemble.normalize(tl(volume="0.456"))["main"][0].get("volume") == 0.46)
check("省略：不記", "volume" not in assemble.normalize(tl())["main"][0])
check("1：不記", "volume" not in assemble.normalize(tl(volume=1))["main"][0])
check("0（靜音）收下", assemble.normalize(tl(volume=0))["main"][0].get("volume") == 0.0)
check("上限收下", assemble.normalize(tl(volume=assemble.MAX_MAIN_VOLUME))["main"][0].get("volume") == 2.0)
for bad in (-0.1, assemble.MAX_MAIN_VOLUME + 0.01):
    err = error_of(assemble.normalize, tl(volume=bad))
    check(f"{bad}：說要在範圍裡、說是主軌第幾段", err is not None and "主軌第 1 段" in err and "200%" in err, err)
err = error_of(assemble.normalize, tl(volume="大聲"))
check("不是數字：說清楚", err is not None and "volume" in err, err)

# ----- 2 -----
media = {"a.mp4": {"video": True, "audio": True}, "b.mp4": {"video": True, "audio": False}}


def graph(timeline):
    cmd = assemble.build_command(assemble.normalize(timeline), "o.mp4", media, (640, 360, 30))
    return cmd[cmd.index("-filter_complex") + 1]


g = graph(tl(volume=0.5))
check("指令：那段的聲音接 volume=0.5", "atrim=duration=10,volume=0.5[ma0]" in g, g)
check("指令：沒調不接", "volume" not in graph(tl()))
g = graph({"main": [{"path": "b.mp4", "in": 0, "out": 3, "volume": 0.5}, {"path": "a.mp4", "in": 0, "out": 3}]})
check("指令：沒聲音補靜音的那段不接、沒調的那段也不接", "volume" not in g, g)
cut = assemble.apply_cuts(tl(volume=0.3), [(0.0, 2.0), (5.0, 7.0)])
check("剪點切成兩段：每段都帶著音量", [c.get("volume") for c in cut["main"]] == [0.3, 0.3], cut["main"])

# ----- 3 -----
state = project.new_state()
state.update(media="/x/a.mp4", volume=0.75)
check("專案：收下", project.normalize_state(state).get("volume") == 0.75)
check("專案：1 不寫", "volume" not in project.normalize_state(dict(state, volume=1.0)))
check("專案：舊的（沒這個鍵）照舊", "volume" not in project.normalize_state(dict(project.new_state(), media="/x/a.mp4")))
for bad, word in ((2.5, "200%"), (-1, "200%"), ("x", "數字"), (True, "數字"), (float("nan"), "數字")):
    err = error_of(project.normalize_state, dict(state, volume=bad))
    check(f"專案：{bad!r} 說清楚", err is not None and "主片音量" in err and word in err, err)
err = error_of(project.normalize_state, dict(state, media="", volume=0.5))
check("專案：沒有主片卻有音量", err is not None and "沒有主片" in err, err)
tmp = tempfile.mkdtemp()
path = project.save(state, os.path.join(tmp, "p"))
back, _missing = project.load(path)
check("專案：存了再讀回一樣", back.get("volume") == 0.75, back.get("volume"))
path = project.save(dict(state, volume=1.0), os.path.join(tmp, "q"))
with open(path, encoding="utf-8") as fh:
    text = fh.read()
check("專案：1 不寫進檔案", '"volume"' not in text, text[:200])

# ----- 4 -----
if not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 ffmpeg：略過真的輸出")
else:
    def run(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    src = os.path.join(tmp, "src.mp4")
    run("-f", "lavfi", "-i", "color=c=blue:size=160x90:rate=15", "-f", "lavfi", "-i",
        "sine=frequency=440:sample_rate=44100", "-t", "3", "-c:v", "libx264", "-preset", "ultrafast",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", src)

    def rms(volume):
        out = os.path.join(tmp, "out.mp4")
        clip = {"path": src, "in": 0.0, "out": 3.0}
        if volume is not None:
            clip["volume"] = volume
        assemble.render({"main": [clip]}, out)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", out, "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le",
                              "pipe:1"], capture_output=True, check=True).stdout
        pcm = array.array("h", raw)[8000:16000]  # 第 1～2 秒
        return math.sqrt(sum(v * v for v in pcm) / max(len(pcm), 1))

    full, half, silent = rms(None), rms(0.5), rms(0.0)
    check("真的輸出：沒調的聽得到", full > 1000, full)
    check("真的輸出：50% 約一半", 0.4 * full < half < 0.6 * full, (half, full))
    check("真的輸出：0% 無聲", silent < 0.01 * full, (silent, full))
shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

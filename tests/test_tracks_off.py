# -*- coding: utf-8 -*-
"""
剪輯器 E-12h：軌道標頭的隱藏／靜音（`assemble.without_tracks`；專案的 `tracks_off`）。

1. without_tracks：關掉的軌換成空的、其他照舊、不改原本的；不認得的軌拋錯。
2. 專案：存了再讀回一樣（照固定順序、不重複）；都開著不寫；壞值說清楚；舊專案照舊。
3. 真的輸出：疊加關掉＝看不到那張紅圖；音樂關掉＝聽不到配樂。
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


# ----- 1 -----
tl = {"main": [{"path": "a.mp4", "out": 5}], "overlays": [{"path": "o.png", "at": 1}],
      "music": [{"path": "m.mp3", "at": 0, "out": 3}], "fade_in": 0.5}
out = assemble.without_tracks(tl, ["overlays"])
check("疊加關掉：疊加空的、音樂與其他照舊", out["overlays"] == [] and out["music"] == tl["music"]
      and out["main"] == tl["main"] and out["fade_in"] == 0.5, out)
check("不改原本的", len(tl["overlays"]) == 1)
out = assemble.without_tracks(tl, {"overlays", "music"})
check("兩軌都關", out["overlays"] == [] and out["music"] == [], out)
check("都開著：一樣", assemble.without_tracks(tl, []) == tl and assemble.without_tracks(tl, None) == tl)
err = error_of(assemble.without_tracks, tl, ["cues"])
check("不認得的軌：拋錯", err is not None and "cues" in err, err)

# ----- 2 -----
state = dict(project.new_state(), media="/x/a.mp4")
check("專案：收下、照固定順序、不重複", project.normalize_state(dict(state, tracks_off=["music", "overlays", "music"]))
      .get("tracks_off") == ["overlays", "music"])
check("專案：都開著不寫", "tracks_off" not in project.normalize_state(dict(state, tracks_off=[])))
check("專案：舊的（沒這個鍵）照舊", "tracks_off" not in project.normalize_state(state))
for bad, word in (("overlays", "清單"), ([1], "清單"), (["cues"], "cues")):
    err = error_of(project.normalize_state, dict(state, tracks_off=bad))
    check(f"專案：{bad!r} 說清楚", err is not None and "關掉的軌" in err and word in err, err)
tmp = tempfile.mkdtemp()
path = project.save(dict(state, tracks_off=["music"]), os.path.join(tmp, "p"))
back, _missing = project.load(path)
check("專案：存了再讀回一樣", back.get("tracks_off") == ["music"], back.get("tracks_off"))
path = project.save(state, os.path.join(tmp, "q"))
with open(path, encoding="utf-8") as fh:
    check("專案：都開著不寫進檔案", "tracks_off" not in fh.read())

# ----- 3 -----
if not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 ffmpeg：略過真的輸出")
else:
    def run(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    def p(name):
        return os.path.join(tmp, name)

    run("-f", "lavfi", "-i", "color=c=blue:size=320x180:rate=15", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
        "-t", "3", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
        p("base.mp4"))
    run("-f", "lavfi", "-i", "color=c=red:size=64x64", "-frames:v", "1", p("red.png"))
    run("-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100", "-t", "3", p("tone.wav"))
    full = {"main": [{"path": p("base.mp4"), "out": 3.0}],
            "overlays": [{"path": p("red.png"), "at": 0.0, "duration": 3.0}],
            "music": [{"path": p("tone.wav"), "at": 0.0, "in": 0.0, "out": 3.0, "volume": 1.0}]}

    def measure(timeline):
        out = p("out.mp4")
        assemble.render(timeline, out)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1.5", "-i", out, "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "rgb24", "pipe:1"], capture_output=True, check=True).stdout
        i = (90 * 320 + 160) * 3
        pcm = array.array("h", subprocess.run(["ffmpeg", "-v", "error", "-i", out, "-vn", "-ac", "1", "-ar", "8000",
                                               "-f", "s16le", "pipe:1"], capture_output=True, check=True).stdout)
        return tuple(raw[i:i + 3]), math.sqrt(sum(v * v for v in pcm) / max(len(pcm), 1))

    (px_on, loud_on) = measure(full)
    (px_off, loud_off) = measure(assemble.without_tracks(full, ["overlays", "music"]))
    check("真的輸出：都開著＝紅圖、有配樂", px_on[0] > 200 and px_on[2] < 60 and loud_on > 1000, (px_on, loud_on))
    check("真的輸出：疊加關掉＝看到底下的藍", px_off[2] > 200 and px_off[0] < 60, px_off)
    check("真的輸出：音樂關掉＝無聲", loud_off < 50, loud_off)
shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

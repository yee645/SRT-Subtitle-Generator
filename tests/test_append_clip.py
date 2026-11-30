# -*- coding: utf-8 -*-
"""
剪輯器 E-11d1：接片——影片整支接在主片後面（`subtitle/insertclip.py` 的 append_timeline／append_state）。
介面在 test_qt_append_clip.py。
1. 新主片的時間軸：主片整支＋每一支整支依序接；每一支接在哪一秒、多長。沒長度、沒東西接、主片沒長度：拒收。
2. 新檔名：「片名_接片1.mp4」，已經有就換號碼；插入的檔名照舊。
3. 整份專案：字幕、標記、手動剪點、素材都不動；接縫各加一個主片切點（每一支是獨立的一段）；
   自動剪點的微調照留（插入會清掉，接在最後不用）；主片換成新檔；不改傳進來的。
4. 真的用 ffmpeg 接（尺寸不一樣、沒有聲音的也接得起來）：長度＝加總。
"""
import copy
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble  # noqa: E402
from subtitle import cutmarks  # noqa: E402
from subtitle import insertclip as ic  # noqa: E402
from subtitle import project  # noqa: E402
from subtitle.media import probe_duration  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def refused(fn):
    try:
        fn()
    except ValueError:
        return True
    return False


# ----- 1. 時間軸 -----
tl, steps = ic.append_timeline("/m.mp4", 10, [("/a.mp4", 4), ("/b.mov", 2.5)])
check("主片整支＋兩支依序整支接", [(c["path"], c["in"], c["out"]) for c in tl["main"]]
      == [("/m.mp4", 0.0, 10.0), ("/a.mp4", 0.0, 4.0), ("/b.mov", 0.0, 2.5)]
      and tl["overlays"] == [] == tl["music"], str(tl))
check("每一支接在哪一秒、多長（累加）", steps == [(10.0, 4.0), (14.0, 2.5)], str(steps))
check("沒長度的拒收", refused(lambda: ic.append_timeline("/m.mp4", 10, [("/a.mp4", 0)])))
check("沒東西接拒收", refused(lambda: ic.append_timeline("/m.mp4", 10, [])))
check("主片沒長度拒收", refused(lambda: ic.append_timeline("/m.mp4", 0, [("/a.mp4", 3)])))

# ----- 2. 檔名 -----
taken = {"/x/a_接片1.mp4"}
check("接片檔名：片名_接片N.mp4、已經有就換號碼",
      ic.insert_output_path("/x/a.mov", taken.__contains__, tag=ic.APPEND_TAG) == "/x/a_接片2.mp4")
check("插入的檔名照舊", ic.insert_output_path("/x/a.mov", lambda _p: False) == "/x/a_插入1.mp4")

# ----- 3. 整份專案 -----
cues = [{"start": 1.0, "end": 2.0, "text": "一"}, {"start": 8.0, "end": 9.5, "text": "二"}]
state = project.normalize_state({
    "media": "/x/m.mp4", "cues": cues,
    "cuts": {"source": "jumpcut", "overrides": {f"jumpcut:2.150-7.850": {"enabled": False}},
             "manual": [[3.0, 4.0]], "splits": [5.0]},
    "markers": [{"t": 6.0, "note": "看這裡"}],
    "tracks": {"overlays": [{"path": "/x/o.png", "at": 2.0, "in": 0.0, "out": 3.0}], "music": []},
})
before = copy.deepcopy(state)
new = ic.append_state(state, steps, "/x/m_接片1.mp4")
check("不改傳進來的", state == before)
check("主片換成新檔", new["media"] == "/x/m_接片1.mp4")
check("字幕不動", [(c["start"], c["end"], c["text"]) for c in new["cues"]] == [(1.0, 2.0, "一"), (8.0, 9.5, "二")])
check("標記不動", [m["t"] for m in new["markers"]] == [6.0])
check("手動剪點不動", new["cuts"]["manual"] == [[3.0, 4.0]], str(new["cuts"].get("manual")))
check("素材不動", [o["at"] for o in new["tracks"]["overlays"]] == [2.0])
check("接縫各加一個切點：原片尾、每一支的接縫（原本的切點留著）",
      {5.0, 10.0, 14.0} <= set(new["cuts"]["splits"]), str(new["cuts"]["splits"]))
segments = cutmarks.main_segments(16.5, new["cuts"].get("manual") or (), new["cuts"]["splits"])
check("畫面軌：原本兩段＋接上來的兩支各自一段（照主片片段算）",
      [(round(a, 3), round(b, 3)) for a, b in segments][-3:] == [(5.0, 10.0), (10.0, 14.0), (14.0, 16.5)],
      str(segments))
check("自動剪點的微調照留（接在最後，字幕沒動）",
      new["cuts"]["overrides"] == {"jumpcut:2.150-7.850": {"enabled": False}}, str(new["cuts"]["overrides"]))
_inserted, dropped = ic.shift_state(state, 5.0, 2.0, "/x/m_插入1.mp4")
check("（對照：插在中間會清掉微調）", dropped == 1 and not _inserted["cuts"]["overrides"])
check("接完的專案整理得過", bool(project.normalize_state(new)))
check("沒有要接的：照抄一份（不是同一個物件）", ic.append_state(state, [], "/x/n.mp4") is not state)

# ----- 4. 真的接 -----
if shutil.which("ffmpeg") and shutil.which("ffprobe"):
    work = tempfile.mkdtemp(prefix="append-")
    try:
        def make(name, size, seconds, audio=True):
            path = os.path.join(work, name)
            cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=25"]
            if audio:
                cmd += ["-f", "lavfi", "-i", "sine=frequency=440"]
            cmd += ["-t", str(seconds), "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
            cmd += ["-c:a", "aac", "-shortest", path] if audio else [path]
            subprocess.run(cmd, check=True)
            return path
        main = make("主片.mp4", "320x180", 3)
        a = make("手機一.mp4", "180x320", 2)  # 直的
        b = make("手機二.mp4", "320x180", 1.5, audio=False)  # 沒有聲音
        timeline, steps = ic.append_timeline(main, probe_duration(main),
                                             [(a, probe_duration(a)), (b, probe_duration(b))])
        out = ic.insert_output_path(main, tag=ic.APPEND_TAG)
        assemble.render(timeline, out)
        got = probe_duration(out)
        check("真的接：長度＝三支加總（誤差 0.15 秒內）", abs(got - 6.5) <= 0.15, str(got))
        info = assemble.probe_media(out)
        check("真的接：照主片的尺寸、有聲音", (info["width"], info["height"]) == (320, 180) and info["audio"], str(info))
        check("真的接：檔案在主片旁邊、原本的主片還在", os.path.dirname(out) == work
              and os.path.basename(out) == "主片_接片1.mp4" and os.path.isfile(main))
    finally:
        shutil.rmtree(work, ignore_errors=True)
else:
    print("SKIP 沒有 ffmpeg：略過真的接片")

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

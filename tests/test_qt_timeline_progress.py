# -*- coding: utf-8 -*-
"""
E-25c：長片載入波形與縮圖時顯示進度（`gui_qt/timeline.py`、`gui_qt/player.py`）。

1. loading_note：「正在分析波形… 35%」，超出 0～1 的夾回來。
2. TimelineView.set_loading：資料還沒到的那一列寫上百分比；資料到了就不動。
3. TimelineLoader 的進度回呼：百分比的整數變了才送；取消之後不送；帶著這次的編號。
4. 開一支片子：縮圖那一列先寫「等波形分析完就抽縮圖…」；背景工作送出波形與縮圖的進度，
   列上寫的是百分比；舊編號的進度丟掉。
"""
import copy
import os
import subprocess
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


try:
    import PySide6  # noqa: F401
except ImportError:
    PySide6 = None

if PySide6 is None:
    print("SKIP 這個環境沒有 PySide6")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, ms=20000):
        for _ in range(ms // 50):
            if cond():
                return True
            wait(50)
        return cond()

    check("進度字：百分比", tl.loading_note(tl.WAVE_LOADING, 0.356) == "正在分析波形… 35%",
          tl.loading_note(tl.WAVE_LOADING, 0.356))
    check("進度字：超過 1 夾成 100%", tl.loading_note(tl.THUMB_LOADING, 1.7) == "正在抽縮圖… 100%")
    check("進度字：負的夾成 0%", tl.loading_note(tl.THUMB_LOADING, -0.2) == "正在抽縮圖… 0%")

    view = tl.TimelineView()
    view.reset(tl.WAVE_LOADING, tl.THUMB_WAITING)
    check("還沒有波形：寫上百分比", view.set_loading("wave", 0.4) == "正在分析波形… 40%"
          and view.wave_note == "正在分析波形… 40%", view.wave_note)
    check("還沒有縮圖：寫上百分比", view.set_loading("thumbs", 0.1) == "正在抽縮圖… 10%"
          and view.thumb_note == "正在抽縮圖… 10%", view.thumb_note)
    view.set_peaks(object(), "波形好了")
    check("波形到了：進度不再改那一列", view.set_loading("wave", 0.9) == "" and view.wave_note == "波形好了",
          view.wave_note)
    check("不認得的種類不改", view.set_loading("music", 0.5) == "")

    loader = tl.TimelineLoader()
    got = []
    loader.progress.connect(lambda gen, kind, ratio: got.append((gen, kind, ratio)))
    cancel = threading.Event()
    report = loader._reporter(7, cancel, "wave")
    for r in (0.0, 0.001, 0.004, 0.012, 0.0125, 0.5, 1.0, 1.0):
        report(r)
    check("百分比變了才送", [r for _g, _k, r in got] == [0.0, 0.01, 0.5, 1.0], got)
    check("帶著編號與種類", all(g == 7 and k == "wave" for g, k, _r in got), got)
    cancel.set()
    report(0.2)
    check("取消之後不送", len(got) == 4, got)

    clip = os.path.join(tmp, "長片.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=5:d=40",
                    "-f", "lavfi", "-i", "sine=d=40:sample_rate=8000", "-c:v", "libx264", "-preset", "ultrafast",
                    "-g", "5", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", clip], check=True)
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    notes = {"wave": [], "thumbs": []}
    orig = p.timeline.set_loading

    def spy(kind, ratio):
        out = orig(kind, ratio)
        if out:
            notes[kind].append(out)
        return out
    p.timeline.set_loading = spy
    p.open_video(clip)
    check("剛開：波形列寫正在分析", p.timeline.wave_note.startswith(tl.WAVE_LOADING), p.timeline.wave_note)
    check("剛開：縮圖列寫要等波形", p.timeline.thumb_note == tl.THUMB_WAITING, p.timeline.thumb_note)
    check("縮圖抽好", wait_until(lambda: p.timeline.filmstrip is not None, 60000))
    check("波形列寫過百分比", any(n.startswith(tl.WAVE_LOADING) and n.endswith("%") for n in notes["wave"]),
          notes["wave"])
    check("縮圖列寫過百分比", any(n.startswith(tl.THUMB_LOADING) and n.endswith("%") for n in notes["thumbs"]),
          notes["thumbs"])
    before = len(notes["wave"]) + len(notes["thumbs"])
    p.timeline.filmstrip = None
    p._on_timeline_progress(p.loader.generation - 1, "thumbs", 0.3)
    check("舊編號的進度丟掉", len(notes["wave"]) + len(notes["thumbs"]) == before
          and p.timeline.thumb_note != "正在抽縮圖… 30%", p.timeline.thumb_note)
    p._on_timeline_progress(p.loader.generation, "thumbs", 0.3)
    check("這次的進度寫上去", p.timeline.thumb_note == "正在抽縮圖… 30%", p.timeline.thumb_note)
    p.shutdown()
    win.close()

print()
print("全部通過" if not failures else f"{len(failures)} 項失敗：{failures}")
sys.exit(1 if failures else 0)

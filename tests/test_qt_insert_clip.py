# -*- coding: utf-8 -*-
"""
剪輯器 E-10f2：來源監看〔插入到主片〕。規則在 test_insertclip.py；這裡真的插（ffmpeg 輸出新主片、量畫面）：
1. 素材是影片、有入出點：〔插入到主片〕可以按；聲音檔不能（提示寫原因）。
2. 插入：背景輸出新主片（放在原片旁邊「_插入1.mp4」，原片不動），輸出中按鈕停用、下面寫進度。
3. 好了：主片換成新檔、長了插入的秒數；畫面照「前段＋素材＋後段」；字幕、標記往後推；插進來那段在畫面軌是獨立一段。
4. 專案算有變更；狀態列講插了什麼、原片沒動。
"""
import copy
import os
import shutil
import subprocess
import sys
import tempfile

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

if PySide6 is None or not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過插入到主片（規則本身在 test_insertclip.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import assemble  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, timeout_ms=20000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    def make(name, *args):
        path = os.path.join(tmp, name)
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args, path], check=True)
        return path

    # 主片：黑的、8 秒後變白、有聲音；素材：紅的、沒有聲音
    main = make("main.mp4", "-f", "lavfi", "-i", "color=c=black:s=64x36:r=25:d=10", "-f", "lavfi", "-i",
                "sine=frequency=440:duration=10", "-vf",
                "drawbox=x=0:y=0:w=64:h=36:color=white@1:t=fill:enable='gte(t,8)'", "-c:v", "libx264", "-preset",
                "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest")
    clip = make("clip.mp4", "-f", "lavfi", "-i", "color=c=red:s=64x36:r=25:d=5", "-c:v", "libx264", "-preset",
                "ultrafast", "-pix_fmt", "yuv420p")
    song = make("song.m4a", "-f", "lavfi", "-i", "sine=frequency=220:duration=4", "-c:a", "aac")

    def brightness(path, t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        if not raw:
            return (0, 0, 0)
        n = len(raw) // 3
        return tuple(sum(raw[i::3]) // n for i in range(3))

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    errors = []
    p._show_track_error = errors.append

    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 9.5)
    wait(100)
    p.set_cues([{"start": 1.0, "end": 2.0, "text": "前面"}, {"start": 6.0, "end": 7.0, "text": "後面"}])
    p.add_marker(5.0, "看這裡")
    p.player.setPosition(4000)
    wait_until(lambda: abs(p.player.position() - 4000) < 60, 5000)

    # ----- 1. 按鈕 -----
    check("開聲音檔：〔插入到主片〕不能按、提示寫原因", win.open_source_monitor(song))
    sm = win.source_monitor
    wait_until(lambda: sm.slider.maximum() > 3500, 10000)
    check("聲音檔：不能插、提示寫沒有畫面", not sm.insert_btn.isEnabled() and "沒有畫面" in sm.insert_btn.toolTip()
          and not sm.insert())
    check("開影片素材", win.open_source_monitor(clip))
    wait_until(lambda: sm.slider.maximum() > 4500, 10000)
    wait(100)
    check("影片：可以插、提示講會輸出新主片", sm.insert_btn.isEnabled() and "新的主片" in sm.insert_btn.toolTip())
    sm.seek(1.0)
    wait_until(lambda: abs(sm.player.position() - 1000) < 60, 5000)
    sm.set_mark("in")
    sm.seek(3.0)
    wait_until(lambda: abs(sm.player.position() - 3000) < 60, 5000)
    sm.set_mark("out")

    # ----- 2. 插入 -----
    QTest.mouseClick(sm.insert_btn, Qt.LeftButton)
    check("開始輸出：按鈕停用、下面寫進度", sm.inserting() and not sm.insert_btn.isEnabled()
          and "正在輸出" in sm.range_label.text(), sm.range_label.text())
    ok = wait_until(lambda: not sm.inserting() and p.media_path != main, 120000)
    wait(300)
    new = os.path.join(tmp, "main_插入1.mp4")
    check("輸出好、主片換成「_插入1.mp4」", ok and p.media_path == new and os.path.exists(new), f"{p.media_path} {errors}")
    check("原片沒動（還在、長度不變）", os.path.exists(main) and abs(assemble.probe_seconds(main) - 10.0) < 0.1)
    wait_until(lambda: p.timeline.duration > 11.5, 20000)
    check("新主片長 12 秒（插了 2 秒）", abs(p.media_duration() - 12.0) < 0.15, str(p.media_duration()))

    # ----- 3. 畫面與時間 -----
    r = brightness(new, 2.0)
    check("插入點之前：照原片（黑）", max(r) < 40, str(r))
    r = brightness(new, 5.0)
    check("插入點 4～6 秒：素材（紅）", r[0] > 150 and r[1] < 80 and r[2] < 80, str(r))
    r = brightness(new, 10.5)
    check("後段往後推 2 秒：原片 8.5 秒的白在 10.5 秒", min(r) > 200, str(r))
    check("字幕往後推", [(c["text"], c["start"]) for c in p.cues] == [("前面", 1.0), ("後面", 8.0)], str(p.cues))
    check("審片標記往後推", [m["t"] for m in p.markers] == [7.0], str(p.markers))
    segs = [tuple(s) for s in p.main_segments()]
    check("插進來那段在畫面軌是獨立一段", (4.0, 6.0) in segs, str(segs))

    # ----- 4. 專案、狀態列 -----
    check("專案算有變更", p.project_changed())
    msg = win.statusBar().currentMessage()
    check("狀態列講插了幾秒、原片沒動", "插入了 2.0 秒" in msg and "原本的主片沒動" in msg, msg)
    check("沒有錯誤", not errors, str(errors))
    sm.close()
    win.close()

    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

# -*- coding: utf-8 -*-
"""
剪輯器 E-21c：選了疊加畫面時，屬性寫出上下層（核心在 test_overlaylayers.py）。
1. 沒跟別段同時出現：不寫（那一行藏起來）。
2. 兩段重疊：先加的寫「被 1 段蓋住」、後加的寫「蓋在 1 段上面」。
3. 拖開不再重疊：說明跟著拿掉；音樂、文字不寫。
4. 剪輯器放在屬性面板（FEATURE_MAP）；四頁籤那一列很擠、換行會把影片擠小，不放進版面，改寫在檔名的提示裡。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import app as qt_app  # noqa: E402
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

    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x180:r=25:d=8",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", main], check=True)
    logos = []
    for name, color in (("red.png", "red"), ("blue.png", "blue")):
        path = os.path.join(tmp, name)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={color}:s=160x90", "-frames:v",
                        "1", path], check=True)
        logos.append(path)
    song = os.path.join(tmp, "bgm.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=3", song], check=True)

    def open_editor():
        win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
        win.resize(1440, 900)
        win.show()
        wait(100)
        p = win.player_panel
        p._ask_discard = lambda *a: "discard"
        p._ask_project_discard = lambda *a: "discard"
        p.open_video(main)
        for _ in range(200):
            if p.media_duration() > 7:
                break
            wait(50)
        return win, p

    win, p = open_editor()
    check("FEATURE_MAP 有這一列、放在屬性面板",
          any(path == "player_panel.layer_label" and where == "inspector" for _n, path, where in ed.FEATURE_MAP))

    # ----- 1 -----
    p.add_track("overlays", logos[0], at=1.0)
    wait(200)
    p.timeline.select_track_item("overlays", 0)
    wait(100)
    check("只有一段：不寫、藏起來", p.layer_label.text() == "" and not p.layer_label.isVisible(), p.layer_label.text())

    # ----- 2 -----
    p.add_track("overlays", logos[1], at=2.0)
    wait(200)
    p.timeline.select_track_item("overlays", 0)
    wait(100)
    check("先加的：被 1 段蓋住", p.layer_label.isVisible() and "被 1 段蓋住" in p.layer_label.text()
          and "蓋在" not in p.layer_label.text(), p.layer_label.text())
    check("在屬性面板裡看得到（不是只有提示）", p.layer_label.isVisibleTo(win) and p.layer_label.width() > 100,
          str(p.layer_label.width()))
    p.timeline.select_track_item("overlays", 1)
    wait(100)
    check("後加的：蓋在 1 段上面", "蓋在 1 段上面" in p.layer_label.text() and "被" not in p.layer_label.text(),
          p.layer_label.text())
    check("提示跟字一樣（被截掉時滑鼠停著看得到）", p.layer_label.toolTip() == p.layer_label.text())

    # ----- 3 -----
    p.tracks["overlays"][1]["at"] = 6.0
    p.refresh_tracks()
    wait(100)
    p.timeline.select_track_item("overlays", 1)
    wait(100)
    check("拖開不再重疊：說明拿掉", p.layer_label.text() == "" and not p.layer_label.isVisible(), p.layer_label.text())
    p.add_track("music", song, at=1.0)
    wait(200)
    p.timeline.select_track_item("music", 0)
    wait(100)
    check("音樂：不寫", not p.layer_label.isVisible())
    p.shutdown()
    win.close()

    # ----- 4 -----
    shell = qt_app.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    shell.resize(*qt_app.DEFAULT_SIZE)
    shell.show()
    wait(100)
    sp = shell.player_panel
    sp._ask_discard = lambda *a: "discard"
    sp._ask_project_discard = lambda *a: "discard"
    shell.tabs.setCurrentIndex(1)
    sp.open_video(main)
    for _ in range(200):
        if sp.media_duration() > 7:
            break
        wait(50)
    sp.add_track("overlays", logos[0], at=1.0)
    wait(200)
    sp.add_track("overlays", logos[1], at=2.0)
    wait(200)
    video_before = sp._video_rect()
    sp.timeline.select_track_item("overlays", 0)
    wait(150)
    check("四頁籤：上下層寫在檔名的提示裡", "被 1 段蓋住" in sp.prop_label.toolTip(), sp.prop_label.toolTip())
    check("四頁籤：那一行不放進版面、不顯示（也不會變成獨立的小視窗）",
          sp.layer_label.parentWidget() is None and not sp.layer_label.isVisible())
    check("四頁籤：影片畫面大小不變", sp._video_rect() == video_before, f"{video_before} → {sp._video_rect()}")
    sp.timeline.select_track_item("overlays", 1)
    wait(100)
    sp.tracks["overlays"][1]["at"] = 6.0
    sp.refresh_tracks()
    wait(100)
    sp.timeline.select_track_item("overlays", 1)
    wait(100)
    check("四頁籤：不再重疊時提示清掉", sp.prop_label.toolTip() == "", sp.prop_label.toolTip())
    sp.shutdown()
    shell.close()
    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

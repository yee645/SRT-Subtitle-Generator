# -*- coding: utf-8 -*-
"""
剪輯器版面 E-18h：矮的視窗（1280×720 筆電）時間軸可以縮、軌道上下捲。

之前時間軸固定整條攤開（約 380px），1280×720 時上面的預覽與兩側面板只剩 230px 左右，最下面的音樂軌還被切掉。
1. 1280×720：第一次顯示時時間軸最多佔上下的一半（TIMELINE_SHARE），上面至少一半；
   軌道區可以上下捲，捲到底看得到最下面那一軌（音樂）的底。橫向捲軸關掉（左右捲是時間軸自己的）。
2. 1440×900：跟之前一樣整條攤開，不用捲。
3. 使用者拖過中間那條分隔線之後，換左邊的頁不會被改回去（只有第一次顯示時分配）。
4. 軌道區最矮 TIMELINE_MIN_HEIGHT（再矮就捲）。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過矮視窗的時間軸")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QPoint, Qt, QTimer  # noqa: E402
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

    def wait_until(cond, limit=20000):
        waited = 0
        while not cond() and waited < limit:
            wait(50)
            waited += 50
        return cond()

    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25", "-t", "6",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", main], check=True)

    def editor(w, h):
        win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
        win.resize(w, h)
        win.show()
        wait(150)
        p = win.player_panel
        p.open_video(main)
        wait_until(lambda: p.timeline.duration > 0)
        wait(150)
        return win

    def close(win):
        p = win.player_panel
        p._ask_discard = lambda *a: "discard"
        p._ask_project_discard = lambda *a: "discard"
        p.shutdown()
        win.close()
        wait(30)

    ed.apply_initial_theme(app, "dark")
    # ----- 1 -----
    win = editor(1280, 720)
    top, bottom = win.vsplit.sizes()
    check("1280×720：時間軸最多佔一半", bottom <= (top + bottom) * ed.TIMELINE_SHARE + 2, (top, bottom))
    check("1280×720：上面（預覽與兩側）至少一半", top >= (top + bottom) * (1 - ed.TIMELINE_SHARE) - 2, (top, bottom))
    area = win.timeline_scroll
    bar = area.verticalScrollBar()
    check("1280×720：軌道區可以上下捲", bar.maximum() > 0, bar.maximum())
    check("橫向捲軸關掉（左右捲是時間軸自己的）",
          area.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff)
    bar.setValue(bar.maximum())
    wait(50)
    tl_view = win.player_panel.timeline
    music = tl_view.row_y["music"] + tl_view.row_h["music"]
    bottom_y = tl_view.mapTo(area.viewport(), QPoint(0, int(music))).y()
    check("捲到底：音樂軌的底看得到", 0 < bottom_y <= area.viewport().height(), (bottom_y, area.viewport().height()))
    # ----- 3 -----
    total = sum(win.vsplit.sizes())
    win.vsplit.setSizes([total - 200, 200])
    wait(30)
    mine = win.vsplit.sizes()
    win.show_section("smart")
    wait(50)
    win.show_section("media")
    wait(50)
    check("拖過分隔線後換頁不會被改回去", win.vsplit.sizes() == mine, (mine, win.vsplit.sizes()))
    # ----- 4 -----
    check("軌道區最矮 TIMELINE_MIN_HEIGHT", area.minimumHeight() == ed.TIMELINE_MIN_HEIGHT > 0)
    close(win)

    # ----- 2 -----
    win = editor(1440, 900)
    area = win.timeline_scroll
    check("1440×900：整條攤開，不用捲", area.verticalScrollBar().maximum() == 0, area.verticalScrollBar().maximum())
    check("1440×900：軌道區跟全部軌道一樣高", area.viewport().height() >= win.timeline_stack.height(),
          (area.viewport().height(), win.timeline_stack.height()))
    close(win)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("矮視窗的時間軸（E-18h）測試全數通過。")

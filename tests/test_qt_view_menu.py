# -*- coding: utf-8 -*-
"""
剪輯器 E-17g：檢視選單的頁面跟左邊圖示列一致。

之前左邊圖示列有六區（媒體、字幕、文字、效果、智慧剪輯、健檢），檢視選單只有五個，漏了「文字」。
1. 檢視選單最前面那一段＝圖示列的每一區，名字與順序一樣。
2. 每一項按下去：圖示列那一顆選起來、左側面板換到那一頁。
"""
import copy
import os
import shutil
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過檢視選單")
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

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    # ----- 1 -----
    items = dict(ed.MENUS)["檢視"]
    head = []
    for item in items:
        if item is None:
            break
        head.append(item)
    rail = [(key, label) for key, _icon, label, _tip in ed.RAIL]
    check("檢視選單第一段＝圖示列每一區（名字、順序一樣）", [h[0] for h in head] == [label for _k, label in rail],
          f"{[h[0] for h in head]} vs {[label for _k, label in rail]}")
    check("每一項都是切到那一區", [h[1] for h in head] == [f"@show_section:{key}" for key, _l in rail],
          [h[1] for h in head])
    # ----- 2 -----
    for key, label in reversed(rail):
        win.menu_actions[f"檢視/{label}"].trigger()
        wait(20)
        check(f"按「檢視/{label}」：圖示列選起來、換到那一頁", win.rail_buttons[key].isChecked()
              and win.left_stack.currentWidget() is win.left_pages[key])
    win.player_panel._ask_discard = lambda *a: "discard"
    win.player_panel._ask_project_discard = lambda *a: "discard"
    win.player_panel.shutdown()
    win.close()
    wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("檢視選單（E-17g）測試全數通過。")

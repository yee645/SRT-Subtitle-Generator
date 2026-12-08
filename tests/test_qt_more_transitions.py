# -*- coding: utf-8 -*-
"""
剪輯器 E-13c1：〔更多轉場〕（屬性面板接縫那一列，接縫下拉旁邊）。真的輸出在 test_transition_types.py。

1. 接縫下拉照舊只有硬切、溶接、黑場；旁邊〔更多轉場〕列出全部八種，每一種有說明。
2. 選白場：下拉多一項「接縫白場」並選它；長度能改；seam_transition 是白場；選單上白場打勾。
3. 再選圓形展開：下拉最後那一項換成它（不會越加越多）。選回溶接：下拉選溶接。
4. 存專案、再開：接縫是進階轉場也照樣還原（下拉補上那一項）。不認得的種類不收。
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

if PySide6 is None:
    print("SKIP 這個環境沒有 PySide6：略過〔更多轉場〕（真的輸出在 test_transition_types.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication, QToolButton  # noqa: E402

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

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "dark"
    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"

    def items():
        return [p.seam_combo.itemText(i) for i in range(p.seam_combo.count())]

    # ----- 1 -----
    check("接縫下拉照舊三項", items() == ["接縫硬切", "接縫溶接", "接縫黑場"])
    check("〔更多轉場〕在屬性面板、緊鄰接縫下拉", ed.region(win, "inspector").isAncestorOf(p.seam_more_btn)
          and p.seam_more_btn.parentWidget() is p.seam_combo.parentWidget())
    names = [a.text() for a in p.seam_menu.actions()]
    check("剪輯器裡寫全名〔更多轉場…〕、提示列出全部", p.seam_more_btn.text() == "更多轉場…"
          and all(label in p.seam_more_btn.toolTip() for label, _f in assemble.TRANSITIONS.values()))
    check("按〔更多轉場…〕就跳出這份選單", p.seam_more_btn.menu() is p.seam_menu
          and p.seam_more_btn.popupMode() == QToolButton.InstantPopup)
    check("列出全部八種", names == [label for label, _f in assemble.TRANSITIONS.values()], str(names))
    check("每一種有說明", all(a.toolTip() and a.toolTip() != a.text() for a in p.seam_menu.actions()))

    # ----- 2 -----
    p.seam_actions["fadewhite"].trigger()
    check("選白場：下拉多一項並選它", items()[-1] == "接縫白場" and len(items()) == 4
          and p.seam_combo.currentData() == "fadewhite")
    check("長度能改、seam_transition 是白場", p.seam_spin.isEnabled()
          and p.seam_transition() == {"type": "fadewhite", "duration": 0.5}, str(p.seam_transition()))
    check("選單上白場打勾、別的沒勾", p.seam_actions["fadewhite"].isChecked()
          and sum(a.isChecked() for a in p.seam_actions.values()) == 1)

    # ----- 3 -----
    p.seam_actions["circleopen"].trigger()
    check("再選圓形展開：最後那一項換掉（不會越加越多）", items() == ["接縫硬切", "接縫溶接", "接縫黑場", "接縫圓形展開"]
          and p.seam_combo.currentData() == "circleopen")
    p.seam_actions["dissolve"].trigger()
    check("選回溶接：下拉選溶接", p.seam_combo.currentData() == "dissolve" and p.seam_actions["dissolve"].isChecked())
    p.seam_combo.setCurrentIndex(0)
    check("下拉選硬切：選單都不勾、長度不能改", not any(a.isChecked() for a in p.seam_actions.values())
          and not p.seam_spin.isEnabled() and p.seam_transition() is None)

    # ----- 4 -----
    p.set_seam_type("slideright")
    state = p.project_state()
    check("專案記下進階轉場", state["seam"]["type"] == "slideright", str(state["seam"]))
    win2 = ed.EditorWindow(copy.deepcopy(cfg))
    win2.show()
    wait(50)
    p2 = win2.player_panel
    p2._ask_discard = lambda *a, **k: "discard"
    p2._ask_project_discard = lambda *a, **k: "discard"
    p2.apply_project(copy.deepcopy(state))
    wait(50)
    check("再開：下拉補上那一項並選它", p2.seam_combo.currentData() == "slideright"
          and p2.seam_combo.itemText(p2.seam_combo.count() - 1) == "接縫右推", str(p2.seam_combo.currentData()))
    check("不認得的種類不收", not p2.set_seam_type("zoomin") and p2.seam_combo.currentData() == "slideright")
    win2.close()
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("〔更多轉場〕（E-13c1）介面測試全數通過。")

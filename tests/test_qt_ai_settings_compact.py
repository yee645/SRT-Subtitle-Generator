# -*- coding: utf-8 -*-
"""
E-24b：AI 助手設定選「不使用」時不留大片空白（`gui_qt/ai_dialog.py`）。

1. 選「不使用」：模式那一塊的高度就是那一行說明的高度，「要用哪些 AI 功能」緊接在下面。
2. 換成本機、雲端：那一頁整頁露出來（欄位都看得到，沒有被壓扁）；換回不使用又縮回去。
"""
import copy
import os
import sys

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
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import ai_dialog  # noqa: E402

    app = QApplication.instance() or QApplication([])
    dlg = ai_dialog.AIDialog(copy.deepcopy(config.DEFAULT_CONFIG))
    dlg.show()
    app.processEvents()

    def state(mode):
        dlg.mode_buttons[mode].setChecked(True)
        app.processEvents()
        page = dlg.pages.currentWidget()
        return dlg.pages.height(), page.sizeHint().height(), dlg.features_group.y()

    # ----- 1 -----
    off_h, off_hint, off_y = state("off")
    check("不使用：模式那一塊只有那行說明高", off_h <= off_hint + 4, f"{off_h} {off_hint}")
    # ----- 2 -----
    for mode in ("local", "cloud"):
        h, hint, y = state(mode)
        check(f"{mode}：整頁露出來", h >= hint, f"{h} {hint}")
        check(f"{mode}：功能那一塊往下移", y > off_y + 40, f"{y} {off_y}")
    back_h, _hint, back_y = state("off")
    check("換回不使用：縮回去", back_h == off_h and back_y == off_y, f"{back_h} {back_y}")
    dlg.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

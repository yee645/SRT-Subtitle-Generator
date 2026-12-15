# -*- coding: utf-8 -*-
"""
E-23c：介面字級好找（`subtitle/editorguide.py` 的 NEW_IN_EDITOR）。

1. 版面介紹有「字太小」那一條：寫在選單「檢視」→「字級」、選項名稱跟選單一樣（大、特大）、
   說清楚 Ctrl+＝ 是時間軸拉近不是放大字。
2. 介紹全文看得到這一條；快捷鍵表 Ctrl+= 那一列照舊是時間軸拉近（跟 3.2 文件的表一致，不改）。
3. 剪輯器「檢視」選單真的有「字級」，選項就是介紹寫的那幾個；介紹視窗裡也看得到這一條。
"""
import copy
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import designtokens, editorguide as eg  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
item = dict(eg.NEW_IN_EDITOR).get("字太小", "")
check("介紹有「字太小」那一條", bool(item))
check("寫在選單「檢視」→「字級」", "「檢視」→「字級」" in item, item)
labels = [label for _k, label, _f in designtokens.FONT_SCALES]
check("選項名稱跟選單一樣", all(f"{name}" in item for name in labels[1:]), str(labels))
check("說清楚 Ctrl+＝ 不會放大字", "Ctrl+＝" in item and "不會放大字" in item, item)

# ----- 2 -----
body = eg.body_text()
check("介紹全文看得到", "◆ 字太小" in body and item in body)
check("快捷鍵表 Ctrl+= 照舊是時間軸拉近", dict(eg.KEYS).get("Ctrl+=／Ctrl+-／Shift+Z", "").startswith("時間軸拉近"))

# ----- 3 -----
try:
    import PySide6  # noqa: F401
except ImportError:
    PySide6 = None
if PySide6 is None:
    print("SKIP 這個環境沒有 PySide6（選單部分）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402

    app = QApplication.instance() or QApplication([])
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    view = next((a.menu() for a in win.menuBar().actions() if a.text() == "檢視"), None)
    sub = next((a.menu() for a in view.actions() if a.menu() and a.text() == "字級"), None) if view else None
    check("「檢視」選單有「字級」", sub is not None)
    check("字級選項就是介紹寫的那幾個", sub is not None and [a.text() for a in sub.actions()] == labels,
          str([a.text() for a in sub.actions()]) if sub else "")
    win.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

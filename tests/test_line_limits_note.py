# -*- coding: utf-8 -*-
"""
E-33f：生成字幕前講每行最多幾個字、在哪裡改（`subtitle/profiles.py`、`gui_qt/generate_dialog.py`）。

每行字數其實在「字幕樣式…」的斷句設定裡（中文單行上限、英文單行上限），但試用的人找不到。

1. line_limits_text：照斷句設定講中文幾字、英文幾個字母；沒設照預設（18、45）；超出範圍照夾限後的講。
2. 生成字幕視窗（剪輯器）：說明裡有這一句、講斷句設定在哪裡改；改了斷句設定再打開，數字跟著換。
"""
import copy
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import profiles  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
check("沒設：照預設 18 字、45 個字母", profiles.line_limits_text(None) == "每行最多：中文 18 字、英文 45 個字母",
      profiles.line_limits_text(None))
check("照設定", profiles.line_limits_text({"max_chars_cjk": 12, "max_chars_latin": 30})
      == "每行最多：中文 12 字、英文 30 個字母")
odd = profiles.line_limits_text({"max_chars_cjk": 999, "max_chars_latin": 1})
check("超出範圍：照夾限後的講（跟斷句真的用的一樣）", odd == "每行最多：中文 40 字、英文 10 個字母", odd)

# ----- 2 -----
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
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt.generate_dialog import GenerateDialog  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    p = win.player_panel

    def open_generate():  # 沒開影片時 open_generate 不開；直接建同一個視窗、照打開時一樣 prepare
        d = GenerateDialog(p, win)
        d.prepare()
        return d

    dlg = open_generate()
    text = dlg.notice.text()
    check("生成視窗：講每行最多幾個字", "每行最多：中文 18 字、英文 45 個字母" in text, text)
    check("生成視窗：講每行字數在斷句設定裡改", "每行字數" in text and "斷句設定" in text, text)
    dlg.close()
    p._config["segmentation"] = dict(p._config.get("segmentation") or {}, max_chars_cjk=14)
    dlg = open_generate()
    check("改了斷句設定再打開：數字跟著換", "中文 14 字" in dlg.notice.text(), dlg.notice.text())
    dlg.close()
    win.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

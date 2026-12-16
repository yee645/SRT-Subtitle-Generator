# -*- coding: utf-8 -*-
"""
E-24c：即時查譯在字級特大時不壓扁（`gui_qt/quicklookup_dialog.py`）。

1. 查譯頁放在可以捲動的區域裡（頁籤上的是捲動區域，裡面才是查譯頁）。
2. 字級特大、視窗已經到螢幕高度：中文翻譯、關鍵詞兩個框至少 MIN_TEXT_LINES 行高；
   查譯頁不被壓到比它最少需要的高度還矮（放不下就捲動，捲軸出現）。
3. 標準字級時照舊放得下，不需要捲動。
"""
import copy
import os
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
    print("SKIP 這個環境沒有 PySide6")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import quicklookup_dialog as qd  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def measure(scale):
        win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
        win.resize(1280, 800)
        win.set_font_scale(scale)
        win.show()
        wait(100)
        dlg = win.open_lookup()
        wait(300)
        scroll = dlg.tabs.widget(0)
        page = scroll.widget() if isinstance(scroll, QScrollArea) else scroll
        line = dlg.dst_text.fontMetrics().lineSpacing()
        dlg.term_text.setStyleSheet("font-size: 30px")  # 字更大時最少高度跟著變（照目前字型算，不是建立時寫死）
        big_min = (dlg.term_text.minimumSizeHint().height(), dlg.term_text.fontMetrics().lineSpacing())
        out = {"scroll": scroll, "page": page, "dst": dlg.dst_text.height(), "term": dlg.term_text.height(),
               "line": line, "page_h": page.height(), "page_min": page.minimumSizeHint().height(),
               "bar": scroll.verticalScrollBar().isVisible() if isinstance(scroll, QScrollArea) else False,
               "dlg_h": dlg.height(), "big_min": big_min}
        dlg.close()
        win.close()
        wait(50)
        return out

    big = measure("xlarge")
    # ----- 1 -----
    check("查譯頁在捲動區域裡", isinstance(big["scroll"], QScrollArea) and big["page"] is not big["scroll"])
    # ----- 2 -----
    need = big["line"] * qd.MIN_TEXT_LINES
    check("特大：中文翻譯框至少三行高", big["dst"] >= need, f"{big['dst']} < {need}")
    check("特大：關鍵詞框至少三行高", big["term"] >= need, f"{big['term']} < {need}")
    check("特大：查譯頁沒有被壓扁", big["page_h"] >= big["page_min"], f"{big['page_h']} < {big['page_min']}")
    check("特大：放不下就捲動", big["bar"], str(big))
    check("字更大：最少高度照新字型算", big["big_min"][0] >= big["big_min"][1] * qd.MIN_TEXT_LINES, str(big["big_min"]))
    # ----- 3 -----
    std = measure("standard")
    check("標準字級：不用捲動", not std["bar"], str(std))
    check("標準字級：兩個框也至少三行", std["dst"] >= std["line"] * qd.MIN_TEXT_LINES
          and std["term"] >= std["line"] * qd.MIN_TEXT_LINES, str(std))

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

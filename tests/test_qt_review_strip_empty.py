# -*- coding: utf-8 -*-
"""
E-30b：四頁籤①審片助手的段落色條還沒有段落時寫一行說明（`gui_qt/review_panel.py` 的 STRIP_EMPTY、SegmentStrip.empty_text）。

1. 還沒分析：色條上寫 STRIP_EMPTY（寬度夠時完整、太窄時尾端省略），淺色、深色都真的畫出字（不是一條空白）。
2. 有段落之後：不寫字，只畫色塊。
3. 剪輯器：色條空的時候照舊整條藏起來（說明只在四頁籤看得到）。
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
    from PySide6.QtGui import QPalette  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import app as qt_app  # noqa: E402
    from gui_qt import review_panel as rpm  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def text_pixels(strip):
        """色條中間那一列、跟底色差很多的像素數（畫了字才會有）。"""
        img = strip.grab().toImage()
        base = strip.palette().color(QPalette.AlternateBase)
        y = img.height() // 2
        count = 0
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            if abs(c.red() - base.red()) + abs(c.green() - base.green()) + abs(c.blue() - base.blue()) > 60:
                count += 1
        return count

    for theme in ("light", "dark"):
        qt_app.apply_theme(app, theme)
        cfg = copy.deepcopy(config.DEFAULT_CONFIG)
        cfg["theme"] = theme
        win = qt_app.MainWindow(cfg)
        win.resize(1366, 768)
        win.show()
        wait(200)
        strip = win.review_panel.strip
        # ----- 1 -----
        check(f"{theme}：還沒分析，色條寫說明", strip.empty_text() == rpm.STRIP_EMPTY, strip.empty_text())
        check(f"{theme}：說明真的畫出來", text_pixels(strip) > 20, str(text_pixels(strip)))
        strip.resize(120, strip.height())
        check(f"{theme}：太窄時尾端省略", strip.empty_text().endswith("…") and len(strip.empty_text()) < len(rpm.STRIP_EMPTY),
              strip.empty_text())
        strip.resize(win.review_panel.width(), strip.height())
        # ----- 2 -----
        strip.set_items([{"start": 0.0, "end": 5.0, "keep": True, "kind": "speech", "tags": []},
                         {"start": 5.0, "end": 9.0, "keep": False, "kind": "silence", "tags": []}], 9.0)
        wait(50)
        check(f"{theme}：有段落之後不寫字", strip.empty_text() == "")
        strip.update()
        wait(30)
        check(f"{theme}：有段落之後畫色塊", text_pixels(strip) > strip.width() // 2, str(text_pixels(strip)))
        strip.set_items([], 0.0)
        wait(50)
        check(f"{theme}：清空之後又寫說明", strip.empty_text() == rpm.STRIP_EMPTY)
        win.close()

    # ----- 3 -----
    from gui_qt import editor as ed  # noqa: E402
    editor = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    editor.show()
    editor.show_section("smart")
    wait(150)
    check("剪輯器：色條空的時候照舊藏起來", editor.review_panel.strip.isHidden())
    editor.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

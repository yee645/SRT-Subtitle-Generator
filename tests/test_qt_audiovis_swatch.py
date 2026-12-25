# -*- coding: utf-8 -*-
"""
E-31b：音訊轉影片〔選顏色…〕上畫目前的波形顏色（`gui_qt/audiovis_dialog.py` 的 _sync_swatch）。

1. 打開時按鈕上就有色塊，色塊中間的顏色就是色碼欄的顏色。
2. 改色碼欄：色塊跟著換；色碼打錯（不是 #RRGGBB）時拿掉色塊。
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
    from PySide6.QtGui import QColor  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import app as qt_app  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def center_color(btn):
        icon = btn.icon()
        if icon.isNull():
            return None
        img = icon.pixmap(14, 14).toImage()
        return img.pixelColor(img.width() // 2, img.height() // 2).name()

    win = qt_app.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.show()
    wait(100)
    dlg = win.open_audiovis()
    wait(100)
    # ----- 1 -----
    start = dlg.color_edit.text().strip()
    check("打開時按鈕上有色塊、顏色就是色碼欄的", center_color(dlg.color_btn) == QColor(start).name(),
          f"{center_color(dlg.color_btn)} vs {start}")
    # ----- 2 -----
    dlg.color_edit.setText("#ff0000")
    check("改色碼：色塊跟著換", center_color(dlg.color_btn) == "#ff0000", str(center_color(dlg.color_btn)))
    dlg.color_edit.setText("紅色")
    check("色碼打錯：拿掉色塊", dlg.color_btn.icon().isNull())
    dlg.color_edit.setText("#00ff0")
    check("少一碼：也拿掉色塊", dlg.color_btn.icon().isNull())
    dlg.color_edit.setText("#00FF00")
    check("大寫色碼：照樣畫", center_color(dlg.color_btn) == "#00ff00", str(center_color(dlg.color_btn)))
    dlg.close()
    win.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

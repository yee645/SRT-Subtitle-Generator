# -*- coding: utf-8 -*-
"""
E-32c：進階輸出設定視窗放不下時捲動（`gui_qt/export_settings.py`，沿用 E-27a 的 `gui_qt/fit_scroll.py`）。

字級特大時這個視窗最少要 750px 高，1366×768 筆電扣掉工作列放不下，〔套用〕〔取消〕會跑到螢幕外面。

1. 欄位與說明在捲動區域裡；〔恢復預設〕〔套用〕〔取消〕在捲動區外面。
2. 標準、大、特大字級：視窗的最小高度在 1366×768 筆電放得下（≤ LAPTOP_ROOM）；打開時不超過螢幕可用範圍。
3. 螢幕放得下時照內容開高、不出現捲軸，欄位不被壓到比建議高度矮太多（不小於最少需要的高度）。
4. 視窗拉矮：出現直捲軸，三顆按鈕整顆都在視窗裡、照建議高度。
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
    from PySide6.QtCore import QEventLoop, QRect, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import export_settings as es  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from gui_qt.fit_scroll import FitScroll  # noqa: E402
    from subtitle import outputspec  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    LAPTOP_ROOM = 728  # 1366×768 扣掉 40px 工作列
    SHORT = 480

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def inside(widget, top):
        rect = QRect(widget.mapTo(top, widget.rect().topLeft()), widget.size())
        return top.rect().contains(rect)

    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1366, 768)
    win.show()
    wait(100)
    for scale in ("standard", "large", "xlarge"):
        win.set_font_scale(scale)
        dlg = es.ExportSettingsDialog(outputspec.DEFAULT, 60.0, win)
        dlg.show()
        wait(150)
        buttons = (dlg.reset_btn, dlg.ok_btn, dlg.cancel_btn)
        # ----- 1 -----
        check(f"{scale}：欄位在捲動區域裡", isinstance(dlg.body_scroll, FitScroll)
              and dlg.body_scroll.widget().isAncestorOf(dlg.video_box)
              and dlg.body_scroll.widget().isAncestorOf(dlg.audio_box)
              and dlg.body_scroll.widget().isAncestorOf(dlg.estimate_label))
        check(f"{scale}：三顆按鈕在捲動區外面", not any(dlg.body_scroll.isAncestorOf(b) for b in buttons))
        # ----- 2 -----
        room = dlg.screen().availableGeometry()
        check(f"{scale}：最小高度在 1366×768 筆電放得下", dlg.minimumSizeHint().height() <= LAPTOP_ROOM,
              str(dlg.minimumSizeHint().height()))
        check(f"{scale}：打開時不超過螢幕", dlg.height() <= room.height() and dlg.width() <= room.width(),
              f"{dlg.size()} {room}")
        # ----- 3 -----
        page = dlg.body_scroll.widget()
        bar = dlg.body_scroll.verticalScrollBar()
        m = dlg.layout().contentsMargins()
        want = page.sizeHint().height() + dlg.ok_btn.height() + dlg.layout().spacing() + m.top() + m.bottom()
        if want <= room.height():
            check(f"{scale}：放得下：照內容開高、沒有捲軸", dlg.height() >= want and not bar.isVisible(),
                  f"{dlg.height()} want {want} bar {bar.isVisible()}")
        else:
            check(f"{scale}：放不下：開到螢幕高", dlg.height() == room.height(), f"{dlg.height()} {room.height()}")
        check(f"{scale}：頁面不小於最少需要的高度", page.height() >= page.minimumSizeHint().height(),
              f"{page.height()} min {page.minimumSizeHint().height()}")
        # ----- 4 -----
        dlg.resize(dlg.width(), SHORT)
        wait(150)
        check(f"{scale}：拉矮：出現直捲軸", bar.isVisible() and bar.maximum() > 0, f"{bar.isVisible()} {bar.maximum()}")
        check(f"{scale}：拉矮：三顆按鈕整顆在視窗裡",
              all(b.isVisible() and inside(b, dlg) for b in buttons))
        check(f"{scale}：拉矮：按鈕照建議高度",
              all(b.height() >= b.sizeHint().height() for b in buttons),
              str([(b.height(), b.sizeHint().height()) for b in buttons]))
        dlg.close()
    win.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

# -*- coding: utf-8 -*-
"""
E-27a：字幕樣式視窗放不下時捲動，不壓扁欄位（`gui_qt/style_panel.py`、`gui_qt/fit_scroll.py`）。

1. 內容放在捲動區域裡；〔還原成打開時的樣式〕〔關閉〕在捲動區外面。
2. 標準與特大字級：視窗不超過螢幕可用的範圍；放不下時出現捲軸。
3. 欄位不被壓到比它最少需要的還小：底條顏色按鈕的字不被切掉，字級、斷句的數字框照建議高度。
4. 螢幕放得下時照內容開寬、開高（不出現橫向捲軸），放不下時開到螢幕大小；至少 MIN_WIDTH。
5. 即時查譯照舊用同一套（E-24c）。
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
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import fit_scroll  # noqa: E402
    from gui_qt import quicklookup_dialog as qd  # noqa: E402
    from gui_qt import style_panel  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def run(scale):
        win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
        win.resize(1280, 800)
        win.set_font_scale(scale)
        win.show()
        wait(100)
        win.cue_panel.style_btn.click()
        wait(300)
        dlg = win.cue_panel.style_dialog
        scroll = dlg.body_scroll
        page = scroll.widget()
        room = dlg.screen().availableGeometry()
        check(f"{scale}：內容在捲動區域裡", isinstance(scroll, fit_scroll.FitScroll)
              and page.isAncestorOf(dlg.look_box) and page.isAncestorOf(dlg.segmentation_box))
        check(f"{scale}：〔關閉〕〔還原〕在捲動區外面", not page.isAncestorOf(dlg.close_btn)
              and not page.isAncestorOf(dlg.reset_btn) and dlg.close_btn.isVisible())
        check(f"{scale}：視窗不超過螢幕", dlg.width() <= room.width() and dlg.height() <= room.height(),
              f"{dlg.size()} {room}")
        need = page.minimumSizeHint()
        check(f"{scale}：頁面不被壓到比最少需要的小", page.width() >= need.width() and page.height() >= need.height(),
              f"{page.size()} {need}")
        btn = dlg.box_color_btn
        check(f"{scale}：底條顏色按鈕的字不被切掉", btn.width() >= btn.sizeHint().width(),
              f"{btn.width()} < {btn.sizeHint().width()}")
        spin = dlg.size_spin
        check(f"{scale}：字級數字框照建議高度", spin.height() >= spin.sizeHint().height(),
              f"{spin.height()} {spin.sizeHint().height()}")
        bar = scroll.verticalScrollBar()
        if need.height() > scroll.viewport().height():
            check(f"{scale}：放不下時有直捲軸", bar.isVisible() and bar.maximum() > 0)
        m = dlg.layout().contentsMargins()
        fits_wide = need.width() + bar.sizeHint().width() + m.left() + m.right() <= room.width()
        check(f"{scale}：螢幕放得下就照內容開高（最高到螢幕）",
              dlg.height() >= min(need.height() + dlg.close_btn.height() + m.top() + m.bottom(), room.height()),
              f"{dlg.height()} need {need.height()} room {room.height()}")
        check(f"{scale}：螢幕放得下就照內容開寬（最寬到螢幕）",
              dlg.width() >= min(need.width() + bar.sizeHint().width() + m.left() + m.right(), room.width()),
              f"{dlg.width()} need {need.width()} room {room.width()}")
        print("  寬度放得下" if fits_wide else "  寬度放不下（螢幕比內容窄）")
        if fits_wide:
            check(f"{scale}：螢幕夠寬時沒有橫向捲軸", not scroll.horizontalScrollBar().isVisible())
        check(f"{scale}：至少 MIN_WIDTH 或螢幕寬", dlg.width() >= min(style_panel.MIN_WIDTH, room.width()), f"{dlg.width()}")
        dlg.close()
        win.close()
        return need

    std = run("standard")
    big = run("xlarge")
    check("特大字級的內容比標準大", big.width() > std.width() and big.height() > std.height(), f"{std} {big}")
    check("即時查譯用同一套", qd._FitScroll is fit_scroll.FitScroll and qd._LookupPage is fit_scroll.FitPage)

print()
print("全部通過" if not failures else f"{len(failures)} 項失敗：{failures}")
sys.exit(1 if failures else 0)

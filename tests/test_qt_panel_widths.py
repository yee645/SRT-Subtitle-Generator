# -*- coding: utf-8 -*-
"""
剪輯器 E-12a：剛打開剪輯器時三欄照設計寬度擺。

原本建構時 splitter 還沒拿到真實寬度，setSizes 的值被等比例縮掉：1440×900 打開時左側只有 300px，
媒體頁要 312px → 橫捲軸、〔移除〕只露一半、說明字被切。
1. 1440×900 剛打開（還沒開影片）：左側＝媒體頁的寬度、屬性面板＝INSPECTOR_FIRST_WIDTH（一直以來的 240）；媒體頁沒有橫捲軸、按鈕整顆看得到。
2. 只在第一次顯示時擺：之後使用者拉的寬度，藏起來再顯示不會被改回去；拉得比設計寬的不縮。
3. 最小視窗（1100×700）剛打開：預覽區不比它的最窄寬度窄，左側面板照樣放得下媒體頁。
4. 字放大（大）的設定打開：兩邊跟著放寬。
5. 最小視窗＋特大字（兩邊要的加起來放不下）：預覽區照樣不比最窄寬度窄。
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
    print("SKIP 這個環境沒有 PySide6")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QPoint, QTimer  # noqa: E402
    from PySide6.QtWidgets import QAbstractButton, QApplication, QScrollArea  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import designtokens  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def fresh(size, cfg=None):
        win = ed.EditorWindow(cfg or copy.deepcopy(config.DEFAULT_CONFIG))
        win.resize(*size)
        win.show()
        wait(200)
        return win

    def media_clipped(win):
        """媒體頁：有沒有橫捲軸、有沒有看得到的按鈕右邊被捲動區切掉。"""
        page = win.left_pages["media"]
        areas = [a for a in [page, *page.findChildren(QScrollArea)] if isinstance(a, QScrollArea) and a.isVisible()]
        bars = [a for a in areas if a.horizontalScrollBar().isVisible()]
        cut = []
        for area in areas:
            view = area.viewport()
            for b in area.widget().findChildren(QAbstractButton):
                if b.isVisible():
                    right = b.mapTo(view, QPoint(b.width(), 0)).x()
                    if right > view.width():
                        cut.append(f"{b.text()}:{right}>{view.width()}")
        return bool(areas), bars, cut

    # ----- 1 -----
    win = fresh((1440, 900))
    sizes = win.hsplit.sizes()
    check("1440×900 剛打開：在媒體頁", win.current_section() == "media", win.current_section())
    check("左側＝媒體頁的寬度", sizes[0] == ed.SECTION_WIDTH["media"], sizes)
    check("屬性面板＝剛打開的寬度（預覽是主角）", sizes[2] == ed.INSPECTOR_FIRST_WIDTH, sizes)
    found, bars, cut = media_clipped(win)
    check("（準備）找得到媒體頁的捲動區", found)
    check("媒體頁沒有橫捲軸", not bars, len(bars))
    check("媒體頁的按鈕整顆看得到", not cut, cut)

    # ----- 2 -----
    total = sum(sizes)
    win.hsplit.setSizes([380, total - 380 - 330, 330])
    wait(30)
    moved = win.hsplit.sizes()
    win.hide()
    wait(30)
    win.show()
    wait(100)
    check("藏起來再顯示：使用者拉的寬度不變", win.hsplit.sizes() == moved, f"{moved} → {win.hsplit.sizes()}")
    check("拉得比設計寬：再擺一次也不縮", win.fit_panel_widths() == moved, win.hsplit.sizes())
    win.close()

    # ----- 3 -----
    win = fresh(tuple(ed.EDITOR_MIN))
    sizes = win.hsplit.sizes()
    check("最小視窗：預覽區不比最窄寬度窄", sizes[1] >= win._preview_panel.minimumWidth(),
          f"{sizes} min={win._preview_panel.minimumWidth()}")
    check("最小視窗：左側照樣是媒體頁的寬度", sizes[0] == ed.SECTION_WIDTH["media"], sizes)
    _found, bars, cut = media_clipped(win)
    check("最小視窗：媒體頁沒有橫捲軸、按鈕沒被切", not bars and not cut, (len(bars), cut))
    win.close()

    # ----- 4 -----
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["qt_font_scale"] = "large"
    win = fresh((1440, 900), cfg)
    factor = designtokens.font_scale("large")
    sizes = win.hsplit.sizes()
    check("（準備）字是大的", win.font_scale == "large" and factor > 1, win.font_scale)
    check("字放大：左側、屬性面板跟著放寬", sizes[0] >= round(ed.SECTION_WIDTH["media"] * factor)
          and sizes[2] >= round(ed.INSPECTOR_FIRST_WIDTH * factor), sizes)
    win.close()

    # ----- 5 -----
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["qt_font_scale"] = "xlarge"
    win = fresh(tuple(ed.EDITOR_MIN), cfg)
    sizes = win.hsplit.sizes()
    want = round(ed.SECTION_WIDTH["media"] * designtokens.font_scale("xlarge")) + \
        round(ed.INSPECTOR_FIRST_WIDTH * designtokens.font_scale("xlarge"))
    check("（準備）最小視窗＋特大字：兩邊要的加起來放不下", want > sum(sizes) - win._preview_panel.minimumWidth(),
          (want, sizes, win._preview_panel.minimumWidth()))
    check("放不下：預覽區照樣不比最窄寬度窄", sizes[1] >= win._preview_panel.minimumWidth(),
          f"{sizes} min={win._preview_panel.minimumWidth()}")
    win.close()
    wait(50)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

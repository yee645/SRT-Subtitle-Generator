# -*- coding: utf-8 -*-
"""
E-30a：四頁籤④輸出與發佈在矮視窗不壓扁（`gui_qt/output_panel.py` 的 body_page、body_scroll）。

1. 輸出設定與品牌套版放在「放不下才捲動」的區域裡；進度與結果在區域外面（下方）。
2. 1366×768 這類矮視窗：④頁每一顆看得到的按鈕、小標題、勾選框都不比自己建議的高度矮（不被壓扁），
   〔匯出 SRT…〕那排完整；放不下的部分出現垂直捲軸。
3. 視窗夠高時不出現捲軸。
4. 剪輯器的匯出視窗照樣把「輸出」「品牌套版」搬過去；它自己會捲動，輸出設定拿出④的捲動區域，不做捲動裡再捲動。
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
    from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel  # noqa: E402

    import config  # noqa: E402
    from gui_qt import app as qt_app  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from gui_qt.fit_scroll import FitScroll  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    win = qt_app.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    out = win.output_panel
    win.tabs.setCurrentIndex(3)
    win.resize(1366, 768)
    win.show()
    wait(200)

    # ----- 1 -----
    scroll = getattr(out, "body_scroll", None)
    check("有捲動區域（放不下才捲）", isinstance(scroll, FitScroll))
    if isinstance(scroll, FitScroll):
        check("輸出設定在捲動區域裡", out.body_page.isAncestorOf(out.output_box))
        check("品牌套版在捲動區域裡", out.body_page.isAncestorOf(out.branding))
        check("進度與結果在捲動區域外面、排在下面", not out.body_page.isAncestorOf(out.status_area)
              and out.layout().indexOf(out.status_area) > out.layout().indexOf(scroll))

    # ----- 2 -----
    def squashed():
        bad = []
        for w in out.output_box.findChildren(QAbstractButton) + out.branding.findChildren(QAbstractButton) + \
                [out.single_heading]:
            if w.isVisibleTo(out) and w.height() < w.sizeHint().height():
                bad.append((w.text() if hasattr(w, "text") else type(w).__name__, w.height(), w.sizeHint().height()))
        return bad

    available = win.screen().availableGeometry().height()
    win.resize(1366, min(768, available))
    wait(200)
    bad = squashed()
    check("矮視窗：按鈕、小標題、勾選框都沒被壓扁", not bad, str(bad[:5]))
    check("矮視窗：〔匯出 SRT…〕那排完整", all(b.height() >= b.sizeHint().height() for b in out.export_btns.values()),
          str([(b.height(), b.sizeHint().height()) for b in out.export_btns.values()]))
    heading = out.single_heading
    check("矮視窗：「只做單獨一件事」的字沒被切掉", heading.height() >= heading.fontMetrics().height(),
          (heading.height(), heading.fontMetrics().height()))
    if isinstance(scroll, FitScroll):
        check("矮視窗：放不下的部分出現垂直捲軸", scroll.verticalScrollBar().maximum() > 0,
              str(scroll.verticalScrollBar().maximum()))
        labels = [w for w in out.output_box.findChildren(QLabel) if w.isVisibleTo(out) and not w.wordWrap()]
        check("矮視窗：不換行的標籤沒被壓扁", all(w.height() >= w.sizeHint().height() for w in labels),
              str([(w.text(), w.height()) for w in labels if w.height() < w.sizeHint().height()][:3]))

    # ----- 3 -----
    win.resize(1366, 1800)
    wait(200)
    if isinstance(scroll, FitScroll):
        tall_ok = win.height() >= 1700
        check("視窗夠高：沒有捲軸", (not tall_ok) or scroll.verticalScrollBar().maximum() == 0,
              f"{win.height()} {scroll.verticalScrollBar().maximum()}")
    win.close()

    # ----- 4 -----
    from gui_qt import editor as ed  # noqa: E402
    editor = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    editor.show()
    wait(100)
    eout = editor.output_panel
    dlg = editor.open_export() if hasattr(editor, "open_export") else None
    wait(100)
    check("剪輯器：輸出與品牌套版搬進匯出視窗", dlg is not None and dlg.isAncestorOf(eout.output_box)
          and dlg.isAncestorOf(eout.branding))
    check("剪輯器：不做捲動裡再捲動（輸出設定不在④的捲動區域裡、那個區域藏起來）",
          not eout.body_page.isAncestorOf(eout.output_box) and eout.body_scroll.isHidden())
    check("剪輯器：輸出設定照樣排在進度與結果上面", eout.layout().indexOf(eout.output_box) >= 0
          and eout.layout().indexOf(eout.output_box) < eout.layout().indexOf(eout.body_scroll))
    if dlg is not None:
        dlg.close()
    editor.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

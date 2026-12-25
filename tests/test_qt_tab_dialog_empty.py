# -*- coding: utf-8 -*-
"""
E-31a：四頁籤的系列一致性比對與批次一鍵完成，清單空的時候寫說明（`gui_qt/series_dialog.py`、`gui_qt/batch_dialog.py`）。

1. 系列一致性比對：影片清單空的時候清單中間寫 FILES_EMPTY（不算清單的一列）；加了影片就藏起來、清空又出現；
   比對報告空的時候的提示文字是 REPORT_EMPTY。
2. 批次一鍵完成：結果表空的時候寫 RESULT_EMPTY；處理中改寫 RESULT_BUSY；有結果就藏起來。
3. 說明裡的按鈕名稱跟畫面上的按鈕對得上。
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
    from gui_qt import app as qt_app  # noqa: E402
    from gui_qt import batch_dialog as bd  # noqa: E402
    from gui_qt import series_dialog as sd  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    win = qt_app.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1366, 768)
    win.show()
    wait(100)

    # ----- 1 -----
    dlg = win.health_panel.open_series()
    wait(100)
    hint = dlg.files_empty
    check("系列：清單空的時候有說明", hint.isVisible() and hint.text() == sd.FILES_EMPTY, hint.text())
    check("系列：說明畫在清單裡、不算一列", hint.parentWidget() is dlg.file_list.viewport() and dlg.file_list.count() == 0)
    check("系列：說明的按鈕名稱對得上", f"〔{dlg.add_btn.text()}〕" in hint.text()
          and f"〔{dlg.add_current_btn.text()}〕" in hint.text(), hint.text())
    paths = []
    for n in (1, 2):
        path = os.path.join(tmp, f"第{n}集.mp4")
        open(path, "wb").close()
        paths.append(path)
    dlg.add_paths(paths)
    wait(30)
    check("系列：加了影片就藏起來", hint.isHidden() and dlg.file_list.count() == 2)
    dlg.clear_files()
    wait(30)
    check("系列：清空又出現", hint.isVisible())
    check("系列：報告空的時候有提示", dlg.report.placeholderText() == sd.REPORT_EMPTY
          and f"〔{dlg.run_btn.text()}〕" in sd.REPORT_EMPTY, dlg.report.placeholderText())
    dlg.close()

    # ----- 2 -----
    bdlg = win.open_batch()
    wait(100)
    hint = bdlg.result_empty
    check("批次：結果表空的時候有說明", hint.isVisible() and hint.text() == bd.RESULT_EMPTY, hint.text())
    check("批次：說明畫在結果表裡", hint.parentWidget() is bdlg.result_tree.viewport())
    check("批次：說明的按鈕名稱對得上", f"〔{bdlg.start_btn.text()}〕" in hint.text(), hint.text())
    bdlg.worker.busy = True
    bdlg.refresh()
    check("批次：處理中改寫", hint.isVisible() and hint.text() == bd.RESULT_BUSY, hint.text())
    bdlg._on_finished([{"path": os.path.join(tmp, "a.mp4"), "ok": False, "error": "找不到檔案"}])
    wait(30)
    check("批次：有結果就藏起來", hint.isHidden() and bdlg.result_tree.topLevelItemCount() == 1)
    bdlg.worker.busy = False
    bdlg.close()
    win.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

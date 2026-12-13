# -*- coding: utf-8 -*-
"""
剪輯器 E-19e：字幕辨識設定好找。

第三次群體試用評估：辨識模型與專有名詞提示藏在右上角〔金鑰〕裡，模型下拉只有 tiny～large 英文名稱。
1. 右上角那顆改寫「轉寫與金鑰」（跟其他說明裡寫的〔轉寫與金鑰…〕一致），提示寫出模型、語言、專有名詞提示與金鑰。
2. 1280 寬的視窗：右上角幾顆按鈕的字都放得下（沒有被截）、〔匯出〕還在視窗裡。
3. 轉寫設定的模型選項文字照舊是模型名稱；每一項有白話提示；下面一行說明跟著選的模型變。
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
    print("SKIP 這個環境沒有 PySide6：略過轉寫設定入口")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from gui_qt import transcribe_dialog as tdlg  # noqa: E402
    from subtitle import transcribecfg as tc  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1280, 720)
    win.show()
    wait(150)
    tool = win.transcription_tool

    # ----- 1 -----
    check("右上角寫轉寫與金鑰", tool.text() == "轉寫與金鑰", tool.text())
    check("提示寫出模型、語言、專有名詞提示與金鑰",
          all(k in tool.toolTip() for k in ("模型", "語言", "專有名詞提示", "金鑰")), tool.toolTip())

    # ----- 2 -----
    for btn in (win.transcription_tool, win.lookup_tool, win.guide_tool, win.theme_tool):
        need = btn.fontMetrics().horizontalAdvance(btn.text()) + btn.iconSize().width()
        check(f"1280 寬：{btn.text()} 的字放得下", btn.width() >= need, f"{btn.width()} < {need}")
    right = win.export_button.mapTo(win, win.export_button.rect().topRight()).x()
    check("1280 寬：〔匯出〕在視窗裡", 0 < right <= win.width(), f"{right} {win.width()}")

    # ----- 3 -----
    dlg = tdlg.TranscriptionDialog(win.config_data if hasattr(win, "config_data") else win.player_panel._config, win)
    box = dlg.model_box
    check("模型選項文字照舊", [box.itemText(i) for i in range(box.count())] == list(tc.MODELS))
    check("每一項有白話提示", all(box.itemData(i, Qt.ToolTipRole) == tdlg.MODEL_NOTES[box.itemText(i)]
                                    for i in range(box.count())))
    check("說明照目前的模型", dlg.model_note.text() == tdlg.MODEL_NOTES[box.currentText()], dlg.model_note.text())
    box.setCurrentText("large")
    wait(20)
    check("換模型說明跟著換", dlg.model_note.text() == tdlg.MODEL_NOTES["large"], dlg.model_note.text())
    check("五種都有說明", set(tdlg.MODEL_NOTES) == set(tc.MODELS))
    dlg.close()
    cfg_tiny = {"transcription": {"model": "tiny"}}
    dlg2 = tdlg.TranscriptionDialog(cfg_tiny, win)
    check("設定是第一項（tiny）時說明也有", dlg2.model_note.text() == tdlg.MODEL_NOTES["tiny"], dlg2.model_note.text())
    dlg2.close()

    win.player_panel._ask_discard = lambda *a: "discard"
    win.player_panel._ask_project_discard = lambda *a: "discard"
    win.player_panel.shutdown()
    win.close()
    wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("轉寫設定入口（E-19e）測試全數通過。")

# -*- coding: utf-8 -*-
"""
剪輯器 E-20：E-19 新介面在 1366×768、字級特大下的截圖檢查找到的三項。
a. 匯出視窗：「這次會輸出」下面兩行說明會換行，內容寬度不超過捲動區（沒有橫向捲軸）。
b. 顏色按鈕的色塊外面描一圈主題的次要文字色；白色在淺色主題也看得到，換主題跟著重畫。
c. 轉寫設定視窗（`gui_qt/dialog_fit.py`）：高度照會換行的說明撐開，說明不跟上面的欄位疊在一起。
d. 整個程式的對話框都一樣（`dialog_fit.install`，主視窗建立時裝好）：打開時拉高，最多拉到螢幕可用的高度。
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
    from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget  # noqa: E402

    import config  # noqa: E402
    from gui_qt import dialog_fit  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import player as player_mod  # noqa: E402
    from gui_qt import theme as theme_mod  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from gui_qt.transcribe_dialog import TranscriptionDialog  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    win = ed.EditorWindow(cfg)
    win.resize(1366, 768)
    win.set_font_scale("xlarge")
    win.show()
    wait(150)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"

    # ----- a. 匯出視窗 -----
    out = win.output_panel
    check("兩行說明會換行", out.finish_note.wordWrap() and out.lufs_note.wordWrap())
    dlg = win.open_export()
    wait(300)
    scroll = win.export_scroll
    body = scroll.widget()
    check("字級特大：內容寬度不超過捲動區（沒有橫向捲軸）",
          body.width() <= scroll.viewport().width() and not scroll.horizontalScrollBar().isVisible(),
          f"{body.width()} > {scroll.viewport().width()}")
    check("〔選擇…〕整顆在捲動區裡", out.dir_btn.mapTo(body, out.dir_btn.rect().topRight()).x()
          <= scroll.viewport().width(), str(out.dir_btn.mapTo(body, out.dir_btn.rect().topRight()).x()))
    dlg.close()

    # ----- b. 色塊 -----
    def corners(icon):
        img = icon.pixmap(player_mod.SWATCH_PX, player_mod.SWATCH_PX).toImage()
        mid = player_mod.SWATCH_PX // 2
        return QColor(img.pixel(0, 0)).name(), QColor(img.pixel(mid, mid)).name()

    for name in ("light", "dark"):
        win.apply_editor_theme(name)
        wait(50)
        edge, center = corners(p._swatch("#ffffff"))
        check(f"{name}：白色色塊中間是白的、外框是主題的次要文字色",
              center == "#ffffff" and edge == theme_mod.tokens(name)["text.secondary"].lower(), f"{edge} {center}")
    check("兩種主題的外框顏色不一樣（真的跟主題走）",
          theme_mod.tokens("light")["text.secondary"] != theme_mod.tokens("dark")["text.secondary"])
    p.open_video(os.path.join(ROOT, "research", "qt_probe", "probe_clip.mp4"))
    for _ in range(200):
        if p.media_duration() > 1:
            break
        wait(50)
    p.add_text(at=0.0, text="標題")
    wait(100)
    check("加了一段文字、選著", p.timeline.track_selected is not None and p.timeline.track_selected[0] == "texts",
          str(p.timeline.track_selected))
    win.apply_editor_theme("light")
    wait(50)
    edge, center = corners(p.text_color_btn.icon())
    check("選著文字換主題：〔文字顏色…〕的色塊跟著重畫", edge == theme_mod.tokens("light")["text.secondary"].lower(),
          edge)
    edge, _c = corners(p.text_stroke_color_btn.icon())
    check("〔描邊顏色…〕也有外框", edge == theme_mod.tokens("light")["text.secondary"].lower(), edge)

    # ----- c. 轉寫設定視窗 -----
    plain = QWidget()
    check("沒有版面：不用撐（0）", dialog_fit.needed_height(plain) == 0)
    box = QWidget()
    lay = QVBoxLayout(box)
    note = QLabel("很長的說明" * 40)
    note.setWordWrap(True)
    lay.addWidget(note)
    box.resize(200, 20)
    need = dialog_fit.needed_height(box)
    check("會換行的說明：照寬度算出要多高", need > 20, str(need))
    check("不夠高就拉高", dialog_fit.fit_height(box) == need and box.height() == need, str(box.height()))
    box.resize(200, need + 50)
    check("比需要的高：不縮小", dialog_fit.fit_height(box) == need + 50)

    trd = TranscriptionDialog(p._config, win)
    trd.show()
    wait(200)
    check("字級特大：視窗高度至少是版面要的高度",
          trd.height() >= trd.layout().totalHeightForWidth(trd.width()),
          f"{trd.height()} < {trd.layout().totalHeightForWidth(trd.width())}")
    pairs = ((trd.key_edit, trd.key_note), (trd.python_edit, trd.python_note), (trd.prompt_edit, trd.prompt_note))
    for field, note_label in pairs:
        bottom = field.mapTo(trd, field.rect().bottomLeft()).y()
        top = note_label.mapTo(trd, note_label.rect().topLeft()).y()
        check(f"說明不壓到上面的欄位（{type(field).__name__}）", top > bottom
              and note_label.height() >= note_label.heightForWidth(note_label.width()),
              f"{top} <= {bottom} / {note_label.height()} < {note_label.heightForWidth(note_label.width())}")
    trd.close()
    win.set_font_scale("standard")
    wait(100)
    trd2 = TranscriptionDialog(p._config, win)
    trd2.show()
    wait(200)
    standard_height = trd2.height()
    win.set_font_scale("xlarge")
    wait(200)
    check("開著時字級變大：跟著拉高", trd2.height() > standard_height
          and trd2.height() >= trd2.layout().totalHeightForWidth(trd2.width()),
          f"{standard_height} → {trd2.height()} / {trd2.layout().totalHeightForWidth(trd2.width())}")
    trd2.close()

    # ----- d. 所有對話框 -----
    check("主視窗建立時就裝好（只裝一次）", getattr(app, "_dialog_fitter", None) is dialog_fit.install())
    big = QWidget()
    big_lay = QVBoxLayout(big)
    big_note = QLabel("很長的說明" * 2000)
    big_note.setWordWrap(True)
    big_lay.addWidget(big_note)
    big.resize(300, 100)
    big.show()
    wait(50)
    limit = dialog_fit.screen_height(big)
    check("最多拉到螢幕可用的高度", limit > 0 and dialog_fit.needed_height(big) > limit
          and dialog_fit.fit_height(big) == limit, f"{limit} {big.height()}")
    big.close()

    from gui_qt.ai_dialog import AIDialog  # noqa: E402
    from gui_qt.audiovis_dialog import AudioVisDialog  # noqa: E402
    from gui_qt.batch_dialog import BatchDialog  # noqa: E402
    from gui_qt.game_clip import GameClipDialog  # noqa: E402
    from gui_qt.quicklookup_dialog import QuickLookupDialog  # noqa: E402
    from gui_qt.series_dialog import SeriesDialog  # noqa: E402

    builders = {AIDialog: lambda: AIDialog(p._config, win), AudioVisDialog: lambda: AudioVisDialog(p, win),
                BatchDialog: lambda: BatchDialog(p, win), GameClipDialog: lambda: GameClipDialog(p._config, win),
                QuickLookupDialog: lambda: QuickLookupDialog(p, win.cue_panel, win),
                SeriesDialog: lambda: SeriesDialog(p, win)}
    for cls, make in builders.items():
        dlg = make()
        dlg.show()
        wait(150)
        need = min(dialog_fit.needed_height(dlg), dialog_fit.screen_height(dlg))
        check(f"{cls.__name__}：字級特大打開時高度夠（{dlg.height()} ≥ {need}）", need > 0 and dlg.height() >= need,
              f"{dlg.height()} < {need}")
        dlg.close()

    p.shutdown()
    win.close()
    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

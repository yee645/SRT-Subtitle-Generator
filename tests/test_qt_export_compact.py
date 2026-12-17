# -*- coding: utf-8 -*-
"""
E-26：剪輯器匯出視窗不重複、不留空框（`gui_qt/editor.py` 的匯出視窗）。

a. 品牌套版：框裡原本那段說明藏起來（跟段落說明重複）；段落說明帶著原本的細節
   （檔名加「_套版」、輸出到一半不能停、先燒錄再套版、字幕往後推）；四頁籤的品牌套版框照舊顯示說明。
b. 素材出處：沒有出處文字時只留狀態那一行（文字框、兩顆按鈕藏起來，「沒有用到」只寫一次）；
   有要附出處的素材時文字框與按鈕都出現；只用到 CC0 的也只留狀態那一行。
c. 輸出結果框：還沒有內容時只佔一行高（放得下提示字、不超過兩行），有結果再長高（比一行高、整個下方區域
   最高 128px）；清空又縮回一行；字級特大時一行的高度跟著字變高，提示字不被切掉。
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
    from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

    import config  # noqa: E402
    from gui_qt import app as app_mod  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1280, 800)
    win.show()
    dlg = win.open_export()
    wait(200)
    box = win.output_panel.branding
    section = win.export_sections["branding"]
    check("a 品牌套版：框裡的說明藏起來", not box.note_label.isVisible())
    shown = [w.text() for w in section.findChildren(QLabel) if w.isVisible()]
    check("a 品牌套版：看得到的字裡「設定一次、之後每支沿用」只出現一次",
          sum("設定一次、之後每支沿用" in t for t in shown) == 1, shown)
    note = ed.EXPORT_NOTES["branding"]
    for part in ("_套版", "輸出到一半不能停", "先燒錄再套版", "往後推"):
        check(f"a 段落說明帶著細節：{part}", part in note, note)

    status = win.credits_status
    check("b 沒用到：狀態寫沒有", status.isVisible() and "沒有用到" in status.text(), status.text())
    check("b 沒用到：文字框與按鈕藏起來", not win.credits_box.isVisible() and not win.credits_copy_btn.isVisible()
          and not win.credits_save_btn.isVisible())
    texts = [w.text() for w in win.export_sections["credits"].findChildren(QLabel) if w.isVisible()]
    check("b 沒用到：「沒有用到要附出處的素材」只出現一次",
          sum("沒有用到要附出處的素材" in t for t in texts) + ("沒有用到" in win.credits_box.placeholderText()
                                                       and win.credits_box.isVisible()) == 1, texts)
    by = {"title": "Piano", "author": "benpm", "license": "CC BY 4.0", "url": "https://example.org/1"}
    zero = {"title": "Sunset", "author": "x", "license": "CC0 1.0", "url": "https://example.org/2"}
    win.project_credits = lambda: [("a.m4a", by)]
    win.refresh_credits()
    wait(50)
    check("b 有要附的：文字框與按鈕出現", win.credits_box.isVisible() and win.credits_copy_btn.isVisible()
          and win.credits_save_btn.isVisible() and win.credits_copy_btn.isEnabled()
          and "benpm" in win.credits_box.toPlainText())
    win.project_credits = lambda: [("b.png", zero)]
    win.refresh_credits()
    wait(50)
    check("b 只有 CC0：只留狀態那一行", not win.credits_box.isVisible() and not win.credits_copy_btn.isVisible()
          and "都不用附出處" in status.text(), status.text())

    out = win.output_panel
    rbox = out.result_box

    def line_px(box):
        return box.fontMetrics().lineSpacing()

    def results_ok(label):
        win.open_export()
        wait(100)
        h = rbox.viewport().height()
        check(f"c {label}：沒內容只佔一行", h < 2 * line_px(rbox), f"{h} vs line {line_px(rbox)}")
        check(f"c {label}：一行放得下提示字", h >= line_px(rbox), f"{h}")
        empty_h = rbox.height()
        rbox.setPlainText("\n".join(f"→ /tmp/out{i}.mp4" for i in range(5)))
        wait(100)
        check(f"c {label}：有結果長高", rbox.viewport().height() > 2 * line_px(rbox) and out.status_area.height() <= 128,
              f"{rbox.height()} {out.status_area.height()}")
        rbox.setPlainText("")
        wait(100)
        check(f"c {label}：清空縮回一行", rbox.viewport().height() < 2 * line_px(rbox), f"{rbox.viewport().height()}")
        return line_px(rbox), empty_h

    standard, standard_h = results_ok("標準字級")
    win.set_font_scale("xlarge")
    large, large_h = results_ok("特大字級")
    check("c 特大字級的一行比標準高", large > standard, f"{large} {standard}")
    check("c 特大字級沒內容的框也跟著變高", large_h > standard_h, f"{large_h} {standard_h}")
    win.close()

    shell = app_mod.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    shell.show()
    wait(100)
    shell_box = shell.output_panel.branding
    check("a 四頁籤：品牌套版框照舊有說明", not shell_box.note_label.isHidden()
          and "設定一次、之後每支沿用" in shell_box.note_label.text())
    shell.close()

print()
print("全部通過" if not failures else f"{len(failures)} 項失敗：{failures}")
sys.exit(1 if failures else 0)

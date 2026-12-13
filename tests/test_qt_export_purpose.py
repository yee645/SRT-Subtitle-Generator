# -*- coding: utf-8 -*-
"""
剪輯器 E-19a：匯出視窗的「用途」選單（`gui_qt/export_purpose.py`）。

1. 匯出視窗「一鍵完成輸出」段落最上面有用途選單，預設設定顯示「自訂」與自訂的說明。
2. 選「傳 LINE 或給手機看」：剪好的影片規格變 720p、檔案小、聲音 128k，兩顆燒字幕的勾選都勾上，SRT 取消；
   說明換成這個用途的那一句；規格也寫進設定（qt_output_spec）。
3. 自己改一欄（品質改高）：選單自動變「自訂」，其他欄位不被改回去。
4. 選「自己留存」：原尺寸、高品質、兩顆都不燒、SRT 勾上。
5. 兩顆燒字幕的勾選不一致：顯示「自訂」。
6. 選「自訂」：什麼都不改。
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
    print("SKIP 這個環境沒有 PySide6：略過匯出用途選單")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import exportpurpose as ep  # noqa: E402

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
    win.resize(1440, 900)
    win.show()
    wait(100)
    p, out = win.player_panel, win.output_panel
    row = win.export_purpose

    def choose(key):
        row.combo.setCurrentIndex(row.combo.findData(key))
        wait(20)

    def state():
        return (p.output_spec(), p.burn_box.isChecked(), out.burn_box.isChecked(), out.format_boxes["srt"].isChecked())

    # ----- 1 -----
    finish = win.export_sections["finish"]
    check("用途選單在「一鍵完成輸出」段落裡", finish.isAncestorOf(row))
    lay = finish.layout()
    order = [lay.itemAt(i).widget() for i in range(lay.count())]
    check("用途選單在輸出設定上面", order.index(row) < order.index(out), order)
    check("預設顯示自訂", row.current() == ep.CUSTOM, row.current())
    check("預設的說明是自訂的那一句", row.note.text() == ep.CUSTOM_NOTE, row.note.text())
    check("選單有提示文字", bool(row.combo.toolTip()))

    # ----- 2 -----
    choose("phone")
    spec, burn_cut, burn_finish, srt = state()
    check("傳 LINE：720p、檔案小、128k",
          (spec["resolution"], spec["quality"], spec["audio"]) == ("720p", "small", "128"), spec)
    check("傳 LINE：兩顆燒字幕都勾上", burn_cut and burn_finish)
    check("傳 LINE：SRT 取消", not srt)
    check("傳 LINE：選單停在傳 LINE", row.current() == "phone", row.current())
    check("傳 LINE：說明換成這一句", row.note.text() == ep.note("phone"), row.note.text())
    check("規格寫進設定", p._config.get("qt_output_spec", {}).get("resolution") == "720p", p._config.get("qt_output_spec"))
    check("燒錄寫進設定", p._config.get("qt_burn_cuts") is True and out.config["automation"]["burn_video"] is True)

    # ----- 3 -----
    p.spec_boxes["quality"].setCurrentIndex(p.spec_boxes["quality"].findData("high"))
    wait(20)
    check("自己改一欄：變自訂", row.current() == ep.CUSTOM, row.current())
    check("自己改一欄：說明變自訂", row.note.text() == ep.CUSTOM_NOTE)
    spec, burn_cut, burn_finish, srt = state()
    check("自己改一欄：其他欄不被改回去",
          spec["quality"] == "high" and spec["resolution"] == "720p" and burn_cut and burn_finish, (spec, burn_cut))

    # ----- 4 -----
    choose("archive")
    spec, burn_cut, burn_finish, srt = state()
    check("留存：原尺寸、高品質", spec["resolution"] == "source" and spec["quality"] == "high", spec)
    check("留存：兩顆都不燒、SRT 勾上", not burn_cut and not burn_finish and srt)
    check("留存：選單停在留存", row.current() == "archive")

    # ----- 5 -----
    choose("social")
    check("（準備）社群", row.current() == "social")
    p.burn_box.setChecked(False)
    wait(20)
    check("兩顆燒字幕不一致：變自訂", row.current() == ep.CUSTOM, row.current())
    out.burn_box.setChecked(False)
    out.format_boxes["srt"].setChecked(True)
    wait(20)
    check("兩顆都不燒、SRT 勾上：對回 YouTube", row.current() == "youtube", row.current())
    out.burn_box.setChecked(True)  # 剪好的影片不燒、一鍵完成輸出要燒：一樣不一致
    wait(20)
    check("只有一鍵完成輸出要燒：變自訂（不當成 YouTube）", row.current() == ep.CUSTOM, row.current())
    out.burn_box.setChecked(False)
    wait(20)

    # ----- 6 -----
    before = state()
    choose(ep.CUSTOM)
    check("選自訂：什麼都不改", state() == before, (before, state()))
    check("選自訂：說明是自訂的那一句", row.note.text() == ep.CUSTOM_NOTE)

    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p.shutdown()
    win.close()
    wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("匯出用途選單（E-19a）測試全數通過。")

# -*- coding: utf-8 -*-
"""
E-33d：輸出前明講字幕有沒有燒進畫面（第 5 次群體試用，討論後 5 票第一）。

1. 核心：clipbasket.burn_note 兩種寫法；finishplan.describe 有剪輯沒勾燒錄時寫「字幕不燒進畫面」。
2. 切片籃：籃子空的時候不多一行；有東西時〔全部輸出…〕上面那一行照〔匯出〕的「字幕燒進畫面」寫，
   勾、取消勾都馬上跟著換；那一行在〔全部輸出…〕上面。
"""
import copy
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import clipbasket, finishplan  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
check("燒：寫燒進畫面", clipbasket.burn_note(True) == clipbasket.BURN_ON and "燒進畫面" in clipbasket.BURN_ON)
check("沒燒：寫不燒、只附 .srt", clipbasket.burn_note(False) == clipbasket.BURN_OFF
      and all(w in clipbasket.BURN_OFF for w in ("不燒進畫面", ".srt")))
check("怎麼改寫在提示裡", all(w in clipbasket.BURN_HOW for w in ("〔匯出〕", "字幕燒進畫面", ".srt")))
plain = {"mode": finishplan.TIMELINE, "burn": False, "dir": "d", "video": "d/a_剪好.mp4", "subtitles": []}
check("一鍵完成：有剪輯沒勾燒錄，明講字幕不燒進畫面",
      "剪好的影片（字幕不燒進畫面）" in finishplan.describe(plain, ["素材軌 1 段"]))
check("一鍵完成：勾了燒錄照舊", "剪好的影片（字幕燒進畫面）" in finishplan.describe(dict(plain, burn=True), ["x"]))

# ----- 2 -----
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
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["qt_burn_cuts"] = False
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p, bl = win.player_panel, win.basket_list
    check("籃子空的：不多一行", not bl.burn_label.isVisibleTo(bl))
    p._set_basket(clipbasket.add([], 0.5, 2.0)[0])
    wait(50)
    check("有東西、沒勾燒錄：寫不燒", bl.burn_label.isVisibleTo(bl) and bl.burn_label.text() == clipbasket.BURN_OFF,
          bl.burn_label.text())
    p.burn_box.setChecked(True)
    check("勾了燒錄：馬上改成燒進畫面", bl.burn_label.text() == clipbasket.BURN_ON, bl.burn_label.text())
    p.burn_box.setChecked(False)
    check("取消勾：馬上改回不燒", bl.burn_label.text() == clipbasket.BURN_OFF, bl.burn_label.text())
    lay = bl.layout()
    order = [lay.itemAt(i).widget() for i in range(lay.count())]
    out_row = next(i for i in range(lay.count()) if lay.itemAt(i).layout() is not None
                   and any(lay.itemAt(i).layout().itemAt(j).widget() is bl.export_btn
                           for j in range(lay.itemAt(i).layout().count())))
    check("那一行在〔全部輸出…〕那一排的正上方", order.index(bl.burn_label) == out_row - 1, f"{order.index(bl.burn_label)} {out_row}")
    check("那一行的提示講怎麼改", clipbasket.BURN_HOW in bl.burn_label.toolTip(), bl.burn_label.toolTip())
    check("窄面板裡一行放得下（不換行）", bl.burn_label.fontMetrics().horizontalAdvance(clipbasket.BURN_OFF)
          <= bl.burn_label.width(), f"{bl.burn_label.fontMetrics().horizontalAdvance(clipbasket.BURN_OFF)} {bl.burn_label.width()}")
    p._set_basket([])
    check("清空籃子：那一行收起來", not bl.burn_label.isVisibleTo(bl))
    win.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

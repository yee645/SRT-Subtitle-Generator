# -*- coding: utf-8 -*-
"""
剪輯器 E-21a、E-21b（第三次群體試用評估報告第 6 節★）：
a. 匯出視窗「一鍵完成輸出」的〔燒錄硬字幕影片〕〔燒錄時響度正規化〕有提示，剪輯器在後面補上「燒進畫面」「LUFS」的白話說明
   （林老師把「燒錄」當成燒光碟）。
b. 字幕清單下面那一行講可以雙擊直接改字（四頁籤有寫、剪輯器原本漏了）。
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
    from gui_qt import output_panel as op  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import plainterms  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    out = win.output_panel
    burn_note = next(n for t, n in plainterms.TERMS if t == "燒")
    lufs_note = next(n for t, n in plainterms.TERMS if t == "LUFS")

    # ----- a -----
    tip = out.burn_box.toolTip()
    check("〔燒錄硬字幕影片〕有提示：講會另外輸出一支、原片不動", tip.startswith(op.OUTPUT_BURN_TIP)
          and "原片不動" in tip and "_subtitled" in tip, tip)
    check("剪輯器在後面補「燒進畫面」的白話說明（不是燒光碟）", plainterms.MARK + burn_note in tip, tip)
    tip = out.loudnorm_box.toolTip()
    check("〔燒錄時響度正規化〕有提示", tip.startswith(op.LOUDNORM_TIP), tip)
    check("補上 LUFS 的白話說明", plainterms.MARK + lufs_note in tip, tip)
    check("白話說明只補一次（重跑 explain_terms 不重複）",
          win.explain_terms() == 0 and out.burn_box.toolTip().count(plainterms.MARK + burn_note) == 1)

    # ----- b -----
    cp = win.cue_panel
    win.player_panel.set_cues([{"start": 1.0, "end": 2.0, "text": "第一句"}])
    wait(30)
    win.player_panel.timeline.select_cue(0, seek=False)
    wait(30)
    check("清單下面那一行講可以雙擊直接改字", "雙擊" in cp.note.text() and cp.note.text().endswith(ed.CUE_EDIT_HINT),
          cp.note.text())

    win.player_panel._ask_discard = lambda *a: "discard"
    win.player_panel._ask_project_discard = lambda *a: "discard"
    win.close()
    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

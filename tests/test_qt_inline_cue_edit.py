# -*- coding: utf-8 -*-
"""
剪輯器 E-11k1：字幕清單雙擊直接改字。

1. 只有字幕那一欄能改（第幾句、時間不能）；提示寫怎麼改。
2. 真的雙擊字幕格：出現編輯框；打字按 Enter → 那句改好、播放器的字幕跟著換、下面講改好了；Ctrl+Z 復原回原本的。
3. 雙行字幕：清單上是「上 / 下」，改成「新上 / 新下」切回兩行。
4. Esc：不改。改成空的：不收、清單放回原本的、下面講原因。只改空白：不算改（沒有多一步復原）。
5. F2 也能改（鍵盤）。
6. 字裡本來就有「 / 」的句子：清單上不能改（提示講），雙擊跳到下面的編輯框、選好全部字。
7. 正在下面編輯框改的那句在清單上改了：離開編輯框不會把舊字寫回去。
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
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication, QLineEdit  # noqa: E402

    import config  # noqa: E402
    from gui_qt import cue_panel as cpm  # noqa: E402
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
    win.resize(1440, 900)
    win.show()
    wait(100)
    win.show_section("subtitles") if hasattr(win, "show_section") else None
    wait(50)
    p, cp = win.player_panel, win.cue_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    t = cp.table
    p.set_cues([{"start": 0.0, "end": 1.0, "text": "第一句"},
                {"start": 1.0, "end": 2.0, "text": "上一行\n下一行"},
                {"start": 2.0, "end": 3.0, "text": "做 A / B 測試"},
                {"start": 3.0, "end": 4.0, "text": "第四句"}])
    wait(50)

    def editor_in_table():
        return next((w for w in t.viewport().findChildren(QLineEdit) if w.isVisible()), None)

    def double_click(row):
        rect = t.visualItemRect(t.item(row, 2))
        QTest.mouseClick(t.viewport(), Qt.LeftButton, pos=rect.center())
        QTest.mouseDClick(t.viewport(), Qt.LeftButton, pos=rect.center())
        wait(30)

    def type_and(key, text):
        line = editor_in_table()
        if line is None:
            return False
        line.selectAll()
        line.insert(text)  # QTest.keyClicks 打不了中文：照打字一樣蓋掉選起來的字
        QTest.keyClick(line, key)
        wait(30)
        return True

    # ----- 1 -----
    flags = [bool(t.item(0, c).flags() & Qt.ItemIsEditable) for c in range(3)]
    check("只有字幕那一欄能改", flags == [False, False, True], flags)
    check("提示講雙擊直接改", cpm.INLINE_TIP in t.item(0, 2).toolTip(), t.item(0, 2).toolTip())
    check("「字幕內容」欄名的提示講雙擊直接改（說明那一行只講位置，照 E-9 的規矩）",
          t.horizontalHeaderItem(2).toolTip() == cpm.INLINE_TIP)
    check("四頁籤的說明寫清單上也能雙擊改", "雙擊" in cpm.HINT)

    # ----- 2 -----
    double_click(0)
    check("雙擊：出現編輯框、裡面是原本的字", editor_in_table() is not None and editor_in_table().text() == "第一句")
    undo_before = len(p.history.undo_stack) if hasattr(p, "history") and hasattr(p.history, "undo_stack") else None
    check("打字按 Enter", type_and(Qt.Key_Return, "大家好"))
    check("那句改好了", p.cues[0]["text"] == "大家好" and t.item(0, 2).text() == "大家好", p.cues[0])
    check("下面講改好了、怎麼復原", "第 1 句改好了" in cp.note.text() and "Ctrl+Z" in cp.note.text(), cp.note.text())
    check("時間不動", (p.cues[0]["start"], p.cues[0]["end"]) == (0.0, 1.0))
    p.undo()
    wait(30)
    check("Ctrl+Z 復原回原本的", p.cues[0]["text"] == "第一句" and t.item(0, 2).text() == "第一句", p.cues[0])
    p.redo()
    wait(30)
    check("重做又是新的", p.cues[0]["text"] == "大家好")

    # ----- 3 -----
    check("雙行字幕清單上是「上 / 下」", t.item(1, 2).text() == "上一行 / 下一行")
    double_click(1)
    check("雙行字幕改好切回兩行", type_and(Qt.Key_Return, "新的上 / 新的下") and p.cues[1]["text"] == "新的上\n新的下",
          p.cues[1])
    double_click(1)
    check("打「50/50」不會切開", type_and(Qt.Key_Return, "機率 50/50") and p.cues[1]["text"] == "機率 50/50", p.cues[1])

    # ----- 4 -----
    double_click(3)
    check("Esc：不改", type_and(Qt.Key_Escape, "不要這個") and p.cues[3]["text"] == "第四句"
          and t.item(3, 2).text() == "第四句")
    double_click(3)
    check("改成空的：不收", type_and(Qt.Key_Return, "   ") and p.cues[3]["text"] == "第四句", p.cues[3])
    check("改成空的：清單放回原本的、講原因", t.item(3, 2).text() == "第四句" and "沒有套用" in cp.note.text(),
          (t.item(3, 2).text(), cp.note.text()))
    undo_count = len(getattr(getattr(p, "history", None), "undo_stack", []) or [])
    cues_before = copy.deepcopy(p.cues)
    double_click(3)
    type_and(Qt.Key_Return, "  第四句  ")
    check("只改空白：字幕不變", p.cues == cues_before)
    p.undo()
    wait(30)
    check("只改空白：沒有多一步復原（復原退的是上一個真的修改）", p.cues[1]["text"] != "機率 50/50", p.cues[1])
    p.redo()
    wait(30)

    p.set_cues(p.cues[:4] + [{"start": 4.0, "end": 5.0, "text": "  原檔前後有空白  "}])
    wait(30)
    stack = copy.deepcopy(p.cues)
    double_click(4)
    type_and(Qt.Key_Return, "原檔前後有空白")
    check("原文帶前後空白、清單上只修掉空白：不算改（字幕照原檔）", p.cues == stack, p.cues[4])
    p.set_cues(p.cues[:4])
    wait(30)

    # ----- 5 -----
    t.setCurrentCell(0, 2)
    t.setFocus()
    QTest.keyClick(t, Qt.Key_F2)
    wait(30)
    check("F2 也能改", type_and(Qt.Key_Return, "用鍵盤改") and p.cues[0]["text"] == "用鍵盤改", p.cues[0])

    # ----- 6 -----
    check("字裡有「 / 」：清單上不能改", not t.item(2, 2).flags() & Qt.ItemIsEditable)
    check("字裡有「 / 」：提示講改到編輯框", cpm.INLINE_UNSAFE_TIP in t.item(2, 2).toolTip())
    double_click(2)
    wait(30)
    check("字裡有「 / 」：雙擊沒有清單上的編輯框", editor_in_table() is None)
    check("字裡有「 / 」：雙擊跳到下面的編輯框、選好全部字",
          cp.editor.hasFocus() and cp.editor.textCursor().selectedText() == "做 A / B 測試",
          (cp.editor.hasFocus(), cp.editor.textCursor().selectedText()))

    # ----- 7 -----
    t.setFocus()
    t.selectRow(3)
    wait(20)
    check("下面的編輯框是第 4 句", cp.editor.toPlainText() == "第四句")
    double_click(3)
    type_and(Qt.Key_Return, "清單上改的")
    cp.editor.setFocus()
    wait(10)
    t.setFocus()
    wait(30)
    check("離開編輯框不會把舊字寫回去", p.cues[3]["text"] == "清單上改的" and cp.editor.toPlainText() == "清單上改的",
          (p.cues[3], cp.editor.toPlainText()))

    win.close()
    wait(50)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

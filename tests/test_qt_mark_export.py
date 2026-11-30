# -*- coding: utf-8 -*-
"""
剪輯器 E-11e3：切片籃〔匯出 EDL…〕、審片標記〔複製成章節〕〔匯出 EDL…〕。
1. 位置：屬性面板、FEATURE_MAP 有、檔案選單三項；沒有段落／標記時不能按。
2. 切片籃 EDL：先問存哪裡（建議「片名_切片籃.edl」放主片旁邊）；不選就不寫；寫好的內容一段一事件、
   時間碼照量到的影格率；下面那一行與狀態列講寫到哪裡。
3. 標記章節：剪貼簿裡是章節文字；合規則時講複製了幾章；不合規則講 YouTube 不會顯示的原因。
4. 標記 EDL：先問存哪裡（「片名_標記.edl」）；內容是 Resolve 格式、帶備註；講去 Resolve 哪裡匯入。
"""
import copy
import os
import shutil
import subprocess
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

if PySide6 is None or not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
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

    def wait_until(cond, timeout_ms=30000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    main = os.path.join(tmp, "訪談.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=25:d=100",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", main], check=True)

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    bl, ml = win.basket_list, win.marker_list

    # ----- 1 -----
    check("FEATURE_MAP：切片籃 EDL、標記章節在屬性面板",
          any(path == "basket_list.edl_btn" and where == "inspector" for _n, path, where in ed.FEATURE_MAP)
          and any(path == "marker_list.chapters_btn" and where == "inspector" for _n, path, where in ed.FEATURE_MAP))
    check("檔案選單三項", all(f"檔案/{t}" in win.menu_actions for t in
                         ("切片籃匯出 EDL…", "審片標記匯出 EDL…", "審片標記複製成 YouTube 章節")))
    check("提示講匯到哪裡", "Premiere" in bl.edl_btn.toolTip() and "Resolve" in ml.edl_btn.toolTip()
          and "YouTube" in ml.chapters_btn.toolTip())
    check("沒開影片：都不能按", not bl.edl_btn.isEnabled() and not ml.chapters_btn.isEnabled()
          and not ml.edl_btn.isEnabled())
    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 99)
    wait_until(lambda: abs(win.media_fps - 25) < 0.01, 10000)
    check("影格率量到了、播放器也知道（EDL 用）", abs(p.media_fps - 25) < 0.01, str(p.media_fps))
    check("沒有段落、沒有標記：不能按", not bl.edl_btn.isEnabled() and not ml.chapters_btn.isEnabled())

    # ----- 2 -----
    p.mark_in, p.mark_out = 1.5, 3.0
    p._refresh_in_out()
    p.add_to_basket()
    p.rename_basket(0, "開場")
    p.mark_in, p.mark_out = 10.0, 12.0
    p._refresh_in_out()
    p.add_to_basket()
    wait(20)
    check("有段落：可以按", bl.edl_btn.isEnabled())
    asked = []
    p._ask_edl_path = lambda title, suggested: asked.append((title, suggested)) or ""
    QTest.mouseClick(bl.edl_btn, Qt.LeftButton)
    check("先問存哪裡：主片旁邊的「片名_切片籃.edl」", asked and asked[-1][1] == os.path.join(tmp, "訪談_切片籃.edl"),
          str(asked))
    check("不選：不寫", not os.path.exists(os.path.join(tmp, "訪談_切片籃.edl")))
    out = os.path.join(tmp, "out.edl")
    p._ask_edl_path = lambda title, suggested: out
    win._sync_menus()
    win.menu_actions["檔案/切片籃匯出 EDL…"].trigger()
    wait(20)
    text = open(out, encoding="utf-8").read() if os.path.exists(out) else ""
    events = [line for line in text.split("\n") if line[:3].isdigit()]
    check("選單也能匯出：兩個事件、時間碼照 25 格／秒", len(events) == 2 and events[0].split()[-4:]
          == ["00:00:01:13", "00:00:03:00", "00:00:00:00", "00:00:01:12"], text)
    check("段名寫進去", "* COMMENT: 開場" in text and "* FROM CLIP NAME: 訪談.mp4" in text)
    check("下面那一行講寫到哪裡、幾格／秒", out in bl.note_label.text() and "25 格" in bl.note_label.text(),
          bl.note_label.text())
    check("狀態列也講", out in win.statusBar().currentMessage())

    # ----- 3 -----
    for t, note in ((3.0, ""), (40.0, "正題"), (80.0, "收尾")):
        p.add_marker(t, note)
    wait(20)
    check("有標記：章節、EDL 可以按", ml.chapters_btn.isEnabled() and ml.edl_btn.isEnabled())
    QApplication.clipboard().setText("")
    QTest.mouseClick(ml.chapters_btn, Qt.LeftButton)
    wait(20)
    check("剪貼簿：章節文字", QApplication.clipboard().text() == "0:00 標記1\n0:40 正題\n1:20 收尾",
          repr(QApplication.clipboard().text()))
    check("合規則：講複製了幾章、沒有警告", "複製了 3 章" in ml.note_label.text() and "不會顯示" not in ml.note_label.text()
          and ml.note_label.isVisibleTo(ml), ml.note_label.text())
    p.remove_marker(2) if hasattr(p, "remove_marker") else p._set_markers(p.markers[:2])
    wait(20)
    ml.copy_chapters()
    check("不合規則（只有 2 章）：講 YouTube 不會顯示、為什麼", "不會顯示" in ml.note_label.text()
          and "3 章" in ml.note_label.text(), ml.note_label.text())

    # ----- 4 -----
    asked.clear()
    mout = os.path.join(tmp, "m.edl")
    p._ask_edl_path = lambda title, suggested: asked.append(suggested) or mout
    QTest.mouseClick(ml.edl_btn, Qt.LeftButton)
    wait(20)
    check("標記 EDL：建議「片名_標記.edl」", asked == [os.path.join(tmp, "訪談_標記.edl")], str(asked))
    mtext = open(mout, encoding="utf-8").read() if os.path.exists(mout) else ""
    check("標記 EDL：Resolve 格式、帶備註", " |C:ResolveColorBlue |M:正題 |D:1" in mtext
          and "01:00:40:00" in mtext, mtext)
    check("講去 Resolve 哪裡匯入", "Resolve" in ml.note_label.text() and mout in ml.note_label.text(), ml.note_label.text())

    win.close()
    wait(50)

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

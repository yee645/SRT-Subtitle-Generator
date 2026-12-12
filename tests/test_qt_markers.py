# -*- coding: utf-8 -*-
"""
剪輯器 E-10c：審片標記（照 Premiere 的 M）。規則在 test_markers.py；這裡在剪輯器裡真的按鍵：
1. 沒開影片：M 不動作、講原因；清單寫「按 M」。
2. M：播放頭加標記，尺規上畫小旗子、屬性面板清單多一行並選著；同一個地方按兩次不重複。
3. 備註：在清單下面那一欄寫，Enter 存；尺規上的旗子提示跟著換。
4. Shift+M／Ctrl+Shift+M：跳下一個／上一個，清單跟著選；沒有了講一聲。
5. 點清單：播放頭跳過去。〔刪除〕拿掉。
6. 打字的地方按 m 是打字。
7. 存專案重開：標記與備註都在；換片子清掉。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過審片標記（規則本身在 test_markers.py）")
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

    def wait_until(cond, timeout_ms=20000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    video = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25", "-t", "8",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", video], check=True)
    other = os.path.join(tmp, "other.mp4")
    shutil.copy(video, other)

    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    win.activateWindow()
    wait(100)
    p = win.player_panel
    tv = p.timeline
    ml = win.marker_list

    def key(k, mod=Qt.NoModifier, target=None):
        QTest.keyClick(target or tv, k, mod)
        wait(40)

    def seek(seconds):
        p.player.setPosition(int(seconds * 1000))
        wait_until(lambda: abs(p.player.position() - seconds * 1000) < 50, 5000)
        wait(30)

    # ----- 1. 沒開影片 -----
    check("沒開影片：M 不動作、講原因", win.add_marker() == -1 and p.markers == []
          and "先開影片" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    check("清單是空的：寫「按 M」、上一個下一個刪除都不能按",
          ml.empty_label.isVisibleTo(ml) and not ml.list.isVisibleTo(ml) and "M" in ml.empty_label.text()
          and not any(b.isEnabled() for b in (ml.prev_btn, ml.next_btn, ml.remove_btn)))
    check("屬性面板「專案」頁有審片標記這一區（沒開影片時跟著整頁空狀態藏起來，E-17b）",
          win.inspector_pages["project"].isAncestorOf(ml) and ml.isVisibleTo(win.inspector_body))
    check("編輯選單有標記的三項（寫著快捷鍵）",
          all(f"編輯/{t}" in win.menu_actions for t in ("加審片標記", "下一個標記", "上一個標記"))
          and "Shift+M" in win.menu_actions["編輯/下一個標記"].text())

    p.open_video(video)
    wait_until(lambda: tv.duration > 7.5)
    wait(100)
    tv.set_zoom(50, 0, 0)
    tv.setFocus()

    # ----- 2. M -----
    seek(5.0)
    key(Qt.Key_M)
    seek(2.0)
    key(Qt.Key_M)
    check("按兩次 M：兩個標記、依時間排", [m["t"] for m in p.markers] == [2.0, 5.0], str(p.markers))
    check("尺規上畫兩面旗子（位置照時間）", tv.marker_xs() == [2.0 * tv.px_per_sec, 5.0 * tv.px_per_sec],
          str(tv.marker_xs()))
    check("清單兩行、選著剛加的那個", ml.list.count() == 2 and ml.list.currentRow() == 0
          and ml.list.item(0).text() == "1　00:00:02.00" and ml.list.isVisibleTo(win))
    check("狀態列講加了第幾個、怎麼寫備註", "加了標記 1" in win.statusBar().currentMessage(),
          win.statusBar().currentMessage())
    key(Qt.Key_M)
    check("同一個地方再按一次：不重複加", len(p.markers) == 2)
    check("算專案的變更", p.project_changed())
    tv.set_zoom(100, 0, 0)
    wait(30)
    check("縮放後旗子照新倍率重畫", tv.marker_xs() == [200.0, 500.0], str(tv.marker_xs()))

    # ----- 3. 備註 -----
    ml.note_edit.setFocus()
    ml.note_edit.selectAll()
    ml.note_edit.insert("這句講錯")  # QTest 只能打 ASCII：中文用 insert，按鍵的部分用 keyClicks
    QTest.keyClicks(ml.note_edit, "mmm")
    QTest.keyClick(ml.note_edit, Qt.Key_Return)
    wait(40)
    check("寫備註、Enter 存（打字時按 m 是打字，不會加標記）",
          p.markers[0]["note"] == "這句講錯mmm" and len(p.markers) == 2, str(p.markers))
    check("清單不冒橫捲軸（長備註截成…，提示看全文）",
          ml.list.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff and ml.list.item(0).toolTip() == "這句講錯mmm")
    check("清單那一行與尺規旗子的提示跟著換", ml.list.item(0).text() == "1　00:00:02.00　這句講錯mmm"
          and "這句講錯mmm" in tv.marker_items[0].toolTip())

    # ----- 4. 上一個／下一個 -----
    tv.setFocus()
    seek(0.0)
    key(Qt.Key_M, Qt.ShiftModifier)
    check("Shift+M：跳到下一個（第 1 個），清單跟著選", abs(p.player.position() - 2000) < 60
          and ml.list.currentRow() == 0, f"{p.player.position()} {ml.list.currentRow()}")
    check("狀態列寫第幾個與備註", "標記 1／2" in win.statusBar().currentMessage()
          and "這句講錯" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    key(Qt.Key_M, Qt.ShiftModifier)
    check("再按：第 2 個", abs(p.player.position() - 5000) < 60 and ml.list.currentRow() == 1)
    key(Qt.Key_M, Qt.ShiftModifier)
    check("最後一個之後：不動、講「沒有下一個標記了」", abs(p.player.position() - 5000) < 60
          and "沒有下一個" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    key(Qt.Key_M, Qt.ControlModifier | Qt.ShiftModifier)
    check("Ctrl+Shift+M：跳回上一個", abs(p.player.position() - 2000) < 60 and ml.list.currentRow() == 0)
    QTest.mouseClick(ml.next_btn, Qt.LeftButton)
    wait(40)
    check("〔下一個〕按鈕同 Shift+M", abs(p.player.position() - 5000) < 60)

    # ----- 5. 點清單、刪除 -----
    seek(7.0)
    rect = ml.list.visualItemRect(ml.list.item(0))
    QTest.mouseClick(ml.list.viewport(), Qt.LeftButton, Qt.NoModifier, rect.center())
    wait(60)
    check("點清單第 1 行：播放頭跳過去", abs(p.player.position() - 2000) < 60, str(p.player.position()))
    QTest.mouseClick(ml.remove_btn, Qt.LeftButton)
    wait(40)
    check("〔刪除〕：拿掉選的那個、尺規少一面旗子、選取移到剩下的", [m["t"] for m in p.markers] == [5.0]
          and len(tv.marker_xs()) == 1 and ml.list.currentRow() == 0)

    seek(6.5)
    tv.setFocus()
    key(Qt.Key_M)
    rect = ml.list.visualItemRect(ml.list.item(1))
    QTest.mouseClick(ml.list.viewport(), Qt.LeftButton, Qt.NoModifier, rect.center())
    wait(40)
    QTest.mouseClick(ml.remove_btn, Qt.LeftButton)
    wait(40)
    check("選第 2 個再〔刪除〕：拿掉的是選的那個（不是第一個）", [m["t"] for m in p.markers] == [5.0], str(p.markers))

    # ----- 7. 專案 -----
    seek(3.0)
    tv.setFocus()
    key(Qt.Key_M)
    p.set_marker_note(0, "開場")
    proj = os.path.join(tmp, "a.srtproj")
    check("存專案", p.save_project(proj))
    p._ask_discard = lambda *a: "discard"
    p.open_video(other)
    wait_until(lambda: tv.duration > 7.5 and p.media_path == other)
    wait(100)
    check("換片子：標記清掉、清單空、尺規沒有旗子", p.markers == [] and ml.list.count() == 0 and tv.marker_xs() == []
          and ml.empty_label.isVisibleTo(win))
    p.open_project(proj)
    wait_until(lambda: tv.duration > 7.5 and p.media_path == video)
    wait(100)
    check("開專案：標記與備註都回來", p.markers == [{"t": 3.0, "note": "開場"}, {"t": 5.0, "note": ""}]
          and ml.list.count() == 2 and len(tv.marker_xs()) == 2, str(p.markers))
    check("剛開的專案沒有變更", not p.project_changed())
    win.close()

    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

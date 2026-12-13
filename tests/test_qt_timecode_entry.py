# -*- coding: utf-8 -*-
"""
剪輯器 E-19g：預覽下方的時間碼可以輸入跳轉。

1. 沒開影片：點時間碼不換成輸入框，狀態列講原因。
2. 開了影片：點一下（滑鼠左鍵）換成輸入框，帶著現在的時間、整段選起來、有焦點；時間碼藏起來。
3. 打 0:04 按 Enter：播放頭跳到 4 秒，換回時間碼。
4. 打看不懂的：不跳、留在輸入框、狀態列講怎麼打。
5. Esc：不跳、換回時間碼。
6. 超過片長：停在片尾。
7. Ctrl+G 與選單「播放／跳到時間…」也打開輸入框；提示寫點一下可以輸入；介紹的快捷鍵寫了 Ctrl+G。
8. 輸入框打字時 I、O、J 這些單鍵不會被快捷鍵搶走（字留在框裡）。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過時間碼輸入")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import editorguide as eg  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, limit=20000):
        waited = 0
        while not cond() and waited < limit:
            wait(50)
            waited += 50
        return cond()

    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25", "-t", "6",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", main], check=True)

    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    win.activateWindow()
    wait(100)
    p = win.player_panel
    lab, edit = win.timecode_label, win.timecode_edit

    # ----- 1 -----
    QTest.mouseClick(lab, Qt.LeftButton)
    wait(20)
    check("沒開影片：不換成輸入框", not edit.isVisible() and lab.isVisible())
    check("沒開影片：講原因", "先開影片" in win.statusBar().currentMessage(), win.statusBar().currentMessage())

    p.open_video(main)
    check("（準備）片子開了", wait_until(lambda: p.player.duration() > 5000))
    p.player.setPosition(1000)
    wait(100)

    # ----- 2 -----
    QTest.mouseClick(lab, Qt.LeftButton)
    wait(30)
    check("點一下換成輸入框", edit.isVisible() and not lab.isVisible())
    check("帶現在的時間、整段選起來", edit.text().startswith("00:00:01") and edit.selectedText() == edit.text(),
          (edit.text(), edit.selectedText()))
    check("輸入框有焦點", edit.hasFocus() or QApplication.focusWidget() is edit)

    # ----- 8 -----
    edit.setFocus()
    QTest.keyClicks(edit, "IOJ")
    wait(20)
    check("單鍵不被快捷鍵搶走", edit.text() == "IOJ" and p.mark_in is None, edit.text())

    # ----- 3 -----
    edit.setText("0:04")
    QTest.keyClick(edit, Qt.Key_Return)
    check("跳到 4 秒", wait_until(lambda: abs(p.player.position() - 4000) < 60, 3000), p.player.position())
    check("換回時間碼", lab.isVisible() and not edit.isVisible())

    # ----- 4 -----
    win.start_timecode_entry()
    edit.setText("abc")
    QTest.keyClick(edit, Qt.Key_Return)
    wait(30)
    check("看不懂：留在輸入框", edit.isVisible())
    check("看不懂：講怎麼打", "看不懂" in win.statusBar().currentMessage() and "1:23" in win.statusBar().currentMessage(),
          win.statusBar().currentMessage())
    check("看不懂：不跳", abs(p.player.position() - 4000) < 60, p.player.position())

    # ----- 5 -----
    edit.setText("0:01")
    QTest.keyClick(edit, Qt.Key_Escape)
    wait(30)
    check("Esc：換回時間碼、不跳", lab.isVisible() and not edit.isVisible() and abs(p.player.position() - 4000) < 60)

    # ----- 6 -----
    win.start_timecode_entry()
    check("超過片長：停在片尾", win.finish_timecode_entry("10:00") == p.player.duration())

    # ----- 7 -----
    check("Ctrl+G 綁好", "goto_time" in win.key_shortcuts and any(
        sc.key().toString() == "Ctrl+G" for sc in win.key_shortcuts["goto_time"]))
    win.key_shortcuts["goto_time"][0].activated.emit()
    wait(20)
    check("Ctrl+G 打開輸入框", edit.isVisible())
    win.cancel_timecode_entry()
    win.menu_actions["播放/跳到時間…"].trigger()
    wait(20)
    check("選單打開輸入框", edit.isVisible())
    win.cancel_timecode_entry()
    check("提示寫點一下可以輸入", "點一下" in lab.toolTip() and "Ctrl+G" in lab.toolTip(), lab.toolTip())
    check("介紹寫了 Ctrl+G", any("Ctrl+G" in k for k, _w in eg.KEYS))

    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p.shutdown()
    win.close()
    wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("時間碼輸入（E-19g）測試全數通過。")

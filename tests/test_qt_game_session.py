# -*- coding: utf-8 -*-
"""
剪輯器 E-15d1：遊戲錄影的「一場一組」（gui_qt/game_clip.py、editor.py、media_bin.py）。

錄影命令換成 lavfi 假畫面（同 test_qt_game_clip.py）。

1. 開始錄＝一場：場次標籤是開始的時間（到秒）。
2. 按熱鍵存的片段：標著場次、遊戲、「熱鍵」；按〔存剛剛…〕的標著「手動存」；暫存資料夾名稱不當標籤。
3. 狀態講第幾支；〔看這一場的片段（N）〕存過才能按。
4. 按〔看這一場的片段〕：左邊切到「媒體」、全域、搜尋框打場次，列出的就是這一場的片段。
5. 停止再開始＝新的一場（標籤不同、計數重來）；舊的一場照樣找得到。
"""
import copy
import os
import shutil
import sys
import tempfile
import time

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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg（規則在 test_gameclip.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import game_clip as gm  # noqa: E402
    from gui_qt import media_bin as mb  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import assetlib  # noqa: E402
    from subtitle import gameclip as gc  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    mb.LIBRARY_ROOT = os.path.join(tmp, "lib")
    gm.BUFFER_ROOT = os.path.join(tmp, "gameclip")
    ffmpeg = shutil.which("ffmpeg")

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

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "light"
    cfg[gm.CONFIG_KEY] = {"source": "window", "window_exe": "Apex Legends.exe", "keep": 10, "tray": False}
    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    win.player_panel._ask_discard = lambda *a, **k: "discard"
    win.player_panel._ask_project_discard = lambda *a, **k: "discard"
    win.player_panel._show_project_message = lambda *a: None
    dlg = win.open_game_clip()
    rec = dlg.recorder
    gm.FORCE_AVAILABLE = True
    gm.COMMAND_FOR = lambda s, folder: gc.test_command(ffmpeg, folder, keep=s["keep"], fps=10, size="160x90")
    dlg._update_buttons()
    saved = []
    win.gameClipAdded.connect(saved.append)

    check("還沒存過：〔看這一場的片段〕不能按", not dlg.session_btn.isEnabled() and dlg.show_session() == "")

    # ----- 1 -----
    check("開始錄", dlg.start())
    first = rec.session
    check("場次標籤是開始的時間", first.startswith(gc.SESSION_PREFIX) and len(first) == len("場次12/10-21:05:33"), first)
    check("緩衝有東西", wait_until(lambda: len(gc.segments(rec.buffer)) >= 3))

    # ----- 2 -----
    dlg._hotkey.shortcut.activated.emit()
    check("熱鍵存一支", wait_until(lambda: len(saved) == 1))
    tags = saved[0]["tags"] if saved else []
    check("標著場次、遊戲、熱鍵", first in tags and "Apex_Legends" in tags and "熱鍵" in tags and "手動存" not in tags,
          str(tags))
    check("暫存資料夾名稱不當標籤", "clips" not in tags, str(tags))
    dlg.save_btn.click()
    check("按鈕存一支", wait_until(lambda: len(saved) == 2))
    tags2 = saved[1]["tags"] if len(saved) > 1 else []
    check("按鈕的標著手動存", first in tags2 and "手動存" in tags2 and "熱鍵" not in tags2, str(tags2))

    # ----- 3 -----
    check("狀態講第幾支、回到錄影中", f"{first} 第 2 支" in dlg.status_label.text() and rec.state == "recording",
          dlg.status_label.text())
    check("〔看這一場的片段（2）〕能按", dlg.session_btn.isEnabled() and dlg.session_btn.text() == "看這一場的片段（2）",
          dlg.session_btn.text())

    # ----- 4 -----
    win.show_section("text")
    dlg.session_btn.click()
    wait(50)
    bin_ = win.media_bin
    check("切到媒體、全域、搜尋框打場次", win.current_section() == "media" and bin_.scope == "global"
          and bin_.search_box.text() == first)
    shown = assetlib.search(bin_.library, first)
    check("列出的就是這一場的兩支", sorted(i["id"] for i in shown) == sorted(i["id"] for i in saved)
          and len(gc.session_items(bin_.library, first)) == 2)

    # ----- 5 -----
    dlg.stop()
    time.sleep(1.1)  # 場次到秒
    # 假畫面每次都從頭開始：換個大小，第二場的片段內容才不會跟第一場一模一樣（素材庫會當成重複的略過）
    gm.COMMAND_FOR = lambda s, folder: gc.test_command(ffmpeg, folder, keep=s["keep"], fps=10, size="176x96")
    check("再開始", dlg.start())
    second = rec.session
    check("新的一場：標籤不同", second != first and second.startswith(gc.SESSION_PREFIX))
    check("緩衝有東西（第二場）", wait_until(lambda: len(gc.segments(rec.buffer)) >= 3))
    dlg._hotkey.shortcut.activated.emit()
    check("第二場存一支", wait_until(lambda: len(saved) == 3))
    check("計數重來", f"{second} 第 1 支" in dlg.status_label.text() and dlg.session_btn.text() == "看這一場的片段（1）",
          dlg.status_label.text())
    check("兩場各自找得到", len(gc.session_items(bin_.library, first)) == 2
          and len(gc.session_items(bin_.library, second)) == 1)
    dlg.stop()

    gm.FORCE_AVAILABLE = False
    gm.COMMAND_FOR = None
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("遊戲錄影一場一組（E-15d1）介面測試全數通過。")

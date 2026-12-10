# -*- coding: utf-8 -*-
"""
剪輯器 E-15b1：遊戲錄影的遊戲清單與「遊戲在前景就自動開始錄」（gui_qt/game_clip.py）。

前景程式與時鐘換成假的（`FOREGROUND`、`CLOCK`），錄影命令換成 lavfi 假畫面（同 test_qt_game_clip.py）。

1. 遊戲清單：下拉第一項是「從清單選…」，接著內建的、再來錄過的；選一個＝填好執行檔名、下拉回到第一項；
   只有錄視窗時看得到。
2. 自己按開始錄一個新遊戲：記進設定的遊戲清單（下拉多一項）；內建的不重複記。
3. 勾自動：記進設定、開始每 2 秒看一次；不是 Windows 時不能勾。
4. 前景不是遊戲：不錄。前景是清單上的遊戲：自動開始錄（錄視窗、執行檔名填好、講偵測到誰）。
5. 切走不到一分鐘不停；超過就自動停、講原因。
6. 自己按開始的：切走多久都不停。
7. 取消勾選：停止偵測；關剪輯器：偵測停、錄影停。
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

if PySide6 is None or not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg（規則在 test_gamewatch.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QProcess, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import game_clip as gm  # noqa: E402
    from gui_qt import media_bin as mb  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import gameclip as gc  # noqa: E402
    from subtitle import gamewatch as gw  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    mb.LIBRARY_ROOT = os.path.join(tmp, "lib")
    gm.BUFFER_ROOT = os.path.join(tmp, "gameclip")
    ffmpeg = shutil.which("ffmpeg")
    fg = {"exe": "explorer.exe"}
    clock = {"t": 1000.0}
    gm.FOREGROUND = lambda: fg["exe"]
    gm.CLOCK = lambda: clock["t"]

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "light"
    cfg[gw.CONFIG_KEY] = [{"exe": "old.exe", "name": "舊遊戲"}]
    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    win.player_panel._ask_discard = lambda *a, **k: "discard"
    win.player_panel._ask_project_discard = lambda *a, **k: "discard"
    win.player_panel._show_project_message = lambda *a: None
    dlg = win.open_game_clip()
    wait(50)

    # ----- 1 -----
    items = [dlg.game_combo.itemText(i) for i in range(dlg.game_combo.count())]
    check("清單：第一項、內建、錄過的", items[0] == gm.PICK_TEXT and items[1] == gw.label(
        {"exe": gw.BUILTIN[0][0], "name": gw.BUILTIN[0][1]}) and items[-1] == "舊遊戲（old.exe）"
          and len(items) == 2 + len(gw.BUILTIN), str(items[-2:]))
    dlg.game_combo.setCurrentIndex(len(gw.BUILTIN))
    dlg.game_combo.activated.emit(len(gw.BUILTIN))  # 第 len(BUILTIN) 項＝最後一個內建（第 0 項是「從清單選…」）
    check("選一個：填好執行檔名、下拉回第一項", dlg.exe_edit.text() == gw.BUILTIN[-1][0]
          and dlg.game_combo.currentIndex() == 0, dlg.exe_edit.text())
    check("錄視窗時看得到清單", dlg.game_combo.isVisible())
    dlg.source_combo.setCurrentIndex(dlg.source_combo.findData("screen"))
    wait(20)
    check("錄螢幕時藏起來", not dlg.game_combo.isVisible())
    dlg.source_combo.setCurrentIndex(dlg.source_combo.findData("window"))

    # ----- 3（不是 Windows）-----
    check("不是 Windows：不能勾自動", not dlg.auto_box.isEnabled())
    gm.FORCE_AVAILABLE = True
    gm.COMMAND_FOR = lambda s, folder: gc.test_command(ffmpeg, folder, keep=s["keep"], fps=15)
    dlg._update_buttons()

    # ----- 2 -----
    dlg.exe_edit.setText(r"C:\Games\NewGame.exe")
    check("自己按開始：錄起來", dlg.start() and dlg.recorder.recording)
    check("新遊戲記進清單", win.config_data[gw.CONFIG_KEY][-1]["exe"] == "NewGame.exe"
          and dlg.game_combo.itemText(dlg.game_combo.count() - 1) == "NewGame（NewGame.exe）",
          str(win.config_data[gw.CONFIG_KEY]))
    dlg.stop()
    dlg.exe_edit.setText("dota2.exe")
    dlg.start()
    dlg.stop()
    check("內建的不重複記", len(win.config_data[gw.CONFIG_KEY]) == 2)

    # ----- 3 -----
    dlg.auto_box.setChecked(True)
    check("勾自動：記進設定、開始偵測", win.config_data[gm.CONFIG_KEY]["auto"] is True and dlg.watch_timer.isActive()
          and dlg.watch_timer.interval() == int(gw.POLL_SECONDS * 1000))
    check("講在等遊戲", "等遊戲出現在前景" in dlg.status_label.text())

    # ----- 4 -----
    dlg.exe_edit.setText("")
    check("前景不是遊戲：不錄", dlg.watch_tick() is None and not dlg.recorder.recording)
    fg["exe"] = "CS2.exe"
    check("前景是遊戲：自動開始", dlg.watch_tick() == "start" and dlg.recorder.recording)
    check("錄視窗、執行檔填好、講偵測到誰", dlg.source_combo.currentData() == "window"
          and dlg.exe_edit.text() == "cs2.exe" and "偵測到 Counter-Strike 2" in dlg.status_label.text(),
          dlg.status_label.text())
    check("在前景時不動", dlg.watch_tick() is None and dlg.recorder.recording)

    # ----- 5 -----
    fg["exe"] = "discord.exe"
    dlg.watch_tick()
    clock["t"] += gw.AWAY_SECONDS - 1
    check("切走不到一分鐘：不停", dlg.watch_tick() is None and dlg.recorder.recording)
    clock["t"] += 2
    proc = dlg.recorder.process
    check("超過一分鐘：自動停", dlg.watch_tick() == "stop" and not dlg.recorder.recording
          and proc.state() == QProcess.NotRunning)
    check("講原因", "離開前景超過" in dlg.status_label.text(), dlg.status_label.text())

    # ----- 6 -----
    fg["exe"] = "cs2.exe"
    dlg.watch_tick()  # 自動開始的錄影…
    dlg.recorder.process.kill()  # …ffmpeg 自己停掉
    for _ in range(40):
        if not dlg.recorder.recording:
            break
        wait(50)
    fg["exe"] = "discord.exe"
    dlg.exe_edit.setText("solo.exe")
    dlg.start_btn.click()
    wait(50)
    clock["t"] += 10 * gw.AWAY_SECONDS
    dlg.watch_tick()
    clock["t"] += 10 * gw.AWAY_SECONDS
    check("自己按開始的：切走多久都不停", dlg.watch_tick() is None and dlg.recorder.recording)
    dlg.stop()

    # ----- 7 -----
    dlg.auto_box.setChecked(False)
    check("取消勾選：停止偵測、記進設定", not dlg.watch_timer.isActive() and win.config_data[gm.CONFIG_KEY]["auto"] is False)
    dlg.auto_box.setChecked(True)
    dlg.tray_box.setChecked(False)  # E-15b2 起預設關剪輯器是縮到系統匣；這裡驗真的關
    fg["exe"] = "dota2.exe"
    dlg.watch_tick()
    proc = dlg.recorder.process
    win.close()
    wait(50)
    check("關剪輯器：偵測停、錄影停", not dlg.watch_timer.isActive() and proc.state() == QProcess.NotRunning)

    gm.FORCE_AVAILABLE = False
    gm.COMMAND_FOR = None
    gm.FOREGROUND = None
    gm.CLOCK = __import__("time").monotonic
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("遊戲清單與自動錄影（E-15b1）介面測試全數通過。")

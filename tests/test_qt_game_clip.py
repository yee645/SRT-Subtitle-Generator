# -*- coding: utf-8 -*-
"""
剪輯器 E-15a2：遊戲錄影的介面（gui_qt/game_clip.py 與剪輯器的接線）。

真的擷取只有 Windows 有；這裡把錄影命令換成 lavfi 假畫面（`COMMAND_FOR`），其餘走真的那一條：
QProcess 開關 ffmpeg、熱鍵（Linux 上退成視窗內的快捷鍵）、等目前那段寫完、無損接片段、放進全域素材庫。

1. 位置：檔案選單有〔遊戲錄影…〕；開出來是不擋住剪輯器的對話框，再開是同一個；設定照設定檔填。
2. 錄視窗才問遊戲、錄螢幕才問第幾個螢幕。
3. 不是 Windows：講原因、〔開始錄影〕不能按、硬叫也不錄。
4. 開始前的檢查：錄視窗沒填遊戲、熱鍵亂打都不錄、講原因。
5. 開始：錄影中、按鈕變〔停止錄影〕、設定欄位鎖住、設定記進設定檔、熱鍵狀態講清楚（Linux＝只在本程式視窗）。
6. 按熱鍵：存片段中 → 存好、放進全域素材庫的「遊戲精彩」、暫存的那份刪掉、狀態列講；連按兩下只存一支。
7. 沒在錄時按〔存剛剛…〕：講要先開始。
8. ffmpeg 自己停掉：講原因、回到沒在錄、熱鍵取消。
9. 停止：ffmpeg 收掉、按鈕回來；關剪輯器時錄影中也會停。
"""
import copy
import json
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg（規則在 test_gameclip.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QProcess, QTimer  # noqa: E402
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
    lib = os.path.join(tmp, "lib")
    mb.LIBRARY_ROOT = lib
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
    cfg[gm.CONFIG_KEY] = {"source": "screen", "monitor": 1, "fps": 30, "keep": 12, "hotkey": "Ctrl+Alt+F10"}
    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"
    p._show_project_message = lambda *a: None

    # ----- 1 -----
    file_menu = next(m for m in win.menuBar().findChildren(type(win.menuBar().addMenu("x")))
                     if m.title() == "檔案")
    check("檔案選單有〔遊戲錄影…〕", "遊戲錄影…" in [a.text() for a in file_menu.actions()])
    dlg = win.open_game_clip()
    wait(50)
    check("開出來、不擋住剪輯器", dlg.isVisible() and not dlg.isModal())
    check("再開是同一個", win.open_game_clip() is dlg)
    check("設定照設定檔填", dlg.source_combo.currentData() == "screen" and dlg.monitor_spin.value() == 2
          and dlg.fps_combo.currentData() == 30 and dlg.keep_spin.value() == 12
          and dlg.hotkey_edit.text() == "Ctrl+Alt+F10" and dlg.mic_combo.currentText() == gm.NO_MIC)
    check("講只在這台電腦", "不會上傳" in dlg.note.text())

    # ----- 2 -----
    check("錄螢幕：問第幾個螢幕、不問遊戲", dlg.monitor_spin.isVisible() and not dlg.exe_edit.isVisible()
          and not dlg._form.labelForField(dlg._exe_row).isVisible())
    dlg.source_combo.setCurrentIndex(dlg.source_combo.findData("window"))
    wait(20)
    check("錄視窗：問遊戲、不問螢幕", dlg.exe_edit.isVisible() and dlg.exe_btn.isVisible()
          and not dlg.monitor_spin.isVisible() and dlg._form.labelForField(dlg._exe_row).isVisible())

    # ----- 3 -----
    dlg.exe_edit.setText("game.exe")  # 其他都填好了，只差不是 Windows
    check("不是 Windows：講原因、不能按", not gm.available() and dlg.status_label.text() == gm.UNAVAILABLE_TEXT
          and not dlg.start_btn.isEnabled())
    check("不是 Windows：硬叫也不錄、講原因", dlg.start() is False and not dlg.recorder.recording
          and dlg.status_label.text() == gm.UNAVAILABLE_TEXT and dlg.recorder.process is None)

    # ----- 4 -----
    gm.FORCE_AVAILABLE = True
    gm.COMMAND_FOR = lambda s, folder: gc.test_command(ffmpeg, folder, keep=s["keep"], fps=15)
    dlg._update_buttons()
    check("可以錄時能按", dlg.start_btn.isEnabled() and not dlg.save_btn.isEnabled())
    dlg.exe_edit.setText("")
    check("錄視窗沒填遊戲：不錄、講原因", dlg.start() is False and "還沒選要錄哪個遊戲" in dlg.status_label.text())
    dlg.source_combo.setCurrentIndex(dlg.source_combo.findData("screen"))
    dlg.hotkey_edit.setText("Ctrl+Nope")
    check("熱鍵亂打：不錄、講原因", dlg.start() is False and "熱鍵不能用" in dlg.status_label.text()
          and not dlg.recorder.recording, dlg.status_label.text())
    dlg.hotkey_edit.setText("Ctrl+Alt+F10")
    dlg.keep_spin.setValue(14)

    # ----- 5 -----
    check("開始錄影", dlg.start() and dlg.recorder.recording and dlg.recorder.state == "recording")
    check("按鈕變〔停止錄影〕、可以存、欄位鎖住", dlg.start_btn.text() == "停止錄影" and dlg.save_btn.isEnabled()
          and dlg.save_btn.text() == "存剛剛 14 秒" and not dlg.keep_spin.isEnabled() and not dlg.source_combo.isEnabled())
    check("設定記進設定檔", win.config_data[gm.CONFIG_KEY]["source"] == "screen"
          and win.config_data[gm.CONFIG_KEY]["keep"] == 14,
          str(win.config_data[gm.CONFIG_KEY]))
    check("熱鍵狀態：Linux 只在本程式視窗", dlg._hotkey.status == "window-only"
          and "只在本程式視窗" in dlg.status_label.text(), dlg.status_label.text())
    check("緩衝裡開始有小檔", wait_until(lambda: len(gc.segments(dlg.recorder.buffer)) >= 4, 20000))

    # ----- 6 -----
    saved = []
    win.gameClipAdded.connect(lambda item: saved.append(item))
    dlg._hotkey.shortcut.activated.emit()  # 熱鍵（Linux 上是視窗內快捷鍵，按到走同一條）
    check("按熱鍵：存片段中", dlg.recorder.state == "saving" and dlg.status_label.text() == gm.STATES["saving"])
    wait(800)
    dlg._hotkey.shortcut.activated.emit()  # 等的時候再按一下：同一支
    check("存好", wait_until(lambda: saved, 15000))
    wait(gc.SEGMENT_SECONDS * 1000 + 800)
    check("連按兩下只存一支", len(saved) == 1, str(len(saved)))
    item = saved[0] if saved else {}
    index = json.load(open(os.path.join(lib, "index.json"), encoding="utf-8")) if saved else {"items": []}
    check("放進全域素材庫的「遊戲精彩」", item.get("category") == gc.CATEGORY and item.get("source") == gc.SOURCE
          and len(index["items"]) == 1 and index["items"][0]["category"] == gc.CATEGORY, str(item))
    full = assetlib.path_of(lib, item) if saved else ""
    check("素材庫裡那支是 mp4、量得到長度", full.endswith(".mp4") and os.path.isfile(full) and (item.get("seconds") or 0) > 3,
          str(item.get("seconds")))
    check("暫存的那份刪掉", not os.listdir(dlg.recorder.staging) if os.path.isdir(dlg.recorder.staging) else True)
    check("狀態列講存到哪", "遊戲精彩" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    check("存完回到錄影中", dlg.recorder.state == "recording" and dlg.start_btn.text() == "停止錄影")

    # ----- 9 停止 -----
    proc = dlg.recorder.process
    dlg.start_btn.click()
    wait(50)
    check("停止：ffmpeg 收掉、按鈕回來", proc.state() == QProcess.NotRunning and not dlg.recorder.recording
          and dlg.start_btn.text() == "開始錄影" and not dlg.save_btn.isEnabled() and dlg.keep_spin.isEnabled())
    check("停止：熱鍵取消", dlg._hotkey.status == "off" and dlg._hotkey.shortcut is None)

    # ----- 7 -----
    check("沒在錄時存：講要先開始", dlg.save_now() is False and "先按〔開始錄影〕" in dlg.status_label.text())

    # ----- 8 -----
    check("再開始", dlg.start())
    dlg.recorder.process.kill()
    check("ffmpeg 自己停掉：講原因", wait_until(lambda: "錄影停了" in dlg.status_label.text(), 5000),
          dlg.status_label.text())
    check("回到沒在錄、熱鍵取消", not dlg.recorder.recording and dlg.start_btn.text() == "開始錄影"
          and dlg._hotkey.status == "off")

    # ----- 深淺主題 -----
    for _ in range(2):
        win.toggle_theme()
        wait(50)
    check("深淺主題切換後對話框照舊", dlg.start_btn.text() == "開始錄影")

    # ----- 9 關剪輯器 -----
    dlg.tray_box.setChecked(False)  # E-15b2 起預設關剪輯器是縮到系統匣；這裡驗真的關（縮到系統匣在 test_qt_game_tray.py）
    check("關之前再開始", dlg.start())
    proc = dlg.recorder.process
    win.close()
    wait(50)
    check("關剪輯器：錄影停掉", proc.state() == QProcess.NotRunning and not dlg.recorder.recording)
    gm.FORCE_AVAILABLE = False
    gm.COMMAND_FOR = None
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("遊戲錄影（E-15a2）介面測試全數通過。")

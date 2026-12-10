# -*- coding: utf-8 -*-
"""
剪輯器 E-15b2：遊戲錄影的系統匣、關掉剪輯器照錄、開機在背景開好（gui_qt/game_clip.py、editor.py、app.py）。

錄影命令換成 lavfi 假畫面、開機啟動的機碼換成假的（`RUN_KEY`）、結束程式換成記一筆（`quit_app`）。

1. 預設：「縮到系統匣」勾著、開機啟動不是 Windows 不能勾；沒在錄、沒開自動錄時系統匣沒有圖示。
2. 圖示：錄影中紅、等遊戲主色、沒在錄灰（深色主題色票）。
3. 開機啟動：勾＝寫進機碼（帶 --game-clip）、順便打開自動錄；取消＝刪掉；寫不進去＝勾選退回、講原因。
4. 開著自動錄：系統匣出現（等遊戲）；開始錄＝錄影中、選單〔存剛剛 N 秒〕能按、〔停止錄影〕；從選單停。
5. 關剪輯器（自動錄開著）：視窗藏起來、沒有真的關、錄影設定照舊、最後一個視窗藏起來不會結束程式；點圖示＝回來。
6. 「縮到系統匣」取消勾：關剪輯器就是真的關。
7. 系統匣〔結束程式〕：真的關、停錄影、收圖示、叫程式結束。
8. 開機叫起來（--game-clip）：剪輯器不顯示、自動錄打開、系統匣出現；main.py 認得這個旗標。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg（規則在 test_autostart.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QProcess, QTimer  # noqa: E402
    from PySide6.QtGui import QColor  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    import main as main_mod  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import game_clip as gm  # noqa: E402
    from gui_qt import media_bin as mb  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import autostart, designtokens  # noqa: E402
    from subtitle import gameclip as gc  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    mb.LIBRARY_ROOT = os.path.join(tmp, "lib")
    gm.BUFFER_ROOT = os.path.join(tmp, "gameclip")
    ffmpeg = shutil.which("ffmpeg")
    quits = []
    gm.quit_app = lambda: quits.append(1)
    gm.FOREGROUND = lambda: "explorer.exe"

    class FakeKey:
        def __init__(self, fail=False):
            self.values = {}
            self.fail = fail

        def get(self, name):
            return self.values.get(name)

        def set(self, name, value):
            if self.fail:
                raise PermissionError("拒絕存取")
            self.values[name] = value

        def delete(self, name):
            if self.fail:
                raise PermissionError("拒絕存取")
            self.values.pop(name, None)

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def make_window():
        cfg = copy.deepcopy(config.DEFAULT_CONFIG)
        cfg["theme"] = "light"
        cfg[gm.CONFIG_KEY] = {"source": "screen", "keep": 12}
        w = ed.EditorWindow(cfg)
        w.resize(1440, 900)
        w.player_panel._ask_discard = lambda *a, **k: "discard"
        w.player_panel._ask_project_discard = lambda *a, **k: "discard"
        w.player_panel._show_project_message = lambda *a: None
        return w

    ed.apply_initial_theme(app, "light")
    win = make_window()
    win.show()
    wait(100)
    dlg = win.open_game_clip()
    wait(50)
    tray = dlg.tray

    # ----- 1 -----
    check("預設勾著縮到系統匣", dlg.tray_box.isChecked() and dlg.settings["tray"] is True)
    check("不是 Windows：開機啟動、縮到系統匣不能勾", not dlg.boot_box.isEnabled() and not dlg.tray_box.isEnabled()
          and not dlg.boot_box.isChecked())
    check("沒在錄、沒開自動錄：系統匣沒有圖示", not tray.visible() and tray.state == "idle")
    check("不是 Windows：關剪輯器不縮", not dlg.keep_running())

    # ----- 2 -----
    for state, (tok, tip) in gm.TRAY_STATES.items():
        img = gm.tray_icon(state).pixmap(32, 32).toImage()
        check(f"圖示顏色：{tip}", img.pixelColor(16, 16).name() == QColor(designtokens.token("dark", tok)).name(),
              img.pixelColor(16, 16).name())

    # ----- 3 -----
    gm.FORCE_AVAILABLE = True
    gm.COMMAND_FOR = lambda s, folder: gc.test_command(ffmpeg, folder, keep=s["keep"], fps=15)
    key = FakeKey()
    gm.RUN_KEY = key
    dlg._update_buttons()
    check("可以錄時能勾", dlg.boot_box.isEnabled() and dlg.tray_box.isEnabled())
    dlg.boot_box.setChecked(True)
    check("開機啟動：寫進機碼、帶旗標", autostart.is_enabled(key) and key.values[autostart.VALUE_NAME].endswith("--game-clip"))
    check("開機啟動：順便打開自動錄、講", dlg.auto_box.isChecked() and "開機時會在背景開好" in dlg.status_label.text())
    dlg.boot_box.setChecked(False)
    check("取消：刪掉", autostart.VALUE_NAME not in key.values and "不會自動開" in dlg.status_label.text())
    gm.RUN_KEY = FakeKey(fail=True)
    dlg.boot_box.setChecked(True)
    check("寫不進去：勾選退回、講原因", not dlg.boot_box.isChecked() and "拒絕存取" in dlg.status_label.text(),
          dlg.status_label.text())
    gm.RUN_KEY = key

    # ----- 4 -----
    check("開著自動錄：系統匣出現、等遊戲", tray.visible() and tray.state == "watching"
          and tray.icon.toolTip() == gm.TRAY_STATES["watching"][1])
    check("沒在錄：選單不能存", not tray.save_action.isEnabled() and tray.toggle_action.text() == "開始錄影")
    tray.toggle_action.trigger()
    check("從選單開始：錄影中", dlg.recorder.recording and tray.state == "recording"
          and tray.icon.toolTip() == gm.TRAY_STATES["recording"][1])
    check("選單：存剛剛 12 秒能按、停止錄影", tray.save_action.isEnabled() and tray.save_action.text() == "存剛剛 12 秒"
          and tray.toggle_action.text() == "停止錄影")
    proc = dlg.recorder.process
    tray.toggle_action.trigger()
    check("從選單停", not dlg.recorder.recording and proc.state() == QProcess.NotRunning and tray.state == "watching")

    # ----- 5 -----
    check("關剪輯器前：該縮", dlg.keep_running())
    dlg.show()
    win.close()
    wait(50)
    check("關剪輯器：視窗藏起來、沒有真的關", not win.isVisible() and not dlg.isVisible() and win._tray_mode
          and dlg.watch_timer.isActive() and tray.visible() and not quits)
    check("最後一個視窗藏起來不會結束程式", not app.quitOnLastWindowClosed())
    tray.openEditorRequested.emit()
    wait(50)
    check("點圖示：剪輯器回來", win.isVisible())
    tray.settings_action.trigger()
    wait(20)
    check("選單〔遊戲錄影設定…〕：對話框回來", dlg.isVisible())

    # ----- 7 -----
    dlg.start()
    proc = dlg.recorder.process
    check("結束程式：真的關", win.quit_from_tray() and not win.isVisible())
    wait(50)
    check("結束程式：停錄影、收圖示、叫程式結束", proc.state() == QProcess.NotRunning and not tray.visible()
          and quits == [1])

    # ----- 6 -----
    app.setQuitOnLastWindowClosed(True)
    win2 = make_window()
    win2.show()
    wait(50)
    d2 = win2.open_game_clip()
    d2.auto_box.setChecked(True)
    d2.tray_box.setChecked(False)
    check("取消勾選：記進設定、不縮", win2.config_data[gm.CONFIG_KEY]["tray"] is False and not d2.keep_running())
    win2.close()
    wait(50)
    check("取消勾選：關剪輯器就是真的關", not win2.isVisible() and not d2.watch_timer.isActive() and not win2._tray_mode)

    # ----- 8 -----
    win3 = make_window()
    check("開機叫起來：成功", win3.start_game_clip_background())
    d3 = win3.game_clip_dialog
    check("開機叫起來：剪輯器與對話框都不顯示", not win3.isVisible() and not d3.isVisible())
    check("開機叫起來：自動錄打開、系統匣出現", d3.auto_box.isChecked() and d3.watch_timer.isActive() and d3.tray.visible()
          and win3._tray_mode and not app.quitOnLastWindowClosed())
    check("main.py 認得 --game-clip", main_mod.GAME_CLIP_FLAG == autostart.FLAG)
    win3.quit_from_tray()
    wait(50)
    check("背景開的也結束得了", not d3.tray.visible() and quits == [1, 1])

    app.setQuitOnLastWindowClosed(True)
    gm.FORCE_AVAILABLE = False
    gm.COMMAND_FOR = None
    gm.RUN_KEY = None
    gm.FOREGROUND = None
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("遊戲錄影系統匣與開機啟動（E-15b2）介面測試全數通過。")

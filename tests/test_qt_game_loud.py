# -*- coding: utf-8 -*-
"""
剪輯器 E-15c1：遊戲錄影「聲音突然變大就自動存」的介面（gui_qt/game_clip.py）。

錄影命令換成 lavfi 假畫面＋假聲音：前面一直很小聲，第 14～15 秒突然大聲（像大叫）。

1. 控制項：勾選、敏感度（敏感／一般／不敏感）、每場上限，照設定填；錄影中鎖住；開始時記進設定。
2. 沒勾：錄影中不看音量。
3. 勾了：真的錄、真的量，突然大聲那段＝自動存一支、講「聲音突然變大」與這一場還能存幾支、放進素材庫；
   前面安靜那段不觸發。
4. 沒選麥克風時提醒聽不到。
5. 停止：不再看音量。
"""
import copy
import json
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg（規則在 test_gameloud.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import game_clip as gm  # noqa: E402
    from gui_qt import media_bin as mb  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import gameclip as gc  # noqa: E402
    from subtitle import gameloud as gl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    lib = os.path.join(tmp, "lib")
    mb.LIBRARY_ROOT = lib
    gm.BUFFER_ROOT = os.path.join(tmp, "gameclip")
    ffmpeg = shutil.which("ffmpeg")
    BURST = "aevalsrc=if(between(t\\,14\\,15)\\,0.8\\,0.01)*sin(2*PI*440*t):s=48000"

    def command(s, folder):
        cmd = gc.test_command(ffmpeg, folder, keep=s["keep"], fps=10, size="160x90")
        cmd[cmd.index("sine=frequency=440:sample_rate=48000")] = BURST
        return cmd

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, timeout_ms=30000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(100)
            waited += 100
        return cond()

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "light"
    cfg[gm.CONFIG_KEY] = {"source": "screen", "keep": 10, "loud": False, "loud_level": "high", "loud_cap": 5,
                          "tray": False}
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
    gm.COMMAND_FOR = command
    dlg._update_buttons()

    # ----- 1 -----
    check("照設定填", not dlg.loud_box.isChecked() and dlg.loud_level_combo.currentData() == "high"
          and dlg.loud_cap_spin.value() == 5)
    check("敏感度三級", [dlg.loud_level_combo.itemText(i) for i in range(dlg.loud_level_combo.count())]
          == [n for _c, n, _z in gl.SENSITIVITY])

    # ----- 2 -----
    check("沒勾：開始錄", dlg.start())
    check("沒勾：不看音量", rec.loud is None and not rec._loud_timer.isActive() and rec.loud_tick() == 0)
    dlg.stop()

    # ----- 3 -----
    dlg.loud_box.setChecked(True)
    dlg.loud_level_combo.setCurrentIndex(dlg.loud_level_combo.findData("normal"))
    dlg.loud_cap_spin.setValue(3)
    saved = []
    win.gameClipAdded.connect(saved.append)
    loud_msgs = []
    rec.loudTriggered.connect(loud_msgs.append)
    check("勾了：開始錄", dlg.start())
    check("記進設定", win.config_data[gm.CONFIG_KEY]["loud"] is True
          and win.config_data[gm.CONFIG_KEY]["loud_level"] == "normal" and win.config_data[gm.CONFIG_KEY]["loud_cap"] == 3)
    check("錄影中鎖住", not dlg.loud_box.isEnabled() and not dlg.loud_level_combo.isEnabled()
          and not dlg.loud_cap_spin.isEnabled())
    check("觸發器照設定", rec.loud is not None and rec.loud.z == gl.SENSITIVITY_Z["normal"] and rec.loud.cap == 3
          and rec._loud_timer.isActive())
    check("沒選麥克風：提醒聽不到", gm.NO_MIC_LOUD in dlg.status_label.text(), dlg.status_label.text())
    check("前面安靜：不觸發", wait_until(lambda: len(rec._seen) >= 5, 20000) and not loud_msgs and not saved)
    check("突然大聲：自動存", wait_until(lambda: loud_msgs, 20000), str(len(rec._seen)))
    check("講聲音突然變大、還能存幾支", "聲音突然變大" in dlg.status_label.text() and "還能自動存 2 支" in dlg.status_label.text()
          and loud_msgs == [2], dlg.status_label.text())
    check("存好放進素材庫", wait_until(lambda: saved, 15000))
    index = json.load(open(os.path.join(lib, "index.json"), encoding="utf-8")) if saved else {"items": []}
    check("素材庫裡一支「遊戲精彩」", len(index["items"]) == 1 and index["items"][0]["category"] == gc.CATEGORY)
    check("大聲那段只觸發一次（冷卻時間內不重複）", rec.loud is not None and len(rec.loud.fired) == 1, str(rec.loud.fired if rec.loud else None))

    # ----- 5 -----
    dlg.stop()
    check("停止：不再看音量", rec.loud is None and not rec._loud_timer.isActive() and rec.loud_tick() == 0)

    # ----- 只量寫完的小段 -----
    import time as _time  # noqa: E402
    fake = os.path.join(tmp, "fakebuf")
    os.makedirs(fake)
    now = _time.time()
    for i, (name, size) in enumerate((("seg000.ts", 5), ("seg001.ts", 0), ("seg002.ts", 5), ("seg003.ts", 5))):
        path = os.path.join(fake, name)
        with open(path, "wb") as f:
            f.write(b"x" * size)
        os.utime(path, (now - 10 + i * 2, now - 10 + i * 2))
    measured = []
    gm.LOUD_COMPUTE = lambda p, hop: measured.append(os.path.basename(p)) or []
    rec.buffer, rec.process, rec.loud, rec._seen = fake, object(), gl.LoudTrigger(), set()
    rec.loud_tick()
    check("只量寫完的：還在寫的最後一段、空檔不量", measured == ["seg000.ts", "seg002.ts"], str(measured))
    rec.loud_tick()
    check("量過的不再量", measured == ["seg000.ts", "seg002.ts"], str(measured))
    rec.process, rec.loud = None, None
    gm.LOUD_COMPUTE = None

    gm.FORCE_AVAILABLE = False
    gm.COMMAND_FOR = None
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("遊戲錄影音量觸發（E-15c1）介面測試全數通過。")

# -*- coding: utf-8 -*-
"""
剪輯器 E-15h2：遊戲錄影「畫面也要很激烈」——聲音與畫面一起投票（gui_qt/game_clip.py）。

錄影命令換成 lavfi：灰色畫面，第 30～31 秒突然變白（像爆炸閃光）；聲音前面很小聲，第 14～15 秒與第 30～31 秒
突然大聲。真的錄、真的用 ffmpeg 量聲音與畫面。

1. 控制項：音量那一列多〔畫面也要很激烈〕，照設定填；錄影中鎖住；開始時記進設定。
2. 勾了：第 14 秒只有聲音變大（畫面沒動）→ 不存；第 30 秒聲音和畫面都激烈 → 存一支、狀態講兩個都有、
   這一場還能存幾支照投票算（被否決的不佔名額）。
3. 停止：投票、畫面觸發器都清掉。
4. 沒勾：照舊只看聲音（不量畫面）。
"""
import copy
import json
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
    from subtitle import gamevisual as gv  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    lib = os.path.join(tmp, "lib")
    mb.LIBRARY_ROOT = lib
    gm.BUFFER_ROOT = os.path.join(tmp, "gameclip")
    ffmpeg = shutil.which("ffmpeg")
    BURST = "aevalsrc=if(between(t\\,14\\,15)+between(t\\,30\\,31)\\,0.8\\,0.01)*sin(2*PI*440*t):s=48000"
    FLASH = "color=c=gray:size=160x90:rate=10,geq=lum='if(between(T,30,31),235,128)':cb=128:cr=128"

    def command(s, folder):
        cmd = gc.test_command(ffmpeg, folder, keep=s["keep"], fps=10, size="160x90")
        cmd[cmd.index("sine=frequency=440:sample_rate=48000")] = BURST
        cmd[cmd.index("testsrc2=size=160x90:rate=10")] = FLASH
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
    cfg[gm.CONFIG_KEY] = {"source": "screen", "keep": 10, "loud": False, "loud_level": "high", "loud_cap": 5, "loud_visual": True,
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
    check("照設定填", dlg.loud_visual_box.isChecked() and dlg.loud_visual_box.text().startswith("畫面也要很激烈"))
    form = dlg._form
    row = form.getWidgetPosition(dlg.loud_visual_box)[0]
    check("在「自動存」那一列底下", row > 0 and form.itemAt(row - 1, form.ItemRole.FieldRole).layout() is not None
          and form.itemAt(row - 1, form.ItemRole.FieldRole).layout().indexOf(dlg.loud_box) >= 0)
    check("沒勾聲音：不能勾畫面", not dlg.loud_box.isChecked() and not dlg.loud_visual_box.isEnabled())
    dlg.loud_box.setChecked(True)
    check("勾了聲音：可以勾畫面", dlg.loud_visual_box.isEnabled())
    dlg.loud_level_combo.setCurrentIndex(dlg.loud_level_combo.findData("normal"))
    saved = []
    win.gameClipAdded.connect(saved.append)
    loud_msgs = []
    rec.loudTriggered.connect(loud_msgs.append)
    T0 = time.time()
    check("開始錄", dlg.start())
    check("記進設定", win.config_data[gm.CONFIG_KEY]["loud_visual"] is True and dlg.settings["loud_visual"] is True)
    check("錄影中鎖住", not dlg.loud_visual_box.isEnabled())
    check("有投票：上限、冷卻在投票；音量觸發器不設上限", rec.vote is not None and rec.visual is not None
          and rec.vote.cap == 5 and rec.vote.cooldown == gl.COOLDOWN and rec.loud.cap > 10 ** 6 and rec.loud.cooldown == 0)

    # ----- 2 -----
    check("第 14 秒只有聲音：音量觸發器有反應", wait_until(lambda: rec.loud is not None and rec.loud.fired, 30000))
    wait(3000)
    check("第 14 秒只有聲音：不存", not loud_msgs and not saved and rec.vote is not None and not rec.vote.fired)
    check("第 30 秒聲音與畫面都有：存", wait_until(lambda: loud_msgs, 30000))
    check("狀態講兩個都有、還能存 4 支（被否決的不佔名額）", "聲音突然變大、畫面也很激烈" in dlg.status_label.text()
          and loud_msgs == [4], dlg.status_label.text() + str(loud_msgs))
    fired = list(rec.vote.fired) if rec.vote else []
    check("成立的時間在第 30 秒附近", len(fired) == 1 and 27 <= fired[0] - T0 <= 34, str(fired))
    check("存好放進素材庫", wait_until(lambda: saved, 15000))
    tags = saved[0]["tags"] if saved else []
    check("標籤是聲音變大", "聲音變大" in tags, str(tags))

    # ----- 3 -----
    dlg.stop()
    check("停止：投票、畫面觸發器都清掉", rec.vote is None and rec.visual is None and rec.loud is None)

    # ----- 4 -----
    dlg.loud_visual_box.setChecked(False)
    measured = []
    gm.VISUAL_COMPUTE = lambda p, start: measured.append(p) or []
    check("沒勾：開始錄", dlg.start() and rec.vote is None and rec.visual is None and rec.loud is not None
          and rec.loud.cap == 5)
    check("沒勾：不量畫面", wait_until(lambda: len(rec._seen) >= 2, 15000) and not measured)
    dlg.stop()
    gm.VISUAL_COMPUTE = None

    gm.FORCE_AVAILABLE = False
    gm.COMMAND_FOR = None
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("遊戲錄影畫面活躍度投票（E-15h2）介面測試全數通過。")

# -*- coding: utf-8 -*-
"""
剪輯器 E-15i2：精彩合輯〔照興奮程度排〕（gui_qt/game_clip.py、editor.py）。

錄影命令換成 lavfi 假畫面；轉寫換成假的（`game_clip.TRANSCRIBE`），照片段回傳不同的逐字稿。

1. 對話框有〔照興奮程度排〕，照設定填，勾了記進設定。
2. 沒勾：不轉寫，照錄的順序接（E-15d2 原本的樣子）。
3. 勾了：背景轉寫每支（設定一定走本機：就算開著雲端 API 也關掉），轉寫中〔做成精彩合輯〕不能按；
   好了照分數排（高的在前、轉寫失敗的放後面），標記的備註寫興奮詞，狀態講幾支聽不出來。
"""
import copy
import os
import shutil
import sys
import tempfile
import threading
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
    from subtitle import concatcopy  # noqa: E402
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
    cfg.setdefault("transcription", {})["use_api"] = True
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

    # ----- 1 -----
    check("照設定填：沒勾", not dlg.rank_box.isChecked())
    calls, concats = [], []
    gm.TRANSCRIBE = None
    win._concat_highlight = (lambda orig: (lambda paths, out, total: (concats.append(list(paths)), orig(paths, out, total))[1]))(win._concat_highlight)

    check("開始錄", dlg.start())
    session = rec.session
    check("緩衝有東西", wait_until(lambda: len(gc.segments(rec.buffer)) >= 4))
    for n, kind in enumerate(("hotkey", "loud", "button")):
        if n:
            wait(2500)
        rec.save_now(kind)
        check(f"存第 {n + 1} 支", wait_until(lambda: len(saved) == n + 1))
    dlg.stop()
    wait_until(lambda: not rec.recording)
    paths = [assetlib.path_of(win.media_bin.library_root, i) for i in saved]

    # ----- 2 -----
    def fake(path, config):
        calls.append((path, config["transcription"]["use_api"]))
        k = paths.index(path)
        if k == 0:
            raise RuntimeError("沒有聲音軌")
        if k == 1:
            return [{"word": "笑死", "start": 1.0, "end": 1.5}, {"word": " OMG!", "start": 2.0, "end": 2.3}]
        return [{"word": "nice", "start": 0.5, "end": 0.8}]
    gm.TRANSCRIBE = fake
    dlg.highlight_btn.click()
    check("沒勾：不轉寫、照錄的順序接", not calls and concats and concats[-1] == paths, str(concats))

    # ----- 3 -----
    dlg.rank_box.setChecked(True)
    check("勾了記進設定", win.config_data[gm.CONFIG_KEY]["highlight_rank"] is True)
    gate = threading.Event()
    slow = lambda path, config: (gate.wait(10), fake(path, config))[1]  # noqa: E731
    gm.TRANSCRIBE = slow
    concats.clear()
    result = win.make_game_highlight(session)
    check("勾了：先在背景轉寫（還沒接）", result == "" and not concats and dlg.scorer.busy)
    check("轉寫中不能再按", not dlg.highlight_btn.isEnabled())
    gate.set()
    check("轉寫完接起來", wait_until(lambda: concats, 30000))
    check("每支都轉寫、一定走本機", sorted(c[0] for c in calls) == sorted(paths) and all(c[1] is False for c in calls),
          str(calls))
    check("使用者的設定沒被改", win.config_data["transcription"]["use_api"] is True)
    check("照分數排：笑死＋OMG 在前、nice 其次、轉寫失敗的放後面", concats and concats[-1] == [paths[1], paths[2], paths[0]],
          str(concats))
    notes = [m["note"] for m in win.player_panel.markers]
    check("標記寫興奮詞", len(notes) == 3 and notes[0] == "第 1 支：聲音變大（興奮 3.5：笑死、omg）"
          and notes[1] == "第 2 支：手動存（興奮 1：nice）" and notes[2] == "第 3 支：熱鍵", str(notes))
    msg = dlg.status_label.text()
    check("狀態講照興奮程度排、1 支聽不出來", "照興奮程度排" in msg and "1 支聽不出來" in msg, msg)
    check("做完可以再按", dlg.highlight_btn.isEnabled() and not dlg.scorer.busy)

    gm.TRANSCRIBE = None
    gm.FORCE_AVAILABLE = False
    gm.COMMAND_FOR = None
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("遊戲錄影精彩合輯照興奮程度排（E-15i2）測試全數通過。")

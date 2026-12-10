# -*- coding: utf-8 -*-
"""
剪輯器 E-15d2：遊戲錄影的「精彩合輯」（gui_qt/game_clip.py、editor.py）。

錄影命令換成 lavfi 假畫面（同 test_qt_game_clip.py）。

1. 還沒存過片段：〔做成精彩合輯〕不能按。
2. 一場存三支（熱鍵、聲音變大、按鈕）→ 按〔做成精彩合輯〕：接成一支（長度＝三支加起來），放進全域素材庫
   「遊戲精彩」、標著場次／遊戲／精彩合輯，開成主片；時間軸上三個觸發點標記，位置照累計長度、備註講怎麼觸發。
3. 再做一次：合輯本身不會被接進去（還是三支的長度）。
4. 只有一支的一場：直接開那一支，不另外做合輯。
5. 片段檔案被刪掉：講找不到、不換主片。接失敗：講原因、不換主片、不留合輯。
6. 改到一半的專案不放棄：不換主片、不做合輯。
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

    check("還沒存過：〔做成精彩合輯〕不能按", not dlg.highlight_btn.isEnabled() and dlg.make_highlight() == "")

    def kinds():
        return [m["note"] for m in win.player_panel.markers]

    # ----- 2 -----
    check("開始錄", dlg.start())
    first = rec.session
    check("緩衝有東西", wait_until(lambda: len(gc.segments(rec.buffer)) >= 4))
    dlg._hotkey.shortcut.activated.emit()
    check("熱鍵存一支", wait_until(lambda: len(saved) == 1))
    wait(2500)  # 片段內容要不一樣（素材庫會把一模一樣的當重複略過）
    rec.save_now("loud")
    check("聲音變大存一支", wait_until(lambda: len(saved) == 2))
    wait(2500)
    dlg.save_btn.click()
    check("按鈕存一支", wait_until(lambda: len(saved) == 3))
    check("〔做成精彩合輯〕能按", dlg.highlight_btn.isEnabled())
    dlg.stop()
    wait_until(lambda: not rec.recording)
    lens = [i["seconds"] for i in saved]
    check("三支都量得到長度", all(isinstance(s, float) and s > 0 for s in lens), str(lens))
    got = []
    win.player_panel.open_video = (lambda orig: (lambda path: (got.append(path), orig(path))[1]))(win.player_panel.open_video)
    dlg.highlight_btn.click()
    bin_ = win.media_bin
    hl = [i for i in bin_.library if gc.HIGHLIGHT_TAG in i["tags"]]
    check("合輯放進全域素材庫、遊戲精彩", len(hl) == 1 and hl[0]["category"] == gc.CATEGORY, str(hl))
    tags = hl[0]["tags"] if hl else []
    check("合輯標著場次、遊戲、精彩合輯；沒有觸發方式", first in tags and "Apex_Legends" in tags
          and "熱鍵" not in tags and not any(t.startswith("highlight-") for t in tags), str(tags))
    path = assetlib.path_of(bin_.library_root, hl[0]) if hl else ""
    check("合輯檔名照場次", os.path.basename(path) == gc.highlight_name(first), path)
    check("開成主片", got == [path] and win.player_panel.media_path == path, str(got))
    dur = concatcopy.duration(path) if path else None
    check("合輯長度＝三支加起來", dur is not None and abs(dur - sum(lens)) <= concatcopy.TOLERANCE, f"{dur} vs {lens}")
    want, _total = gc.trigger_markers([(lens[0], ["熱鍵"]), (lens[1], ["聲音變大"]), (lens[2], ["手動存"])])
    check("時間軸三個觸發點、位置照累計長度、備註講怎麼觸發",
          [round(m["t"], 2) for m in win.player_panel.markers] == [round(m["t"], 2) for m in want]
          and kinds() == ["第 1 支：熱鍵", "第 2 支：聲音變大", "第 3 支：手動存"], str(win.player_panel.markers))
    check("狀態列講幾支、幾個觸發點", "3 支" in win.statusBar().currentMessage()
          and "3 個觸發點" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    check("暫存的合輯資料夾刪掉了", not [d for d in os.listdir(tempfile.gettempdir()) if d.startswith("highlight-")
                                        and os.path.isfile(os.path.join(tempfile.gettempdir(), d, gc.highlight_name(first)))])

    # ----- 3 -----
    calls = []
    win._concat_highlight = lambda paths, out, total: calls.append(list(paths)) or ed.EditorWindow._concat_highlight(win, paths, out, total)
    os.remove(path)  # 同一支再放會被當重複；先把舊的檔刪掉，看新的有沒有接到合輯
    bin_.library = [i for i in bin_.library if gc.HIGHLIGHT_TAG not in i["tags"]]
    bin_._save_library()
    result = win.make_game_highlight(first)
    check("再做一次：合輯本身不接進去", len(calls) == 1 and len(calls[0]) == 3
          and all(gc.HIGHLIGHT_TAG not in p for p in calls[0]) and result, str(calls))

    # ----- 4 -----
    time.sleep(1.1)
    gm.COMMAND_FOR = lambda s, folder: gc.test_command(ffmpeg, folder, keep=s["keep"], fps=10, size="176x96")
    check("第二場開始", dlg.start())
    second = rec.session
    check("緩衝有東西（第二場）", wait_until(lambda: len(gc.segments(rec.buffer)) >= 3))
    dlg._hotkey.shortcut.activated.emit()
    check("第二場存一支", wait_until(lambda: len(saved) == 4))
    dlg.stop()
    wait_until(lambda: not rec.recording)
    calls.clear()
    before = len(bin_.library)
    one = assetlib.path_of(bin_.library_root, saved[3])
    check("只有一支：直接開那一支", win.make_game_highlight(second) == one and win.player_panel.media_path == one
          and not calls and len(bin_.library) == before)
    check("只有一支：一個觸發點", kinds() == ["第 1 支：熱鍵"], str(kinds()))

    # ----- 5 -----
    os.remove(one)
    win.player_panel.open_video(path_keep := assetlib.path_of(bin_.library_root, saved[0]))
    check("片段被刪掉：講找不到、不換主片", win.make_game_highlight(second) == ""
          and "找不到" in win.statusBar().currentMessage() and win.player_panel.media_path == path_keep)

    def broken(paths, out, total):
        open(out, "wb").close()
        raise RuntimeError("直接接失敗：壞掉了")
    win._concat_highlight = broken
    before = len(bin_.library)
    check("接失敗：講原因、不換主片、不留合輯", win.make_game_highlight(first) == ""
          and "壞掉了" in win.statusBar().currentMessage() and win.player_panel.media_path == path_keep
          and len(bin_.library) == before, win.statusBar().currentMessage())

    # ----- 6 -----
    win._concat_highlight = lambda paths, out, total: calls.append(list(paths)) or ed.EditorWindow._concat_highlight(win, paths, out, total)
    calls.clear()
    win.player_panel._maybe_drop_project = lambda: False
    check("專案不放棄：不換主片、不做合輯", win.make_game_highlight(first) == "" and not calls
          and win.player_panel.media_path == path_keep)

    gm.FORCE_AVAILABLE = False
    gm.COMMAND_FOR = None
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("遊戲錄影精彩合輯（E-15d2）測試全數通過。")

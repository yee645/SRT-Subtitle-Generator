# -*- coding: utf-8 -*-
"""
剪輯器 E-13a1c：檔案 →〔把素材收進專案資料夾…〕（gui_qt/editor.py 的 collect_assets）。

規則（列檔、計畫、複製、換路徑）在 test_collect.py；這裡驗介面：

1. 檔案選單有這一項。沒開影片、還沒存專案：不搬，狀態列講要先做什麼。
2. 先問：列出要複製幾個、多大、複製到哪、找不到的；不要就什麼都不動。
3. 要：複製到專案旁邊的「素材」資料夾，主片、素材軌、素材庫都改用那一份，專案存好（沒有沒存的變更）；
   原檔不動；素材軌的時間照舊。
4. 再按一次：都已經在裡面了，不問、講一聲。
5. 整個專案資料夾搬走、原檔刪掉：開專案什麼都不缺。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過收素材介面（規則在 test_collect.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import collect, project  # noqa: E402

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

    def run(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    src = os.path.join(tmp, "拍的")
    proj_dir = os.path.join(tmp, "我的專案")
    os.makedirs(src)
    os.makedirs(proj_dir)
    main = os.path.join(src, "main.mp4")
    logo = os.path.join(src, "logo.png")
    song = os.path.join(src, "song.m4a")
    run("-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25", "-f", "lavfi", "-i", "sine=frequency=440",
        "-t", "8", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-c:a", "aac", main)
    run("-f", "lavfi", "-i", "testsrc2=size=160x90", "-frames:v", "1", logo)
    run("-f", "lavfi", "-i", "sine=frequency=220", "-t", "3", "-c:a", "aac", song)

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "dark"
    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"
    p._show_project_message = lambda *a, **k: None
    asked = []
    answer = [False]
    win._confirm_collect = lambda text: asked.append(text) or answer[0]

    def status():
        return win.statusBar().currentMessage()

    # ----- 1 -----
    action = win.menu_actions.get("檔案/把素材收進專案資料夾…")
    check("檔案選單有這一項", action is not None)
    check("沒開影片：不搬、講一聲", win.collect_assets() is None and "先開影片" in status() and not asked)
    p.open_video(main)
    check("開影片", wait_until(lambda: p.media_duration() > 0 and p.timeline.duration > 0))
    wait(50)
    check("還沒存專案：不搬、講要先存", win.collect_assets() is None and "先存專案" in status() and not asked)
    p.add_track("overlays", logo, at=1.0)
    p.add_track("music", song, at=2.0)
    win.media_bin.add_files([logo, main])
    project_path = os.path.join(proj_dir, "作品" + project.SUFFIX)
    check("存專案", p.save_project(project_path))

    # ----- 2 -----
    action.trigger()
    check("先問：幾個、多大、複製到哪", len(asked) == 1 and "3 個檔案" in asked[0] and " KB）" in asked[0]
          and os.path.join(proj_dir, collect.FOLDER) in asked[0] and "main.mp4" in asked[0], asked[-1] if asked else "")
    check("不要：什麼都不動", not os.path.exists(os.path.join(proj_dir, collect.FOLDER))
          and os.path.samefile(p.media_path, main) and p.tracks["overlays"][0]["path"] == logo)

    # ----- 3 -----
    answer[0] = True
    result = win.collect_assets()
    folder = os.path.join(proj_dir, collect.FOLDER)
    check("要：複製三個", result is not None and result["copied"] == 3 and result["failed"] == [], str(result))
    check("檔案都在「素材」資料夾", all(os.path.isfile(os.path.join(folder, n)) for n in ("main.mp4", "logo.png", "song.m4a")))
    check("原檔不動", all(os.path.isfile(f) for f in (main, logo, song)))
    check("等影片重新開好", wait_until(lambda: p.media_duration() > 0 and p.timeline.duration > 0))
    check("主片改用那一份", os.path.dirname(os.path.abspath(p.media_path)) == folder, p.media_path)
    check("素材軌改用那一份、時間照舊", p.tracks["overlays"][0]["path"] == os.path.join(folder, "logo.png")
          and p.tracks["music"][0]["path"] == os.path.join(folder, "song.m4a")
          and p.tracks["overlays"][0]["at"] == 1.0 and p.tracks["music"][0]["at"] == 2.0)
    check("素材庫改用那一份", sorted(p.bin_paths) == sorted(os.path.join(folder, n) for n in ("logo.png", "main.mp4"))
          and sorted(e["path"] for e in win.media_bin.entries) == sorted(p.bin_paths), str(p.bin_paths))
    check("專案存好了、沒有沒存的變更", not p.project_changed() and os.path.samefile(p.project_path, project_path))
    saved, missing = project.load(project_path)
    check("專案檔裡記的是那一份", saved["media"] == os.path.join(folder, "main.mp4") and missing == [])
    check("狀態列講收好了", "收好了" in status() and "3 個" in status(), status())

    # ----- 4 -----
    n = len(asked)
    check("再按一次：都在裡面了、不問", win.collect_assets() is None and len(asked) == n and "已經在專案資料夾裡" in status())

    # ----- 5 -----
    win.close()
    moved = os.path.join(tmp, "別台電腦", "我的專案")
    shutil.copytree(proj_dir, moved)
    shutil.rmtree(src)
    shutil.rmtree(proj_dir)
    loaded, missing = project.load(os.path.join(moved, "作品" + project.SUFFIX))
    check("整個資料夾搬走、原檔刪掉：什麼都不缺", missing == [] and loaded["media"].startswith(moved)
          and loaded["tracks"]["music"][0]["path"].startswith(moved), str(missing))
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("把素材收進專案資料夾（E-13a1c）測試全數通過。")

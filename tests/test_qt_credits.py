# -*- coding: utf-8 -*-
"""
剪輯器 E-13a3c：〔匯出〕視窗的「素材出處」一段（gui_qt/editor.py）。規則在 test_freeassets.py（credits_for）。

1. 匯出視窗目錄有「素材出處」，FEATURE_MAP 有；沒用到線上素材時寫「沒有」、按鈕停用。
2. 音樂軌用了全域素材庫裡 CC BY 的素材、疊加用了下載到這個專案的 CC0 圖：出處只列 CC BY 那個（名稱、作者、
   授權與條款、出處），目錄寫要附幾個；只放在素材庫、沒用上的不列。
3. 〔複製出處〕放進剪貼簿；〔存成文字檔…〕存得出來；複製或存過之後狀態寫已經處理。
4. 輸出完（照剪點輸出、輸出多軌）：還沒複製或存過就在狀態列提醒；處理過就不提醒；出處變了又會提醒。
5. 全部只用 CC0：寫「都不用附出處」、不提醒。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過素材出處介面（規則在 test_freeassets.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import free_assets as fad  # noqa: E402
    from gui_qt import media_bin as mb  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import assetlib, freeassets  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    lib = os.path.join(tmp, "lib")
    mb.LIBRARY_ROOT = lib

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

    src = os.path.join(tmp, "src")
    os.makedirs(src)
    main = os.path.join(src, "main.mp4")
    song = os.path.join(src, "Piano Melody.m4a")
    spare = os.path.join(src, "Spare.m4a")
    logo = os.path.join(tmp, fad.UNSAVED_FOLDER, "Sunset.png")
    os.makedirs(os.path.dirname(logo))
    run("-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25", "-f", "lavfi", "-i", "sine=frequency=440",
        "-t", "6", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-c:a", "aac", main)
    run("-f", "lavfi", "-i", "sine=frequency=220", "-t", "3", "-c:a", "aac", song)
    run("-f", "lavfi", "-i", "sine=frequency=330", "-t", "2", "-c:a", "aac", spare)
    run("-f", "lavfi", "-i", "testsrc2=size=160x90", "-frames:v", "1", logo)

    def result(n, title, license, author, kind):
        return {"provider": "openverse", "kind": kind, "media": "audio" if kind != "image" else "image",
                "id": f"id{n}", "title": title, "author": author, "license": license, "version": "4.0",
                "page": f"https://example.org/{n}", "download": f"https://example.org/{n}.mp3", "preview": "",
                "thumb": "", "ext": "mp3", "seconds": 3.0, "width": None, "height": None, "tags": [],
                "source": "jamendo"}

    items, new, _w = freeassets.add_to_library(lib, [], song, result(1, "Piano Melody", "by", "benpm", "music"),
                                               "2026-12-09")
    items, new2, _w = freeassets.add_to_library(lib, items, spare, result(2, "Spare", "by", "nobody", "music"),
                                                "2026-12-09")
    assetlib.save_index(lib, items)
    lib_song = assetlib.path_of(lib, new)
    freeassets.save_record(os.path.dirname(logo), logo, dict(result(3, "Sunset", "cc0", "攝影者", "image"), ext="png"))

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

    def status():
        return win.statusBar().currentMessage()

    def nav_titles():
        return [win.export_nav.item(i).text() for i in range(win.export_nav.count())]

    # ----- 1 -----
    check("FEATURE_MAP 有素材出處（在匯出視窗）", any(path == "credits_box" and where == "export"
                                              for _n, path, where in ed.FEATURE_MAP))
    win.open_export()
    wait(30)
    check("目錄有素材出處", ed.CREDITS_TITLE in nav_titles(), str(nav_titles()))
    check("沒用到：寫沒有、按鈕停用", "沒有用到" in win.credits_status.text() and not win.credits_copy_btn.isEnabled()
          and not win.credits_save_btn.isEnabled() and win.credits_box.toPlainText() == "")
    check("沒用到：輸出完不提醒", win._remind_credits() is False)
    win.show_export_section("credits")
    check("捲得到這一段", win.export_nav.currentItem().data(Qt.UserRole) == "credits")
    win.export_dialog.hide()

    # ----- 2 -----
    p.open_video(main)
    check("開影片", wait_until(lambda: p.media_duration() > 0 and p.timeline.duration > 0))
    wait(50)
    p.add_track("music", lib_song, at=1.0)
    p.add_track("overlays", logo, at=0.5)
    win.media_bin.add_files([assetlib.path_of(lib, new2)])  # 只放在素材庫、沒用上
    win.open_export()
    wait(30)
    text = win.credits_box.toPlainText()
    check("只列 CC BY 那個：名稱、作者、授權與條款、出處", text.startswith("素材出處：") and "「Piano Melody」" in text
          and "作者：benpm" in text and "CC BY 4.0（https://creativecommons.org/licenses/by/4.0/）" in text
          and "https://example.org/1" in text, text)
    check("CC0 的圖、沒用上的不列", "Sunset" not in text and "Spare" not in text, text)
    check("目錄寫要附幾個", f"{ed.CREDITS_TITLE}（1）" in nav_titles(), str(nav_titles()))
    check("狀態寫要附幾個、記得貼", "1 個要附出處" in win.credits_status.text() and "記得" in win.credits_status.text())

    # ----- 4（先輸出、還沒處理） -----
    win.statusBar().clearMessage()
    p.track_exporter.finished.emit({"output": os.path.join(tmp, "out.mp4"), "subtitles": None})
    wait(30)
    check("輸出多軌完：提醒", ed.CREDITS_TITLE in status() and "1 個" in status(), status())
    win.statusBar().clearMessage()
    p.exporter.finished.emit({"output": os.path.join(tmp, "cut.mp4"), "subtitles": None, "dropped": 0, "cut_count": 1,
                          "removed_seconds": 1.5})
    wait(30)
    check("照剪點輸出完：也提醒", ed.CREDITS_TITLE in status(), status())

    # ----- 3 -----
    QApplication.clipboard().clear()
    check("〔複製出處〕", win.copy_credits() == text and QApplication.clipboard().text() == text)
    check("複製過：狀態寫已經處理", "已經複製或存過" in win.credits_status.text())
    win.statusBar().clearMessage()
    check("處理過：輸出完不提醒", win._remind_credits() is False and ed.CREDITS_TITLE not in status())
    saved = os.path.join(tmp, "出處.txt")
    win._credits_save_path = lambda: saved
    check("〔存成文字檔…〕", win.save_credits() == saved and open(saved, encoding="utf-8").read().strip() == text)
    win._credits_save_path = lambda: ""
    check("存檔取消：不存", win.save_credits() == "")

    # ----- 4（出處變了） -----
    other = os.path.join(src, "Rain.m4a")
    run("-f", "lavfi", "-i", "sine=frequency=550", "-t", "2", "-c:a", "aac", other)
    items, new3, _w = freeassets.add_to_library(lib, items, other, result(4, "Rain", "by-sa", "rainy", "sfx"),
                                                "2026-12-09")
    assetlib.save_index(lib, items)
    p.add_track("music", assetlib.path_of(lib, new3), at=3.5)
    win.statusBar().clearMessage()
    check("多用了一個：又提醒", win._remind_credits() is True and "2 個" in status(), status())
    check("出處兩個都列", "Rain" in win.credits_box.toPlainText() and "Piano Melody" in win.credits_box.toPlainText())

    # ----- 5 -----
    p.tracks["music"] = []
    p.refresh_tracks()
    win.refresh_credits()
    check("只剩 CC0：寫都不用附、按鈕停用", "都不用附出處" in win.credits_status.text()
          and not win.credits_copy_btn.isEnabled() and nav_titles().count(ed.CREDITS_TITLE) == 1,
          win.credits_status.text())
    check("只剩 CC0：不提醒", win._remind_credits() is False)

    win.export_dialog.hide()
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

# -*- coding: utf-8 -*-
"""
剪輯器 E-13a1a：全域素材庫（gui_qt/media_bin.py 的〔專案〕〔全域〕切換、搜尋框、分類下拉）。

規則（索引、匯入複製、分類、標籤、搜尋排序）在 test_assetlib.py；這裡驗介面：

1. 素材庫上面有〔專案〕〔全域〕切換（一次只按下一顆）、搜尋框、分類下拉；一開始是〔專案〕。
2. 專案分頁也能搜尋（找檔名）與用分類篩（照種類）；找不到的寫一句、不顯示空格子。
3. 全域分頁：空的時候寫怎麼用；〔匯入素材…〕複製一份進素材庫（原檔不動、索引寫進磁碟、照分類放資料夾），
   略過的講原因；格子照 assetlib.search 排；提示寫分類、標籤；分類下拉加上用到的自訂分類。
4. 全域素材〔加到播放頭〕放上時間軸，並自動記進這個專案的素材庫、更新「最後使用」（存進索引）；
   拖到時間軸也一樣；沒開主片時拖不上去就不記。
5. 〔移除〕在全域分頁先問：不要就不動；要就刪掉素材庫裡的複本（原檔、專案裡記的不動）。
6. 索引壞掉：改名留著、下面那一行講，不出錯。
7. 切換時搜尋字留著；專案分頁的〔移除〕照舊只拿掉、不問。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過全域素材庫介面（規則在 test_assetlib.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QMimeData, QPointF, Qt, QTimer, QUrl  # noqa: E402
    from PySide6.QtGui import QDragEnterEvent, QDropEvent  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import media_bin as mb  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import assetlib  # noqa: E402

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

    src = os.path.join(tmp, "下載")
    os.makedirs(src)
    main = os.path.join(tmp, "main.mp4")
    intro = os.path.join(src, "intro clip.mp4")
    ding = os.path.join(src, "ding 鈴聲.m4a")
    piano = os.path.join(src, "piano song.m4a")
    logo = os.path.join(src, "logo.png")
    notes = os.path.join(src, "notes.txt")
    run("-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25", "-f", "lavfi", "-i", "sine=frequency=440",
        "-t", "12", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-c:a", "aac", main)
    run("-f", "lavfi", "-i", "testsrc2=size=180x320:rate=25", "-t", "3", "-pix_fmt", "yuv420p", "-c:v", "libx264",
        intro)
    run("-f", "lavfi", "-i", "sine=frequency=880", "-t", "1", "-c:a", "aac", ding)
    run("-f", "lavfi", "-i", "sine=frequency=220", "-t", "15", "-c:a", "aac", piano)
    run("-f", "lavfi", "-i", "testsrc2=size=160x90", "-frames:v", "1", logo)
    open(notes, "w").close()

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
    errors = []
    p._show_track_error = lambda msg: errors.append(msg)
    t = p.timeline
    bin_ = win.media_bin
    win.show_section("media")
    wait(30)

    def names():
        return [os.path.basename(bin_.list.item(i).data(Qt.UserRole)) for i in range(bin_.list.count())]

    def select(*files):
        bin_.list.clearSelection()
        for i in range(bin_.list.count()):
            if bin_.list.item(i).data(Qt.UserRole) in files:
                bin_.list.item(i).setSelected(True)

    def set_category(code):
        bin_.category_box.setCurrentIndex(bin_.category_box.findData(code))

    def lib_path(name):
        for item in bin_.library:
            if item["name"] == name:
                return assetlib.path_of(bin_.library_root, item)
        return ""

    def disk_index():
        with open(os.path.join(lib, assetlib.INDEX_NAME), encoding="utf-8") as fp:
            return {i["name"]: i for i in json.load(fp)["items"]}

    # ----- 1 -----
    check("有〔專案〕〔全域〕、搜尋框、分類下拉，都看得到",
          all(w.isVisible() for w in (bin_.project_btn, bin_.global_btn, bin_.search_box, bin_.category_box)))
    check("一開始是〔專案〕、只按下一顆", bin_.scope == "project" and bin_.project_btn.isChecked()
          and not bin_.global_btn.isChecked())
    cats = [bin_.category_box.itemData(i) for i in range(bin_.category_box.count())]
    check("分類下拉：全部＋內建分類", cats == ["", "music", "sfx", "video", "image", "graphic"]
          and bin_.category_box.itemText(0) == mb.ALL_CATEGORIES, str(cats))
    check("沒切到〔全域〕之前不讀素材庫（不建資料夾）", not os.path.exists(lib) and not bin_._library_loaded)

    # ----- 2 -----
    bin_.add_files([main, intro, logo, piano])
    check("專案：照匯入的順序", names() == ["main.mp4", "intro clip.mp4", "logo.png", "piano song.m4a"], str(names()))
    bin_.search_box.setText("INTRO")
    check("專案：搜尋檔名（不分大小寫）", names() == ["intro clip.mp4"], str(names()))
    bin_.search_box.setText("")
    set_category("music")
    check("專案：分類照種類（音樂＝聲音）", names() == ["piano song.m4a"], str(names()))
    set_category("graphic")
    check("專案：圖形＝圖片", names() == ["logo.png"], str(names()))
    set_category("")
    bin_.search_box.setText("找不到的字")
    check("專案：找不到寫一句、不顯示空格子", bin_.empty_label.isVisible() and bin_.empty_label.text() == mb.NO_MATCH_TEXT
          and not bin_.list.isVisible())
    bin_.search_box.setText("")
    check("清掉搜尋：全部回來、那一句收起來", len(names()) == 4 and not bin_.empty_label.isVisible()
          and bin_.list.isVisible())

    # ----- 3 -----
    check("切到〔全域〕", bin_.set_scope("global") and bin_.global_btn.isChecked() and not bin_.project_btn.isChecked()
          and bin_.scope == "global")
    check("全域空的：寫怎麼用、不顯示空格子", bin_.empty_label.isVisible() and bin_.empty_label.text() == mb.GLOBAL_EMPTY_TEXT
          and not bin_.list.isVisible())
    check("提示改成全域的說法", bin_.import_btn.toolTip() == mb.GLOBAL_IMPORT_TIP
          and bin_.remove_btn.toolTip() == mb.GLOBAL_REMOVE_TIP)
    added, skipped = bin_.import_to_library([intro, ding, piano, logo, notes, ding])
    check("匯入：收四個、略過兩個", len(added) == 4 and len(skipped) == 2, f"{len(added)} {len(skipped)}")
    check("略過的講原因", "notes.txt（不是影片、圖片或聲音）" in bin_.empty_label.text()
          and "全域素材庫裡已經有" in bin_.empty_label.text() and bin_.empty_label.isVisible(), bin_.empty_label.text())
    check("原檔不動", all(os.path.isfile(f) for f in (intro, ding, piano, logo)))
    idx = disk_index()
    check("索引寫進磁碟", set(idx) == {"intro clip", "ding 鈴聲", "piano song", "logo"}, str(sorted(idx)))
    check("照分類放資料夾（短的聲音是音效）", idx["ding 鈴聲"]["category"] == "sfx" and idx["piano song"]["category"] == "music"
          and idx["intro clip"]["file"].startswith("影片" + os.sep) and idx["logo"]["category"] == "image"
          and os.path.isfile(os.path.join(lib, idx["ding 鈴聲"]["file"])), str(idx["ding 鈴聲"]))
    check("量到的資訊變成標籤", "直式" in idx["intro clip"]["tags"] and "無聲" in idx["intro clip"]["tags"]
          and "下載" in idx["ding 鈴聲"]["tags"] and "短" in idx["ding 鈴聲"]["tags"], str(idx["intro clip"]["tags"]))
    check("格子裡是複本，不是原檔", sorted(names()) == sorted(os.path.basename(f) for f in (intro, ding, piano, logo))
          and all(bin_.list.item(i).data(Qt.UserRole).startswith(lib + os.sep) for i in range(bin_.list.count())))
    tip = next(bin_.list.item(i).toolTip() for i in range(bin_.list.count())
               if bin_.list.item(i).data(Qt.UserRole) == lib_path("ding 鈴聲"))
    check("提示寫分類、標籤、還沒用過", tip.startswith("音效：ding 鈴聲") and "標籤：" in tip and "鈴聲" in tip
          and "還沒用過" in tip, tip)
    check("全域背景抽縮圖", wait_until(lambda: os.path.isfile(bin_.info.get(lib_path("intro clip"), {}).get("thumb", ""))))
    bin_.search_box.setText("鈴聲")
    check("全域：搜尋標籤", names() == ["ding 鈴聲.m4a"], str(names()))
    bin_.search_box.setText("")
    set_category("music")
    check("全域：分類照記的分類（音效不算音樂）", names() == ["piano song.m4a"], str(names()))
    set_category("")
    bin_.library[0]["category"] = "片頭"
    bin_._fill_categories()
    check("分類下拉加上用到的自訂分類", bin_.category_box.findData("片頭") > 0)
    bin_.library[0]["category"] = assetlib.guess_category(bin_.library[0]["kind"], bin_.library[0]["seconds"])
    bin_._fill_categories()

    # ----- 4 -----
    select(lib_path("ding 鈴聲"))
    check("沒開主片：〔加到播放頭〕不能按", not bin_.add_btn.isEnabled())
    select(lib_path("intro clip"))
    check("全域素材也能看素材、開成主片", bin_.preview_btn.isEnabled() and bin_.main_btn.isEnabled())
    bin_._on_timeline_drop([lib_path("ding 鈴聲")], "music", 0.0)
    check("沒開主片：拖到時間軸放不上去，不記", lib_path("ding 鈴聲") not in [e["path"] for e in bin_.entries]
          and disk_index()["ding 鈴聲"]["used"] == "")
    p._maybe_drop_project = lambda: True
    bin_.set_scope("project")
    select(main)
    check("開主片", bin_.open_selected_as_main() and wait_until(lambda: p.media_duration() > 0 and t.duration > 0))
    wait(30)
    before = [e["path"] for e in bin_.entries]
    check("切回〔專案〕：只有專案素材", names() == [os.path.basename(x) for x in before])
    bin_.set_scope("global")
    p.player.setPosition(2000)
    wait_until(lambda: abs(p.player.position() - 2000) < 50)
    select(lib_path("ding 鈴聲"))
    music_before = len(p.tracks["music"])
    check("全域素材〔加到播放頭〕", bin_.add_selected() == 1 and len(p.tracks["music"]) == music_before + 1)
    check("放上時間軸的是素材庫裡的複本", os.path.samefile(p.tracks["music"][-1]["path"], lib_path("ding 鈴聲")))
    check("自動記進這個專案的素材庫", lib_path("ding 鈴聲") in [e["path"] for e in bin_.entries]
          and lib_path("ding 鈴聲") in p.bin_paths)
    idx = disk_index()
    check("更新最後使用（存進索引）", idx["ding 鈴聲"]["used"] != "" and idx["piano song"]["used"] == "")
    check("用過的排前面", names()[0] == "ding 鈴聲.m4a", str(names()))
    tip = bin_.list.item(0).toolTip()
    check("提示寫最後使用的日子", f"最後使用：{idx['ding 鈴聲']['used'][:10]}" in tip, tip)

    def drop(files, row, seconds):
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(f) for f in files])
        x = seconds * t.px_per_sec - t.horizontalScrollBar().value()
        y = t.row_y[row] + t.row_h[row] / 2 - t.verticalScrollBar().value()
        pos = QPointF(x, y)
        enter = QDragEnterEvent(pos.toPoint(), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(t.viewport(), enter)
        ev = QDropEvent(pos, Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(t.viewport(), ev)
        wait(30)
        return ev.isAccepted()

    music_before = len(p.tracks["music"])
    check("拖到時間軸", drop([lib_path("piano song")], "music", 6.0) and len(p.tracks["music"]) == music_before + 1)
    check("拖上去的也記進專案、更新最後使用", lib_path("piano song") in p.bin_paths
          and disk_index()["piano song"]["used"] != "")
    count = len(bin_.entries)
    check("拖不是全域的素材：不多記", bin_.note_used([main]) == 0 and len(bin_.entries) == count)
    check("同一個再用一次：專案裡不重複", bin_.note_used([lib_path("ding 鈴聲")]) == 1 and len(bin_.entries) == count)

    # ----- 5 -----
    asked = []
    bin_._confirm = lambda text: asked.append(text) or False
    copy_path = lib_path("logo")
    select(copy_path)
    check("〔移除〕先問，不要就不動", bin_.remove_selected() == 0 and len(asked) == 1 and "logo.png" in asked[0]
          and os.path.isfile(copy_path) and "logo" in disk_index())
    bin_._confirm = lambda text: True
    select(copy_path)
    check("要：刪掉素材庫裡的複本", bin_.remove_selected() == 1 and not os.path.exists(copy_path)
          and "logo" not in disk_index() and "logo.png" not in names())
    check("原檔不動", os.path.isfile(logo))
    used_copy = lib_path("ding 鈴聲")
    select(used_copy)
    bin_.remove_selected()
    check("刪掉用過的：專案裡記的那一筆不動", used_copy in [e["path"] for e in bin_.entries])

    # ----- 6 -----
    with open(os.path.join(lib, assetlib.INDEX_NAME), "w", encoding="utf-8") as fp:
        fp.write("{壞掉")
    bin_._load_library(force=True)
    bin_._refresh()
    check("索引壞掉：改名留著、講一聲、清單是空的", os.path.isfile(os.path.join(lib, "index.json.bad"))
          and "讀不出來" in bin_.empty_label.text() and bin_.empty_label.isVisible() and bin_.library == []
          and not bin_.list.isVisible())

    # ----- 7 -----
    bin_.search_box.setText("main")
    bin_.set_scope("project")
    check("切換時搜尋字留著", bin_.search_box.text() == "main" and names() == ["main.mp4"], str(names()))
    bin_.search_box.setText("")
    check("回〔專案〕：全域的話收起來", "讀不出來" not in bin_.empty_label.text())
    bin_._confirm = lambda text: asked.append("project") or True
    n = len(asked)
    select(logo)
    check("專案的〔移除〕不問、只拿掉（不刪檔）", bin_.remove_selected() == 1 and len(asked) == n
          and os.path.isfile(logo) and os.path.isfile(intro))

    win.toggle_theme()
    wait(30)
    check("換淺色：素材庫照樣有圖示", all(not bin_.list.item(i).icon().isNull() for i in range(bin_.list.count())))
    check("沒有冒出錯誤", errors == [], str(errors))
    win.toggle_theme()
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("全域素材庫（E-13a1a）測試全數通過。")

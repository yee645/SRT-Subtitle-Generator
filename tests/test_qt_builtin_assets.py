# -*- coding: utf-8 -*-
"""
剪輯器 E-13a2：內建素材（gui_qt/builtin_assets.py 畫圖、gui_qt/media_bin.py 的〔內建〕分頁）。

規則（清單、幾何、倒數參數、登記）在 test_builtinassets.py；這裡驗真的畫出來的東西與介面：

1. 畫圖：純色底整張是那個顏色、尺寸對；漸層上下兩端是兩個顏色；圖形是透明底、中間有白色、四角透明；
   倒數片是 3 秒、1920×1080 的影片。
2. 素材庫上面多〔內建〕；沒切過去之前不產生。第一次切過去：產生全部、寫索引與記號、講一聲；
   放在全域素材庫資料夾的「內建」子資料夾，全域分頁看不到（各自的索引）。
3. 〔內建〕不能匯入、不能刪、沒有右鍵選單；能加到播放頭、看素材；分類下拉只列底圖、倒數、圖形；
   常用標籤也列；提示寫授權。
4. 用了（加到播放頭）：記進專案、更新最後使用。
5. 再開一次（新的視窗）：不重畫（檔案時間不變）；記號在但檔案被刪了也不補（使用者刪的就算了）。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過內建素材（規則在 test_builtinassets.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import subprocess

    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtGui import QColor, QImage  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import builtin_assets as ba  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import media_bin as mb  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import assemble, assetlib, builtinassets  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    lib = os.path.join(tmp, "lib")
    mb.LIBRARY_ROOT = lib
    broot = os.path.join(lib, builtinassets.FOLDER)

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

    specs = {s["key"]: s for s in builtinassets.catalog()}

    # ----- 1 -----
    img = ba.draw_background(specs["solid-teal-v"])
    check("純色底：尺寸與顏色", (img.width(), img.height()) == (1080, 1920)
          and img.pixelColor(10, 10) == QColor("#0f766e") and img.pixelColor(1000, 1900) == QColor("#0f766e"))
    img = ba.draw_background(specs["gradient-ocean-h"])
    top, bottom = img.pixelColor(960, 0), img.pixelColor(960, 1079)
    check("漸層：上下兩端是兩個顏色", (img.width(), img.height()) == (1920, 1080)
          and abs(top.blue() - QColor("#06b6d4").blue()) < 8 and abs(bottom.red() - QColor("#1e3a8a").red()) < 8,
          f"{top.name()} {bottom.name()}")
    for key in ("shape-arrow", "shape-circle", "shape-frame", "shape-bubble", "shape-bar"):
        img = ba.draw_shape(specs[key])
        w, h = img.width(), img.height()
        corners = [img.pixelColor(x, y).alpha() for x, y in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))]
        white = sum(1 for x in range(0, w, 8) for y in range(0, h, 8)
                    if img.pixelColor(x, y).alpha() == 255 and img.pixelColor(x, y).lightness() > 240)
        check(f"{key}：透明底、有白色的部分", img.hasAlphaChannel() and corners == [0, 0, 0, 0] and white > 20,
              f"{corners} {white}")
    arrow = ba.draw_shape(specs["shape-arrow"])
    check("箭頭在中線上有、在角落沒有", arrow.pixelColor(400, 400).alpha() == 255 and arrow.pixelColor(60, 60).alpha() == 0)
    circle = ba.draw_shape(specs["shape-circle"])
    check("圓圈是空心的", circle.pixelColor(400, 400).alpha() == 0 and circle.pixelColor(400, 60).alpha() > 0)
    frame = ba.draw_countdown_frame(specs["countdown-321"], 3)
    check("倒數畫格：深色底、中間有亮的數字", frame.pixelColor(5, 5) == QColor("#111111")
          and any(frame.pixelColor(x, 540).lightness() > 200 for x in range(860, 1060, 4)))
    out = os.path.join(tmp, "cd.mp4")
    check("倒數片：3 秒、1920×1080", ba.build_countdown(specs["countdown-321"], out)
          and abs(assemble.probe_seconds(out) - 3.0) < 0.15
          and (assemble.probe_media(out)["width"], assemble.probe_media(out)["height"]) == (1920, 1080))
    keep_root = os.path.join(tmp, "keep")
    one = [specs["countdown-321"]]
    kept = os.path.join(keep_root, *one[0]["file"].split("/"))
    os.makedirs(os.path.dirname(kept))
    with open(kept, "wb") as fh:
        fh.write(b"already-here")
    done, failed = ba.build(keep_root, one)
    with open(kept, "rb") as fh:
        check("已經有的檔不重畫（算做好了）", fh.read() == b"already-here" and done == one and failed == [])

    # ----- 2 -----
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
    p._show_track_error = lambda msg: None
    bin_ = win.media_bin
    win.show_section("media")
    wait(30)
    check("有〔內建〕", bin_.builtin_btn.isVisible() and bin_.builtin_btn.isCheckable())
    check("沒切過去之前不產生", not os.path.exists(broot))
    check("切到〔內建〕", bin_.set_scope("builtin") and bin_.builtin_btn.isChecked() and not bin_.global_btn.isChecked())
    n = len(builtinassets.catalog())
    check("全部產生、登記", len(bin_.builtin) == n and all(
        os.path.isfile(assetlib.path_of(broot, i)) for i in bin_.builtin), f"{len(bin_.builtin)}/{n}")
    check("寫了索引與記號", os.path.isfile(os.path.join(broot, assetlib.INDEX_NAME))
          and not builtinassets.needs_build(broot))
    check("講一聲", f"產生了 {n} 個" in bin_.empty_label.text() and bin_.empty_label.isVisible(), bin_.empty_label.text())
    check("格子裡都列出來", bin_.list.count() == n and bin_.list.isVisible())
    video = [i for i in bin_.builtin if i["kind"] == "video"][0]
    check("倒數片記了長度", video["seconds"] and abs(video["seconds"] - 3.0) < 0.15)
    bin_.set_scope("global")
    check("全域看不到內建的（各自的索引）", bin_.library == [] and bin_.list.count() == 0
          and "產生了" not in bin_.empty_label.text())
    bin_.set_scope("builtin")
    check("切回內建：前一句收掉", "產生了" not in bin_.empty_label.text() and not bin_.empty_label.isVisible())

    # ----- 3 -----
    check("不能匯入", not bin_.import_btn.isEnabled())
    bin_.list.item(0).setSelected(True)
    check("不能刪、沒有〔標籤…〕", not bin_.remove_btn.isEnabled() and not bin_.tag_btn.isVisible()
          and bin_.remove_selected() == 0 and len(bin_.builtin) == n)
    check("沒有右鍵選單", bin_.item_menu() is None)
    cats = [bin_.category_box.itemData(i) for i in range(bin_.category_box.count())]
    check("分類只列底圖、倒數、圖形", cats == ["", "底圖", "倒數", "圖形"], str(cats))
    bin_.category_box.setCurrentIndex(bin_.category_box.findData("圖形"))
    check("篩圖形", bin_.list.count() == 5)
    bin_.category_box.setCurrentIndex(0)
    bin_.search_box.setText("漸層 直式")
    check("搜尋：漸層＋直式", bin_.list.count() == 6)
    bin_.search_box.setText("")
    check("常用標籤也列", bin_.tags_label.isVisible() and "底" in bin_.tags_label.text())
    check("提示寫授權", "授權：" + builtinassets.LICENSE in bin_.list.item(0).toolTip(), bin_.list.item(0).toolTip())
    bin_.set_scope("project")
    check("回專案：〔匯入〕又能按", bin_.import_btn.isEnabled())

    # ----- 4 -----
    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25", "-t", "6",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", main], check=True)
    p.open_video(main)
    check("開主片", wait_until(lambda: p.media_duration() > 0 and p.timeline.duration > 0))
    wait(50)
    bin_.set_scope("builtin")
    bar = [i for i in bin_.builtin if i["id"] == "builtin-shape-bar"][0]
    bar_path = assetlib.path_of(broot, bar)
    bin_.list.clearSelection()
    for i in range(bin_.list.count()):
        if bin_.list.item(i).data(Qt.UserRole) == bar_path:
            bin_.list.item(i).setSelected(True)
    before = len(p.tracks["overlays"])
    check("加到播放頭", bin_.add_selected() == 1 and len(p.tracks["overlays"]) == before + 1
          and p.tracks["overlays"][-1]["path"] == bar_path)
    stored, _note = assetlib.load_index(broot)
    check("記進專案、更新最後使用", bar_path in p.bin_paths
          and [i for i in stored if i["id"] == "builtin-shape-bar"][0]["used"] != "")
    check("用過的排前面", bin_.list.item(0).data(Qt.UserRole) == bar_path)
    win.close()

    # ----- 5 -----
    stamp = os.path.getmtime(bar_path)
    os.remove(assetlib.path_of(broot, [i for i in stored if i["id"] == "builtin-solid-black-h"][0]))
    win2 = ed.EditorWindow(copy.deepcopy(cfg))
    win2.show()
    wait(50)
    win2.media_bin.set_scope("builtin")
    check("再開一次：不重畫、刪掉的不補", os.path.getmtime(bar_path) == stamp
          and not os.path.exists(os.path.join(broot, specs["solid-black-h"]["file"]))
          and len(win2.media_bin.builtin) == n)
    win2.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("內建素材（E-13a2）測試全數通過。")

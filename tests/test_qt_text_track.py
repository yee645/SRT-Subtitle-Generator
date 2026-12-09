# -*- coding: utf-8 -*-
"""
剪輯器 E-13f1b：文字軌的介面（規則在 test_texttrack.py）。

1. 沒開影片：〔加文字〕不能按、直接呼叫也不加。時間軸多一列「文字」（疊加上面），標頭寫「文字」、沒有鎖頭與眼睛。
2. 〔加文字〕（左側「媒體」的匯入、〔編輯〕選單）：在播放頭放一段 3 秒的「文字」，選起來；屬性面板標題「文字」、
   文字框是字本身；時間軸文字列一塊、塊上寫字與位置。
3. 改字：文字框打字＝一串打字一筆復原；打成空的不收、講原因。位置、字級、粗體、底板、入場出場、顏色（問顏色換掉）
   都寫回那一段；位置選回「正中間」拿掉拖過的 pos。
4. 預覽：時間內畫出來（字、顏色、位置照 texttrack.layout：左下字條的字左邊貼著畫面寬 6% 的地方、底邊在 80%），
   時間外不畫；後加的疊在上面；入場動畫進行中半透明。
5. 時間軸：雙擊文字塊＝選起來、屬性面板的文字框整段選起來；拖右邊改長度（照 trim_item）；分割、刪除、複製貼上、
   復原都走素材軌同一條路。右鍵文字那一列有〔在播放頭加文字〕、沒有鎖定與隱藏。
6. 存專案：文字在最上層的 texts（不在 tracks 裡）；再開回來一樣、預覽照畫。多軌輸出的時間軸帶著文字。
7. 深淺主題切換不出錯。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg（規則在 test_texttrack.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QPoint, Qt, QTimer  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import assemble, texttrack  # noqa: E402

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

    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x305080:s=640x360:rate=25:d=8",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", main], check=True)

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
    p._show_project_message = lambda *a: None
    errors = []
    p._show_track_error = errors.append
    t = p.timeline

    # ----- 1 -----
    check("沒開影片：〔加文字〕不能按", not p.add_text_btn.isEnabled())
    check("沒開影片：直接呼叫也不加", not p.add_text() and p.tracks["texts"] == [])
    check("時間軸有文字列、排在疊加上面", "texts" in t.row_y and t.row_y["cuts"] < t.row_y["texts"] < t.row_y["overlays"])
    check("標頭寫「文字」", ("texts", "文字", "track.title") in tl.TRACK_HEADERS)
    check("文字列沒有鎖頭與眼睛", "texts" not in tl.TRACK_TOGGLES and win.track_header.toggle_rect("texts") is None
          and win.track_header.lock_rect("texts") is None)
    check("文字列的說明", "雙擊改字" in tl.HEADER_TIPS["texts"])
    menu_items = [a.text() for m in win.menuBar().findChildren(type(win.menuBar().actions()[0].menu()))
                  for a in m.actions()]
    check("〔編輯〕選單有「在播放頭加文字」", any(x.startswith("在播放頭加文字") for x in menu_items))
    check("功能地圖寫了加文字", any(row[1] == "player_panel.add_text_btn" for row in ed.FEATURE_MAP))

    p.open_video(main)
    wait_until(lambda: p.media_duration() > 7.5)
    wait(150)
    check("開了影片：〔加文字〕能按", p.add_text_btn.isEnabled())

    # ----- 2 -----
    p.player.setPosition(1000)
    wait(80)
    p.add_text_btn.click()
    wait(50)
    check("加在播放頭、3 秒、「文字」", p.tracks["texts"] == [{"text": "文字", "at": 1.0, "duration": 3.0}],
          p.tracks["texts"])
    check("選起來了", t.track_selected == ("texts", 0))
    check("屬性面板：標題「文字」、文字框是字", win.inspector_mode() == "track" and win.track_page_title.text() == "文字"
          and p.text_edit.toPlainText() == "文字", (win.inspector_mode(), win.track_page_title.text()))
    check("文字的屬性看得到、疊加的看不到", p.text_edit.isVisible() and p.text_place_combo.isVisible()
          and not p.position_combo.isVisible() and not p.volume_spin.isVisible())
    rects = t.track_rects("texts")
    check("時間軸文字列一塊", len(rects) == 1 and abs(rects[0].left() - 1.0 * t.px_per_sec) < 1
          and abs(rects[0].width() - 3.0 * t.px_per_sec) < 1, rects)
    check("塊的提示寫字與位置", "文字（正中間）" in t.track_items["texts"][0].toolTip())
    check("摘要寫文字幾段", "文字 1 段" in p._track_summary(), p._track_summary())

    # ----- 3 -----
    p.text_edit.setPlainText("王")
    p.text_edit.setPlainText("王小明\n產品經理")
    check("打字寫回", p.tracks["texts"][0]["text"] == "王小明\n產品經理", p.tracks["texts"][0])
    p.history.end_merge()
    p.undo()
    wait(20)
    check("一串打字一筆復原", p.tracks["texts"][0]["text"] == "文字", p.tracks["texts"][0])
    check("復原後文字框跟著", p.text_edit.toPlainText() == "文字")
    p.redo()
    wait(20)
    check("重做", p.tracks["texts"][0]["text"] == "王小明\n產品經理")
    p.text_edit.setPlainText("   ")
    check("打成空的不收", p.tracks["texts"][0]["text"] == "王小明\n產品經理")
    check("打成空的講原因", "Delete" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    p.text_edit.setPlainText("王小明\n產品經理")
    p.text_place_combo.setCurrentIndex(p.text_place_combo.findData("lower_left"))
    p.text_size_spin.setValue(6)
    p.text_bold_box.setChecked(False)
    p.text_box_box.setChecked(True)
    p.text_anim_combos["anim_in"].setCurrentIndex(p.text_anim_combos["anim_in"].findData("fade"))
    p.text_anim_combos["anim_out"].setCurrentIndex(p.text_anim_combos["anim_out"].findData("sink"))
    p._ask_color = lambda current: "#ffd700".upper()
    check("顏色：問了就改", p.choose_text_color())
    item = p.tracks["texts"][0]
    check("屬性都寫回", item.get("place") == "lower_left" and item.get("size") == 6.0 and item.get("bold") is False
          and item.get("box") is True and item.get("anim_in") == "fade" and item.get("anim_out") == "sink"
          and item.get("color") == "#FFD700", item)
    p._ask_color = lambda current: None
    check("顏色：取消不改", not p.choose_text_color() and p.tracks["texts"][0]["color"] == "#FFD700")
    check("改完能過 normalize", texttrack.normalize_item(p.tracks["texts"][0], 8.0) == p.tracks["texts"][0])
    p.set_track_props(pos=[0.3, 0.3])
    wait(10)
    check("拖過的位置：選單寫自訂位置", p.text_place_combo.currentData() == "custom")
    p.text_place_combo.setCurrentIndex(p.text_place_combo.findData("lower_left"))
    check("選回預設位置：拿掉 pos", "pos" not in p.tracks["texts"][0] and p.tracks["texts"][0]["place"] == "lower_left")
    check("塊上寫入場出場與底板", "入場淡入" in t.track_items["texts"][0].toolTip()
          and "出場往下沉" in t.track_items["texts"][0].toolTip() and "底板" in t.track_items["texts"][0].toolTip())

    # ----- 4 -----
    p.player.setPosition(2500)
    wait(150)
    p.refresh_overlays()
    check("時間內畫出來", p.texts_shown == [0] and p.text_items[0].isVisible()
          and p.text_items[0].text() == "王小明\n產品經理", (p.texts_shown,))
    rect = p._video_rect()
    widget = p.text_items[0]
    box = widget.mapRectToScene(widget.text_rect())
    check("左下字條：字的左邊在畫面寬 6%", abs(box.left() - (rect.left() + 0.06 * rect.width())) < 3,
          (box.left(), rect.left() + 0.06 * rect.width()))
    check("左下字條：字的底邊在畫面高 80%", abs(box.bottom() - (rect.top() + 0.80 * rect.height())) < 3,
          (box.bottom(), rect.top() + 0.80 * rect.height()))
    check("底板照畫", widget.box() is not None and widget.box()[0].name().upper() == "#000000")
    check("多行靠左（跟 ASS 一樣）", widget.line_align == 0)
    check("排在疊加上面、字幕底下", 0.5 < widget.zValue() < 1)
    p.refresh_texts(1.1)
    check("入場動畫進行中：半透明", 0 < widget.opacity() < 1, widget.opacity())
    p.refresh_texts(0.5)
    check("時間外不畫", p.texts_shown == [] and not widget.isVisible())
    check("（準備）再加一段在同一時間", p.add_text(at=2.0, text="重點"))
    p.refresh_texts(2.5)
    check("兩段都畫、後加的疊在上面", p.texts_shown == [0, 1]
          and p.text_items[1].zValue() > p.text_items[0].zValue())

    # ----- 5 -----
    t.select_track_item("", -1)
    rect0 = t.track_rects("texts")[0]
    view_pt = t.mapFromScene(rect0.left() + 5, rect0.center().y())
    QTest.mouseDClick(t.viewport(), Qt.LeftButton, Qt.NoModifier, QPoint(view_pt.x(), view_pt.y()))
    wait(50)
    check("雙擊：選起來、文字框整段選起來", t.track_selected == ("texts", 0)
          and p.text_edit.textCursor().selectedText().replace(" ", "\n") == "王小明\n產品經理",
          (t.track_selected, p.text_edit.textCursor().selectedText()))
    trimmed = assemble.trim_item("texts", p.tracks["texts"][0], "end", 5.0, p.media_duration())
    t.trackItemChanged.emit("texts", 0, trimmed)
    wait(20)
    check("拖右邊改長度", p.tracks["texts"][0]["duration"] == 4.0, p.tracks["texts"][0])
    p.player.setPosition(3000)
    wait(80)
    t.select_track_item("texts", 0, seek=False)
    win.split_at_playhead()
    wait(30)
    texts = p.tracks["texts"]
    check("分割：兩段（後段接在前段後面）、入場留前段、出場留後段", len(texts) == 3 and texts[0]["duration"] == 2.0
          and texts[1]["at"] == 3.0 and texts[0].get("anim_in") == "fade" and "anim_out" not in texts[0]
          and texts[1].get("anim_out") == "sink" and "anim_in" not in texts[1], texts)
    p.undo()
    wait(20)
    check("分割可以復原", len(p.tracks["texts"]) == 2 and p.tracks["texts"][0]["duration"] == 4.0)
    t.select_track_item("texts", 1, seek=False)
    p.copy_selected_track()
    p.player.setPosition(6000)
    wait(80)
    check("貼得上", p.paste_error() == "", p.paste_error())
    kind, index = p.paste_track()
    check("貼在播放頭、同樣的字", kind == "texts" and p.tracks["texts"][index]["at"] == 6.0
          and p.tracks["texts"][index]["text"] == "重點")
    p.remove_selected_track()
    check("刪除", len(p.tracks["texts"]) == 2 and not errors, str(errors))
    menu = win.timeline_menu("texts", "")
    names = [a.text() for a in menu.actions()]
    check("右鍵文字列：〔在播放頭加文字〕、沒有鎖定與隱藏", "在播放頭加文字" in names
          and not any("鎖" in n or "隱藏" in n for n in names), names)
    menu.deleteLater()

    # ----- 6 -----
    proj = os.path.join(tmp, "p.srtproj")
    check("存專案", p.save_project(proj))
    doc = json.load(open(proj, encoding="utf-8"))
    check("存在最上層的 texts、tracks 裡沒有", len(doc.get("texts") or []) == 2 and "texts" not in doc["tracks"],
          list(doc))
    saved = copy.deepcopy(p.tracks["texts"])
    export = p.timeline_for_export()
    check("多軌輸出的時間軸帶著文字", export["texts"] == saved)
    check("輸出時間軸過得了 normalize", assemble.normalize(export)["texts"] == saved)
    p.open_video(main)
    wait_until(lambda: p.media_duration() > 7.5)
    check("換片子清掉文字", p.tracks["texts"] == [])
    check("開專案", p.open_project(proj))
    wait_until(lambda: p.media_duration() > 7.5)
    wait(100)
    check("開回來一樣", p.tracks["texts"] == saved, p.tracks["texts"])
    p.refresh_texts(2.5)
    check("開回來預覽照畫", p.texts_shown == [0, 1])
    check("沒改就不算有變更", not p.project_changed())

    # ----- 7 -----
    for _ in range(2):
        win.toggle_theme()
        wait(50)
    check("深淺主題切換後文字列照畫", len(t.track_rects("texts")) == 2)

    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("文字軌介面（E-13f1b）測試全數通過。")

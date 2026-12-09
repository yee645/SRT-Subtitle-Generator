# -*- coding: utf-8 -*-
"""
剪輯器 E-13f2：左側「文字」區與文字模板（規則在 test_texttemplates.py）。

1. 圖示列多一區「文字」（字幕與效果之間）：最上面〔加文字〕、下面模板清單六個；選一個下面寫會放成什麼樣子。
   沒開影片整區不能用。
2. 〔放到播放頭〕、雙擊清單：照模板放一段、選起來；清單上那一個標「（目前）」；可以復原。
3. 拖到時間軸的文字列：預覽寫「放一段文字」、放下照那一秒放；拖到別列：不放、寫原因。
4. 〔套用到選取的文字〕：字與時間照留、樣式換掉；沒選文字不能按。改了任何一項就不標「目前」。
5. 〔把選取的文字存成模板…〕：問名稱（取消不存）、存進設定 qt_text_templates、清單多一個 ★；
   放上去就是存的樣子；內建名稱存不了、寫原因；〔刪除〕只有自己的能按。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg（規則在 test_texttemplates.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QMimeData, QPointF, Qt, QTimer  # noqa: E402
    from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import text_templates as panel_mod  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import effectdrop, texttemplates  # noqa: E402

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
    cfg["theme"] = "light"
    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"  # 關視窗時不問要不要存專案
    p._show_project_message = lambda *a: None
    errors = []
    p._show_track_error = errors.append
    t = p.timeline
    tp = win.text_templates

    # ----- 1 -----
    check("圖示列有「文字」、在字幕與效果之間", list(win.rail_buttons)[1:4] == ["subtitles", "text", "effects"])
    win.show_section("text")
    wait(30)
    check("文字區：〔加文字〕在最上面", p.add_text_btn.isVisible() and win.left_pages["text"].isAncestorOf(p.add_text_btn))
    check("清單六個內建", tp.names() == [x["name"] for x in texttemplates.BUILTIN], tp.names())
    tp.select("lower_third")
    check("選一個：下面寫會放成什麼樣子", "左下字條" in tp.detail.text() and "預設放 4 秒" in tp.detail.text(),
          tp.detail.text())
    check("每一項有說明", all(tp.list.item(i).toolTip() for i in range(tp.list.count())))
    check("沒開影片：不能用", not tp.list.isEnabled() and not tp.add_btn.isEnabled() and not tp.apply_btn.isEnabled())
    check("沒開影片：直接呼叫也不放", not win.add_text_template("title") and p.tracks["texts"] == [])

    p.open_video(main)
    wait_until(lambda: p.media_duration() > 7.5)
    wait(150)
    check("開了影片：清單與〔放到播放頭〕能用、沒選文字不能套用與存", tp.list.isEnabled() and tp.add_btn.isEnabled()
          and not tp.apply_btn.isEnabled() and not tp.save_btn.isEnabled())
    check("〔刪除〕內建的不能按", not tp.delete_btn.isEnabled())

    # ----- 2 -----
    p.player.setPosition(1000)
    wait(80)
    tp.select("lower_third")
    tp.add_btn.click()
    wait(30)
    want = texttemplates.item_for(texttemplates.find("lower_third"), 1.0, p.media_duration())
    check("〔放到播放頭〕：照模板放一段", p.tracks["texts"] == [want], p.tracks["texts"])
    check("選起來了、屬性面板是那段的字", t.track_selected == ("texts", 0) and p.text_edit.toPlainText() == "名字\n職稱")
    check("清單標「目前」", tp.list.item(1).text().endswith(panel_mod.NOW_MARK), tp.names())
    check("選了文字：能套用、能存", tp.apply_btn.isEnabled() and tp.save_btn.isEnabled())
    p.undo()
    wait(20)
    check("可以復原", p.tracks["texts"] == [])
    tp.select("title")
    p.player.setPosition(2000)
    wait(80)
    tp.list.itemDoubleClicked.emit(tp.list.currentItem())
    wait(30)
    check("雙擊清單＝放到播放頭", len(p.tracks["texts"]) == 1 and p.tracks["texts"][0]["at"] == 2.0
          and p.tracks["texts"][0]["text"] == "標題", p.tracks["texts"])

    # ----- 3 -----
    held = []

    def mime(code):
        data = QMimeData()
        data.setData(effectdrop.MIME, effectdrop.encode("text", code))
        held.append(data)
        return data

    def point(seconds, row):
        x = seconds * t.px_per_sec - t.horizontalScrollBar().value()
        y = t.row_y[row] + t.row_h[row] / 2 - t.verticalScrollBar().value()
        return QPointF(x, y)

    def enter(code, seconds, row):
        ev = QDragEnterEvent(point(seconds, row).toPoint(), Qt.CopyAction, mime(code), Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(t.viewport(), ev)
        return ev.isAccepted()

    def drop(code, seconds, row):
        enter(code, seconds, row)
        ev = QDropEvent(point(seconds, row), Qt.CopyAction, mime(code), Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(t.viewport(), ev)
        wait(30)
        return ev.isAccepted()

    drag = tp.list.mimeData([tp.list.item(2)])
    check("清單拖出去的是文字模板的資料", effectdrop.decode(bytes(drag.data(effectdrop.MIME))) == ("text", "chapter"))
    check("拖到文字列：收", enter("chapter", 5.0, "texts"))
    check("預覽寫「放一段文字」", t.drop_chips() == [("texts", "accept", "放一段文字")], str(t.drop_chips()))
    QApplication.sendEvent(t.viewport(), QDragLeaveEvent())
    check("拖到疊加列：預覽寫原因", enter("chapter", 5.0, "overlays")
          and t.drop_chips() == [("texts", "refuse", "放在文字列")], str(t.drop_chips()))
    QApplication.sendEvent(t.viewport(), QDragLeaveEvent())
    drop("chapter", 5.0, "overlays")
    check("拖到別列：不放、狀態列講原因", len(p.tracks["texts"]) == 1 and "文字" in win.statusBar().currentMessage())
    drop("chapter", 5.0, "texts")
    check("放在文字列：照那一秒放", len(p.tracks["texts"]) == 2 and abs(p.tracks["texts"][1]["at"] - 5.0) < 0.05
          and p.tracks["texts"][1]["text"] == "第一章" and p.tracks["texts"][1]["place"] == "top", p.tracks["texts"])

    # ----- 4 -----
    t.select_track_item("texts", 0, seek=False)
    wait(20)
    p.text_edit.setPlainText("我的標題")
    tp.select("caption")
    check("〔套用到選取的文字〕", tp.apply_btn.isEnabled() and win.apply_text_template("caption"))
    item = p.tracks["texts"][0]
    check("套用：字與時間照留、樣式換掉", item["text"] == "我的標題" and item["at"] == 2.0 and item["duration"] == 3.0
          and item["place"] == "bottom" and item["box"] is True and "anim_out" in item and "stroke" not in item, item)
    check("套用之後標「目前」", tp.current == "caption")
    p.undo()
    wait(20)
    check("套用可以復原", p.tracks["texts"][0].get("size") == 10.0 and "box" not in p.tracks["texts"][0],
          p.tracks["texts"][0])
    win.apply_text_template("caption")
    p.text_size_spin.setValue(9)
    wait(20)
    check("改了一項就不標「目前」", tp.current == "" and not any(n.endswith(panel_mod.NOW_MARK) for n in tp.names()))
    t.select_track_item("", -1)
    wait(20)
    check("沒選文字：不能套用", not tp.apply_btn.isEnabled() and not win.apply_text_template("title"))

    # ----- 5 -----
    t.select_track_item("texts", 0, seek=False)
    p._ask_color = lambda current: "#00FF00"
    p.choose_text_color()
    asked = []
    win._ask_text_template_name = lambda suggestion: asked.append(suggestion) or ""
    check("存成模板：取消不存", win.save_text_template() is None and asked == ["我的文字 1"]
          and not win.config_data.get(texttemplates.CONFIG_KEY))
    win._ask_text_template_name = lambda suggestion: "標題卡"
    check("內建名稱存不了、寫原因", win.save_text_template() is None and "內建" in tp.note.text(), tp.note.text())
    win._ask_text_template_name = lambda suggestion: "綠色字卡"
    saved = win.save_text_template()
    check("存好了：設定裡有、清單多一個 ★ 並選著", saved is not None
          and [x["name"] for x in win.config_data[texttemplates.CONFIG_KEY]] == ["綠色字卡"]
          and tp.names()[-1].startswith(panel_mod.USER_MARK + "綠色字卡") and tp.current_code() == saved["code"],
          tp.names())
    check("存好的就是選取那段的樣子（標「目前」）", tp.current == saved["code"])
    check("自己的能刪", tp.delete_btn.isEnabled())
    p.player.setPosition(6500)
    wait(80)
    check("放自己的模板", win.add_text_template(saved["code"]))
    new = p.tracks["texts"][-1]
    check("放上去就是存的樣子", new["text"] == "我的標題" and new["color"] == "#00FF00" and new["size"] == 9.0
          and new["place"] == "bottom", new)
    tp.delete_btn.click()
    wait(20)
    check("刪掉自己的", win.config_data[texttemplates.CONFIG_KEY] == [] and len(tp.names()) == 6)
    check("刪除內建：不刪", not win.delete_text_template("title"))
    check("沒有錯誤訊息", not errors, str(errors))

    for _ in range(2):
        win.toggle_theme()
        wait(50)
    check("深淺主題切換後清單照舊", len(tp.names()) == 6)

    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("文字區與文字模板（E-13f2）介面測試全數通過。")

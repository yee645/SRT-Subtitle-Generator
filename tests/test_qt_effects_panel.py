# -*- coding: utf-8 -*-
"""
剪輯器 E-13c3a：左側「效果」區（gui_qt/effects_panel.py、時間軸的拖放、editor 的套用）。

規則在 test_effectdrop.py；這裡驗介面：

1. 圖示列有「效果」、檢視選單也能切過去；區裡有轉場清單（硬切＋八種，每一項有說明，預設選溶接）。
   沒開影片整區不能用。
2. 開影片、剪成三段：清單能用；播放頭在第一段時〔套到播放頭這一段〕不能按、在第二段以後能按。
3. 拖轉場到時間軸：在接縫上預覽框起來、寫「溶接（第 2 段）」；不在接縫上寫原因（拒絕的標籤）；
   放下：只改那一個接縫（seam_overrides）、時間軸斜線多一塊、狀態列講一聲；放在段中間不改、講原因。
   拖別的程式的文字進來不收。
4. 〔套到播放頭這一段〕：改播放頭那一段的接縫；〔整支都用這個〕：改整支（下拉）、個別改過的照留。
   雙擊清單一項＝〔套到播放頭這一段〕。
5. 存專案再開：拖上去的接縫還在。
6. 深淺主題切換不出錯。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg（規則在 test_effectdrop.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QMimeData, QPointF, Qt, QTimer  # noqa: E402
    from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDragMoveEvent, QDropEvent  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import assemble, effectdrop  # noqa: E402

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
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25:d=12",
                    "-f", "lavfi", "-i", "sine=frequency=150:sample_rate=48000:d=12", "-c:v", "libx264",
                    "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", main], check=True)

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
    fx = win.effects_panel
    t = p.timeline

    # ----- 1 -----
    check("圖示列有「效果」", "effects" in win.rail_buttons and win.rail_buttons["effects"].text() == "效果")
    win.menu_actions["檢視/效果"].trigger()
    check("檢視選單切到效果區", win.current_section() == "effects" and fx.isVisible())
    names = [fx.list.item(i).text() for i in range(fx.list.count())]
    check("清單：硬切＋八種", names == ["硬切"] + [v[0] for v in assemble.TRANSITIONS.values()], names)
    check("每一項有說明", all(fx.list.item(i).toolTip() for i in range(fx.list.count())))
    check("預設選溶接", fx.current_code() == "dissolve")
    check("按鈕有提示", fx.here_btn.toolTip() and fx.all_btn.toolTip())
    check("沒開影片：整區不能用", not fx.list.isEnabled() and not fx.all_btn.isEnabled() and not fx.here_btn.isEnabled())
    check("FEATURE_MAP 有效果區、在左側效果區裡", any(path == "effects_panel" and where == "left:effects"
                                                for _n, path, where in ed.FEATURE_MAP)
          and win.left_pages["effects"].isAncestorOf(fx))

    # ----- 2 -----
    p.open_video(main)
    wait_until(lambda: p.player.duration() > 0)
    wait(100)
    p.set_cues([{"start": 1.0, "end": 3.0, "text": "一"}, {"start": 5.0, "end": 7.0, "text": "二"},
                {"start": 9.0, "end": 11.0, "text": "三"}])
    p.show_cut_marks("jumpcut")
    wait(50)
    keep = assemble.usable_keep(p._preview_keep)
    check("剪成三段、兩個接縫", len(keep) == 3, str(keep))
    k1, k2 = assemble.seam_key(keep[1][0]), assemble.seam_key(keep[2][0])

    def seek(seconds):
        p.player.setPosition(int(seconds * 1000))
        wait_until(lambda: abs(p.player.position() - int(seconds * 1000)) <= 1, 5000)
        wait(20)

    seek((keep[0][0] + keep[0][1]) / 2)
    check("開了影片：清單能用", fx.list.isEnabled() and fx.all_btn.isEnabled())
    check("播放頭在第一段：〔套到播放頭這一段〕不能按", not fx.here_btn.isEnabled())
    seek((keep[1][0] + keep[1][1]) / 2)
    check("播放頭在第二段：能按", fx.here_btn.isEnabled())

    # ----- 3 -----
    held = []  # 事件只拿 QMimeData 的指標：留著參照

    def mime(code=None, text=None):
        data = QMimeData()
        if code is not None:
            data.setData(effectdrop.MIME, effectdrop.encode("transition", code))
        if text is not None:
            data.setText(text)
        held.append(data)
        return data

    def point(seconds, row="cuts"):
        x = seconds * t.px_per_sec - t.horizontalScrollBar().value()
        y = t.row_y[row] + t.row_h[row] / 2 - t.verticalScrollBar().value()
        return QPointF(x, y)

    def move(data, seconds, row="cuts"):
        ev = QDragMoveEvent(point(seconds, row).toPoint(), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(t.viewport(), ev)
        return ev.isAccepted()

    def enter(data, seconds, row="cuts"):
        ev = QDragEnterEvent(point(seconds, row).toPoint(), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(t.viewport(), ev)
        return ev.isAccepted()

    def drop(data, seconds, row="cuts"):
        enter(data, seconds, row)  # 真的拖放一定先進來
        ev = QDropEvent(point(seconds, row), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(t.viewport(), ev)
        wait(30)
        return ev.isAccepted()

    gap1 = (keep[0][1] + keep[1][0]) / 2
    check("拖進來：收", enter(mime("dissolve"), gap1))
    chips = t.drop_chips()
    check("在接縫上：預覽寫「溶接（第 2 段）」", chips == [("cuts", "accept", "溶接（第 2 段）")], str(chips))
    check("在接縫上：框起來", any(not hasattr(i, "childItems") or not i.childItems() for i in t.drop_items)
          and len(t.drop_items) == 2)
    check("在接縫上：提示寫會改哪一個", "第 2 段" in t.drop_hint and "其他接縫不變" in t.drop_hint, t.drop_hint)
    mid = (keep[1][0] + keep[1][1]) / 2
    check("移到段中間：照樣收著（放下才不做）", move(mime("dissolve"), mid))
    chips = t.drop_chips()
    check("段中間：寫原因（拒絕的標籤）", chips == [("cuts", "refuse", "放在接縫上")] and "接縫上" in t.drop_hint, str(chips))
    QApplication.sendEvent(t.viewport(), QDragLeaveEvent())
    check("拖走：預覽清掉", not t.drop_items and t.drop_hint == "")
    check("別的程式的文字：不收", not enter(mime(text="transition:dissolve"), gap1) and not t.drop_items)

    spans0 = len(t.seam_rects())
    check("放在段中間：不改", drop(mime("fadeblack"), mid) and p.seam_overrides == {}
          and "接縫上" in win.statusBar().currentMessage())
    check("放在第 1 個接縫：只改那一個", drop(mime("fadeblack"), gap1) and p.seam_overrides == {k1: "fadeblack"},
          str(p.seam_overrides))
    check("放下後預覽清掉", not t.drop_items)
    check("時間軸斜線畫出來（原本沒有）", spans0 == 0 and len(t.seam_rects()) > 0, f"{spans0} → {len(t.seam_rects())}")
    check("狀態列講一聲", "黑場" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    check("整支照舊是硬切", (p.seam_combo.currentData() or "") == "")
    check("剛好放在下一段開頭旁邊也算", drop(mime(""), keep[2][0] + 3 / t.px_per_sec) and p.seam_overrides.get(k2) == "")

    # ----- 4 -----
    seek((keep[2][0] + keep[2][1]) / 2)
    fx.select("circleopen")
    fx.here_btn.click()
    check("〔套到播放頭這一段〕：改第 3 段的接縫", p.seam_overrides == {k1: "fadeblack", k2: "circleopen"}, str(p.seam_overrides))
    fx.select("wipeleft")
    fx.all_btn.click()
    check("〔整支都用這個〕：整支改、個別的照留", p.seam_combo.currentData() == "wipeleft"
          and p.seam_overrides == {k1: "fadeblack", k2: "circleopen"})
    check("〔整支都用這個〕：狀態列講一聲", "擦除" in win.statusBar().currentMessage())
    fx.select("dissolve")
    item = fx.list.currentItem()
    fx.list.itemDoubleClicked.emit(item)
    check("雙擊＝套到播放頭這一段", p.seam_overrides[k2] == "dissolve")
    seek((keep[0][0] + keep[0][1]) / 2)
    check("播放頭在第一段按（直接呼叫）：不改、講原因", not win.apply_transition_here("fadewhite")
          and p.seam_overrides == {k1: "fadeblack", k2: "dissolve"} and "第二段" in win.statusBar().currentMessage())

    # ----- 5 -----
    proj = os.path.join(tmp, "a.srtproj")
    check("存專案", p.save_project(proj))
    p.seam_overrides = {}
    check("開專案", p.open_project(proj))
    wait_until(lambda: p.player.duration() > 0)
    check("開專案：拖上去的接縫還在", p.seam_overrides == {k1: "fadeblack", k2: "dissolve"}, str(p.seam_overrides))

    # ----- 6 -----
    try:
        win.apply_editor_theme("light")
        enter(mime("dissolve"), gap1)
        QApplication.sendEvent(t.viewport(), QDragLeaveEvent())
        win.apply_editor_theme("dark")
        check("深淺主題切換不出錯", True)
    except Exception as exc:  # noqa: BLE001
        check("深淺主題切換不出錯", False, repr(exc))
    win.close()

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("效果區（E-13c3a）介面測試全數通過。")

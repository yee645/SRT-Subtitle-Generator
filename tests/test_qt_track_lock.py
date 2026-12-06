# -*- coding: utf-8 -*-
"""
剪輯器 E-12j：軌道鎖定（疊加、音樂兩列的鎖頭，照 Premiere）。

1. 標頭：疊加、音樂兩列各一個鎖頭（在那一列裡、眼睛／喇叭的左邊、不壓到名稱也不跟它重疊），其他列沒有；
   提示講會怎樣；滑過去游標變手指；按鎖頭不會順便關掉那一軌。
2. 真的用滑鼠按疊加的鎖頭：鎖住 → 方塊畫斜線、不能拖、修不了頭尾、Delete 刪不掉、分割講原因、
   屬性的框停用、沒有淡入淡出把手、預覽上沒有拖曳框、加新的畫面講原因、狀態列講怎麼打開；
   還是點得到；輸出照舊（鎖住不等於關掉）；摘要寫鎖住；專案有變更、不記復原。音樂軌照舊可以拖。
3. 再按一下打開：又可以拖、框啟用、斜線不見。
4. 兩套主題：鎖住的鎖頭是強調色，開著的是次要字色。
5. 存專案再開回來：還是鎖著；換開另一支影片：全部打開。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QPoint, QPointF, QTimer, Qt  # noqa: E402
    from PySide6.QtGui import QImage, QPainter  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import designtokens  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, timeout_ms=30000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    def make_video(name):
        path = os.path.join(tmp, name)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x0000ff:s=320x180:r=25:d=6",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-c:v", "libx264", "-preset",
                        "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path], check=True)
        return path

    main, other = make_video("主片.mp4"), make_video("另一支.mp4")
    red = os.path.join(tmp, "紅.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=320x180", "-frames:v", "1",
                    red], check=True)
    music = os.path.join(tmp, "歌.m4a")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=660:duration=3", music],
                   check=True)

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    win.apply_editor_theme("dark")
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p._show_project_message = lambda *a: None
    errors = []
    p._show_track_error = errors.append
    tv, header = p.timeline, win.track_header

    p.open_video(main)
    check("（準備）影片有畫面", wait_until(lambda: not p.video_item.nativeSize().isEmpty()))
    wait_until(lambda: p.media_duration() > 5.5)
    check("（準備）加入紅色圖片（蓋滿）與一段音樂", p.add_track("overlays", red, at=0.0)
          and p.add_track("music", music, at=0.0) and not errors, str(errors))
    p.tracks["overlays"][0]["duration"] = 5.0
    p.refresh_tracks()
    tv.select_track_item("", -1, seek=False)
    wait(50)

    def preview_pixel(ms):
        p.refresh_overlays(ms)
        wait(30)
        rect = p._video_rect()
        image = QImage(int(p.scene.width()), int(p.scene.height()), QImage.Format_RGB32)
        image.fill(0)
        painter = QPainter(image)
        p.scene.render(painter, image.rect(), p.scene.sceneRect())
        painter.end()
        c = image.pixelColor(int(rect.center().x()), int(rect.center().y()))
        return c.red(), c.green(), c.blue()

    def header_pixels():
        return header.grab().toImage()

    def icon_colors(name):
        """鎖頭那一格裡有畫的像素顏色（取最常見的那個）。"""
        image = header_pixels()
        ratio = image.devicePixelRatio()
        r = header.lock_rect(name)
        seen = {}
        for x in range(int(r.left() * ratio), int(r.right() * ratio)):
            for y in range(int(r.top() * ratio), int(r.bottom() * ratio)):
                c = image.pixelColor(x, y)
                key = (c.red() // 16, c.green() // 16, c.blue() // 16)
                seen[key] = seen.get(key, 0) + 1
        return seen

    def near(name, hex_color, tol=48):
        """鎖頭那一格裡跟這個顏色很接近的像素有幾個（線條邊緣會跟底色混，看接近的就好）。"""
        image = header_pixels()
        ratio = image.devicePixelRatio()
        r = header.lock_rect(name)
        want = [int(hex_color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
        count = 0
        for x in range(int(r.left() * ratio), int(r.right() * ratio)):
            for y in range(int(r.top() * ratio), int(r.bottom() * ratio)):
                c = image.pixelColor(x, y)
                if sum(abs(a - b) for a, b in zip((c.red(), c.green(), c.blue()), want)) <= tol:
                    count += 1
        return count

    def click(name):
        QTest.mouseClick(header, Qt.LeftButton, Qt.NoModifier, header.lock_rect(name).center().toPoint())
        wait(40)

    statuses = []
    p._status = lambda message, ms=8000: statuses.append(message)
    pps = tv.px_per_sec

    def view_point(kind, seconds, dy=None):
        y = tv.row_y[kind] + (tv.row_h[kind] / 2 if dy is None else dy)
        pt = tv.mapFromScene(QPointF(seconds * pps, y))
        return QPoint(pt.x(), pt.y())

    mid_drag = []  # 拖到一半（還沒放開）時，時間軸上那一軌的樣子

    def drag(kind, from_s, to_s, dy=None):
        vp = tv.viewport()
        start, end = view_point(kind, from_s, dy), view_point(kind, to_s, dy)
        QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, start)
        for k in range(1, 7):
            QTest.mouseMove(vp, QPoint(start.x() + (end.x() - start.x()) * k // 6, end.y()))
            wait(10)
        mid_drag.append(copy.deepcopy(tv.tracks[kind]))
        QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, end)
        wait(40)

    def hatched(kind):
        return any(c.data(0) == "locked" for c in tv.track_items[kind][0].childItems())

    # ----- 1 -----
    check("疊加、音樂兩列有鎖頭，其他列沒有", header.lock_rect("overlays") is not None
          and header.lock_rect("music") is not None
          and all(header.lock_rect(n) is None for n in ("thumbs", "wave", "cues", "cuts")))
    for name in ("overlays", "music"):
        row, box, toggle = header.row_rect(name), header.lock_rect(name), header.toggle_rect(name)
        check(f"{name}：鎖頭在那一列裡、名稱的右邊、眼睛／喇叭的左邊，不重疊",
              row.contains(box) and box.left() >= row.left() + 14 + 28 and box.right() < toggle.left()
              and box.width() >= 12, (row, box, toggle))
        check(f"{name}：鎖頭與眼睛／喇叭各按各的（中心點不會兩個都算）",
              header.lock_at(box.center()) == name and header.toggle_at(box.center()) is None
              and header.lock_at(toggle.center()) is None)
    check("提示講會怎樣", "不能拖" in header.lock_tip("overlays") and "音樂" in header.lock_tip("music")
          and "疊加" in header.lock_tip("overlays"))
    QTest.mouseMove(header, header.lock_rect("music").center().toPoint())
    wait(20)
    check("滑過去：游標變手指", header.cursor().shape() == Qt.PointingHandCursor)
    QTest.mouseMove(header, QPoint(10, int(header.row_rect("cues").center().y())))
    wait(20)
    check("滑到別處：游標回來", header.cursor().shape() == Qt.ArrowCursor)
    dark = designtokens.TOKENS["dark"]
    on_accent = near("overlays", dark["accent"])
    check("開著：鎖頭是次要字色、沒有強調色", near("overlays", dark["text.secondary"]) >= 5 and on_accent == 0,
          (near("overlays", dark["text.secondary"]), on_accent))
    check("（準備）沒鎖：沒有斜線", not hatched("overlays") and not hatched("music"))

    # ----- 2 -----
    depth = len(p.history._done)
    click("overlays")
    check("按鎖頭：疊加鎖住", p.tracks_locked == {"overlays"} and tv.tracks_locked == {"overlays"}, p.tracks_locked)
    check("按鎖頭不會順便關掉那一軌", p.tracks_off == set() and len(p.timeline_for_export()["overlays"]) == 1)
    check("鎖住：疊加的方塊畫斜線、音樂的沒有", hatched("overlays") and not hatched("music"))
    check("鎖住：提示換成「按一下解鎖」", "按一下解鎖" in header.lock_tip("overlays")
          and "解鎖" not in header.lock_tip("music"))
    check("鎖住：圖示是強調色", near("overlays", dark["accent"]) >= 5, near("overlays", dark["accent"]))
    check("摘要寫鎖住", "鎖住" in p.track_label.text(), p.track_label.text())
    check("專案有變更、不記復原", p.project_changed() and len(p.history._done) == depth)
    before = copy.deepcopy(p.tracks)
    drag("overlays", 2.5, 3.5)
    check("鎖住：拖不動（還是 0 秒開始）", p.tracks == before and tv.tracks["overlays"][0]["at"] == 0.0,
          (p.tracks["overlays"][0], tv.tracks["overlays"][0]))
    check("鎖住：拖到一半時間軸上也沒動（不是放開後才放回去）", mid_drag[-1] == before["overlays"], mid_drag[-1])
    check("鎖住：還是點得到（選取了那一段）", tv.track_selected == ("overlays", 0), tv.track_selected)
    drag("overlays", 5.0 - 2 / pps, 4.0)
    check("鎖住：拖右邊修不了尾", p.tracks == before, p.tracks["overlays"][0])
    check("鎖住：修尾拖到一半時間軸上也沒動", mid_drag[-1] == before["overlays"], mid_drag[-1])
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)
    check("鎖住：沒有淡入淡出把手", tv.fade_handle_at(view_point("overlays", 0.05, dy=4)) is None
          and not any(str(c.data(0)).startswith("knob_") for c in tv.track_items["overlays"][0].childItems()))
    shown = [w for w in p._prop_widgets["overlays"] if w.isVisible()]
    check("鎖住：屬性看得到、框都停用", shown and not any(w.isEnabled() for w in p._prop_widgets["overlays"]),
          [(w.isVisible(), w.isEnabled()) for w in p._prop_widgets["overlays"]])
    del statuses[:]
    tv.setFocus()
    QTest.keyClick(tv, Qt.Key_Delete)
    wait(30)
    check("鎖住：Delete 刪不掉、狀態列講怎麼打開", len(p.tracks["overlays"]) == 1
          and statuses and "鎖頭" in statuses[-1] and "疊加" in statuses[-1], statuses)
    check("鎖住：直接叫 set_track_props 也不改", p.set_track_props(opacity=0.3) is False and p.tracks == before)
    check("鎖住：直接叫 set_overlay_adjust 也不改", p.set_overlay_adjust(0, {"brightness": 0.5}) == {}
          and p.tracks == before)
    p.player.setPosition(2000)
    wait(60)
    try:
        p.split_track_at_playhead()
        split_err = None
    except ValueError as exc:
        split_err = str(exc)
    check("鎖住：分割講原因", split_err and "鎖住" in split_err and p.tracks == before, split_err)
    p._sync_overlay_handles(2.0)
    check("鎖住：預覽上沒有拖曳框", p.overlay_handles.rect is None and not p.overlay_handles.isVisible())
    del errors[:]
    check("鎖住：加新的畫面講原因", p.add_track("overlays", red, at=1.0) is False and len(p.tracks["overlays"]) == 1
          and errors and "鎖頭" in errors[-1], errors)
    check("鎖住不等於關掉：輸出照舊有疊加", p.timeline_for_export()["overlays"] == before["overlays"])
    music_before = p.tracks["music"][0]["at"]
    drag("music", 1.5, 2.5)
    check("音樂沒鎖：照舊拖得動", abs(p.tracks["music"][0]["at"] - (music_before + 1.0)) < 0.15, p.tracks["music"][0])

    # ----- 3 -----
    click("overlays")
    check("再按一下：打開、斜線不見", p.tracks_locked == set() and not hatched("overlays"))
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)
    # 「保留聲音」對圖片本來就停用（沒有聲音），其他框都啟用
    check("打開：框啟用（圖片沒有聲音那一格照舊停用）", all(w.isEnabled() for w in p._prop_widgets["overlays"]
                                                if w is not p.overlay_audio_box) and not p.overlay_audio_box.isEnabled())
    drag("overlays", 2.5, 3.5)
    check("打開：拖得動", abs(p.tracks["overlays"][0]["at"] - 1.0) < 0.15, p.tracks["overlays"][0])
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)
    knob_x = tv.fade_handle_x(0, "overlays")["fade_in"] / pps
    check("打開：同一個位置抓得到淡入把手（上面「沒有把手」量的是對的地方）",
          tv.fade_handle_at(view_point("overlays", knob_x, dy=4)) == (0, "fade_in"),
          tv.fade_handle_at(view_point("overlays", knob_x, dy=4)))
    click("overlays")
    check("再鎖一次：同一個位置抓不到把手", tv.fade_handle_at(view_point("overlays", knob_x, dy=4)) is None)
    click("overlays")

    # ----- 4 -----
    click("music")
    win.apply_editor_theme("light")
    wait(40)
    light = designtokens.TOKENS["light"]
    check("淺色：鎖住的鎖頭是淺色主題的強調色", near("music", light["accent"]) >= 5, near("music", light["accent"]))
    check("淺色：開著的鎖頭是次要字色、不是強調色", near("overlays", light["text.secondary"], 90) >= 5
          and near("overlays", light["accent"], 90) == 0)

    # ----- 5 -----
    path = os.path.join(tmp, "專案.srtproj")
    check("（準備）存專案", p.save_project(path))
    click("music")
    check("（準備）打開了", p.tracks_locked == set())
    check("（準備）開回專案", p.open_project(p.project_path) is not False)
    wait_until(lambda: p.media_duration() > 5.5)
    wait(50)
    check("開回來：音樂還是鎖著、時間軸也是", p.tracks_locked == {"music"} and tv.tracks_locked == {"music"}
          and not p.project_changed(), (p.tracks_locked, tv.tracks_locked))
    p.open_video(other)
    wait_until(lambda: p.media_path == other)
    wait(100)
    check("換開另一支：全部打開", p.tracks_locked == set() and tv.tracks_locked == set())

    win.close()
    wait(50)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

# -*- coding: utf-8 -*-
"""
剪輯器 E-12h：軌道標頭的隱藏／靜音（疊加軌的眼睛、音樂軌的喇叭）。

1. 標頭：疊加、音樂兩列各一個開關（在那一列裡、名稱的右邊、不壓到名稱），其他列沒有；提示講會怎樣；滑過去游標變手指。
2. 真的用滑鼠按疊加的眼睛：隱藏 → 預覽不疊（看到底下的藍）、時間軸的方塊淡掉、輸出的時間軸沒有疊加、
   摘要寫隱藏中、專案有變更、不記復原；再按一下回來。
3. 按音樂的喇叭：輸出的時間軸沒有音樂、方塊淡掉；疊加照舊。
4. 兩套主題：開著與關掉的圖示顏色不一樣（關掉用強調色），換主題跟著換。
5. 存專案再開回來：還是關著；換開另一支影片：全部打開。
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
    from PySide6.QtCore import QEventLoop, QPoint, QTimer, Qt  # noqa: E402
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
        """開關那一格裡有畫的像素顏色（取最常見的那個）。"""
        image = header_pixels()
        ratio = image.devicePixelRatio()
        r = header.toggle_rect(name)
        seen = {}
        for x in range(int(r.left() * ratio), int(r.right() * ratio)):
            for y in range(int(r.top() * ratio), int(r.bottom() * ratio)):
                c = image.pixelColor(x, y)
                key = (c.red() // 16, c.green() // 16, c.blue() // 16)
                seen[key] = seen.get(key, 0) + 1
        return seen

    def near(name, hex_color, tol=48):
        """開關那一格裡跟這個顏色很接近的像素有幾個（線條邊緣會跟底色混，看接近的就好）。"""
        image = header_pixels()
        ratio = image.devicePixelRatio()
        r = header.toggle_rect(name)
        want = [int(hex_color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
        count = 0
        for x in range(int(r.left() * ratio), int(r.right() * ratio)):
            for y in range(int(r.top() * ratio), int(r.bottom() * ratio)):
                c = image.pixelColor(x, y)
                if sum(abs(a - b) for a, b in zip((c.red(), c.green(), c.blue()), want)) <= tol:
                    count += 1
        return count

    def click(name):
        QTest.mouseClick(header, Qt.LeftButton, Qt.NoModifier, header.toggle_rect(name).center().toPoint())
        wait(40)

    # ----- 1 -----
    check("疊加、音樂兩列有開關，其他列沒有", header.toggle_rect("overlays") is not None
          and header.toggle_rect("music") is not None
          and all(header.toggle_rect(n) is None for n in ("thumbs", "wave", "cues", "cuts")))
    for name in ("overlays", "music"):
        row, box = header.row_rect(name), header.toggle_rect(name)
        check(f"{name}：開關在那一列裡、名稱的右邊（不壓到兩個字的名稱）", row.contains(box) and box.left() >= row.left() + 14 + 28
              and box.width() >= 12, (row, box))
    check("提示講會怎樣", "預覽與輸出都不算" in header.toggle_tip("overlays") and "輸出不放配樂" in header.toggle_tip("music"))
    QTest.mouseMove(header, header.toggle_rect("overlays").center().toPoint())
    wait(20)
    check("滑過去：游標變手指", header.cursor().shape() == Qt.PointingHandCursor)
    QTest.mouseMove(header, QPoint(10, int(header.row_rect("cues").center().y())))
    wait(20)
    check("滑到別處：游標回來", header.cursor().shape() == Qt.ArrowCursor)
    on_colors = icon_colors("overlays")
    on_accent = near("overlays", designtokens.TOKENS["dark"]["accent"])

    # ----- 2 -----
    check("（準備）開著：預覽是紅的", wait_until(lambda: preview_pixel(1000)[0] > 200, 8000), preview_pixel(1000))
    depth = len(p.history._done)
    click("overlays")
    check("按眼睛：疊加隱藏", p.tracks_off == {"overlays"} and tv.tracks_off == {"overlays"}, p.tracks_off)
    px = preview_pixel(1000)
    check("隱藏：預覽看到底下的藍", px[2] > 200 and px[0] < 60, px)
    check("隱藏：時間軸的方塊淡掉、音樂的照舊", tv.track_items["overlays"][0].opacity() < 0.5
          and tv.track_items["music"][0].opacity() == 1.0)
    check("隱藏：輸出的時間軸沒有疊加、有音樂", p.timeline_for_export()["overlays"] == []
          and len(p.timeline_for_export()["music"]) == 1)
    check("隱藏：素材還在", len(p.tracks["overlays"]) == 1)
    check("摘要寫隱藏中", "隱藏中" in p.track_label.text(), p.track_label.text())
    check("專案有變更、不記復原", p.project_changed() and len(p.history._done) == depth)
    check("提示換成「按一下顯示」", "按一下顯示" in header.toggle_tip("overlays"))
    off_colors = icon_colors("overlays")
    check("圖示換了（眼睛畫了一條斜線、顏色換成強調色）", off_colors != on_colors)
    dark = designtokens.TOKENS["dark"]
    check("關掉：圖示是強調色（開著時沒有強調色）", near("overlays", dark["accent"]) >= 5 and on_accent == 0,
          (near("overlays", dark["accent"]), on_accent))
    check("開著的音樂：圖示是次要字色", near("music", dark["text.secondary"]) >= 5, near("music", dark["text.secondary"]))
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)
    p.player.setPosition(1000)
    wait(60)
    p._sync_overlay_handles(1.0)
    check("隱藏中選了疊加：預覽上沒有拖曳框", p.overlay_handles.rect is None and not p.overlay_handles.isVisible())
    click("overlays")
    p._sync_overlay_handles(1.0)
    check("顯示回來、選著疊加：拖曳框回來", p.overlay_handles.rect is not None, p.overlay_handles.rect)
    tv.select_track_item("", -1, seek=False)
    check("再按一下：回來", p.tracks_off == set() and preview_pixel(1000)[0] > 200
          and tv.track_items["overlays"][0].opacity() == 1.0)

    # ----- 3 -----
    click("music")
    check("按喇叭：音樂靜音、輸出沒有音樂、疊加照舊", p.tracks_off == {"music"} and p.timeline_for_export()["music"] == []
          and len(p.timeline_for_export()["overlays"]) == 1)
    check("靜音：音樂的方塊淡掉", tv.track_items["music"][0].opacity() < 0.5)
    check("摘要寫靜音中", "靜音中" in p.track_label.text(), p.track_label.text())

    # ----- 4 -----
    win.apply_editor_theme("light")
    wait(40)
    light = designtokens.TOKENS["light"]
    check("淺色：關掉的圖示是淺色主題的強調色", near("music", light["accent"]) >= 5, near("music", light["accent"]))
    # 淺色底上細線的邊緣混得更淡：放寬到 90（淺色的強調色離次要字色 150 以上，還分得出來）
    check("淺色：開著的疊加是淺色主題的次要字色、不是強調色", near("overlays", light["text.secondary"], 90) >= 5
          and near("overlays", light["accent"], 90) == 0)

    # ----- 5 -----
    path = os.path.join(tmp, "專案.srtproj")
    check("（準備）存專案", p.save_project(path))
    click("music")
    check("（準備）打開了", p.tracks_off == set())
    check("（準備）開回專案", p.open_project(p.project_path) is not False)
    wait_until(lambda: p.media_duration() > 5.5)
    wait(50)
    check("開回來：音樂還是靜音、時間軸也是", p.tracks_off == {"music"} and tv.tracks_off == {"music"}
          and not p.project_changed(), (p.tracks_off, tv.tracks_off))
    p.open_video(other)
    wait_until(lambda: p.media_path == other)
    wait(100)
    check("換開另一支：全部打開", p.tracks_off == set() and tv.tracks_off == set())

    win.close()
    wait(50)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

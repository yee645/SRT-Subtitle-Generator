# -*- coding: utf-8 -*-
"""
剪輯器 E-11k2：疊加畫面在預覽上拖位置、拉角改大小。

灰色主片＋一張紅色圖片（0～4 秒、蓋滿）。
1. 沒選：不畫框。選了、播放頭在那段裡面：框畫在疊加畫面的位置、四個角有把手；位置選單提示講可以拖。
   播放頭移到那段外面：不畫。關掉「預覽畫面素材」：不畫。
2. 拉右下角往左上：變小、左上不動；拖的時候預覽的疊加畫面跟著變（量像素），素材的 rect 還沒改、復原也沒記；
   放開才寫回、狀態列講位置、位置選單變「自訂位置」、提示寫百分比。
3. 按住框裡面拖：搬位置、大小不變；拖到靠邊放開貼齊邊。按在框外：不接（不拖）。
4. Ctrl+Z 一步退回上一個位置；選預設位置（右上）照舊有用；選單上的「自訂位置」選了不改。
5. 真的輸出：成品裡紅色出現在拖好的位置（框裡紅、框外灰）。
6. 深淺色：框與把手跟著主題的強調色。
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
    from PySide6.QtCore import QEventLoop, QPointF, QTimer  # noqa: E402
    from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import player as player_mod  # noqa: E402
    from gui_qt import theme  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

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

    main = os.path.join(tmp, "主片.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x808080:s=320x180:r=25:d=6",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-c:v", "libx264", "-preset",
                    "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", main], check=True)
    red = os.path.join(tmp, "紅.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=320x180", "-frames:v", "1",
                    red], check=True)

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p._show_project_message = lambda *a: None
    errors = []
    p._show_track_error = errors.append
    h, tv = p.overlay_handles, p.timeline

    p.open_video(main)
    check("影片有畫面", wait_until(lambda: not p.video_item.nativeSize().isEmpty()))
    wait_until(lambda: p.media_duration() > 5.5)
    wait(100)
    check("加入紅色圖片（蓋滿）", p.add_track("overlays", red, at=0.0) and not errors, str(errors))
    if p.tracks["overlays"] and "duration" in p.tracks["overlays"][0]:
        pass
    p.player.setPosition(1000)
    p.refresh_overlays(1000)
    wait(50)

    # ----- 1 -----
    tv.select_track_item("overlays", -1, seek=False)
    wait(20)
    check("沒選：不畫框", not h.isVisible())
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)
    video = p._video_rect()
    check("選了、播放頭在裡面：畫框", h.isVisible())
    check("框在疊加畫面的位置（蓋滿＝整個影片）", abs(h.box().width() - video.width()) < 1
          and abs(h.box().x() - video.x()) < 1, (h.box(), video))
    check("位置選單提示講可以在預覽上拖", "預覽上直接拖" in p.position_combo.toolTip())
    p.player.setPosition(5000)
    p.refresh_overlays(5000)
    wait(20)
    check("播放頭在那段外面：不畫", not h.isVisible())
    p.player.setPosition(1000)
    p.refresh_overlays(1000)
    p.preview_box.setChecked(False)
    wait(20)
    check("關掉預覽畫面素材：不畫", not h.isVisible())
    p.preview_box.setChecked(True)
    p.refresh_overlays(1000)
    wait(20)
    check("打開：又畫", h.isVisible())

    def at(fx, fy):
        return QPointF(video.x() + fx * video.width(), video.y() + fy * video.height())

    class Ev:
        def __init__(self, pt):
            self._pos, self.accepted = QPointF(pt), None

        def pos(self):
            return self._pos

        def accept(self):
            self.accepted = True

        def ignore(self):
            self.accepted = False

    def scene_pixel(fx, fy):
        """預覽場景畫出來（影片、把手、直式框先藏起來，只看疊加畫面）那一點的顏色。"""
        hidden = [it for it in (p.video_clip, h, p.vertical_frame, p.subtitle_item) if it.isVisible()]
        for it in hidden:
            it.setVisible(False)
        img = QImage(int(p.scene.width()), int(p.scene.height()), QImage.Format_RGB32)
        img.fill(QColor(128, 128, 128))
        painter = QPainter(img)
        p.scene.render(painter, img.rect(), p.scene.sceneRect())
        painter.end()
        for it in hidden:
            it.setVisible(True)
        pt = at(fx, fy)
        return QColor(img.pixel(int(pt.x()), int(pt.y())))

    def is_red(c):
        return c.red() > 180 and c.green() < 80

    # ----- 2 -----
    undo_before = len(p.history.undo_stack) if hasattr(p.history, "undo_stack") else None
    press = Ev(at(1.0, 1.0))
    h.mousePressEvent(press)
    check("按右下角：接住", press.accepted is True and h._drag is not None and h._drag[0] == "br")
    h.mouseMoveEvent(Ev(at(0.5, 0.5)))
    wait(30)
    check("拖的時候：框變小、左上不動", h.rect == [0.0, 0.0, 0.5, 0.5], h.rect)
    check("拖的時候：素材的 rect 還沒改",
          (p.tracks["overlays"][0].get("rect") or [0, 0, 1, 1]) == [0.0, 0.0, 1.0, 1.0], p.tracks["overlays"][0])
    check("拖的時候：預覽的疊加畫面跟著變（左上紅、右下不是紅）",
          is_red(scene_pixel(0.2, 0.2)) and not is_red(scene_pixel(0.8, 0.8)),
          (scene_pixel(0.2, 0.2).name(), scene_pixel(0.8, 0.8).name()))
    h.mouseReleaseEvent(Ev(at(0.5, 0.5)))
    wait(30)
    check("放開：寫回 rect", p.tracks["overlays"][0].get("rect") == [0.0, 0.0, 0.5, 0.5], p.tracks["overlays"][0])
    check("放開：狀態列講位置", "自訂位置：左 0%、上 0%，大小 50% × 50%" in win.statusBar().currentMessage(),
          win.statusBar().currentMessage())
    check("位置選單：自訂位置、提示寫百分比", p.position_combo.currentData() == "custom"
          and p.position_combo.currentText() == player_mod.CUSTOM_POSITION_LABEL
          and "50% × 50%" in p.position_combo.toolTip(), (p.position_combo.currentText(), p.position_combo.toolTip()))

    # ----- 3 -----
    outside = Ev(at(0.8, 0.8))
    h.mousePressEvent(outside)
    check("按在框外：不接", outside.accepted is False and h._drag is None)
    h.mousePressEvent(Ev(at(0.25, 0.25)))
    h.mouseMoveEvent(Ev(at(0.5, 0.4)))
    check("搬：大小不變", h.rect[2:] == [0.5, 0.5] and abs(h.rect[0] - 0.25) < 1e-3, h.rect)
    h.mouseReleaseEvent(Ev(at(0.745, 0.745)))  # 右邊、下邊差 0.5% 到畫布邊：貼齊
    wait(30)
    check("搬到靠邊放開：貼齊右下", p.tracks["overlays"][0].get("rect") == [0.5, 0.5, 0.5, 0.5],
          p.tracks["overlays"][0].get("rect"))

    # ----- 4 -----
    p.undo()
    wait(30)
    check("Ctrl+Z 一步退回上一個位置", p.tracks["overlays"][0].get("rect") == [0.0, 0.0, 0.5, 0.5],
          p.tracks["overlays"][0].get("rect"))
    check("復原後框也回去", h.rect == [0.0, 0.0, 0.5, 0.5], h.rect)
    p.redo()
    wait(30)
    p.position_combo.setCurrentIndex(p.position_combo.findData("top_right"))
    wait(20)
    check("選預設位置（右上）照舊有用", p.tracks["overlays"][0].get("rect") == [0.62, 0.04, 0.34, 0.34])
    before = copy.deepcopy(p.tracks)
    p.position_combo.setCurrentIndex(p.position_combo.findData("custom"))
    wait(20)
    check("選單上選「自訂位置」：不改", p.tracks == before)
    p.undo()  # 回到拖好的右下
    wait(30)
    check("再復原：回到拖好的右下", p.tracks["overlays"][0].get("rect") == [0.5, 0.5, 0.5, 0.5],
          p.tracks["overlays"][0].get("rect"))

    # ----- 5 -----
    out = os.path.join(tmp, "成品.mp4")
    check("輸出多軌：開始", p.export_tracks(out) is True, str(errors))
    wait_until(lambda: not p.track_exporter.busy, 120000)
    wait(100)

    def out_pixel(fx, fy, t=1.0):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", out, "-frames:v", "1",
                              "-vf", f"crop=4:4:{int(320 * fx) - 2}:{int(180 * fy) - 2},scale=1:1,format=rgb24",
                              "-f", "rawvideo", "-"], capture_output=True).stdout
        return tuple(raw[:3])

    inside, outside_px = out_pixel(0.75, 0.75), out_pixel(0.25, 0.25)
    check("成品：拖好的右下是紅", len(inside) == 3 and inside[0] > 180 and inside[1] < 80, inside)
    check("成品：左上是主片的灰", len(outside_px) == 3 and 100 < outside_px[0] < 160 and abs(outside_px[0] - outside_px[1]) < 20,
          outside_px)

    # ----- 6 -----
    for name in ("dark", "light"):
        win.apply_editor_theme(name)
        wait(10)
        img = QImage(int(p.scene.width()), int(p.scene.height()), QImage.Format_RGB32)
        img.fill(QColor(128, 128, 128))
        painter = QPainter(img)
        h.paint(painter, None)
        painter.end()
        corner = h.box().topLeft()
        c = QColor(img.pixel(int(corner.x() + 2), int(corner.y() + 2)))
        accent = QColor(theme.tokens(name)["accent"])
        check(f"{name}：把手是這個主題的強調色", abs(c.red() - accent.red()) < 30 and abs(c.green() - accent.green()) < 30
              and abs(c.blue() - accent.blue()) < 30, (c.name(), accent.name()))

    win.close()
    wait(50)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

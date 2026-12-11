# -*- coding: utf-8 -*-
"""
剪輯器 E-13h2b2：專案畫面比例（屬性面板「專案」頁的〔畫面比例〕，gui_qt/player.py）。

1. 專案頁有這一格、功能地圖有；沒開影片不能選。
2. 選 9:16：畫布照比例（短邊跟原片一樣）、主片縮進畫布置中（上下黑邊）、外框露出整個畫布、字幕照畫布擺、
   疊加素材的框照畫布算；主片縮放放大後可以填滿畫布。
3. 輸出要重新合成；輸出的時間軸帶畫面比例；真的輸出是 180×320。
4. 存進專案、開專案還原；換片子回到照原片；照原片不寫。輸出中不能改。
5. 畫布虛線邊照主題。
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

if PySide6 is None:
    print("SKIP 這個環境沒有 PySide6")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import assemble, canvasaspect, project  # noqa: E402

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
            wait(20)
            waited += 20
        return cond()

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"

    main = os.path.join(tmp, "主片.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=320x180:r=10:d=4",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", main], check=True)
    other = os.path.join(tmp, "另一支.mp4")
    shutil.copy(main, other)

    def close(a, b, tol=1.5):
        return abs(a - b) <= tol

    # ----- 1 -----
    check("功能地圖有畫面比例", any(path == "player_panel.aspect_combo" for _l, path, _w in ed.FEATURE_MAP))
    check("選項：照原片、16:9、9:16、1:1、4:5", [p.aspect_combo.itemData(i) for i in range(p.aspect_combo.count())]
          == ["source", "16:9", "9:16", "1:1", "4:5"])
    check("沒開影片：不能選", not p.aspect_combo.isEnabled() and p.set_aspect("9:16") == "source")
    p.open_video(main)
    wait_until(lambda: p.media_duration() > 3 and not p.video_item.nativeSize().isEmpty())
    wait(200)
    check("開了影片：能選", p.aspect_combo.isEnabled())
    check("照原片：沒有畫布、外框跟影片一樣", p.canvas_size() is None and p._frame_rect() == p._video_rect())

    # ----- 2 -----
    p.set_cues([{"start": 0.0, "end": 3.0, "text": "字幕"}], "")
    p.aspect_combo.setCurrentIndex(p.aspect_combo.findData("9:16"))
    wait(100)
    check("選 9:16", p.aspect == "9:16" and p.canvas_size() == (180, 320), str(p.canvas_size()))
    frame, video = p._frame_rect(), p._video_rect()
    check("畫布是直的 9:16", close(frame.width() / frame.height(), 9 / 16, 0.01), str(frame))
    check("主片寬滿、上下置中", close(video.width(), frame.width()) and close(video.x(), frame.x())
          and close(video.center().y(), frame.center().y()) and video.height() < frame.height() * 0.5, str(video))
    check("外框露出整個畫布、補黑邊", p.video_clip.rect() == frame and p.video_clip.brush().style() == Qt.SolidPattern)
    sub = p.subtitle_item.sceneBoundingRect()
    check("字幕照畫布擺（在畫布下方，不在影片裡）", p.subtitle_item.isVisible() and frame.contains(sub.center())
          and sub.center().y() > video.bottom(), str((sub, video)))
    pic = os.path.join(tmp, "圖.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=64x64", "-frames:v", "1", pic],
                   check=True)
    p.player.setPosition(1000)
    wait(100)
    check("（準備）加一張疊加圖", p.add_track("overlays", pic, at=0.0))
    p.timeline.select_track_item("overlays", 0, seek=False)
    p.set_track_props(rect=assemble.position_rect("bottom_left"))
    p.refresh_overlays(1000)
    wait_until(lambda: bool(p.overlay_preview.items), 3000)
    bx, by, bw, bh = assemble.overlay_box(assemble.position_rect("bottom_left"), 180, 320)
    got = p.overlay_preview.items[0].rect() if p.overlay_preview.items else None
    sx = frame.width() / 180
    check("疊加素材的框照畫布算（左下角在畫布裡、不在影片裡）", got is not None
          and abs(got.x() - (frame.x() + bx * sx)) < 1.5 and abs(got.y() - (frame.y() + by * sx)) < 1.5
          and abs(got.width() - bw * sx) < 1.5 and got.bottom() > video.bottom(), f"{got} {frame}")
    check("（準備）加一段文字", p.add_text(at=0.5, text="標題"))
    p.tracks["texts"][-1]["place"] = "lower_left"
    p.refresh_texts(1.0)
    widget = p.text_items[0]
    box = widget.mapRectToScene(widget.text_rect())
    check("文字照畫布擺（左下字條：字的底邊在畫布高 80%）", widget.isVisible()
          and abs(box.bottom() - (frame.top() + 0.80 * frame.height())) < 3
          and abs(box.left() - (frame.left() + 0.06 * frame.width())) < 3, (box, frame))
    p.set_main_keys({"zoom": [{"t": 0.0, "v": 3.6}]}, force=True)
    p._apply_main_zoom(1.0)
    scaled = p.video_item.sceneTransform().mapRect(p.video_item.boundingRect())
    check("放大 3.6 倍：填滿畫布（外框裁掉多的）", scaled.height() >= frame.height() - 1, str((scaled, frame)))
    p.set_main_keys({}, force=True)

    # ----- 3 -----
    check("要重新合成", p.main_changed())
    check("輸出的時間軸帶畫面比例", p.timeline_for_export().get("aspect") == "9:16")
    out = os.path.join(tmp, "輸出.mp4")
    check("開始輸出", p.export_tracks(out))
    check("輸出中不能改", p.set_aspect("1:1") == "9:16" and p.aspect == "9:16")
    wait_until(lambda: not p.track_exporter.busy, 120000)
    size = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                           "-of", "csv=p=0", out], capture_output=True, text=True).stdout.strip()
    check("真的輸出是 180×320", size == "180,320", size)

    # ----- 4 -----
    check("專案狀態有畫面比例", p.project_state().get("aspect") == "9:16"
          and project.normalize_state(p.project_state())["aspect"] == "9:16")
    path = os.path.join(tmp, "專案.srtproj")
    check("存專案", p.save_project(path))
    p.open_video(other)
    wait_until(lambda: p.media_duration() > 3)
    check("換片子：回到照原片", p.aspect == "source" and p.aspect_combo.currentData() == "source"
          and "aspect" not in p.project_state())
    check("開專案：還原 9:16", p.open_project(path) and wait_until(lambda: p.aspect == "9:16")
          and p.aspect_combo.currentData() == "9:16")
    p.set_aspect("source")
    check("改回照原片：不寫、不用重新合成", "aspect" not in p.project_state() and not p.main_changed())

    # ----- 5 -----
    p.set_aspect("1:1")
    win.apply_editor_theme("light")
    wait(50)
    from gui_qt import theme  # noqa: E402
    check("畫布虛線邊照主題", p.video_clip.pen().color().name() == theme.tokens("light")["border"].lower()
          and p.video_clip.pen().style() == Qt.DashLine, p.video_clip.pen().color().name())
    p.set_aspect("source")
    check("照原片：沒有邊、沒有底", p.video_clip.pen().style() == Qt.NoPen and p.video_clip.brush().style() == Qt.NoBrush)

    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("專案畫面比例（E-13h2b2）介面測試全數通過。")

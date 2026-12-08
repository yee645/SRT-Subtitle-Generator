# -*- coding: utf-8 -*-
"""
剪輯器 E-13e2：疊加素材的畫面特效。

藍色主片、兩段紅色圖片蓋滿（0～3 秒、4～6 秒）。

1. 選疊加：屬性面板有「畫面特效」（標題＋控件），選音樂、沒選素材時不顯示。
2. 勾黑白：那一段記下來、預覽上的紅色圖片變灰、時間軸塊的提示與字寫「特效 黑白 100%」；可以復原、重做。
3. 改強度、全部拿掉；兩段疊加各自的；換選另一段，面板照那一段填。
4. 鎖住疊加軌：不能改。不合理的清單不收、講原因。
5. 多軌輸出：真的用 ffmpeg 輸出，疊加的紅變灰、主片的藍不變；存專案再開還在。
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
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtGui import QImage, QPainter  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import assemble, vfx  # noqa: E402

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

    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x0000ff:s=320x180:r=25:d=6",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", main], check=True)
    red = os.path.join(tmp, "red.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=320x180", "-frames:v", "1",
                    red], check=True)

    music = os.path.join(tmp, "music.m4a")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=660:duration=2", music],
                   check=True)

    ed.apply_initial_theme(app, "dark")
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
    tv = p.timeline
    fx = win.overlay_effects

    p.open_video(main)
    check("（準備）影片有畫面", wait_until(lambda: not p.video_item.nativeSize().isEmpty()))
    wait_until(lambda: p.media_duration() > 5.5)
    check("（準備）兩段紅色圖片（0～3 秒、4～6 秒；圖片預設 3 秒）", p.add_track("overlays", red, at=0.0)
          and p.add_track("overlays", red, at=4.0) and p.add_track("music", music, at=0.0) and not errors, str(errors))
    p.player.setPosition(1000)
    wait(50)

    def preview_pixel(ms=1000):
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

    def gray(c, tol=8):
        return max(c) - min(c) <= tol

    check("（準備）預覽上是紅色圖片", wait_until(lambda: preview_pixel()[0] > 200 and preview_pixel()[2] < 60, 8000),
          preview_pixel())

    # ----- 1 -----
    tv.select_track_item("overlays", 0, seek=False)
    wait(30)
    check("選疊加：屬性面板有「畫面特效」", fx.isVisible() and win.overlay_effects_title.isVisible()
          and ed.region(win, "inspector").isAncestorOf(fx))
    check("一開始都沒勾", not any(c.isChecked() for c in fx.checks.values()))
    tv.select_track_item("music", 0, seek=False)
    wait(20)
    check("選音樂：不顯示（音樂沒有畫面）", not fx.isVisible() and not win.overlay_effects_title.isVisible())
    tv.select_track_item("", -1, seek=False)
    wait(20)
    check("沒選素材：不顯示", not fx.isVisible())
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)

    # ----- 2 -----
    fx.checks["mono"].setChecked(True)
    check("勾黑白：那一段記下來、另一段不動", p.tracks["overlays"][0].get("effects") == [{"kind": "mono", "amount": 100}]
          and "effects" not in p.tracks["overlays"][1], p.tracks["overlays"])
    c = preview_pixel()
    check("預覽：紅色圖片變灰", gray(c) and c[0] < 140, c)
    tips = [it.toolTip() for it in tv.scene_.items() if "特效 黑白 100%" in (it.toolTip() or "")]
    check("時間軸塊的提示寫出特效", len(tips) == 1, tips)
    check("時間軸塊的字也寫", any("特效 黑白 100%" in getattr(it, "text", lambda: "")()
                               for it in tv.scene_.items() if hasattr(it, "text")))
    p.undo()
    wait(20)
    check("復原：拿掉、面板跟著、預覽回到紅", "effects" not in p.tracks["overlays"][0]
          and not fx.checks["mono"].isChecked() and preview_pixel()[0] > 200)
    p.redo()
    wait(20)
    check("重做：又回來", p.tracks["overlays"][0].get("effects") == [{"kind": "mono", "amount": 100}]
          and fx.checks["mono"].isChecked())

    # ----- 3 -----
    fx.spins["mono"].setValue(50)
    c = preview_pixel()
    check("強度 50：還留一點紅", p.tracks["overlays"][0]["effects"] == [{"kind": "mono", "amount": 50}]
          and c[0] > c[1] + 30 and c[0] < 230, c)
    tv.select_track_item("overlays", 1, seek=False)
    wait(20)
    check("換選第二段：面板照那一段（沒有特效）", not fx.checks["mono"].isChecked())
    fx.checks["vignette"].setChecked(True)
    check("第二段自己的", p.tracks["overlays"][1].get("effects") == [{"kind": "vignette", "amount": 50}]
          and p.tracks["overlays"][0]["effects"] == [{"kind": "mono", "amount": 50}])
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)
    check("選回第一段：面板照第一段", fx.checks["mono"].isChecked() and fx.spins["mono"].value() == 50
          and not fx.checks["vignette"].isChecked())
    fx.clear_btn.click()
    check("全部拿掉：那一段不寫 effects", "effects" not in p.tracks["overlays"][0])
    fx.checks["sepia"].setChecked(True)

    # ----- 4 -----
    p.set_tracks_locked(["overlays"])
    before = copy.deepcopy(p.tracks["overlays"][0])
    check("鎖住：不能改", p.set_overlay_effects(0, [{"kind": "blur"}]) == [{"kind": "sepia", "amount": 80}]
          and p.tracks["overlays"][0] == before)
    p.set_tracks_locked([])
    check("不合理的清單：不收、講原因", p.set_overlay_effects(0, [{"kind": "blur", "amount": 500}])
          == [{"kind": "sepia", "amount": 80}] and errors and "模糊" in errors[-1], errors)
    check("沒這一段：回傳空的", p.set_overlay_effects(9, [{"kind": "mono"}]) == [])
    p.set_overlay_effects(0, [{"kind": "mono"}])

    # ----- 5 -----
    out = os.path.join(tmp, "out.mp4")
    timeline = {"main": [p._main_clip()], "overlays": copy.deepcopy(p.tracks["overlays"]), "music": []}  # 只量畫面
    assemble.render(assemble.normalize(timeline), out)

    def frame_at(sec):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(sec), "-i", out, "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        i = (90 * 320 + 160) * 3
        return raw[i], raw[i + 1], raw[i + 2]

    first, second, between = frame_at(1.0), frame_at(5.0), frame_at(3.5)
    check("輸出：第一段的紅變灰", gray(first, 6) and first[0] < 140, first)
    check("輸出：第二段照樣紅（只有暈影，中間不變）", second[0] > 200 and second[2] < 60, second)
    check("輸出：中間沒有疊加的地方是主片的藍（沒被套到）", between[2] > 200 and between[0] < 60, between)
    path = os.path.join(tmp, "o.srtproj")
    p.save_project(path)
    p.open_project(path)
    wait_until(lambda: len(p.tracks["overlays"]) == 2 and len(p.tracks["music"]) == 1)
    check("存專案再開：兩段的特效都在", p.tracks["overlays"][0].get("effects") == [{"kind": "mono", "amount": 100}]
          and p.tracks["overlays"][1].get("effects") == [{"kind": "vignette", "amount": 50}], p.tracks["overlays"])
    check("每一種名稱都對得上", set(vfx.KINDS) == set(fx.checks))
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("疊加素材的畫面特效（E-13e2）測試全數通過。")

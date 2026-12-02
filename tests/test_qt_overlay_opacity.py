# -*- coding: utf-8 -*-
"""
剪輯器 E-12b：屬性面板調疊加畫面的不透明度。

1. 選了疊加畫面：屬性面板有「不透明度」數字框（10～100%），顯示這段的值；選音樂時不顯示。
2. 調成 50%：素材記 opacity 0.5、預覽上那段整個框變半透明（真的畫出來看像素：紅蓋在藍上變成紅藍各半；
   黑底與圖不能各淡一次——那樣藍只剩四分之一）。
3. 按住上下鍵一連串調整：只記一筆復原；Ctrl+Z 回到原本（沒有 opacity 這個鍵）。
4. 調回 100%：拿掉 opacity（跟沒調過的一樣）。
5. 真的輸出多軌：輸出的畫面也是半透明的那個顏色（跟預覽一致）。
6. 四頁籤的播放器也有同一個數字框（同一個元件）。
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
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtGui import QImage, QPainter  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import player as player_mod  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import assemble  # noqa: E402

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
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x0000ff:s=320x180:r=25:d=6",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-c:v", "libx264", "-preset",
                    "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", main], check=True)
    red = os.path.join(tmp, "紅.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=320x180", "-frames:v", "1",
                    red], check=True)
    music = os.path.join(tmp, "歌.m4a")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=660:duration=2", music],
                   check=True)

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
    spin, tv = p.opacity_spin, p.timeline

    p.open_video(main)
    check("（準備）影片有畫面", wait_until(lambda: not p.video_item.nativeSize().isEmpty()))
    wait_until(lambda: p.media_duration() > 5.5)
    check("（準備）加入紅色圖片（蓋滿）與一段音樂", p.add_track("overlays", red, at=0.0)
          and p.add_track("music", music, at=0.0) and not errors, str(errors))
    p.player.setPosition(1000)
    wait(50)

    # ----- 1 -----
    tv.select_track_item("overlays", 0, seek=False)
    wait(30)
    check("選了疊加：屬性面板有不透明度、在屬性面板裡", spin.isVisible()
          and win.inspector_panel.isAncestorOf(spin), (spin.isVisible(), spin.parent()))
    check("範圍 10～100%、提示講用途", (spin.minimum(), spin.maximum()) == (10, 100)
          and spin.toolTip() == player_mod.OPACITY_TIP and "半透明" in spin.toolTip())
    check("沒調過：顯示 100%", spin.value() == 100)
    tv.select_track_item("music", 0, seek=False)
    wait(20)
    check("選音樂：不顯示", not spin.isVisible())
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)

    def preview_pixel():
        """把預覽場景畫出來，取影片正中間的顏色。"""
        p.refresh_overlays(1000)
        wait(30)
        rect = p._video_rect()
        image = QImage(int(p.scene.width()), int(p.scene.height()), QImage.Format_RGB32)
        image.fill(0)
        painter = QPainter(image)
        p.scene.render(painter, image.rect(), p.scene.sceneRect())
        painter.end()
        c = image.pixelColor(int(rect.center().x()), int(rect.center().y()))
        return c.red(), c.green(), c.blue()

    check("（準備）預覽上看得到紅色圖片", wait_until(lambda: preview_pixel()[0] > 200 and preview_pixel()[2] < 60, 8000),
          preview_pixel())

    # ----- 2 -----
    spin.setValue(50)
    p.history.end_merge()
    wait(30)
    check("調成 50%：素材記 0.5", p.tracks["overlays"][0].get("opacity") == 0.5, p.tracks["overlays"][0])
    frames = p.overlay_preview.items
    check("預覽的框變半透明", frames and abs(frames[0].opacity() - 0.5) < 1e-6, [f.opacity() for f in frames])
    mid = preview_pixel()
    check("預覽畫出來是紅藍各半（整個框一起淡，不是黑底與圖各淡一次）", 100 <= mid[0] <= 155 and 100 <= mid[2] <= 155, mid)

    # ----- 3 -----
    spin.setFocus()
    for _ in range(4):
        QTest.keyClick(spin, Qt.Key_Down)
    QTest.keyClick(spin, Qt.Key_Return)
    wait(30)
    check("按住下鍵一連串：30%", p.tracks["overlays"][0].get("opacity") == 0.3, p.tracks["overlays"][0])
    p.undo()
    wait(30)
    check("一連串只算一筆：Ctrl+Z 回到 50%", p.tracks["overlays"][0].get("opacity") == 0.5 and spin.value() == 50,
          (p.tracks["overlays"][0], spin.value()))
    p.undo()
    wait(30)
    check("再 Ctrl+Z：回到沒調過（沒有 opacity）", "opacity" not in p.tracks["overlays"][0] and spin.value() == 100,
          p.tracks["overlays"][0])
    p.redo()
    wait(30)

    # ----- 4 -----
    spin.setValue(100)
    p.history.end_merge()
    wait(30)
    check("調回 100%：拿掉 opacity", "opacity" not in p.tracks["overlays"][0], p.tracks["overlays"][0])
    check("調回 100%：預覽不透明", abs(p.overlay_preview.items[0].opacity() - 1.0) < 1e-6)
    spin.setValue(50)
    p.history.end_merge()

    # ----- 5 -----
    out = os.path.join(tmp, "輸出.mp4")
    timeline = {"main": [{"path": main, "out": 6.0}], "overlays": copy.deepcopy(p.tracks["overlays"])}
    assemble.render(timeline, out)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1", "-i", out, "-frames:v", "1", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "pipe:1"], capture_output=True, check=True).stdout
    i = (90 * 320 + 160) * 3
    px = tuple(raw[i:i + 3])
    check("真的輸出：也是紅藍之間（跟預覽一致）", 80 <= px[0] <= 175 and 80 <= px[2] <= 175
          and abs(px[0] - mid[0]) < 40 and abs(px[2] - mid[2]) < 40, (px, mid))

    # ----- 6 -----
    check("四頁籤的播放器也有（同一個元件，屬性欄裡）", spin in p._prop_widgets["overlays"])
    check("對照表有這一項", any(path == "player_panel.opacity_spin" for _l, path, _w in ed.FEATURE_MAP))

    win.close()
    wait(50)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

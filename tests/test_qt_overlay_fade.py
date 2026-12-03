# -*- coding: utf-8 -*-
"""
剪輯器 E-12c：屬性面板調疊加畫面自己的淡入淡出。

1. 選了疊加畫面：屬性面板有「淡入」「淡出」兩個秒數框（0～MAX_FADE），顯示這段的值；選音樂時不顯示。
2. 淡入 1 秒：素材記 fade_in；預覽在開頭透明、淡入一半半透明（真的畫出來看像素：紅藍各半）、淡完不透明。
3. 淡出 1 秒：結束前一半時半透明。
4. 按住上下鍵一連串調整：只記一筆復原；調回 0 拿掉這個鍵。
5. 分割：前段留淡入、後段留淡出。
6. 真的輸出：淡入一半的顏色跟預覽一致。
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
    fin, fout, tv = p.fade_in_spin, p.fade_out_spin, p.timeline

    p.open_video(main)
    check("（準備）影片有畫面", wait_until(lambda: not p.video_item.nativeSize().isEmpty()))
    wait_until(lambda: p.media_duration() > 5.5)
    check("（準備）加入紅色圖片（蓋滿）與一段音樂", p.add_track("overlays", red, at=1.0)
          and p.add_track("music", music, at=0.0) and not errors, str(errors))
    p.player.setPosition(1000)
    wait(50)

    # ----- 1 -----
    tv.select_track_item("overlays", 0, seek=False)
    wait(30)
    item = p.tracks["overlays"][0]
    start, end = assemble.item_span("overlays", item, p.media_duration())
    check("（準備）圖片從 1 秒開始", start == 1.0 and end > 3.0, (start, end))
    check("選了疊加：屬性面板有淡入、淡出，在屬性面板裡", fin.isVisible() and fout.isVisible()
          and win.inspector_panel.isAncestorOf(fin) and win.inspector_panel.isAncestorOf(fout))
    check("範圍 0～MAX_FADE 秒、提示講用途", fin.maximum() == assemble.MAX_FADE and fin.minimum() == 0
          and fin.toolTip() == player_mod.FADE_TIPS["fade_in"] and "淡進來" in fin.toolTip()
          and "照比例縮短" in fout.toolTip())
    check("沒調過：顯示 0", fin.value() == 0 and fout.value() == 0)
    tv.select_track_item("music", 0, seek=False)
    wait(20)
    check("選音樂：不顯示", not fin.isVisible() and not fout.isVisible())
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)

    def preview_pixel(ms):
        """把預覽場景在第 ms 毫秒畫出來，取影片正中間的顏色。"""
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

    check("（準備）沒淡入時一開始就是紅的", wait_until(lambda: preview_pixel(1000)[0] > 200, 8000), preview_pixel(1000))

    # ----- 2 -----
    fin.setValue(1.0)
    p.history.end_merge()
    wait(30)
    check("淡入 1 秒：素材記 fade_in", p.tracks["overlays"][0].get("fade_in") == 1.0, p.tracks["overlays"][0])
    first = preview_pixel(1000)
    mid = preview_pixel(1500)
    done = preview_pixel(2500)
    check("預覽：開頭還是藍的（透明）", first[2] > 200 and first[0] < 60, first)
    check("預覽：淡入一半是紅藍各半", 100 <= mid[0] <= 155 and 100 <= mid[2] <= 155, mid)
    check("預覽：淡完是紅的", done[0] > 200 and done[2] < 60, done)

    # ----- 3 -----
    fout.setValue(1.0)
    p.history.end_merge()
    wait(30)
    out_mid = preview_pixel(int((end - 0.5) * 1000))
    check("淡出 1 秒：結束前一半時紅藍各半", p.tracks["overlays"][0].get("fade_out") == 1.0
          and 100 <= out_mid[0] <= 155 and 100 <= out_mid[2] <= 155, (p.tracks["overlays"][0], out_mid))

    # ----- 4 -----
    fin.setFocus()
    for _ in range(3):
        QTest.keyClick(fin, Qt.Key_Up)
    QTest.keyClick(fin, Qt.Key_Return)
    wait(30)
    check("按住上鍵一連串：1.3 秒", p.tracks["overlays"][0].get("fade_in") == 1.3, p.tracks["overlays"][0])
    p.undo()
    wait(30)
    check("一連串只算一筆：Ctrl+Z 回到 1 秒", p.tracks["overlays"][0].get("fade_in") == 1.0 and fin.value() == 1.0,
          (p.tracks["overlays"][0], fin.value()))
    p.redo()
    wait(30)
    fout.setValue(0.0)
    p.history.end_merge()
    wait(30)
    check("調回 0：拿掉 fade_out", "fade_out" not in p.tracks["overlays"][0], p.tracks["overlays"][0])
    fout.setValue(1.0)
    p.history.end_merge()
    fin.setValue(1.0)
    p.history.end_merge()

    # ----- 5 -----
    out = os.path.join(tmp, "輸出.mp4")
    timeline = {"main": [{"path": main, "out": 6.0}], "overlays": copy.deepcopy(p.tracks["overlays"])}
    assemble.render(timeline, out)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1.5", "-i", out, "-frames:v", "1", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "pipe:1"], capture_output=True, check=True).stdout
    i = (90 * 320 + 160) * 3
    px = tuple(raw[i:i + 3])
    check("真的輸出：淡入一半也是紅藍各半（跟預覽一致）", abs(px[0] - mid[0]) < 40 and abs(px[2] - mid[2]) < 40,
          (px, mid))

    # ----- 6 -----
    p.player.setPosition(2000)
    wait_until(lambda: abs(p.player.position() - 2000) < 50, 5000)
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)
    check("（準備）在 2 秒分割", p.split_track_at_playhead())
    wait(30)
    ov = p.tracks["overlays"]
    check("分割：前段留淡入、後段留淡出", len(ov) == 2 and ov[0].get("fade_in") == 1.0
          and "fade_out" not in ov[0] and ov[1].get("fade_out") == 1.0 and "fade_in" not in ov[1], ov)
    check("對照表有這一項", any(path == "player_panel.fade_in_spin" for _l, path, _w in ed.FEATURE_MAP))

    win.close()
    wait(50)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

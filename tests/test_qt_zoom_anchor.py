# -*- coding: utf-8 -*-
"""
剪輯器 E-13g7：主片縮放的中心可以選（屬性面板「專案」頁〔往哪裡放大〕）。

1. 專案頁有這一格、功能地圖有；沒開影片不能選。
2. 往左上放大 2 倍：預覽裡左上角那一點不動、影片往右下長；往中間放大：中心不動。
3. 輸出的時間軸、切片籃一段都帶縮放中心；中間不寫。
4. 存進專案、開專案還原；換片子回到中間；輸出中不能改。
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
    check("功能地圖有縮放中心", any(path == "player_panel.zoom_anchor_combo" for _l, path, _w in ed.FEATURE_MAP))
    check("九個選項", p.zoom_anchor_combo.count() == 9 and p.zoom_anchor_combo.itemText(1) == "往左上放大")
    check("沒開影片：不能選", not p.zoom_anchor_combo.isEnabled() and p.set_zoom_anchor("top_left") == "center")
    p.open_video(main)
    wait_until(lambda: p.media_duration() > 3 and not p.video_item.nativeSize().isEmpty())
    wait(200)
    check("開了影片：能選", p.zoom_anchor_combo.isEnabled())

    # ----- 2 -----
    p.set_main_keys({"zoom": [{"t": 0.0, "v": 2.0, "ease": "linear"}]})
    p.player.setPosition(1000)
    wait(100)
    frame = p._frame_rect()

    def shown():
        p._apply_main_zoom(1.0)
        return p.video_item.sceneTransform().mapRect(p.video_item.boundingRect())

    mid_rect = shown()
    check("往中間放大：中心不動、兩倍大", close(mid_rect.center().x(), frame.center().x())
          and close(mid_rect.center().y(), frame.center().y()) and close(mid_rect.width(), frame.width() * 2, 3),
          str((mid_rect, frame)))
    p.zoom_anchor_combo.setCurrentIndex(p.zoom_anchor_combo.findData("top_left"))
    wait(50)
    tl_rect = shown()
    check("往左上放大：左上角不動、往右下長", p.main_zoom_anchor == "top_left" and close(tl_rect.left(), frame.left())
          and close(tl_rect.top(), frame.top()) and close(tl_rect.right(), frame.left() + frame.width() * 2, 3),
          str((tl_rect, frame)))
    p.set_zoom_anchor("bottom_right")
    br_rect = shown()
    check("往右下放大：右下角不動", close(br_rect.right(), frame.right()) and close(br_rect.bottom(), frame.bottom()),
          str((br_rect, frame)))

    # ----- 3 -----
    clip = p.timeline_for_export()["main"][0]
    check("輸出的時間軸帶縮放中心", clip.get("zoom_anchor") == "bottom_right", str(clip))
    piece = p._with_main_volume({"main": [{"path": main, "in": 1.0, "out": 2.0}]})["main"][0]
    check("切片籃一段也帶", piece.get("zoom_anchor") == "bottom_right", str(piece))
    p.set_zoom_anchor("center")
    check("中間不寫", "zoom_anchor" not in p.timeline_for_export()["main"][0] and "zoom_anchor" not in p.project_state())
    check("不認得的不改", p.set_zoom_anchor("上面一點") == "center")

    # ----- 4 -----
    p.set_zoom_anchor("left")
    check("專案狀態有縮放中心", p.project_state().get("zoom_anchor") == "left")
    path = os.path.join(tmp, "專案.srtproj")
    check("存專案", p.save_project(path))
    p.open_video(other)
    wait_until(lambda: p.media_duration() > 3)
    check("換片子：回到中間", p.main_zoom_anchor == "center" and p.zoom_anchor_combo.currentData() == "center")
    check("開專案：還原往左邊", p.open_project(path) and wait_until(lambda: p.main_zoom_anchor == "left")
          and p.zoom_anchor_combo.currentData() == "left")
    p.track_exporter.busy = True
    check("輸出中不能改", p.set_zoom_anchor("top") == "left")
    p.track_exporter.busy = False

    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("縮放中心（E-13g7）介面測試全數通過。")

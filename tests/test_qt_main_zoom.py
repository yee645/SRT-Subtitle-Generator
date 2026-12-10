# -*- coding: utf-8 -*-
"""
剪輯器 E-13g4b2：主片縮放的關鍵影格（屬性面板「主片段」→「縮放」：縮放框、〔◆ 縮放〕、◀ ▶、緩入緩出、全部拿掉）。

灰色主片（中間一個白方塊，6 秒）。
1. 沒開影片不能改；開了之後專案頁看得到、能改。
2. 1 秒按〔◆ 縮放〕：用現在的倍數打一個；畫面軌一個小菱形。
3. 3 秒改縮放框＝在 3 秒打一個；預覽以中心放大（外框不變）；2 秒時框與預覽是中間的值。
4. 輸出（主片帶關鍵影格、走多軌）、切片籃（只取那一截）、專案存進去。
5. ◀ ▶、緩入緩出、再按 ◆ 拿掉、全部拿掉（預覽回原本大小）。
6. 開專案回來；換片子清掉。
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
    from subtitle import assemble as assemble_mod  # noqa: E402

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
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=0x808080:s=320x180:r=25:d=6,drawbox=x=150:y=80:w=20:h=20:c=white:t=fill",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", main], check=True)
    other = os.path.join(tmp, "另一支.mp4")
    shutil.copy(main, other)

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
    bar, spin = p.main_keys_box, p.main_zoom_spin

    check("沒開影片：縮放不能改", not spin.isEnabled() and not bar.isEnabled())
    p.open_video(main)
    check("影片有畫面", wait_until(lambda: not p.video_item.nativeSize().isEmpty()))
    wait_until(lambda: p.media_duration() > 5.5)
    wait(100)

    def seek(sec):
        ms = int(round(sec * 1000))
        p.player.setPosition(ms)
        p.timeline.set_position(ms)
        p.refresh_overlays(ms)
        wait(30)

    def video_box():
        return p.video_item.mapRectToScene(p.video_item.boundingRect())

    # ----- 1 -----
    check("專案頁：縮放框與〔◆ 縮放〕看得到、能改", spin.isVisible() and bar.isVisible() and spin.isEnabled()
          and bar.buttons["zoom"].isEnabled() and spin.value() == 100 and "還沒有關鍵影格" in bar.label.text())
    check("功能地圖登記", any(t[1] == "player_panel.main_keys_box" for t in ed.FEATURE_MAP))
    base = video_box()
    clip_rect = p.video_clip.rect()

    # ----- 2 -----
    seek(1.0)
    bar.buttons["zoom"].click()
    check("打縮放：值＝現在的（1 倍）", p.main_keys == {"zoom": [{"t": 1.0, "v": 1.0, "ease": "linear"}]}, str(p.main_keys))
    check("◆ 亮起來、畫面軌一個小菱形（在 1 秒）", bar.buttons["zoom"].isChecked()
          and tv.main_key_marks() == [1.0 * tv.px_per_sec], str(tv.main_key_marks()))
    check("狀態列講", "在 1.00 秒打了縮放的關鍵影格" in win.statusBar().currentMessage(), win.statusBar().currentMessage())

    # ----- 3 -----
    seek(3.0)
    spin.setValue(200)
    check("改縮放框＝在這一刻打", [(k["t"], k["v"]) for k in p.main_keys["zoom"]] == [(1.0, 1.0), (3.0, 2.0)], str(p.main_keys))
    box = video_box()
    check("預覽：放大兩倍、中心不動、外框照樣只露出畫面",
          abs(box.width() - 2 * base.width()) < 1 and abs(box.center().x() - base.center().x()) < 1
          and abs(box.center().y() - base.center().y()) < 1 and p.video_clip.rect() == clip_rect,
          str((box, base)))
    seek(2.0)
    check("播放頭移動：框顯示這一刻的倍數、預覽跟著", spin.value() == 150 and abs(p.preview_zoom - 1.5) < 1e-6
          and abs(video_box().width() - 1.5 * base.width()) < 1, str((spin.value(), p.preview_zoom)))
    check("說明", "縮放 2 個關鍵影格" in bar.label.text(), bar.label.text())
    check("兩個小菱形", len(tv.main_key_marks()) == 2)

    # ----- 4 -----
    clip = p._main_clip()
    check("輸出：主片帶上關鍵影格、要走多軌", clip.get("keys") == p.main_keys and p.main_changed())
    basket = p._with_main_volume({"main": [{"path": main, "in": 2.0, "out": 4.0}], "overlays": [], "music": []})
    check("切片籃：只取那一截（從 1.5 倍推到 2 倍）", basket["main"][0].get("keys") == {"zoom": [
        {"t": 0.0, "v": 1.5, "ease": "linear"}, {"t": 1.0, "v": 2.0, "ease": "linear"}]}, str(basket["main"][0].get("keys")))
    state = p.project_state()
    check("專案：存進去", state.get("keys") == p.main_keys)
    path = os.path.join(tmp, "z.srtproj")
    check("存專案", p.save_project(path))

    # ----- 5 -----
    check("◀ 跳到 1 秒", abs(p.jump_main_key(-1) - 1.0) < 1e-6 and spin.value() == 100)
    bar.ease_box.setChecked(True)
    check("緩入緩出", p.main_keys["zoom"][0]["ease"] == "ease")
    check("▶ 跳到 3 秒", abs(p.jump_main_key(1) - 3.0) < 1e-6 and spin.value() == 200)
    bar.buttons["zoom"].click()
    check("再按 ◆：拿掉", len(p.main_keys["zoom"]) == 1 and len(tv.main_key_marks()) == 1)
    bar.clear_btn.click()
    check("全部拿掉：預覽回到原本大小", p.main_keys == {} and tv.main_key_marks() == []
          and abs(video_box().width() - base.width()) < 1 and not p.main_changed())

    # ----- 6 -----
    check("開專案：關鍵影格回來", p.open_project(path) and wait_until(lambda: p.main_keys.get("zoom"))
          and len(p.main_keys["zoom"]) == 2 and p.main_keys["zoom"][1]["v"] == 2.0, str(p.main_keys))
    check("開專案：小菱形也回來", wait_until(lambda: len(tv.main_key_marks()) == 2))
    p.open_video(other)
    wait_until(lambda: p.media_duration() > 5.5)
    check("換片子：關鍵影格清掉", p.main_keys == {} and tv.main_key_marks() == [] and spin.value() == 100)
    check("沒有錯誤訊息", not errors, str(errors))

    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("主片縮放關鍵影格（E-13g4b2）介面測試全數通過。")

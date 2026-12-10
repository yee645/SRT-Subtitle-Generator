# -*- coding: utf-8 -*-
"""
剪輯器 E-13g2：疊加的關鍵影格（屬性面板〔◆ 位置〕〔◆ 不透明度〕、◀ ▶、緩入緩出、全部拿掉；預覽、時間軸小菱形）。

灰色主片＋一張紅色圖片（0～3 秒，右上小畫面）。
1. 屬性面板有「關鍵影格」一塊；四頁籤版面沒有（不會跳出一個沒有家的視窗）。
2. 播放頭在 1 秒按〔◆ 位置〕：打 x、y 各一個（值＝現在的位置）、◆ 亮起來；時間軸塊上一個小菱形。
3. 移到 3 秒、在預覽上拖框：在 3 秒打位置關鍵影格（不是改 rect）；預覽與把手照補間（2 秒在中間）。
4. ◀ ▶ 跳；〔緩入緩出〕改這一格；再按〔◆ 位置〕拿掉這一格；Ctrl+Z 一步退回。
5. 〔◆ 不透明度〕：打了之後改不透明度框＝改這一刻的；播放頭移動時框跟著顯示那一刻的值。
6. 選預設位置：拿掉位置的關鍵影格；〔全部拿掉〕；播放頭不在素材裡不打。
7. 真的輸出：紅框照關鍵影格移動。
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

    p.player.setPosition(1000)
    p.refresh_overlays(1000)
    wait(50)
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)
    p.position_combo.setCurrentIndex(p.position_combo.findData("top_right"))
    item = lambda: p.tracks["overlays"][0]  # noqa: E731

    def seek(sec):
        ms = int(round(sec * 1000))
        p.player.setPosition(ms)
        p.timeline.set_position(ms)
        p.refresh_overlays(ms)
        wait(30)

    def diamonds():
        return sum(1 for it in tv.scene_.items() if it.data(0) == "keyframe")

    # ----- 1 -----
    check("屬性面板有關鍵影格", p.overlay_keys_box.isVisible() and win.overlay_keys_title.isVisible()
          and "還沒有關鍵影格" in p.key_label.text(), p.key_label.text())
    check("沒有關鍵影格：◀ ▶、全部拿掉、緩入緩出不能按", not p.key_prev_btn.isEnabled() and not p.key_next_btn.isEnabled()
          and not p.key_clear_btn.isEnabled() and not p.key_ease_box.isEnabled())
    check("功能地圖登記", any(t[1] == "player_panel.overlay_keys_box" for t in ed.FEATURE_MAP))

    # ----- 2 -----
    seek(1.0)
    rect0 = list(item()["rect"])
    p.key_pos_btn.click()
    keys = item().get("keys", {})
    check("打位置：x、y 各一個（值＝現在的位置）", keys.get("x") == [{"t": 1.0, "v": rect0[0], "ease": "linear"}]
          and keys.get("y") == [{"t": 1.0, "v": rect0[1], "ease": "linear"}], str(keys))
    check("◆ 亮起來、說明寫幾個", p.key_pos_btn.isChecked() and "位置 1 個關鍵影格" in p.key_label.text(), p.key_label.text())
    check("時間軸塊上一個小菱形", diamonds() == 1, str(diamonds()))
    check("狀態列講", "打了位置的關鍵影格" in win.statusBar().currentMessage(), win.statusBar().currentMessage())

    # ----- 3 -----
    seek(3.0)
    check("移到 3 秒：◆ 暗下去", not p.key_pos_btn.isChecked())
    p._on_overlay_rect([0.04, 0.5, 0.34, 0.34])
    keys = item().get("keys", {})
    check("拖框：在 3 秒打位置關鍵影格", [k["t"] for k in keys.get("x", [])] == [1.0, 3.0]
          and keys["x"][1]["v"] == 0.04 and keys["y"][1]["v"] == 0.5, str(keys))
    check("rect 的位置不變（大小照拖的）", item()["rect"][:2] == rect0[:2] and item()["rect"][2:] == [0.34, 0.34], str(item()["rect"]))
    check("兩個小菱形", diamonds() == 2)
    seek(2.0)
    mid = assemble_mod.overlay_rect_at(item(), 2.0, p.media_duration())
    check("2 秒：預覽照補間在中間", abs(mid[0] - (rect0[0] + 0.04) / 2) < 1e-3, str(mid))
    video = p._video_rect()
    check("把手跟著補間的位置", abs(h.box().x() - (video.x() + mid[0] * video.width())) < 3, (h.box(), mid))

    # ----- 4 -----
    seek(2.0)
    check("◀ 跳到 1 秒", abs(p.jump_overlay_key(-1) - 1.0) < 1e-6 and abs(p.player.position() - 1000) < 5)
    check("▶ 跳到 3 秒", abs(p.jump_overlay_key(1) - 3.0) < 1e-6)
    check("最後一個之後沒有下一個", p.jump_overlay_key(1) is None and not p.key_next_btn.isEnabled()
          and p.key_prev_btn.isEnabled())
    p.jump_overlay_key(-1)
    p.key_ease_box.setChecked(True)
    check("緩入緩出：改這一格（x、y 都改）", item()["keys"]["x"][0]["ease"] == "ease" and item()["keys"]["y"][0]["ease"] == "ease")
    seek(3.0)
    p.key_pos_btn.click()
    check("再按 ◆：拿掉這一格", [k["t"] for k in item()["keys"]["x"]] == [1.0] and diamonds() == 1, str(item().get("keys")))
    p.undo()
    check("Ctrl+Z：回來", [k["t"] for k in item()["keys"]["x"]] == [1.0, 3.0], str(item().get("keys")))

    # ----- 5 -----
    seek(1.0)
    p.key_opacity_btn.click()
    check("打不透明度：值＝現在的（100%）", item()["keys"].get("opacity") == [{"t": 1.0, "v": 1.0, "ease": "linear"}])
    seek(3.0)
    p.opacity_spin.setValue(40)
    p.history.end_merge()
    check("改不透明度框＝打這一刻的", [(k["t"], k["v"]) for k in item()["keys"]["opacity"]] == [(1.0, 1.0), (3.0, 0.4)]
          and "opacity" not in item(), str(item()))
    seek(2.0)
    check("播放頭移動：框跟著顯示那一刻的值", p.opacity_spin.value() == 70, str(p.opacity_spin.value()))
    check("說明寫兩種", "位置 2 個" in p.key_label.text() and "不透明度 2 個" in p.key_label.text(), p.key_label.text())

    # ----- 6 -----
    p.position_combo.setCurrentIndex(p.position_combo.findData("bottom_left"))
    check("選預設位置：拿掉位置的關鍵影格、不透明度的留著", "x" not in item()["keys"] and "y" not in item()["keys"]
          and item()["keys"].get("opacity") and item()["rect"] == assemble_mod.position_rect("bottom_left"), str(item()))
    p.key_clear_btn.click()
    check("全部拿掉", "keys" not in item() and diamonds() == 0)
    seek(5.0)
    before = copy.deepcopy(item())
    check("播放頭不在素材裡：不打、講原因", not p.toggle_overlay_key("position") and item() == before
          and "播放頭要在這段素材裡面" in win.statusBar().currentMessage())

    # ----- 6b：大小（E-13g4a）-----
    p.position_combo.setCurrentIndex(p.position_combo.findData("top_right"))
    p.clear_keys()
    base = list(item()["rect"])
    seek(0.5)
    p.overlay_keys_box.buttons["size"].click()
    check("打大小：1 倍", item().get("keys") == {"scale": [{"t": 0.5, "v": 1.0, "ease": "linear"}]}, str(item().get("keys")))
    seek(2.5)
    cx, cy = base[0] + base[2] / 2, base[1] + base[3] / 2
    p._on_overlay_rect([cx - base[2] * 0.75, cy - base[3] * 0.75, base[2] * 1.5, base[3] * 1.5])
    sk = item()["keys"]["scale"]
    check("拉角：在這一刻打大小（1.5 倍）、框本來的大小與位置不變", len(sk) == 2 and abs(sk[1]["v"] - 1.5) < 0.02
          and item()["rect"] == base and "x" not in item()["keys"], str(item()))
    check("狀態列講大小", "打了大小的關鍵影格" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    seek(2.0)
    p._on_overlay_rect([cx - base[2] * 1.5, cy - base[3] * 1.5, base[2] * 3, base[3] * 3])
    check("拉到比畫面還大：照拉的大小（3 倍、不被夾小）", abs(item()["keys"]["scale"][1]["v"] - 3.0) < 0.02
          and item()["rect"] == base, str(item()))
    p.undo()
    seek(1.5)
    r = assemble_mod.overlay_rect_at(item(), 1.5, p.media_duration())
    check("1.5 秒：以中心放大到一半（1.25 倍）", abs(r[2] - base[2] * 1.25) < 0.01 and abs(r[0] + r[2] / 2 - cx) < 1e-3, str(r))
    video = p._video_rect()
    check("把手跟著放大後的框", abs(h.box().width() - r[2] * video.width()) < 3, (h.box(), r))
    check("說明寫大小", "大小 2 個關鍵影格" in p.key_label.text(), p.key_label.text())
    seek(0.5)
    p.key_pos_btn.click()
    seek(2.5)
    p._on_overlay_rect([0.1 - base[2] * 0.25, 0.3 - base[3] * 0.25, base[2] * 1.5, base[3] * 1.5])
    check("大小、位置都打了：拖＝兩個都打在這一刻（位置是放大前的框）", abs(item()["keys"]["x"][-1]["v"] - 0.1) < 0.002
          and abs(item()["keys"]["y"][-1]["v"] - 0.3) < 0.002 and abs(item()["keys"]["scale"][-1]["v"] - 1.5) < 0.02,
          str(item()["keys"]))
    p.clear_keys()

    # ----- 1b：四頁籤 -----
    four = player_mod.PlayerPanel(config=copy.deepcopy(config.DEFAULT_CONFIG))
    if four is not None:
        four.show()
        wait(50)
        check("四頁籤：關鍵影格那塊不在畫面上（沒有家）", four.overlay_keys_box.parent() is None
              and not four.overlay_keys_box.isVisible())
        four.close()

    # ----- 7 -----
    seek(0.5)
    p.position_combo.setCurrentIndex(p.position_combo.findData("top_left"))
    p.key_pos_btn.click()
    seek(2.5)
    p._on_overlay_rect([0.62, 0.04, 0.34, 0.34])
    out = os.path.join(tmp, "out.mp4")
    timeline = p.tracks_timeline() if hasattr(p, "tracks_timeline") else None
    if timeline is None:
        timeline = {"main": [{"path": main, "out": p.media_duration()}], "overlays": copy.deepcopy(p.tracks["overlays"])}
    assemble_mod.render(timeline, out)

    def red_left(t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", out, "-frames:v", "1",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], capture_output=True, check=True).stdout
        y = 30
        return next((x for x in range(320) if raw[(y * 320 + x) * 3] > 180 and raw[(y * 320 + x) * 3 + 1] < 80), -1)
    got = [red_left(t) for t in (0.7, 1.5, 2.8)]
    want = [int(round(320 * assemble_mod.overlay_rect_at(p.tracks["overlays"][0], t, p.media_duration())[0]))
            for t in (0.7, 1.5, 2.8)]
    check("真的輸出：紅框照關鍵影格移動（跟預覽一樣，差 6 像素內）", all(abs(a - b) <= 6 for a, b in zip(got, want))
          and got[0] < got[1] < got[2], str((got, want)))

    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("疊加關鍵影格（E-13g2）介面測試全數通過。")

# -*- coding: utf-8 -*-
"""
剪輯器 E-13g3：音樂的音量關鍵影格（屬性面板〔◆ 音量〕、◀ ▶、緩入緩出、全部拿掉；時間軸小菱形）。

灰色主片＋一段 440 Hz 音樂（1～5 秒）。
1. 選音樂：屬性面板有「關鍵影格」（音樂那一塊；疊加那一塊藏起來）。
2. 播放頭 2 秒按〔◆ 音量〕：用現在的音量打一個；時間軸音樂塊上一個小菱形。
3. 4 秒改音量框＝在 4 秒打一個；3 秒時音量框顯示中間的值；塊上寫「音量關鍵影格 2 個」。
4. ◀ ▶、緩入緩出、再按 ◆ 拿掉、Ctrl+Z、全部拿掉；沒有關鍵影格時改音量框照舊改固定的。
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
    tone = os.path.join(tmp, "tone.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=4", tone], check=True)
    check("加入音樂", p.add_track("music", tone, at=1.0) and not errors, str(errors))
    item = lambda: p.tracks["music"][0]  # noqa: E731

    def seek(sec):
        ms = int(round(sec * 1000))
        p.player.setPosition(ms)
        p.timeline.set_position(ms)
        p.refresh_overlays(ms)
        wait(30)

    def diamonds():
        return sum(1 for it in tv.scene_.items() if it.data(0) == "keyframe")

    def block_tip():
        return next((it.toolTip() for it in tv.scene_.items() if it.toolTip().startswith("音樂")), "")

    # ----- 1 -----
    tv.select_track_item("music", 0, seek=False)
    wait(20)
    check("選音樂：音樂的關鍵影格那塊看得到、疊加那塊藏起來", p.music_keys_box.isVisible() and win.music_keys_title.isVisible()
          and not p.overlay_keys_box.isVisible() and "還沒有關鍵影格" in p.music_keys_box.label.text())
    check("功能地圖登記", any(t[1] == "player_panel.music_keys_box" for t in ed.FEATURE_MAP))
    vol0 = float(item()["volume"])

    # ----- 2 -----
    seek(2.0)
    p.music_keys_box.buttons["volume"].click()
    check("打音量：值＝現在的", item().get("keys") == {"volume": [{"t": 1.0, "v": vol0, "ease": "linear"}]}, str(item().get("keys")))
    check("◆ 亮起來、一個小菱形", p.music_keys_box.buttons["volume"].isChecked() and diamonds() == 1)
    check("狀態列講（時間是時間軸上的）", "在 2.00 秒打了音量的關鍵影格" in win.statusBar().currentMessage(),
          win.statusBar().currentMessage())

    # ----- 3 -----
    seek(4.0)
    p.volume_spin.setValue(100)
    p.history.end_merge()
    check("改音量框＝在這一刻打", [(k["t"], k["v"]) for k in item()["keys"]["volume"]] == [(1.0, vol0), (3.0, 1.0)]
          and float(item()["volume"]) == vol0, str(item()))
    seek(3.0)
    check("播放頭移動：音量框顯示這一刻的值", p.volume_spin.value() == int(round((vol0 + 1.0) / 2 * 100)), str(p.volume_spin.value()))
    tv.select_track_item("music", -1, seek=False)
    p.volume_spin.blockSignals(True)
    p.volume_spin.setValue(5)
    p.volume_spin.blockSignals(False)
    tv.select_track_item("music", 0, seek=False)
    wait(20)
    check("重新選這段：音量框一選就是這一刻的值", p.volume_spin.value() == int(round((vol0 + 1.0) / 2 * 100)), str(p.volume_spin.value()))
    check("塊上寫音量關鍵影格", "音量關鍵影格 2 個" in block_tip() and diamonds() == 2, block_tip())
    check("說明", "音量 2 個關鍵影格" in p.music_keys_box.label.text(), p.music_keys_box.label.text())

    # ----- 4 -----
    check("◀ 跳到 2 秒", abs(p.jump_key(-1) - 2.0) < 1e-6)
    p.music_keys_box.ease_box.setChecked(True)
    check("緩入緩出", item()["keys"]["volume"][0]["ease"] == "ease")
    check("▶ 跳到 4 秒", abs(p.jump_key(1) - 4.0) < 1e-6)
    p.music_keys_box.buttons["volume"].click()
    check("再按 ◆：拿掉", len(item()["keys"]["volume"]) == 1 and diamonds() == 1)
    p.undo()
    check("Ctrl+Z：回來", len(item()["keys"]["volume"]) == 2)
    p.music_keys_box.clear_btn.click()
    check("全部拿掉", "keys" not in item() and diamonds() == 0)
    p.volume_spin.setValue(60)
    p.history.end_merge()
    check("沒有關鍵影格：音量框改固定的", float(item()["volume"]) == 0.6 and "keys" not in item())

    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("音樂音量關鍵影格（E-13g3）介面測試全數通過。")

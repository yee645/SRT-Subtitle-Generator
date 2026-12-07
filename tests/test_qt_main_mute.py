# -*- coding: utf-8 -*-
"""
剪輯器 E-12l：主片靜音（剪映的「關閉原聲」；屬性面板「主片音量」右邊的喇叭）。

1. 還沒開影片：停用。開了：在主片音量右邊、同一列、整顆看得到；只有圖示、提示講會怎樣。
2. 按下去：靜音、播放器不出聲、「聲音」列的波形淡掉、圖示換成打叉的喇叭（強調色）、提示換成怎麼打開；
   主片音量照舊記著；專案有變更、不記復原；〔輸出多軌…〕可以按；多軌與切片籃的時間軸主片音量是 0。
3. 靜音中調音量：播放器照舊不出聲；打開：回到調的音量。
4. 真的照剪點輸出：靜音的那支沒有聲音、畫面照舊。
5. 存專案再開回來：還是靜音、音量也對；換開另一支影片：打開。
6. 兩套主題的圖示顏色；四頁籤也有這顆（寫「靜音」）。
"""
import array
import copy
import math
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
    from PySide6.QtCore import QEventLoop, QPoint, QSize, QTimer  # noqa: E402
    from PySide6.QtGui import QIcon  # noqa: E402
    from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import player as player_mod  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from gui_qt import app as qt_app  # noqa: E402
    from subtitle import clipbasket, designtokens  # noqa: E402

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

    def make(name, freq):
        path = os.path.join(tmp, name)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=blue:s=320x180:r=25:d=6",
                        "-f", "lavfi", "-i", f"sine=frequency={freq}:duration=6", "-c:v", "libx264", "-preset",
                        "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2", "-shortest", path], check=True)
        # 立體聲：單聲道的片走多軌時會補成立體聲（每邊 -3dB），跟直接剪的比會差這一截，不是音量的事
        return path

    main, other = make("主片.mp4", 440), make("另一支.mp4", 660)

    def rms(path):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le",
                              "pipe:1"], capture_output=True, check=True).stdout
        pcm = array.array("h", raw)[4000:12000]  # 第 0.5～1.5 秒（剪點之前）
        return math.sqrt(sum(v * v for v in pcm) / max(len(pcm), 1))

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p._show_project_message = lambda *a: None
    errors = []
    p._show_export_error = errors.append
    p._show_track_error = errors.append
    win.apply_editor_theme("dark")
    wait(40)
    btn, spin = p.main_mute_btn, p.main_volume_spin

    def icon_image(on):
        state = QIcon.On if on else QIcon.Off
        return btn.icon().pixmap(QSize(18, 18), QIcon.Normal, state).toImage()

    def near_count(image, hex_color, tol=60):
        want = [int(hex_color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
        count = 0
        for x in range(image.width()):
            for y in range(image.height()):
                c = image.pixelColor(x, y)
                if c.alpha() > 128 and sum(abs(a - b) for a, b in zip((c.red(), c.green(), c.blue()), want)) <= tol:
                    count += 1
        return count

    # ----- 1 -----
    check("還沒開影片：停用、沒靜音", not btn.isEnabled() and not p.main_muted and not btn.isChecked())
    p.open_video(main)
    check("（準備）影片有畫面", wait_until(lambda: not p.video_item.nativeSize().isEmpty()))
    wait_until(lambda: p.timeline.duration > 5.5)
    check("開了：可以按、在屬性面板裡", btn.isEnabled() and win.inspector_panel.isAncestorOf(btn) and btn.isVisible())
    sp, bp = spin.mapTo(win, QPoint(0, 0)), btn.mapTo(win, QPoint(0, 0))
    check("在主片音量右邊、同一列", bp.x() >= sp.x() + spin.width() and abs((bp.y() + btn.height() / 2)
                                                                  - (sp.y() + spin.height() / 2)) <= 3, (sp, bp))
    view = next(a for a in win.inspector_panel.findChildren(QScrollArea) if a.isAncestorOf(btn))
    right = btn.mapTo(view.viewport(), QPoint(btn.width(), 0)).x()
    check("整顆在屬性面板裡（沒有被擠出去）", right <= view.viewport().width(), (right, view.viewport().width()))
    check("只有圖示、提示講會怎樣", btn.text() == "" and not btn.icon().isNull()
          and "輸出" in btn.toolTip() and "原聲" in btn.toolTip() and "預覽" in btn.toolTip())
    check("提示是沒靜音時那一句", player_mod.MAIN_MUTE_TIPS[False] == btn.toolTip())

    def wave_pixels():
        """「聲音」列裡跟波形顏色（track.audio）很接近的像素有幾個。"""
        tv = p.timeline
        tv.wave.update()
        wait(40)
        image = tv.viewport().grab().toImage()
        ratio = image.devicePixelRatio()
        top = tv.mapFromScene(0, tv.row_y["wave"]).y()
        want = [int(designtokens.TOKENS["dark"]["track.audio"].lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
        count = 0
        for x in range(0, int(image.width()), 3):
            for y in range(int(top * ratio), int((top + tv.row_h["wave"]) * ratio)):
                c = image.pixelColor(x, y)
                if sum(abs(a - b) for a, b in zip((c.red(), c.green(), c.blue()), want)) <= 40:
                    count += 1
        return count

    check("（準備）主片的波形抽好了", wait_until(lambda: p.timeline.peaks is not None, 20000))
    before_mute = wave_pixels()

    # ----- 2 -----
    spin.setValue(80)
    depth = len(p.history._done)
    btn.click()
    wait(30)
    check("按下去：靜音、按鈕按著", p.main_muted and btn.isChecked())
    check("播放器不出聲", p.audio.volume() < 0.01, p.audio.volume())
    check("「聲音」列跟著（波形淡掉）", p.timeline.main_muted)
    after_mute = wave_pixels()
    check("畫出來的波形真的淡掉（原本的顏色幾乎不見）", before_mute > 50 and after_mute < before_mute * 0.2,
          (before_mute, after_mute))
    check("主片音量照舊記著 80%", p.main_volume == 0.8 and spin.value() == 80, (p.main_volume, spin.value()))
    check("提示換成怎麼打開", btn.toolTip() == player_mod.MAIN_MUTE_TIPS[True] and "按一下打開" in btn.toolTip())
    check("專案有變更、不記復原", p.project_changed() and len(p.history._done) == depth)
    check("〔輸出多軌…〕可以按", p.main_changed() and p.assemble_btn.isEnabled())
    check("多軌的時間軸：主片音量 0", p.timeline_for_export()["main"][0].get("volume") == 0.0,
          p.timeline_for_export()["main"][0])
    basket = p._with_main_volume(clipbasket.clip_timeline(main, {"start": 1.0, "end": 2.0}, p.main_adjust))
    check("切片籃的時間軸：主片音量 0", basket["main"][0].get("volume") == 0.0, basket)
    dark = designtokens.TOKENS["dark"]
    on, off = icon_image(True), icon_image(False)
    check("圖示：按下是強調色、沒按是一般字色", near_count(on, dark["accent"]) >= 5 and near_count(off, dark["accent"]) == 0
          and near_count(off, dark["text.primary"]) >= 5, (near_count(on, dark["accent"]), near_count(off, dark["accent"])))
    check("圖示：按下跟沒按畫的不一樣（打叉的喇叭）", on != off)
    from gui_qt import icons  # noqa: E402
    ratio = on.devicePixelRatio()
    check("按下是打叉的喇叭、沒按是喇叭（圖形，不只是顏色）",
          on == icons.pixmap("speaker_off", dark["accent"], 18, ratio).toImage()
          and off == icons.pixmap("speaker", dark["text.primary"], 18, ratio).toImage())

    # ----- 3 -----
    spin.setValue(60)
    check("靜音中調音量：播放器照舊不出聲、音量記成 60%", p.audio.volume() < 0.01 and p.main_volume == 0.6
          and p.timeline_for_export()["main"][0].get("volume") == 0.0)
    btn.click()
    wait(30)
    check("打開：回到 60%", not p.main_muted and abs(p.audio.volume() - 0.6) < 0.01 and not p.timeline.main_muted
          and p.timeline_for_export()["main"][0].get("volume") == 0.6, (p.audio.volume(), p.timeline_for_export()))
    spin.setValue(100)
    check("打開、100%：不算有變更的主片（可以直接複製）", not p.main_changed())

    # ----- 4 -----
    p._set_manual_cuts([(2.0, 4.0)])
    wait(60)
    loud = os.path.join(tmp, "loud.mp4")
    check("照剪點輸出（沒靜音）：開始", p.export_cuts(loud), str(errors))
    check("輸出完成", wait_until(lambda: not p.exporter.busy, 90000) and os.path.exists(loud) and not errors, str(errors))
    btn.click()
    p.last_export = None
    muted = os.path.join(tmp, "muted.mp4")
    check("照剪點輸出（靜音）：開始", p.export_cuts(muted), str(errors))
    check("輸出完成", wait_until(lambda: not p.exporter.busy, 90000) and os.path.exists(muted) and not errors,
          str(errors))
    q, l = rms(muted), rms(loud)
    check("靜音的那支沒有聲音、沒靜音的有", l > 1000 and q < 30, (q, l))
    frames = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_type",
                             "-of", "csv=p=0", muted], capture_output=True, text=True).stdout.strip()
    check("畫面照舊", frames == "video", frames)

    # ----- 5 -----
    spin.setValue(70)
    path = os.path.join(tmp, "專案.srtproj")
    check("（準備）存專案（靜音、70%）", p.save_project(path))
    btn.click()
    check("（準備）打開了", not p.main_muted)
    check("（準備）開回專案", p.open_project(p.project_path) is not False)
    wait_until(lambda: p.timeline.duration > 5.5)
    wait(50)
    check("開回來：還是靜音、音量 70%、按鈕按著", p.main_muted and btn.isChecked() and p.main_volume == 0.7
          and p.audio.volume() < 0.01 and not p.project_changed(), (p.main_muted, p.main_volume))
    check("（準備）開回來：資訊那一行沒寫有變更", "有變更還沒存" not in p.info_label.text(), p.info_label.text())
    btn.click()
    wait(30)
    check("存過之後按靜音：資訊那一行馬上寫有變更還沒存", "有變更還沒存" in p.info_label.text(), p.info_label.text())
    p.open_video(other)
    wait_until(lambda: p.media_path == other)
    wait(100)
    check("換開另一支：打開", not p.main_muted and not btn.isChecked() and not p.timeline.main_muted
          and abs(p.audio.volume() - 1.0) < 0.01)

    # ----- 6 -----
    win.apply_editor_theme("light")
    wait(40)
    light = designtokens.TOKENS["light"]
    check("淺色：按下的圖示是淺色主題的強調色", near_count(icon_image(True), light["accent"]) >= 5)
    win.close()
    wait(50)
    old = qt_app.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    old.show()
    wait(50)
    ob = old.player_panel.main_mute_btn
    check("四頁籤也有這顆、寫「靜音」", ob is not None and ob.text() == "靜音" and ob.isCheckable())
    old.close()
    wait(50)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

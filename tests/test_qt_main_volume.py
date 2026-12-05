# -*- coding: utf-8 -*-
"""
剪輯器 E-12g：主片音量（屬性面板「主片段」的數字框；預覽、照剪點輸出、多軌、切片籃、專案）。

1. 還沒開影片：框停用、100%。開了：在屬性面板「主片段」底下、整顆看得到、提示講用途與預覽上限。
2. 調 50%：主片音量 0.5、播放器音量 0.5；調 150%：播放器最大 1.0（放大只在輸出）；專案標成有變更。
3. 只調音量（沒有素材、沒調畫面）：〔輸出多軌…〕可以按；多軌與切片籃的時間軸帶著 volume。
4. 真的照剪點輸出：調 50% 的那支比 100% 的小聲一半左右（調了音量就走多軌那條路，不是直接複製）。
5. 存專案再開回來：還是 50%；換開另一支影片：回到 100%。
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
    from PySide6.QtCore import QEventLoop, QPoint, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import player as player_mod  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import clipbasket  # noqa: E402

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
    spin = p.main_volume_spin

    # ----- 1 -----
    check("還沒開影片：停用、100%", not spin.isEnabled() and spin.value() == 100 and p.main_volume == 1.0)
    p.open_video(main)
    check("（準備）影片有畫面", wait_until(lambda: not p.video_item.nativeSize().isEmpty()))
    wait_until(lambda: p.timeline.duration > 5.5)
    check("（準備）沒選東西：屬性面板是專案頁", win.inspector_mode() == "project", win.inspector_mode())
    check("開了：可以調、在屬性面板裡", spin.isEnabled() and win.inspector_panel.isAncestorOf(spin) and spin.isVisible())
    check("範圍 0～200%、提示講用途與預覽上限", spin.minimum() == 0 and spin.maximum() == 200
          and spin.toolTip() == player_mod.MAIN_VOLUME_TIP and "靜音" in spin.toolTip() and "預覽最大" in spin.toolTip())
    view = next(a for a in win.inspector_panel.findChildren(QScrollArea) if a.isAncestorOf(spin))
    right = spin.mapTo(view.viewport(), QPoint(spin.width(), 0)).x()
    check("整顆在屬性面板裡（沒有被擠出去）", right <= view.viewport().width()
          and not view.horizontalScrollBar().isVisible(), (right, view.viewport().width()))
    check("排在畫面調整上面", spin.mapTo(win, QPoint(0, 0)).y() < win.main_picture.mapTo(win, QPoint(0, 0)).y())
    check("沒調：不算有變更、〔輸出多軌…〕不能按", not p.main_changed() and not p.assemble_btn.isEnabled())

    # ----- 2 -----
    spin.setValue(50)
    check("調 50%：主片音量 0.5、播放器 0.5", p.main_volume == 0.5 and abs(p.audio.volume() - 0.5) < 0.01,
          (p.main_volume, p.audio.volume()))
    spin.setValue(150)
    check("調 150%：播放器最大 1.0", p.main_volume == 1.5 and abs(p.audio.volume() - 1.0) < 0.01,
          (p.main_volume, p.audio.volume()))
    spin.setValue(50)
    check("專案有變更", p.project_changed())

    # ----- 3 -----
    check("只調音量：〔輸出多軌…〕可以按", p.main_changed() and p.assemble_btn.isEnabled())
    check("多軌的時間軸帶著 volume", p.timeline_for_export()["main"][0].get("volume") == 0.5,
          p.timeline_for_export()["main"][0])
    basket = p._with_main_volume(clipbasket.clip_timeline(main, {"start": 1.0, "end": 2.0}, p.main_adjust))
    check("切片籃的時間軸帶著 volume", basket["main"][0].get("volume") == 0.5, basket)

    # ----- 4 -----
    p._set_manual_cuts([(2.0, 4.0)])
    wait(60)
    quiet = os.path.join(tmp, "quiet.mp4")
    check("照剪點輸出（50%）：開始", p.export_cuts(quiet), str(errors))
    check("輸出完成", wait_until(lambda: not p.exporter.busy, 90000) and os.path.exists(quiet) and not errors,
          str(errors))
    spin.setValue(100)
    p.last_export = None
    loud = os.path.join(tmp, "loud.mp4")
    check("照剪點輸出（100%）：開始", p.export_cuts(loud), str(errors))
    check("輸出完成", wait_until(lambda: not p.exporter.busy, 90000) and os.path.exists(loud) and not errors,
          str(errors))
    q, l = rms(quiet), rms(loud)
    check("50% 的那支約一半大聲", l > 1000 and 0.4 * l < q < 0.6 * l, (q, l))

    # ----- 5 -----
    spin.setValue(50)
    path = os.path.join(tmp, "專案.srtproj")
    check("（準備）存專案", p.save_project(path))
    spin.setValue(100)
    check("（準備）開回專案", p.open_project(p.project_path) is not False)
    wait_until(lambda: p.timeline.duration > 5.5)
    check("開回來：還是 50%、框也是", p.main_volume == 0.5 and spin.value() == 50, (p.main_volume, spin.value()))
    p.open_video(other)
    wait_until(lambda: p.media_path == other)
    wait(100)
    check("換開另一支：回到 100%", p.main_volume == 1.0 and spin.value() == 100 and abs(p.audio.volume() - 1.0) < 0.01,
          (p.main_volume, spin.value()))

    win.close()
    wait(50)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

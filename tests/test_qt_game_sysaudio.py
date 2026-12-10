# -*- coding: utf-8 -*-
"""
剪輯器 E-15c2b：遊戲錄影〔錄電腦播出的聲音〕（gui_qt/game_clip.py）。

PyAudioWPatch 換成假的 loopback（照時鐘給 440 Hz 的聲音），錄影命令用 lavfi 畫面＋真的從本機 TCP 收聲音。

1. 沒裝套件：不能勾，提示怎麼裝。
2. 第一次勾：先提醒會錄到別人的聲音；按「先不要」就不勾；按「要錄」才勾、記住提醒過；之後不再問。
3. 錄影：打開 loopback、Feeder 餵聲音；存下來的片段有聲音（真的有音量）；錄影中不能改。
4. 停止：Feeder 停、串流關、PyAudio 收掉。
5. loopback 打不開：照樣錄（沒有電腦的聲音），狀態講原因。
"""
import copy
import math
import struct
import subprocess
import os
import shutil
import sys
import tempfile
import time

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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg（規則在 test_gameclip.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import game_clip as gm  # noqa: E402
    from gui_qt import media_bin as mb  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import assetlib  # noqa: E402
    from subtitle import gameclip as gc  # noqa: E402
    from subtitle import sysaudio as sa  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    mb.LIBRARY_ROOT = os.path.join(tmp, "lib")
    gm.BUFFER_ROOT = os.path.join(tmp, "gameclip")
    ffmpeg = shutil.which("ffmpeg")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, timeout_ms=20000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "light"
    cfg[gm.CONFIG_KEY] = {"source": "window", "window_exe": "Apex Legends.exe", "keep": 10, "tray": False}
    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    win.player_panel._ask_discard = lambda *a, **k: "discard"
    win.player_panel._ask_project_discard = lambda *a, **k: "discard"
    win.player_panel._show_project_message = lambda *a: None
    dlg = win.open_game_clip()
    rec = dlg.recorder
    gm.FORCE_AVAILABLE = True
    gm.COMMAND_FOR = lambda s, folder: gc.test_command(ffmpeg, folder, keep=s["keep"], fps=10, size="160x90")
    dlg._update_buttons()
    saved = []
    win.gameClipAdded.connect(saved.append)

    # ----- 1 -----
    gm.SYSAUDIO_AVAILABLE = False
    dlg._update_buttons()
    check("沒裝套件：不能勾、提示怎麼裝", not dlg.system_box.isEnabled() and "PyAudioWPatch" in dlg.system_box.toolTip())
    gm.SYSAUDIO_AVAILABLE = True
    dlg._update_buttons()
    check("裝了：可以勾", dlg.system_box.isEnabled() and not dlg.system_box.isChecked())

    # ----- 2 -----
    asked = []
    dlg._confirm_system_audio = lambda: asked.append(1) or False
    dlg.system_box.setChecked(True)
    check("第一次勾：先提醒；按先不要＝不勾", asked == [1] and not dlg.system_box.isChecked()
          and not win.config_data[gm.CONFIG_KEY].get("system_audio_warned"))
    dlg._confirm_system_audio = lambda: asked.append(2) or True
    dlg.system_box.setChecked(True)
    check("按要錄：勾、記住提醒過", asked == [1, 2] and dlg.system_box.isChecked()
          and win.config_data[gm.CONFIG_KEY]["system_audio"] is True and win.config_data[gm.CONFIG_KEY]["system_audio_warned"] is True)
    dlg.system_box.setChecked(False)
    dlg.system_box.setChecked(True)
    check("之後不再問", asked == [1, 2] and dlg.system_box.isChecked())

    # ----- 3 -----
    RATE = 48000

    class Loop:
        def __init__(self):
            self.t0 = time.monotonic()
            self.read_frames = 0
            self.closed = []

        def get_read_available(self):
            return max(0, int((time.monotonic() - self.t0) * RATE) - self.read_frames)

        def read(self, frames):
            out = b"".join(struct.pack("<hh", v, v) for v in
                           (int(9000 * math.sin(2 * math.pi * 440 * (self.read_frames + k) / RATE)) for k in range(frames)))
            self.read_frames += frames
            return out

        def stop_stream(self):
            self.closed.append("stop")

        def close(self):
            self.closed.append("close")

    class PA:
        def __init__(self):
            self.terminated = False

        def terminate(self):
            self.terminated = True

    opened = []

    def open_loop():
        pa, loop = PA(), Loop()
        opened.append((pa, loop))
        return pa, loop, RATE, 2
    gm.OPEN_LOOPBACK = open_loop

    def command(s, folder):
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-re", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=10"]
        cmd += sa.input_args(*rec.system) + ["-map", "0:v", "-map", "1:a"] + gc.encoder_args("libx264", 10)
        return cmd + ["-c:a", "aac", "-b:a", "96k", "-ar", "48000"] + gc.segment_output(folder, s["keep"])
    gm.COMMAND_FOR = command
    check("開始錄", dlg.start())
    check("打開 loopback、找了埠、Feeder 在餵", len(opened) == 1 and rec.system is not None and rec.system[:2] == (RATE, 2)
          and rec.feeder is not None)
    check("錄影中不能改", not dlg.system_box.isEnabled())
    check("緩衝有東西", wait_until(lambda: len(gc.segments(rec.buffer)) >= 4, 30000))
    check("Feeder 真的送到了", rec.feeder is not None and rec.feeder.sent_frames > RATE and not rec.feeder.error,
          str(rec.feeder and (rec.feeder.sent_frames, rec.feeder.error)))
    dlg.save_btn.click()
    check("存一支", wait_until(lambda: len(saved) == 1, 20000))
    path = __import__("subtitle.assetlib", fromlist=["x"]).path_of(win.media_bin.library_root, saved[0]) if saved else ""
    vol = subprocess.run([ffmpeg, "-v", "info", "-i", path, "-af", "volumedetect", "-f", "null", "-"],
                         capture_output=True, text=True).stderr if path else ""
    mean = float(vol.split("mean_volume: ")[1].split(" ")[0]) if "mean_volume: " in vol else -99
    check("片段有電腦的聲音（真的有音量）", mean > -30, str(mean))

    # ----- 4 -----
    pa, loop = opened[0]
    feeder = rec.feeder
    dlg.stop()
    check("停止：Feeder 停、串流關、PyAudio 收掉", rec.feeder is None and rec.system is None and feeder._stop.is_set()
          and loop.closed == ["stop", "close"] and pa.terminated)

    # ----- 5 -----
    def broken():
        raise RuntimeError("打不開電腦聲音（WASAPI loopback）：沒有喇叭")
    gm.OPEN_LOOPBACK = broken
    gm.COMMAND_FOR = lambda s, folder: gc.test_command(ffmpeg, folder, keep=s["keep"], fps=10, size="160x90")
    check("打不開：照樣錄", dlg.start() and rec.recording and rec.system is None and rec.feeder is None)
    check("狀態講原因", "沒有喇叭" in dlg.status_label.text(), dlg.status_label.text())
    dlg.stop()

    dlg.system_box.setChecked(False)
    dlg.system_box.setChecked(True)
    check("錄過幾次（設定重讀過）也不再問", asked == [1, 2] and dlg.settings["system_audio_warned"] is True)
    dlg.system_box.setChecked(False)
    calls = []
    gm.OPEN_LOOPBACK = lambda: calls.append(1) or broken()
    check("沒勾：不打開 loopback", dlg.start() and not calls and rec.system is None
          and win.config_data[gm.CONFIG_KEY]["system_audio"] is False)
    dlg.stop()

    gm.OPEN_LOOPBACK = None
    gm.SYSAUDIO_AVAILABLE = None
    gm.FORCE_AVAILABLE = False
    gm.COMMAND_FOR = None
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("遊戲錄影錄電腦聲音（E-15c2b）介面測試全數通過。")

# -*- coding: utf-8 -*-
"""
E-33h2：剪輯器預覽時放音樂軌（`gui_qt/music_preview.py`，規則在 `subtitle/musicpreview.py`）。

1. 沒在播：不放；播到音樂段之前：不放；播進音樂段：那段一個播放器、檔案對、在播、位置對、音量照設定。
2. 音樂軌靜音（軌道標頭的喇叭）：停；打開：又放。
3. 改音量：預覽音量跟著；暫停：停；跳到音樂段後面：停。
4. 換影片：全停。
"""
import copy
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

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
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtMultimedia import QMediaPlayer  # noqa: E402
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

    def wait_until(cond, timeout_ms=20000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    main = os.path.join(tmp, "主片.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=25:d=12",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=12", "-c:v", "libx264", "-preset",
                    "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", main], check=True)
    music = os.path.join(tmp, "配樂.m4a")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=660:duration=20",
                    "-c:a", "aac", music], check=True)

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p._show_project_message = lambda *a: None
    p._show_track_error = lambda *a: None
    mp = p.music_preview

    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 11)
    wait(100)
    check("加一段音樂（第 2 秒開始，從檔案第 3 秒放）", p.add_track("music", music, at=2.0))
    p.tracks["music"][0] = dict(p.tracks["music"][0], **{"in": 3.0, "volume": 0.4})
    p.refresh_tracks()

    # ----- 1 -----
    check("沒在播：不放", mp.voices == {})
    p.player.setPosition(500)
    p.player.play()
    check("主片在播", wait_until(lambda: p.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState))
    wait(300)
    check("播到音樂段之前：不放", mp.voices == {} and p.player.position() < 2000, str(p.player.position()))
    p.player.setPosition(4000)
    ok = wait_until(lambda: 0 in mp.voices)
    check("播進音樂段：那一段一個播放器", ok and list(mp.voices) == [0], str(list(mp.voices)))
    voice = mp.voices.get(0)
    check("播的是那個音樂檔", voice is not None and voice.player.source().toLocalFile() == music,
          voice and voice.player.source().toLocalFile())
    check("音樂播放器在播", voice is not None and wait_until(
        lambda: voice.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState))
    if voice is not None:
        wait_until(lambda: voice.player.position() > 0, 5000)
        expect = 3.0 + (p.player.position() / 1000.0 - 2.0)
        got = voice.player.position() / 1000.0
        check("位置對（in＋經過的秒數，差 1 秒內）", abs(got - expect) < 1.0, f"{got} vs {expect}")
        check("音量照設定", abs(voice.audio.volume() - 0.4) < 0.02, str(voice.audio.volume()))

    # ----- 2 -----
    p.toggle_track("music")
    check("音樂軌靜音：馬上停（不等下一刻）", mp.voices == {})
    p.toggle_track("music")
    check("打開：馬上又放", 0 in mp.voices)

    # ----- 3 -----
    p.tracks["music"][0] = dict(p.tracks["music"][0], volume=0.8)
    p.refresh_tracks()
    check("改音量：預覽馬上跟著", 0 in mp.voices and abs(mp.voices[0].audio.volume() - 0.8) < 0.02)
    p.player.pause()
    check("暫停：停", wait_until(lambda: mp.voices == {}))
    p.tracks["music"][0] = dict(p.tracks["music"][0], out=5.0)  # 第 2～4 秒
    p.refresh_tracks()
    p.player.setPosition(6000)
    p.player.play()
    wait_until(lambda: p.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState)
    wait(300)
    check("音樂段後面：不放", mp.voices == {}, str(list(mp.voices)))
    p.player.setPosition(2500)
    check("跳回音樂段：放", wait_until(lambda: 0 in mp.voices))

    # ----- 4 -----
    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 11)
    wait(200)
    check("換影片：全停", mp.voices == {} and not p.tracks["music"])
    win.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

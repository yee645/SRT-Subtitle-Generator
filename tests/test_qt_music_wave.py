# -*- coding: utf-8 -*-
"""
剪輯器 E-12k：時間軸上的音樂塊畫波形（照剪映、Premiere 的音訊塊）。

1. 加一段音樂：背景抽好峰值後，塊上畫波形；畫在塊裡、在檔名底下；有聲的那一秒高、安靜的兩秒平。
2. 音量 50%：波形跟著變矮一半；修頭（進點往後）：塊的開頭變成安靜那段；循環：有聲那段在後面又出現。
3. 顏色：塊上字色的半透明（兩套主題），換主題跟著換。
4. 抽不到（不是音訊的檔）：不畫、不當掉；同一個檔只抽一次。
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
    from PySide6.QtCore import QEventLoop, QPoint, QTimer, Qt  # noqa: E402
    from PySide6.QtGui import QImage, QPainter  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import designtokens  # noqa: E402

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

    def make_video(name):
        path = os.path.join(tmp, name)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x0000ff:s=320x180:r=25:d=6",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-c:v", "libx264", "-preset",
                        "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path], check=True)
        return path

    main, other = make_video("主片.mp4"), make_video("另一支.mp4")
    red = os.path.join(tmp, "紅.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=320x180", "-frames:v", "1",
                    red], check=True)
    music = os.path.join(tmp, "歌.m4a")  # 前 1 秒有聲（sine 預設振幅 1/8）、後 2 秒安靜
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=660:duration=1",
                    "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-filter_complex",
                    "[1]atrim=0:2[s];[0][s]concat=n=2:v=0:a=1", music], check=True)
    broken = os.path.join(tmp, "壞掉.mp3")
    with open(broken, "wb") as fh:
        fh.write(b"not audio at all")

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    win.apply_editor_theme("dark")
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p._show_project_message = lambda *a: None
    errors = []
    p._show_track_error = errors.append
    tv, header = p.timeline, win.track_header

    p.open_video(main)
    check("（準備）影片有畫面", wait_until(lambda: not p.video_item.nativeSize().isEmpty()))
    wait_until(lambda: p.media_duration() > 5.5)
    pps = tv.px_per_sec
    calls = []
    real_load = tv.music_wave_loader.load
    tv.music_wave_loader.load = lambda path: (calls.append(path), real_load(path))

    def columns(index=0):
        """波形每一欄：{x 秒（四捨五入到 0.1）: 高度像素}。"""
        wave = tv.music_wave_path(index)
        if wave is None:
            return None
        path = wave.path()
        out = {}
        for i in range(0, path.elementCount() - 1, 2):
            a, b = path.elementAt(i), path.elementAt(i + 1)
            key = round(a.x / pps, 1)
            out[key] = max(out.get(key, 0.0), abs(b.y - a.y))
        return out

    def height(cols, t0, t1):
        vals = [h for k, h in cols.items() if t0 <= k < t1]
        return max(vals) if vals else 0.0

    # ----- 1 -----
    check("（準備）加一段音樂（第 1 秒開始）", p.add_track("music", music, at=1.0) and not errors, str(errors))
    p.tracks["music"][0]["volume"] = 1.0
    p.refresh_tracks()
    check("背景抽好後：音樂塊上有波形", wait_until(lambda: tv.music_wave_path(0) is not None, 15000))
    block = tv.track_items["music"][0]
    wave = tv.music_wave_path(0)
    check("波形在塊裡", block.rect().adjusted(-1, -1, 1, 1).contains(wave.path().boundingRect()),
          (block.rect(), wave.path().boundingRect()))
    kids = block.childItems()
    labels = [c for c in kids if hasattr(c, "text") and callable(c.text)]
    check("波形在檔名底下（先加的在下面、疊放層級不比檔名高）", labels and kids.index(wave) < kids.index(labels[0])
          and wave.zValue() <= labels[0].zValue())
    cols = columns()
    loud, quiet = height(cols, 1.1, 1.9), height(cols, 2.1, 4.0)
    full = block.rect().height() - 4
    check("有聲的那一秒高、安靜的兩秒平", loud > full * 0.08 and quiet < 1.0, (loud, quiet, full))
    check("同一個檔只抽一次", calls.count(music) == 1, calls)

    # ----- 2 -----
    p.tracks["music"][0]["volume"] = 0.5
    p.refresh_tracks()
    wait(30)
    half = height(columns(), 1.1, 1.9)
    check("音量 50%：波形矮一半", abs(half - loud / 2) <= max(1.0, loud * 0.1), (half, loud))
    p.tracks["music"][0].update({"volume": 1.0, "in": 1.0, "at": 1.0, "out": 3.0})
    p.refresh_tracks()
    wait(30)
    check("修頭（進點 1 秒）：塊的開頭是安靜那段（避開接縫那一欄的編碼尾音）", height(columns(), 1.1, 3.0) < 1.0, columns())
    p.tracks["music"][0].update({"in": 0.0, "out": 3.0, "loop": True})
    p.refresh_tracks()
    wait(30)
    cols = columns()
    check("循環：有聲那段在第 4 秒又出現", height(cols, 4.1, 4.9) > full * 0.08 and height(cols, 2.1, 3.9) < 1.0,
          (height(cols, 4.1, 4.9), height(cols, 2.1, 3.9)))
    check("循環後：還是只抽過一次", calls.count(music) == 1, calls)

    # ----- 3 -----
    for theme in ("dark", "light"):
        win.apply_editor_theme(theme)
        wait(40)
        pen = tv.music_wave_path(0).pen().color()
        want = designtokens.TOKENS[theme]["track.text"].lstrip("#").lower()
        got = f"{pen.red():02x}{pen.green():02x}{pen.blue():02x}"
        check(f"{theme}：波形是塊上的字色、半透明", got == want and 60 <= pen.alpha() <= 200, (got, want, pen.alpha()))

    # ----- 4 -----
    p.tracks["music"].append({"path": broken, "at": 0.0, "in": 0.0, "out": 1.0, "volume": 1.0})
    p.refresh_tracks()
    check("抽不到：記成 None、不畫", wait_until(lambda: tv.music_peaks.get(broken, 0) is None, 15000)
          and tv.music_wave_path(1) is None)
    p.refresh_tracks()
    wait(50)
    check("抽不到的不再抽", calls.count(broken) == 1, calls)
    check("第一段照舊有波形", tv.music_wave_path(0) is not None)

    win.close()
    wait(50)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

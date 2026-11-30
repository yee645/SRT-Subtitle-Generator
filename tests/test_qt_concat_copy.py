# -*- coding: utf-8 -*-
"""
剪輯器 E-11d3：接片不重新壓縮（介面）。
1. 主片跟要接的影片規格一樣：直接複製串流（重新壓縮被換成會爆的函式也照樣接好）；last_mode＝copy；
   狀態列寫「直接接、沒有重新壓縮」；長度＝加總；字幕照舊。
2. 規格不一樣（直的手機片）：照舊重新壓縮（last_mode＝render），狀態列不寫「沒有重新壓縮」。
3. 直接接失敗：自動改成重新壓縮、照樣接好，不跳錯誤。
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
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import assemble, concatcopy  # noqa: E402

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

    def make(name, seconds, size="160x90"):
        path = os.path.join(tmp, name)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=25",
                        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", str(seconds),
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-g", "25",
                        "-c:a", "aac", "-shortest", path], check=True)
        return path

    main = make("main.mp4", 4)
    same1 = make("同一台一.mp4", 2)
    same2 = make("同一台二.mp4", 1)
    tall = make("直的.mp4", 2, size="90x160")

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    errors = []
    p._show_track_error = errors.append
    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 3.5)
    wait(100)
    p.set_cues([{"start": 1.0, "end": 2.0, "text": "主片的話"}])

    def append(paths, want_path):
        check(f"開始接（{os.path.basename(want_path)}）", p.append_clips(paths))
        ok = wait_until(lambda: not p.appender.busy and p.media_path == want_path, 120000)
        wait(300)
        return ok

    # ----- 1. 同規格：直接接 -----
    real_render = assemble.render
    rendered = []

    def no_render(*_a, **_k):
        rendered.append(1)
        raise RuntimeError("這次不該重新壓縮")
    assemble.render = no_render
    out1 = os.path.join(tmp, "main_接片1.mp4")
    ok = append([same1, same2], out1)
    assemble.render = real_render
    check("同規格：接好了（重新壓縮被換成會爆的函式也照樣成功）", ok and not rendered and not errors,
          f"{p.media_path} {rendered} {errors}")
    check("同規格：last_mode＝copy", p.appender.last_mode == "copy", p.appender.last_mode)
    check("同規格：規格跟主片一樣", concatcopy.signature(out1) == concatcopy.signature(main))
    wait_until(lambda: p.timeline.duration > 6.5, 20000)
    check("長度 7 秒（4＋2＋1）", abs(p.media_duration() - 7.0) < 0.2, str(p.media_duration()))
    note = win.statusBar().currentMessage()
    check("狀態列寫直接接、沒有重新壓縮", "沒有重新壓縮" in note and "接了 2 支" in note, note)
    check("字幕照舊", [c["text"] for c in p.cues] == ["主片的話"])

    # ----- 2. 規格不一樣：重新壓縮 -----
    out2 = os.path.join(tmp, "main_接片1_接片1.mp4")
    ok = append([tall], out2)
    check("規格不一樣：照舊重新壓縮、接好", ok and p.appender.last_mode == "render" and not errors,
          f"{p.appender.last_mode} {errors}")
    note = win.statusBar().currentMessage()
    check("規格不一樣：狀態列不寫沒有重新壓縮", "沒有重新壓縮" not in note and "接了 1 支" in note, note)

    # ----- 3. 直接接失敗：改成重新壓縮 -----
    real_concat = concatcopy.concat
    tried = []

    def broken(*a, **k):
        tried.append(k.get("expected"))
        raise RuntimeError("直接接失敗：假的")
    concatcopy.concat = broken
    p.open_video(main)
    wait_until(lambda: p.media_path == main and p.timeline.duration > 3.5)
    wait(200)
    out3 = os.path.join(tmp, "main_接片2.mp4")
    ok = append([same1], out3)
    concatcopy.concat = real_concat
    check("直接接失敗：有先試直接接，而且給了預期總長度（4＋2 秒，接完量得出少接）",
          len(tried) == 1 and tried[0] is not None and abs(tried[0] - 6.0) < 0.2, str(tried))
    check("直接接失敗：自動改成重新壓縮、照樣接好、不跳錯誤", ok and p.appender.last_mode == "render" and not errors,
          f"{p.appender.last_mode} {errors}")
    check("直接接失敗：沒有留下清單暫存檔", not [n for n in os.listdir(tmp) if n.startswith(".concat-")])

    win.close()
    wait(60)

    print()
    print("FAIL:", len(failures)) if failures else print("全部通過")
    sys.exit(1 if failures else 0)

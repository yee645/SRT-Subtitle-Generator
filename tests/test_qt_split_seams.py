# -*- coding: utf-8 -*-
"""
E-33j2：主片切點（接片的交界、Ctrl+B）也是接縫，可以放轉場（`gui_qt/player.py`，規則 `cutmarks.export_plan` 的 seam_splits）。

主片 8 秒：0～4 紅、4～8 綠，在 4 秒切開（跟接片後交界的切點一樣），沒有剪點。
1. 全部硬切：不算要輸出（照舊）；但切點那裡找得到接縫（右鍵、屬性面板改得到）。
2. 整支用溶接：可以輸出；時間軸標出接縫吃掉的地方；輸出片長少 0.5 秒、交界中間紅綠各半。
3. 切點那個接縫個別改成硬切：接縫照硬切（seam_kind_at）。
4. 沒有切點：照舊（整支溶接也不算要輸出）。
"""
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
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import app as qt_app  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, timeout_ms=60000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    def run(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    def duration(path):
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "default=nw=1:nk=1", path], capture_output=True, text=True).stdout
        return float(out or 0)

    def rgb(path, t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1",
                              "-vf", "crop=40:40:10:300,scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             capture_output=True).stdout
        return tuple(raw[:3])

    def near(color, want, tol=45):
        return len(color) == 3 and all(abs(c - w) <= tol for c, w in zip(color, want))

    main = os.path.join(tmp, "main.mp4")
    run("-f", "lavfi", "-i", "color=c=red:size=640x360:rate=30:d=4",
        "-f", "lavfi", "-i", "color=c=0x00ff00:size=640x360:rate=30:d=4",
        "-f", "lavfi", "-i", "sine=frequency=150:sample_rate=48000:d=8",
        "-filter_complex", "[0:v][1:v]concat=n=2:v=1[v]", "-map", "[v]", "-map", "2:a",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", main)

    win = qt_app.MainWindow({"subtitle_style": {}})
    win.tabs.setCurrentIndex(1)
    win.resize(1280, 860)
    win.show()
    p = win.player_panel
    errors = []
    p._show_export_error = errors.append
    p._show_track_error = errors.append
    p.open_video(main)
    wait_until(lambda: p.media_duration() > 7.5)
    wait(200)

    # ----- 4（先：還沒切）-----
    p.seam_combo.setCurrentIndex(p.seam_combo.findData("dissolve"))
    check("沒有切點：整支溶接也不算要輸出（照舊）", not p.split_seams() and not p.export_btn.isEnabled()
          and p.export_cuts(os.path.join(tmp, "x.mp4")) is False)
    p.seam_combo.setCurrentIndex(p.seam_combo.findData(""))

    # ----- 1 -----
    p.player.setPosition(4000)
    wait_until(lambda: p.player.position() == 4000, 5000)
    p.split_main_at_playhead()
    wait(50)
    check("切開了：切點在 4 秒", p.main_splits == [4.0], str(p.main_splits))
    check("全部硬切：不算要輸出", not p.split_seams() and not p.export_btn.isEnabled())
    check("切點那裡找得到接縫（第 2 段、4 秒）", p.seam_at(5.0) == (1, 4.0), str(p.seam_at(5.0)))

    # ----- 2 -----
    p.seam_combo.setCurrentIndex(p.seam_combo.findData("dissolve"))
    wait(50)
    check("整支溶接：切點當接縫、可以輸出", p.split_seams() and p.export_btn.isEnabled())
    spans = p.timeline.seam_spans
    check("時間軸標出接縫吃掉的地方（前一段最後 0.5 秒、下一段最前 0.5 秒）", len(spans) == 2
          and abs(spans[0][0] - 3.5) < 0.01 and abs(spans[0][1] - 4.0) < 0.01
          and abs(spans[1][0] - 4.0) < 0.01 and abs(spans[1][1] - 4.5) < 0.01, str(spans))
    out = os.path.join(tmp, "溶接.mp4")
    check("開始輸出", p.export_cuts(out) is True, str(errors))
    wait_until(lambda: not p.exporter.busy, 120000)
    wait(100)
    check("輸出成功、沒有錯誤", os.path.exists(out) and not errors, str(errors))
    check("片長少 0.5 秒（8 − 0.5 ＝ 7.5）", abs(duration(out) - 7.5) < 0.1, str(duration(out)))
    colors = {t: rgb(out, t) for t in (3.0, 3.75, 4.6)}
    check("交界前紅、正中間紅綠各半、交界後綠", near(colors[3.0], (255, 0, 0))
          and near(colors[3.75], (128, 128, 0)) and near(colors[4.6], (0, 255, 0)), str(colors))

    # ----- 3 -----
    p.set_seam_override(4.0, "")
    check("切點那個接縫個別改成硬切", p.seam_kind_at(4.0) == ("", True), str(p.seam_kind_at(4.0)))
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    win.hide()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

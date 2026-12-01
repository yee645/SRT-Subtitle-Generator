# -*- coding: utf-8 -*-
"""
剪輯器 E-11i：品牌套版接了片頭，附的字幕跟著往後推（`gui_qt/branding_box.py`）。
真的用 ffmpeg 套版：2 秒藍色片頭＋3 秒主片。
1. 來源是②開著的影片、旁邊沒字幕檔：用②的字幕，存成「主片_套版.srt」，每句往後推 2 秒；
   狀態列講推了幾秒、存成什麼；推完的第一句開始時畫面已經是主片（不是片頭的藍色）。
2. 另外選的來源、旁邊有 .srt：用那一份（不是②的）。
3. 量不到片頭多長：不寫字幕檔、狀態列講原因（影片照樣套好）。
4. 只有浮水印（沒片頭）、旁邊有字幕檔：照原本的時間附一份、講不用推。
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
    from gui_qt import branding_box as bb  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle.importer import load_subtitle_file  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, timeout_ms=120000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    def ff(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    def blue_at(path, seconds):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{seconds:.3f}", "-i", path, "-frames:v", "1",
                              "-vf", "crop=2:2:4:4,format=rgb24", "-f", "rawvideo", "-"],
                             capture_output=True).stdout
        return len(raw) >= 3 and raw[2] > 150 and raw[0] < 80 and raw[1] < 80

    intro = os.path.join(tmp, "片頭.mp4")
    ff("-f", "lavfi", "-i", "color=c=blue:s=320x180:r=30:d=2", "-c:v", "libx264", "-preset", "ultrafast",
       "-pix_fmt", "yuv420p", intro)
    main = os.path.join(tmp, "主片.mp4")
    ff("-f", "lavfi", "-i", "color=c=red:s=320x180:r=30:d=3", "-f", "lavfi", "-i", "sine=duration=3",
       "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", main)
    other = os.path.join(tmp, "另一支.mp4")
    shutil.copy(main, other)
    with open(os.path.join(tmp, "另一支.srt"), "w", encoding="utf-8") as fh:
        fh.write("1\n00:00:00,500 --> 00:00:01,000\n旁邊的字幕\n")
    logo = os.path.join(tmp, "logo.png")
    ff("-f", "lavfi", "-i", "color=c=white:s=40x40", "-frames:v", "1", logo)

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    win = ed.EditorWindow(cfg)
    win.show()
    wait(50)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"
    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 2.5, 20000)
    p.set_cues([{"start": 0.1, "end": 1.0, "text": "第一句"}, {"start": 1.2, "end": 2.5, "text": "第二句"}])
    box = bb.BrandingBox(p)

    stale = []

    def run(source=""):
        box.source_edit.setText(source)
        started = box.start()
        stale.append(box.subtitle_note.isVisibleTo(box))  # 開始時上一次的字幕說明要收起來
        wait_until(lambda: not box.busy())
        return started and bool(box.last_output) and os.path.exists(box.last_output)

    # ----- 1 -----
    box.path_edits["intro_path"].setText(intro)
    check("套版：影片套好", run())
    srt = os.path.splitext(box.last_output)[0] + ".srt"
    got = load_subtitle_file(srt)["cues"] if os.path.exists(srt) else []
    check("②的字幕：存成「主片_套版.srt」", os.path.basename(srt).startswith("主片_套版") and len(got) == 2, srt)
    check("每句往後推 2 秒", [(round(c["start"], 2), round(c["end"], 2)) for c in got] == [(2.1, 3.0), (3.2, 4.5)]
          if got else False, str(got))
    check("狀態那一行照舊（套版完成：路徑）；下一行講推了幾秒、存成什麼", box.status_label.text() == f"套版完成：{box.last_output}"
          and box.subtitle_note.isVisibleTo(box) and "往後推 2.00 秒" in box.subtitle_note.text()
          and os.path.basename(srt) in box.subtitle_note.text(), box.subtitle_note.text())
    check("推完的第一句開始時已經是主片（片頭最後一刻還是藍的）", got and not blue_at(box.last_output, got[0]["start"])
          and blue_at(box.last_output, 1.9))

    # ----- 2 -----
    check("另外選的來源：影片套好", run(other))
    got = load_subtitle_file(os.path.splitext(box.last_output)[0] + ".srt")["cues"]
    check("開始下一次時：上一次的字幕說明先收起來", stale == [False, False], str(stale))
    check("旁邊有 .srt：用那一份、推 2 秒", [(c["text"], round(c["start"], 2)) for c in got] == [("旁邊的字幕", 2.5)],
          str(got))

    # ----- 3 -----
    box._probe_intro = lambda path: None
    check("量不到片頭：影片照樣套好", run())
    check("量不到片頭：不寫字幕檔、講原因", not os.path.exists(os.path.splitext(box.last_output)[0] + ".srt")
          and "量不到" in box.subtitle_note.text(), box.subtitle_note.text())
    del box._probe_intro

    # ----- 4 -----
    box.path_edits["intro_path"].setText("")
    box.path_edits["watermark_path"].setText(logo)
    check("只有浮水印：影片套好", run(other))
    got = load_subtitle_file(os.path.splitext(box.last_output)[0] + ".srt")["cues"]
    check("只有浮水印：照原本的時間附一份、講不用推", round(got[0]["start"], 2) == 0.5
          and "不用推" in box.subtitle_note.text(), box.subtitle_note.text())
    win.close()
    wait(50)

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

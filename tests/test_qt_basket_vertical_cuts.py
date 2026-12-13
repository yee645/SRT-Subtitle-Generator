# -*- coding: utf-8 -*-
"""
剪輯器 E-19h：切片籃裡直式的段落也套段內剪點（先照剪點剪成橫的暫存檔，再轉直式）。真的剪、真的輸出：
1. 段內剪掉 1 秒：直式片長約 3 秒、1080×1920；.srt 照剪後時間、被剪掉的那句不在；結果寫段內剪掉幾處。
2. 字幕燒進畫面也照剪後的時間；暫存資料夾輸出完就刪掉。
3. 段內沒有剪點：照舊直接從原片轉直式（不產生暫存檔）。
"""
import copy
import glob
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    temp_root = os.path.join(tmp, "systemp")
    os.makedirs(temp_root)
    tempfile.tempdir = temp_root  # 看得到暫存資料夾有沒有留下來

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

    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x180:r=25:d=8",
                    "-f", "lavfi", "-i", "sine=d=8", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", main], check=True)

    def probe(path, entries):
        return subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", entries,
                               "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip()

    def duration(path):
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True).stdout.strip()
        return float(out or 0)

    def bright_rows(path, t):
        """直式畫面下半部（字幕區）有沒有亮的像素。"""
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "gray", "-"], capture_output=True).stdout
        return max(raw[1080 * 960:]) if len(raw) >= 1080 * 1920 else -1

    def leftovers():
        return glob.glob(os.path.join(temp_root, "srt-vertical-*"))

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    errors = []
    p._show_export_error = errors.append
    p._show_track_error = errors.append
    bl = win.basket_list

    def export(folder):
        os.makedirs(folder, exist_ok=True)
        p.last_basket_export = None
        started = p.export_basket(folder)
        wait_until(lambda: not p.basket_busy(), 120000)
        wait(100)
        return started, p.last_basket_export or []

    check("〔全部輸出…〕提示講直式也套段內剪點", "直式的段落也套段內剪點" in bl.export_btn.toolTip(), bl.export_btn.toolTip())
    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 7.5)
    p.set_cues([{"start": 1.2, "end": 1.8, "text": "大家好"}, {"start": 2.2, "end": 2.8, "text": "嗯那個"},
                {"start": 3.5, "end": 4.5, "text": "今天"}])
    p._set_manual_cuts([(2.0, 3.0)])
    wait(60)

    # ----- 1. 段內剪點 -----
    p._set_basket([{"start": 1.0, "end": 5.0, "name": "直", "vertical": True}])
    pre = p._vertical_pre_cut(p.basket[0], [])
    check("有剪點：先剪的計畫長 3 秒、剪掉 1 處", pre is not None and abs(pre["length"] - 3.0) < 0.05
          and pre["cut_count"] == 1, str(pre and {k: pre[k] for k in ("length", "cut_count")}))
    started, outs = export(os.path.join(tmp, "a"))
    clip = os.path.join(tmp, "a", "main_直_直式.mp4")
    check("開始、輸出一支", started and outs == [clip], str(outs))
    check("段內剪掉 1 秒：片長約 3 秒", abs(duration(clip) - 3.0) < 0.3, str(duration(clip)))
    check("還是直式 1080×1920", probe(clip, "stream=width,height") == "1080,1920", probe(clip, "stream=width,height"))
    srt = open(os.path.join(tmp, "a", "main_直_直式.srt"), encoding="utf-8").read()
    check(".srt 照剪後時間（今天 3.5 → 1.5）、被剪掉的那句不在", "00:00:01,500 --> 00:00:02,500" in srt
          and "嗯那個" not in srt and "00:00:00,200 --> 00:00:00,800" in srt, srt)
    check("結果寫段內剪掉幾處", "段內剪掉 1 處" in bl.note_label.text(), bl.note_label.text())
    check("暫存資料夾刪掉了", not leftovers(), str(leftovers()))

    # ----- 2. 字幕燒進畫面 -----
    p.burn_box.setChecked(True)
    check("〔字幕燒進畫面〕勾著", p.burn_style() is not None)
    started, outs = export(os.path.join(tmp, "b"))
    clip = os.path.join(tmp, "b", "main_直_直式.mp4")
    check("燒字幕：開始", started and outs == [clip], str(outs))
    check("剪後 2.0 秒（今天）字幕燒在畫面上", bright_rows(clip, 2.0) > 150, str(bright_rows(clip, 2.0)))
    check("剪後 1.2 秒（兩句之間）沒有字：被剪掉的那句沒燒進去", bright_rows(clip, 1.2) < 60,
          str(bright_rows(clip, 1.2)))
    check("暫存資料夾刪掉了（燒字幕）", not leftovers(), str(leftovers()))
    p.burn_box.setChecked(False)

    # ----- 3. 沒剪點：照舊 -----
    p._set_manual_cuts([])
    wait(60)
    check("沒剪點：不先剪", p._vertical_pre_cut(p.basket[0], []) is None)
    started, outs = export(os.path.join(tmp, "c"))
    check("沒剪點：整段 4 秒、直式", started and len(outs) == 1 and abs(duration(outs[0]) - 4.0) < 0.3
          and probe(outs[0], "stream=width,height") == "1080,1920", str([(o, duration(o)) for o in outs]))
    check("沒剪點：結果不寫剪掉", "段內剪掉" not in bl.note_label.text(), bl.note_label.text())
    check("沒有錯誤", not errors, str(errors))
    win.close()
    tempfile.tempdir = None
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

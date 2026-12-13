# -*- coding: utf-8 -*-
"""
剪輯器 E-16d2：切片籃輸出照時間軸（核心在 test_basket_cuts.py）。真的剪、真的輸出：
1. 段內的剪點照樣剪掉：片長變短、.srt 照剪後的時間、結果寫段內剪掉幾處。
2. 〔帶上疊加、文字、音樂〕預設勾著、記在設定：段內的疊加照時間軸帶進去；不勾就只有主片（剪點照剪）。
3. 段內沒剪點、也沒要帶的：照舊只輸出主片那一段。直式的段落也套段內剪點（E-19h 起；細節在 test_qt_basket_vertical_cuts.py）。
4. 整段都剪光：不開始、講哪一段。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過（核心在 test_basket_cuts.py）")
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
    logo = os.path.join(tmp, "white.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=white:s=320x180", "-frames:v", "1", logo],
                   check=True)

    def peak(path, t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "gray", "-"], capture_output=True).stdout
        return max(raw) if raw else -1

    def duration(path):
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True).stdout.strip()
        return float(out or 0)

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
        wait_until(lambda: not p.basket_busy(), 90000)
        wait(100)
        return started, p.last_basket_export or []

    # ----- 1. 段內剪點 -----
    check("〔帶上疊加、文字、音樂〕預設勾著", bl.tracks_box.isChecked() and p.basket_with_tracks())
    check("提示講音樂從段頭放、直式不帶", "段頭" in bl.tracks_box.toolTip() and "直式" in bl.tracks_box.toolTip())
    check("FEATURE_MAP 有這一列", any(path == "basket_list.tracks_box" for _n, path, _w in ed.FEATURE_MAP))
    check("〔全部輸出…〕提示講段內剪點照樣剪掉", "段內啟用中的剪點" in bl.export_btn.toolTip())
    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 7.5)
    p.set_cues([{"start": 1.2, "end": 1.8, "text": "大家好"}, {"start": 2.2, "end": 2.8, "text": "嗯那個"},
                {"start": 3.5, "end": 4.5, "text": "今天"}])
    p._set_manual_cuts([(2.0, 3.0)])
    wait(60)
    p._set_basket([{"start": 1.0, "end": 5.0, "name": "開場"}])
    started, outs = export(os.path.join(tmp, "a"))
    clip = os.path.join(tmp, "a", "main_開場.mp4")
    check("開始、輸出一支", started and outs == [clip], f"{outs} {p.basket_note if hasattr(p, 'basket_note') else ''}")
    check("段內剪掉 1 秒：片長約 3 秒", abs(duration(clip) - 3.0) < 0.3, str(duration(clip)))
    srt = open(os.path.join(tmp, "a", "main_開場.srt"), encoding="utf-8").read()
    check(".srt 照剪後時間（今天 3.5 → 1.5）、被剪掉的那句不在", "00:00:01,500 --> 00:00:02,500" in srt
          and "嗯那個" not in srt and "00:00:00,200 --> 00:00:00,800" in srt, srt)
    check("結果寫段內剪掉幾處", "段內剪掉 1 處" in bl.note_label.text(), bl.note_label.text())

    # ----- 2. 帶上素材軌 -----
    p.add_track("overlays", logo, at=3.6)  # 段內、剪點後面：剪後 1.6 起
    wait(80)
    started, outs = export(os.path.join(tmp, "b"))
    clip = os.path.join(tmp, "b", "main_開場.mp4")
    check("勾著：段內的疊加帶進去（剪後 2.0 秒是白的）", started and peak(clip, 2.0) > 200, str(peak(clip, 2.0)))
    check("疊加之前照舊是主片（剪後 0.5 秒是黑的）", peak(clip, 0.5) < 40, str(peak(clip, 0.5)))
    bl.tracks_box.setChecked(False)
    check("不勾：記在設定", cfg.get("qt_basket_tracks") is False or p._config.get("qt_basket_tracks") is False)
    started, outs = export(os.path.join(tmp, "c"))
    clip = os.path.join(tmp, "c", "main_開場.mp4")
    check("不勾：沒有疊加、段內剪點照剪", started and peak(clip, 2.0) < 40 and abs(duration(clip) - 3.0) < 0.3,
          f"{peak(clip, 2.0)} {duration(clip)}")
    bl.tracks_box.setChecked(True)

    # ----- 3. 沒剪點、直式 -----
    p._set_manual_cuts([])
    wait(60)
    started, outs = export(os.path.join(tmp, "c2"))
    clip = os.path.join(tmp, "c2", "main_開場.mp4")
    check("段內沒剪點但有疊加（勾著）：照樣帶進去（3.0 秒是白的）、整段 4 秒", started and peak(clip, 3.0) > 200
          and abs(duration(clip) - 4.0) < 0.3, f"{peak(clip, 3.0)} {duration(clip)}")
    p.tracks["overlays"].clear()
    p.refresh_tracks()
    wait(60)
    p._set_basket([{"start": 1.0, "end": 5.0, "name": "整段"}])
    check("段內沒剪點也沒素材：不走時間軸（照舊）", p._basket_cut(p.basket[0], []) is None)
    started, outs = export(os.path.join(tmp, "d"))
    check("照舊：整段 4 秒、結果不寫剪掉", started and abs(duration(outs[0]) - 4.0) < 0.3
          and "段內剪掉" not in bl.note_label.text(), f"{outs} {bl.note_label.text()}")
    p._set_manual_cuts([(2.0, 3.0)])
    wait(60)
    p._set_basket([{"start": 1.0, "end": 5.0, "name": "直", "vertical": True}])
    started, outs = export(os.path.join(tmp, "e"))
    check("直式的段落：開始", started)
    check("直式也套段內剪點（E-19h：剪掉 1 秒，剩 3 秒）", len(outs) == 1 and abs(duration(outs[0]) - 3.0) < 0.3,
          str([(o, duration(o)) for o in outs]))

    # ----- 4. 整段剪光 -----
    p._set_manual_cuts([(1.0, 5.0)])
    wait(60)
    p._set_basket([{"start": 2.0, "end": 4.0, "name": "空的"}])
    check("整段都剪光：不開始", p.export_basket(os.path.join(tmp, "f")) is False and not p.basket_busy())
    check("講哪一段", "空的" in bl.note_label.text() and "沒有開始輸出" in bl.note_label.text(), bl.note_label.text())
    check("沒有錯誤", not errors, str(errors))
    win.close()
    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

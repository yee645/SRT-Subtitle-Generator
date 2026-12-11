# -*- coding: utf-8 -*-
"""
剪輯器 E-11a：剪好的影片順便燒字幕。核心在 test_burn_cut.py；這裡在剪輯器裡真的勾、真的輸出：
1. 匯出視窗「剪好的影片」那一段有〔字幕燒進畫面〕，預設不勾；「一鍵完成」說明講有剪輯就照時間軸輸出（E-16a2）。
2. 勾了寫進設定（關程式時存回）；提示講會照剪後時間燒、旁邊照樣附 .srt。
3. 勾著〔照剪點輸出〕：畫面上照剪後時間有字、旁邊有 .srt、狀態講字幕燒進畫面；接縫有轉場（走多軌那條路）也燒。
4. 勾著〔輸出多軌〕：也燒。
5. 不勾：照舊畫面沒字、只附 .srt。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過（核心在 test_burn_cut.py）")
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
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x180:r=25:d=6",
                    "-f", "lavfi", "-i", "sine=d=6", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", main], check=True)
    logo = os.path.join(tmp, "logo.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=32x32", "-frames:v", "1", logo],
                   check=True)

    def peak(path, t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "gray", "-"], capture_output=True).stdout
        return max(raw) if raw else -1

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["subtitle_style"] = dict(cfg.get("subtitle_style") or {}, font_size=60, text_color="#FFFFFF", position_y=0.5)
    win = ed.EditorWindow(cfg)
    win.apply_editor_theme("dark")
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    errors = []
    p._show_export_error = errors.append
    p._show_track_error = errors.append

    # ----- 1. 位置與說明 -----
    box = p.burn_box
    check("〔字幕燒進畫面〕在匯出視窗「剪好的影片」那一段",
          win.export_sections["video"].isAncestorOf(box) and box.text() == "字幕燒進畫面")
    check("預設不勾（照舊只附 .srt）", not box.isChecked() and p.burn_style() is None)
    check("「一鍵完成」說明講有剪點等剪輯就照時間軸輸出（E-16a2）", "照時間軸輸出剪好的影片" in ed.EXPORT_NOTES["finish"]
          and "剪點" in ed.EXPORT_NOTES["finish"] and "沒有剪輯照原片" in ed.EXPORT_NOTES["finish"])
    check("「剪好的影片」說明講勾了會照剪後時間燒", "字幕燒進畫面" in ed.EXPORT_NOTES["video"])
    check("提示講照剪後時間燒、旁邊照樣附 .srt", "剪後" in box.toolTip() and ".srt" in box.toolTip())
    check("FEATURE_MAP 有這一列（匯出）", any(path == "player_panel.burn_box" and where == "export"
                                         for _n, path, where in ed.FEATURE_MAP))

    # ----- 2. 設定 -----
    box.setChecked(True)
    check("勾了寫進設定", win.player_panel._config.get("qt_burn_cuts") is True)
    check("勾了：燒字幕樣式照字幕樣式面板", p.burn_style() == cfg["subtitle_style"], str(p.burn_style()))

    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 5.5)
    wait(100)
    p.set_cues([{"start": 0.5, "end": 1.5, "text": "████"}, {"start": 4.2, "end": 5.2, "text": "████"}])
    p._set_manual_cuts([(2.0, 4.0)])  # 剪後：0-2｜4-6 → 第二句 4.2 → 2.2
    wait(60)

    # ----- 3. 照剪點輸出 -----
    out = os.path.join(tmp, "cut.mp4")
    check("照剪點輸出：開始", p.export_cuts(out), str(errors))
    ok = wait_until(lambda: not p.exporter.busy and p.last_export is not None, 60000)
    wait(100)
    check("輸出好", ok and os.path.exists(out), str(errors))
    check("畫面上照剪後時間有字（第一句）", peak(out, 1.0) > 200, str(peak(out, 1.0)))
    check("第二句在剪後 2.6 秒", peak(out, 2.6) > 200, str(peak(out, 2.6)))
    check("兩句之間沒字", peak(out, 1.9) < 40, str(peak(out, 1.9)))
    check("旁邊照樣有 .srt", os.path.exists(os.path.join(tmp, "cut.srt")))
    check("狀態講字幕燒進畫面", "字幕燒進畫面" in p.cut_label.text(), p.cut_label.text())
    check("沒有留下暫存 ASS", not [n for n in os.listdir(tmp) if n.endswith(".ass")])

    p.seam_combo.setCurrentIndex(1)  # 接縫轉場：走多軌那條路（xfade）
    wait(60)
    p.last_export = None
    out2 = os.path.join(tmp, "cut_seam.mp4")
    check("接縫有轉場：照樣輸出", p.export_cuts(out2), str(errors))
    ok = wait_until(lambda: not p.exporter.busy and p.last_export is not None, 60000)
    check("接縫有轉場：也燒字幕", ok and peak(out2, 1.0) > 200, f"{peak(out2, 1.0)} {errors}")
    p.seam_combo.setCurrentIndex(0)
    wait(60)

    # ----- 4. 輸出多軌 -----
    p.add_track("overlays", logo, at=5.0)  # 有素材才能輸出多軌（放在第二句後面，不擋字）
    wait(80)
    out3 = os.path.join(tmp, "multi.mp4")
    p.last_assemble = None
    check("輸出多軌：開始", p.export_tracks(out3), str(errors))
    ok = wait_until(lambda: not p.track_exporter.busy and getattr(p, "last_assemble", None) is not None, 60000)
    wait(100)
    check("輸出多軌：也燒字幕", ok and peak(out3, 1.0) > 200, f"{peak(out3, 1.0)} {errors}")
    check("輸出多軌：狀態講字幕燒進畫面", "字幕燒進畫面" in p.track_label.text(), p.track_label.text())

    # ----- 5. 不勾 -----
    box.setChecked(False)
    check("取消勾選寫進設定", p._config.get("qt_burn_cuts") is False)
    p.last_export = None
    out4 = os.path.join(tmp, "plain.mp4")
    check("不勾：照剪點輸出", p.export_cuts(out4))
    ok = wait_until(lambda: not p.exporter.busy and p.last_export is not None, 60000)
    check("不勾：畫面沒字", ok and peak(out4, 1.0) < 40, str(peak(out4, 1.0)))
    check("不勾：照舊附 .srt、狀態不講燒進畫面", os.path.exists(os.path.join(tmp, "plain.srt"))
          and "燒進畫面" not in p.cut_label.text(), p.cut_label.text())
    check("沒有錯誤", not errors, str(errors))
    win.close()

    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

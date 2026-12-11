# -*- coding: utf-8 -*-
"""
剪輯器 E-16a2：④〔完成輸出〕照時間軸所見輸出（核心在 test_finishplan.py）。在剪輯器裡真的剪、真的輸出：
1. 沒開影片、沒剪輯：那句話跟以前一樣（照原片）。
2. 剪掉一段：那句話改成「照時間軸輸出」並列出剪輯；按下去出剪好的影片（照④的燒錄勾選，不管剪輯器上那一格）、
   剪後時間的 .srt＋其他勾選的格式；原片不動；品牌套版來源換成剪好的那一支；同名加編號。
3. ④沒勾燒錄：影片叫 _剪好、畫面沒字。
4. 有素材軌：走〔輸出多軌〕；只改輸出規格：也照時間軸（整支重新合成）。
5. 剪輯器上自己按〔照剪點輸出〕：④不接手。沒有 ffmpeg：不開始、講原因。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過（核心在 test_finishplan.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import output_panel as op  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import pipeline  # noqa: E402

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
    main_size = os.path.getsize(main)
    logo = os.path.join(tmp, "logo.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=32x32", "-frames:v", "1", logo],
                   check=True)

    def peak(path, t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "gray", "-"], capture_output=True).stdout
        return max(raw) if raw else -1

    def duration(path):
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True).stdout.strip()
        return float(out or 0)

    out_dir = os.path.join(tmp, "out")
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["subtitle_style"] = dict(cfg.get("subtitle_style") or {}, font_size=60, text_color="#FFFFFF", position_y=0.5)
    win = ed.EditorWindow(cfg)
    win.apply_editor_theme("dark")
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    out = win.output_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    errors = []
    p._show_export_error = errors.append
    p._show_track_error = errors.append

    # ----- 1. 沒開影片／沒剪輯：照原片 -----
    check("沒開影片：不照時間軸", out.timeline_plan() is None and p.timeline_edit_state() == {})
    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 5.5)
    wait(100)
    p.set_cues([{"start": 0.5, "end": 1.5, "text": "████"}, {"start": 4.2, "end": 5.2, "text": "████"}])
    out.dir_edit.setText(out_dir)
    out.format_boxes["vtt"].setChecked(True)
    out.burn_box.setChecked(True)
    out.refresh()
    check("沒剪輯：照原片、那句話跟以前一樣", out.timeline_plan() is None
          and out.plan_label.text() == "這次會輸出：" + pipeline.describe_output_plan(out.config, main),
          out.plan_label.text())

    # ----- 2. 剪掉一段 -----
    p._set_manual_cuts([(2.0, 4.0)])  # 剪後：0-2｜4-6 → 第二句 4.2 → 2.2
    wait(60)
    out.refresh()
    check("剪掉一段：照時間軸、列出剪輯", out.timeline_plan() is not None
          and "照時間軸輸出" in out.plan_label.text() and "剪掉 1 處" in out.plan_label.text(), out.plan_label.text())
    check("剪輯器上〔字幕燒進畫面〕沒勾（照④的勾選）", not p.burn_box.isChecked())
    check("開始", out.finish_output() is True, out.status_label.text() + str(errors))
    check("輸出中：忙、再按不會重跑、關視窗要問", out.busy() and out.burning() and out.finish_output() is False)
    ok = wait_until(lambda: not out.busy(), 90000)
    wait(100)
    video = os.path.join(out_dir, "main_subtitled.mp4")
    srt, vtt = os.path.join(out_dir, "main_subtitled.srt"), os.path.join(out_dir, "main_subtitled.vtt")
    check("做完：剪好的影片在輸出資料夾", ok and os.path.exists(video), f"{os.listdir(out_dir) if os.path.isdir(out_dir) else ''} {errors}")
    check("真的剪過（約 4 秒）", abs(duration(video) - 4.0) < 0.4, str(duration(video)))
    check("照④勾的燒錄：字幕燒進畫面", peak(video, 1.0) > 200, str(peak(video, 1.0)))
    check("第二句照剪後時間（2.6 秒有字）", peak(video, 2.6) > 200, str(peak(video, 2.6)))
    check("旁邊有剪後時間的 .srt 與勾的 .vtt", os.path.exists(srt) and os.path.exists(vtt))
    vtt_text = open(vtt, encoding="utf-8").read() if os.path.exists(vtt) else ""
    check("VTT 照剪後的時間（第二句 2.2 秒）", "00:00:02.200" in vtt_text, vtt_text)
    check("結果列出三個檔", out.last_outputs == [video, srt, vtt], str(out.last_outputs))
    check("狀態講照時間軸、放在哪個資料夾（E-16b）", "照時間軸" in out.status_label.text()
          and f"在 {out_dir}。" in out.status_label.text(), out.status_label.text())
    check("〔打開資料夾〕選中剪好的影片（E-16b）", out.reveal_btn.isEnabled() and out.reveal_target() == video)
    check("品牌套版來源換成剪好的那一支", out.branding.source_edit.text() == video)
    check("原片不動", os.path.getsize(main) == main_size)
    check("按鈕字回來", out.finish_btn.text() == "完成輸出（依輸出設定）" and out.finish_btn.isEnabled())

    check("再按一次：同名加編號、不覆蓋", out.finish_output() is True)
    wait_until(lambda: not out.busy(), 90000)
    check("第二支叫 (1)", os.path.exists(os.path.join(out_dir, "main_subtitled (1).mp4"))
          and os.path.exists(os.path.join(out_dir, "main_subtitled (1).vtt")), str(os.listdir(out_dir)))

    # ----- 3. 沒勾燒錄 -----
    out.burn_box.setChecked(False)
    out.format_boxes["vtt"].setChecked(False)
    check("沒勾燒錄：開始", out.finish_output() is True)
    wait_until(lambda: not out.busy(), 90000)
    plain = os.path.join(out_dir, "main_剪好.mp4")
    check("影片叫 _剪好、畫面沒字", os.path.exists(plain) and peak(plain, 1.0) < 40, str(os.listdir(out_dir)))
    check("只有影片＋.srt", out.last_outputs == [plain, os.path.join(out_dir, "main_剪好.srt")], str(out.last_outputs))

    # ----- 4. 素材軌、只改輸出規格 -----
    p.add_track("overlays", logo, at=5.0)
    wait(80)
    out.refresh()
    check("有素材軌：那句話列出素材軌", "素材軌 1 段" in out.plan_label.text(), out.plan_label.text())
    check("有素材軌：開始", out.finish_output() is True and out._timeline_job["kind"] == "tracks")
    wait_until(lambda: not out.busy(), 90000)
    multi = os.path.join(out_dir, "main_剪好 (1).mp4")
    check("多軌輸出好、也剪過", os.path.exists(multi) and abs(duration(multi) - 4.0) < 0.4, str(os.listdir(out_dir)))
    p.set_tracks_off({"overlays"})
    out.refresh()
    check("畫面軌隱藏中：不算素材軌（不輸出）", p.timeline_edit_state()["tracks"] == 0
          and "素材軌" not in out.plan_label.text() and "剪掉 1 處" in out.plan_label.text(), out.plan_label.text())
    p.set_tracks_off(set())
    p.tracks["overlays"].clear()
    p.refresh_tracks()
    p._set_manual_cuts([])
    wait(60)
    out.refresh()
    check("拿掉剪點與素材：回到照原片", out.timeline_plan() is None, str(p.timeline_edit_state()))
    box = p.spec_boxes["fps"]
    box.setCurrentIndex(next(i for i in range(box.count()) if box.itemData(i) != "source"))
    out.refresh()
    check("只改輸出規格：也照時間軸", "輸出規格" in out.plan_label.text(), out.plan_label.text())
    check("只改輸出規格：開始（整支重新合成）", out.finish_output() is True and out._timeline_job["kind"] == "tracks")
    wait_until(lambda: not out.busy(), 90000)
    whole = os.path.join(out_dir, "main_剪好 (2).mp4")
    check("整支（約 6 秒）", os.path.exists(whole) and abs(duration(whole) - 6.0) < 0.4, str(os.listdir(out_dir)))
    box.setCurrentIndex(box.findData("source"))

    # ----- 5. 剪輯器上自己按、沒有 ffmpeg -----
    p._set_manual_cuts([(2.0, 4.0)])
    wait(60)
    before = list(out.last_outputs)
    p.last_export = None
    check("剪輯器上自己按〔照剪點輸出〕", p.export_cuts(os.path.join(tmp, "self.mp4")))
    wait_until(lambda: not p.exporter.busy and p.last_export is not None, 60000)
    wait(100)
    check("④不接手（結果不變、不忙）", out.last_outputs == before and not out.busy())
    job = {"kind": "cuts", "plan": {"subtitles": []}, "media": main}
    out._timeline_job = job
    out._on_timeline_done("track_exporter", {"output": os.path.join(tmp, "other.mp4"), "subtitles": None})
    out._on_timeline_failed("track_exporter", "別的輸出失敗")
    check("等的是照剪點輸出：輸出多軌那邊做完或失敗不算", out._timeline_job is job and out.last_outputs == before)
    out._timeline_job = None
    real = op.ffmpeg_available
    op.ffmpeg_available = lambda: False
    check("沒有 ffmpeg：不開始、講原因", out.finish_output() is False and out.status_label.text() == op.NO_FFMPEG_TIMELINE)
    op.ffmpeg_available = real
    check("沒有錯誤", not errors, str(errors))
    win.close()

    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

# -*- coding: utf-8 -*-
"""
剪輯器 E-11f：匯出視窗「剪好的影片」的輸出規格（尺寸、幀率、品質、聲音）。
1. 位置：在匯出視窗「剪好的影片」那一段、FEATURE_MAP 有；四個選單都有提示；預設照原片，下面一行講「照原片」。
2. 設定：讀 qt_output_spec（壞的用預設）；改了寫回設定、下面一行跟著變。
3. 照剪點輸出：預設照舊走原本的剪法（cutmarks.render，不走多軌）；改了規格改走多軌輸出並帶規格，
   真的輸出 1920x1080 的片子 → 1280x720、30 格。
4. 輸出多軌、切片籃橫式：帶規格；切片籃直式照直式短片的設定（不帶）。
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
    from subtitle import assemble, cutmarks, shorts  # noqa: E402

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

    def probe(path):
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=width,height,r_frame_rate", "-of", "csv=p=0", path],
                             capture_output=True, text=True).stdout.strip().split(",")
        return (int(out[0]), int(out[1]), out[2]) if len(out) >= 3 else None

    main = os.path.join(tmp, "訪談.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=25:d=4",
                    "-f", "lavfi", "-i", "sine=duration=4", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", main], check=True)

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["qt_output_spec"] = {"resolution": "8k", "quality": "nonsense"}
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

    # ----- 1、2 -----
    section = win.export_sections["video"]
    check("四個選單在匯出「剪好的影片」那一段", all(section.isAncestorOf(b) for b in p.spec_boxes.values())
          and section.isAncestorOf(p.spec_label))
    check("FEATURE_MAP：輸出規格在匯出", any(path == "player_panel.spec_label" and where == "export"
                                       for _n, path, where in ed.FEATURE_MAP))
    check("四個選單都有提示", all(b.toolTip() for b in p.spec_boxes.values()))
    check("設定壞掉：用預設、講照原片", p.output_spec() == {"resolution": "source", "fps": "source",
                                                "quality": "standard", "audio": "192"}
          and "照原片" in p.spec_label.text(), str(p.output_spec()))
    check("設定壞掉：四個選單都有選到東西（不是空白）", all(b.currentIndex() >= 0 for b in p.spec_boxes.values()),
          str([b.currentIndex() for b in p.spec_boxes.values()]))
    p.spec_boxes["resolution"].setCurrentIndex(p.spec_boxes["resolution"].findData("720p"))
    p.spec_boxes["fps"].setCurrentIndex(p.spec_boxes["fps"].findData("30"))
    check("改了：寫回設定、下面一行跟著變", cfg["qt_output_spec"]["resolution"] == "720p"
          and cfg["qt_output_spec"]["fps"] == "30" and p.spec_label.text().startswith("720p、30 格"),
          f"{cfg['qt_output_spec']} {p.spec_label.text()}")

    # ----- 3 -----
    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 3.5)
    wait(100)
    p.mark_in, p.mark_out = 1.0, 2.0
    p._refresh_in_out()
    p.cut_marked_range()
    calls = []
    real_render, real_cut = assemble.render, cutmarks.render

    def spy_render(*a, **kw):
        calls.append(("assemble", kw.get("spec")))
        return real_render(*a, **kw)

    def spy_cut(*a, **kw):
        calls.append(("cut", None))
        return real_cut(*a, **kw)

    assemble.render, cutmarks.render = spy_render, spy_cut
    try:
        for b, key in ((p.spec_boxes["resolution"], "source"), (p.spec_boxes["fps"], "source")):
            b.setCurrentIndex(b.findData(key))
        out0 = os.path.join(tmp, "預設.mp4")
        check("預設：開始輸出", p.export_cuts(out0))
        wait_until(lambda: not p.exporter.busy)
        check("預設：照舊走原本的剪法（不走多軌）", calls == [("cut", None)], str(calls))
        check("預設：照原尺寸", probe(out0) == (1920, 1080, "25/1"), str(probe(out0)))
        calls.clear()
        p.spec_boxes["resolution"].setCurrentIndex(p.spec_boxes["resolution"].findData("720p"))
        p.spec_boxes["fps"].setCurrentIndex(p.spec_boxes["fps"].findData("30"))
        out1 = os.path.join(tmp, "720.mp4")
        check("改了規格：開始輸出", p.export_cuts(out1))
        wait_until(lambda: not p.exporter.busy)
        check("改了規格：走多軌輸出、帶規格", calls and calls[0][0] == "assemble" and calls[0][1]["resolution"] == "720p",
              str(calls))
        check("改了規格：真的 1280x720、30 格", probe(out1) == (1280, 720, "30/1"), str(probe(out1)) + str(errors))
        check("改了規格：剪的長度照舊（剪掉 1 秒）", abs(float(subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out1],
            capture_output=True, text=True).stdout or 0) - 3.0) < 0.15)

        # ----- 4 -----
        calls.clear()
        p.set_main_adjust({"brightness": 0.05})  # 多軌要有素材軌或畫面調整才輸出
        out2 = os.path.join(tmp, "多軌.mp4")
        check("輸出多軌：開始", p.export_tracks(out2))
        wait_until(lambda: not p.track_exporter.busy)
        check("輸出多軌：帶規格", calls and calls[0][1] and calls[0][1]["fps"] == "30", str(calls) + str(errors))
        calls.clear()
        shot = []
        real_short = shorts.cut_vertical_clip
        shorts.cut_vertical_clip = lambda *a, **kw: shot.append(kw) or real_short(*a, **kw)
        try:
            p.mark_in, p.mark_out = 0.0, 1.0
            p._refresh_in_out()
            p.add_to_basket()
            p.mark_in, p.mark_out = 2.0, 3.0
            p._refresh_in_out()
            p.add_to_basket()
            p.set_basket_vertical(1, True)
            folder = os.path.join(tmp, "籃")
            os.makedirs(folder)
            p.export_basket(folder)
            wait_until(lambda: not p.basket_busy(), 120000)
        finally:
            shorts.cut_vertical_clip = real_short
        check("切片籃橫式：帶規格", [c for c in calls if c[0] == "assemble"] == [("assemble", p.output_spec())], str(calls))
        check("切片籃直式：照直式短片（不走多軌、不帶規格）", len(shot) == 1 and "spec" not in shot[0])
        outs = p.last_basket_export or []
        check("切片籃橫式：真的 1280x720", outs and probe(outs[0])[:2] == (1280, 720), str(outs))
    finally:
        assemble.render, cutmarks.render = real_render, real_cut

    win.close()
    wait(50)

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

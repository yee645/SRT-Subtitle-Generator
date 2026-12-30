# -*- coding: utf-8 -*-
"""
E-33i：直式短片的字幕另外放大字（`subtitle/shorts.py`、`gui_qt/review_panel.py`、`gui_qt/player.py`）。

橫式與直式共用一份字幕樣式；直式畫面窄，字要大一點。這裡加「直式字級」倍數，只影響直式輸出。
1. 設定：預設 1 倍；夾在 0.5～3 倍；不是數字回預設。
2. apply_font_scale：字級與外框照倍數放大、其餘不變、不改傳進來的樣式；1 倍原樣回傳。
3. 放大好的樣式交給 cut_vertical_clip：燒進直式短片的 ASS 用放大後的字級（真的跑 ffmpeg）；
   cut_vertical_clip 的參數不加新的（既有公開介面，`tests/test_v1520.py` 比對簽名）。
4. 剪輯器：智慧剪輯「直式短片」頁有〔直式字級〕；改了寫回設定；直式短片與切片籃的直式段落交出去的樣式都照倍數放大。
"""
import copy
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import shorts  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
check("預設 1 倍", shorts.resolve_shorts_settings(None)["font_scale"] == 1.0)
check("照設定", shorts.resolve_shorts_settings({"shorts": {"font_scale": 1.6}})["font_scale"] == 1.6)
check("太大夾到 3 倍", shorts.resolve_shorts_settings({"shorts": {"font_scale": 9}})["font_scale"] == 3.0)
check("太小夾到 0.5 倍", shorts.resolve_shorts_settings({"shorts": {"font_scale": 0.1}})["font_scale"] == 0.5)
check("不是數字回預設", shorts.resolve_shorts_settings({"shorts": {"font_scale": "大"}})["font_scale"] == 1.0)

# ----- 2 -----
style = {"font_size": 40, "stroke_width": 3, "text_color": "#FFFFFF", "position_y": 0.8}
big = shorts.apply_font_scale(style, 1.5)
check("字級照倍數放大", big["font_size"] == 60, str(big))
check("外框一起放大", big["stroke_width"] == 4 or big["stroke_width"] == 5, str(big))
check("其餘樣式不變", big["text_color"] == "#FFFFFF" and big["position_y"] == 0.8)
check("不改傳進來的樣式", style["font_size"] == 40 and style["stroke_width"] == 3)
check("1 倍原樣回傳", shorts.apply_font_scale(style, 1.0) is style)
check("沒有樣式：照舊 None", shorts.apply_font_scale(None, 2.0) is None)
check("沒寫字級：照預設 26 放大", shorts.apply_font_scale({"text_color": "#FFF"}, 2.0)["font_size"] == 52)

# ----- 3 -----
tmp = tempfile.mkdtemp()
video = os.path.join(tmp, "src.mp4")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=25:d=3",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-c:v", "libx264", "-preset", "ultrafast",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", video], check=True)
seen = []
real_ass = shorts.cues_to_ass


def spy_ass(cues, style=None, **kw):
    seen.append(dict(style or {}))
    return real_ass(cues, style, **kw)


shorts.cues_to_ass = spy_ass
cues = [{"start": 0.2, "end": 1.5, "text": "直式字幕"}]
try:
    shorts.cut_vertical_clip(video, 0.0, 2.0, os.path.join(tmp, "a.mp4"),
                             style=shorts.apply_font_scale(dict(style), 2.0), cues=cues, resolution=(180, 320))
    shorts.cut_vertical_clip(video, 0.0, 2.0, os.path.join(tmp, "b.mp4"), style=dict(style), cues=cues,
                             resolution=(180, 320))
finally:
    shorts.cues_to_ass = real_ass
check("直式短片：燒進去的字級照倍數（2 倍 → 80）", len(seen) == 2 and seen[0].get("font_size") == 80, str(seen))
check("沒給倍數：照字幕樣式", len(seen) == 2 and seen[1].get("font_size") == 40, str(seen))
import inspect  # noqa: E402
check("cut_vertical_clip 沒有加新參數", "font_scale" not in inspect.signature(shorts.cut_vertical_clip).parameters)
check("輸出檔都有", all(os.path.getsize(os.path.join(tmp, n)) > 0 for n in ("a.mp4", "b.mp4")))

# ----- 4 -----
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
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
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

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p._show_project_message = lambda *a: None
    p._show_track_error = lambda *a: None
    rp = win.review_panel
    spin = rp.shorts_font_spin
    check("直式短片頁有〔直式字級〕、預設 1 倍", spin.value() == 1.0 and spin.suffix().strip() == "倍")
    check("提示講只影響直式、橫式不受影響", "直式" in spin.toolTip() and "橫式影片不受影響" in spin.toolTip(),
          spin.toolTip())
    spin.setValue(1.5)
    check("改了就寫回設定（不必先輸出）", p._config["shorts"].get("font_scale") == 1.5, str(p._config.get("shorts")))
    check("shorts_settings 帶倍數", rp.shorts_settings()["font_scale"] == 1.5)

    calls = []
    real_cut = shorts.cut_vertical_clip

    def spy(*args, **kw):
        calls.append(kw)
        return real_cut(*args, **kw)

    shorts.cut_vertical_clip = spy
    try:
        rp.shorter._run(video, [{"start": 0.0, "end": 1.5}], tmp, "src", rp.shorts_settings(), dict(style), cues)
        check("直式短片輸出：樣式照倍數放大（40 → 60）", calls and (calls[-1].get("style") or {}).get("font_size") == 60,
              str(calls[-1:]))
        p.open_video(video)
        wait_until(lambda: p.timeline.duration > 2.5)
        wait(100)
        p.set_cues([dict(c) for c in cues])
        p._set_basket([{"start": 0.0, "end": 1.5, "name": "直的", "vertical": True}])
        p.burn_box.setChecked(True)
        out_dir = os.path.join(tmp, "切片")
        os.makedirs(out_dir)
        before = len(calls)
        check("切片籃開始輸出", p.export_basket(out_dir))
        wait_until(lambda: not p.basket_busy(), 120000)
        wait(50)
        base = int(p.burn_style().get("font_size", 26))
        check("切片籃的直式段落：樣式照倍數放大", len(calls) == before + 1
              and (calls[-1].get("style") or {}).get("font_size") == int(round(base * 1.5)),
              f"{base} {calls[before:]} {p.basket_note}")
    finally:
        shorts.cut_vertical_clip = real_cut
    win.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

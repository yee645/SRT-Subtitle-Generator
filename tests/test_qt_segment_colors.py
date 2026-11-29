# -*- coding: utf-8 -*-
"""
剪輯器版面 E-9q：智慧剪輯的分類色走色票（hallmark 審查 Floor 1：顏色都走色票）。

之前段落色條、圖例的 ■、清單的底色用 `subtitle/review.py` 寫死的四個顏色，不跟主題。
1. 色票 `segment.highlight／review／silence／normal` 兩套都有（顏色寫在規格色表，test_designtokens 比對）。
2. 剪輯器：圖例、色條（實際畫出來的像素）、清單底色都是現在主題的色票。
3. 切換深淺色：三處跟著換；清單選取不變。
4. 四頁籤照舊用原本的四個顏色。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過分類色")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtGui import QColor  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import app as qt_app  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import designtokens as dt  # noqa: E402
    from subtitle import exporter, review  # noqa: E402

    KEYS = ("highlight", "review", "silence", "normal")
    # ----- 1 -----
    for th in dt.THEMES:
        check(f"{th}：四個分類色票都有", all(f"segment.{k}" in dt.TOKENS[th] for k in KEYS))
    check("深淺兩套的分類色不一樣（真的跟主題）",
          any(dt.TOKENS["dark"][f"segment.{k}"] != dt.TOKENS["light"][f"segment.{k}"] for k in KEYS))

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, limit=60000):
        waited = 0
        while not cond() and waited < limit:
            wait(50)
            waited += 50
        return cond()

    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=22050", "-t", "20", "-pix_fmt", "yuv420p",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", main], check=True)
    srt = os.path.join(tmp, "main.srt")
    exporter.export([{"start": 1.0, "end": 4.0, "text": "大家好今天要來介紹這台新的相機"},
                     {"start": 8.0, "end": 11.0, "text": "天啊這個畫質也太誇張了吧！真的超級無敵厲害！"},
                     {"start": 15.0, "end": 18.0, "text": "最後總結一下這台相機值得買"}], srt)

    def state(rp, theme_name):
        """(圖例對不對, 色條像素對不對, 清單底色對不對) 對照 theme_name 的色票。"""
        want = {k: dt.TOKENS[theme_name][f"segment.{k}"] for k in KEYS}
        legend_ok = all(want[k] in rp.legend_marks[k].styleSheet() for k in rp.legend_marks)
        img = rp.strip.grab().toImage()
        ratio = img.devicePixelRatio()
        strip_ok, tint_ok, seen = True, True, 0
        for (x0, x1), item in zip(rp.strip.spans(), rp.items):
            if not item["keep"] or x1 - x0 < 6:
                continue
            got = img.pixelColor(int((x0 + x1) / 2 * ratio), int(20 * ratio)).name()
            strip_ok &= got == want[review.categorize(item)]
            seen += 1
        for row_n, index in enumerate(rp.visible):
            category = review.categorize(rp.items[index])
            if category == "normal":
                continue
            color = rp.tree.topLevelItem(row_n).background(0).color()
            tint_ok &= color.name() == want[category] and color.alpha() == 55
        return legend_ok, strip_ok and seen > 0, tint_ok

    ed.apply_initial_theme(app, "dark")
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "dark"
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    rp = win.review_panel
    p = win.player_panel
    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 0)
    p.load_subtitles(srt)
    wait(300)
    win.show_section("smart")
    check("（準備）分析完", rp.start_analysis() is True and wait_until(lambda: not rp.busy()) and bool(rp.items))
    wait(50)
    check("（準備）有非一般的段落（看得到清單底色）",
          any(review.categorize(rp.items[i]) != "normal" for i in rp.visible))

    # ----- 2 -----
    legend_ok, strip_ok, tint_ok = state(rp, "dark")
    check("深色：圖例的 ■ 是色票", legend_ok)
    check("深色：色條畫出來的顏色是色票", strip_ok)
    check("深色：清單底色是色票（透明度照舊 55）", tint_ok)
    check("色條與面板共用同一份顏色", rp.strip.colors is rp.category_colors)

    # ----- 3 -----
    rp.tree.topLevelItem(1).setSelected(True)
    before = rp.selected_segments()
    win.apply_editor_theme("light")
    wait(50)
    legend_ok, strip_ok, tint_ok = state(rp, "light")
    check("換淺色：圖例跟著換", legend_ok)
    check("換淺色：色條跟著換", strip_ok)
    check("換淺色：清單底色跟著換", tint_ok)
    check("換淺色：清單選取不變", rp.selected_segments() == before and before, (before, rp.selected_segments()))

    # ----- 4 -----（先換回深色：淺色色票剛好跟原本的四個顏色一樣，看不出有沒有改到共用的那份）
    win.apply_editor_theme("dark")
    wait(30)
    check("換回深色：三處跟著換回來", all(state(rp, "dark")))
    tabs = qt_app.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    trp = tabs.review_panel
    check("四頁籤：照舊用原本的四個顏色", trp.category_colors == review.CATEGORY_COLORS
          and trp.strip.colors == review.CATEGORY_COLORS
          and all(review.CATEGORY_COLORS[k] in trp.legend_marks[k].styleSheet() for k in trp.legend_marks))
    check("四頁籤：改面板的顏色不會動到 review.CATEGORY_COLORS 本身", review.CATEGORY_COLORS["highlight"] == "#2e9e44")

    for w in (win, tabs):
        w.player_panel._ask_discard = lambda *a: "discard"
        w.player_panel._ask_project_discard = lambda *a: "discard"
        w.player_panel.shutdown()
        w.close()
    wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("智慧剪輯的分類色走色票（E-9q）測試全數通過。")

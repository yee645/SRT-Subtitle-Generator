# -*- coding: utf-8 -*-
"""
剪輯器 E-19f：文字卡的字型、描邊粗細與描邊顏色。

第三次群體試用評估：文字卡的資料格式本來就有 font、stroke、stroke_color，屬性面板沒開放。
1. 選了文字：屬性面板看得到字型、描邊、描邊顏色，照現在的值填（預設字型、描邊 3）；選疊加時看不到。
2. 改字型（選單選、自己打完）：寫回、能過 normalize；打成空的不改、回到原本的字型。
3. 描邊粗細：寫回；連續調整併成一筆復原；夾在 STROKE_RANGE 裡。
4. 描邊顏色：問了就改、取消不改；按鈕的提示寫顏色名字；開了底板提示寫「不畫描邊」。
5. 輸出的 ASS 照新的字型與描邊（樣式那一行）。
6. 沒選文字時按這幾個不動作。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過文字卡字型與描邊")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import texttrack  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, limit=20000):
        waited = 0
        while not cond() and waited < limit:
            wait(50)
            waited += 50
        return cond()

    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x305080:s=640x360:rate=25:d=8",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", main], check=True)

    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"
    p._show_project_message = lambda *a: None
    errors = []
    p._show_track_error = errors.append
    t = p.timeline

    # ----- 6（沒選）-----
    check("沒選文字：描邊顏色不問", not p.choose_text_stroke_color())
    check("沒選文字：字型不改", not p._on_text_font())

    p.open_video(main)
    check("（準備）片子開了", wait_until(lambda: p.media_duration() > 7.5))
    wait(100)
    check("（準備）加一段文字", p.add_text(at=1.0, text="標題"))
    wait(50)

    # ----- 1 -----
    check("字型、描邊、描邊顏色看得到", p.text_font_box.isVisible() and p.text_stroke_spin.isVisible()
          and p.text_stroke_color_btn.isVisible())
    check("字型照預設", p.text_font_box.currentText() == texttrack.DEFAULTS["font"], p.text_font_box.currentText())
    check("描邊照預設 3", p.text_stroke_spin.value() == texttrack.DEFAULTS["stroke"])
    check("描邊顏色提示寫名字", "黑色" in p.text_stroke_color_btn.toolTip(), p.text_stroke_color_btn.toolTip())
    check("有提示", bool(p.text_font_box.toolTip()) and bool(p.text_stroke_spin.toolTip()))

    # ----- 2 -----
    p.text_font_box.setCurrentIndex(p.text_font_box.findText("標楷體"))
    p.text_font_box.activated.emit(p.text_font_box.currentIndex())
    wait(20)
    check("選字型寫回", p.tracks["texts"][0].get("font") == "標楷體", p.tracks["texts"][0])
    p.text_font_box.setEditText("Noto Sans CJK TC")
    p.text_font_box.lineEdit().editingFinished.emit()
    wait(20)
    check("自己打字型寫回", p.tracks["texts"][0].get("font") == "Noto Sans CJK TC", p.tracks["texts"][0])
    before_errors = len(errors)
    p.text_font_box.setEditText("   ")
    p.text_font_box.lineEdit().editingFinished.emit()
    wait(20)
    check("打成空的不改", p.tracks["texts"][0].get("font") == "Noto Sans CJK TC")
    check("打成空的回到原本的字型", p.text_font_box.currentText() == "Noto Sans CJK TC", p.text_font_box.currentText())
    check("打成空的不算錯（不跳錯誤說明）", len(errors) == before_errors, errors)
    p.text_font_box.setEditText("壞,字型")
    p.text_font_box.lineEdit().editingFinished.emit()
    wait(20)
    check("壞的字型名稱不收、講原因", p.tracks["texts"][0].get("font") == "Noto Sans CJK TC" and errors, errors)

    # ----- 3 -----
    p.history.end_merge()
    p.text_stroke_spin.setValue(5)
    p.text_stroke_spin.setValue(6)
    wait(20)
    check("描邊寫回", p.tracks["texts"][0].get("stroke") == 6, p.tracks["texts"][0])
    p.history.end_merge()
    p.undo()
    wait(20)
    check("連續調整一筆復原", texttrack.style_of(p.tracks["texts"][0])["stroke"] == 3, p.tracks["texts"][0])
    check("復原後數字框跟著", p.text_stroke_spin.value() == 3)
    p.redo()
    wait(20)
    check("描邊範圍照 STROKE_RANGE", (p.text_stroke_spin.minimum(), p.text_stroke_spin.maximum())
          == texttrack.STROKE_RANGE)

    # ----- 4 -----
    p._ask_color = lambda current: "#FF0000"
    check("描邊顏色：問了就改", p.choose_text_stroke_color() and p.tracks["texts"][0].get("stroke_color") == "#FF0000")
    check("描邊顏色提示跟著", "紅色" in p.text_stroke_color_btn.toolTip(), p.text_stroke_color_btn.toolTip())
    p._ask_color = lambda current: None
    check("描邊顏色：取消不改", not p.choose_text_stroke_color() and p.tracks["texts"][0]["stroke_color"] == "#FF0000")
    p.text_box_box.setChecked(True)
    wait(20)
    check("開了底板：提示寫不畫描邊", "不畫描邊" in p.text_stroke_color_btn.toolTip())
    p.text_box_box.setChecked(False)
    wait(20)
    norm = texttrack.normalize_item(p.tracks["texts"][0], 8.0)
    check("改完能過 normalize、值都留著", (norm.get("font"), norm.get("stroke"), norm.get("stroke_color"))
          == ("Noto Sans CJK TC", 6, "#FF0000"), norm)

    # ----- 5 -----
    ass = texttrack.to_ass(p.tracks["texts"], 1920, 1080)
    style_line = next(line for line in ass.splitlines() if line.startswith("Style:"))
    check("ASS 樣式照新的字型", "Noto Sans CJK TC" in style_line, style_line)
    check("ASS 樣式照新的描邊顏色", "&H000000FF" in style_line.upper() or "&H0000FF" in style_line.upper(), style_line)

    # ----- 1（換選別段，照那一段填）-----
    check("（準備）再加一段", p.add_text(at=5.0, text="第二段"))
    wait(20)
    check("選第二段：字型照它的（預設）", p.text_font_box.currentText() == texttrack.DEFAULTS["font"],
          p.text_font_box.currentText())
    check("選第二段：描邊照它的（3）", p.text_stroke_spin.value() == 3)
    t.select_track_item("texts", 0, seek=False)
    wait(20)
    check("選回第一段：字型照它的", p.text_font_box.currentText() == "Noto Sans CJK TC", p.text_font_box.currentText())

    # ----- 1（疊加）-----
    t.select_track_item("", -1)
    wait(20)
    check("沒選：字型看不到", not p.text_font_box.isVisible())

    p.shutdown()
    win.close()
    wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("文字卡字型與描邊（E-19f）測試全數通過。")

# -*- coding: utf-8 -*-
"""
剪輯器 E-13b1：字幕樣式模板（gui_qt/style_templates.py、字幕樣式視窗最上面一排）。

規則在 test_styletemplates.py；這裡驗介面：

1. 打開字幕樣式（屬性面板的〔字幕樣式…〕）：最上面一排模板縮圖；現在的樣式正好是哪一個就亮哪一個；
   光是打開不動到樣式。
2. 縮圖用現在的影片畫面當底（不是灰底），字真的畫上去（縮圖下方有亮的字）；頂部模板的字在上面。
3. 按一個模板：播放器上的字立刻照模板變（字級、顏色）；下面的控件跟著擺好；字型、重點字詞不被換掉；
   那一顆亮起來。
4. 套完微調（字級 +1）：模板一個都不亮；設定照樣寫進這次開啟的設定。
5. 套完存成習慣設定（沿用〔另存新樣式〕）：之後叫回來就是那一組。
6. 還沒開影片：縮圖用灰底、照樣能套。
7. 深淺主題切換不出錯。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過字幕樣式模板的介面（規則在 test_styletemplates.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtGui import QColor, QFontDatabase  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import style_templates as stq  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import styletemplates  # noqa: E402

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

    def bright_rows(image):
        """縮圖裡有很亮（> 200）的像素的那幾列。"""
        rows = []
        for y in range(image.height()):
            if any(QColor(image.pixel(x, y)).lightness() > 200 for x in range(0, image.width(), 2)):
                rows.append(y)
        return rows

    # 綠色底的影片：縮圖底色看得出是不是影片畫面
    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x208040:size=640x360:rate=30:d=6",
                    "-f", "lavfi", "-i", "sine=frequency=150:sample_rate=48000:d=6", "-c:v", "libx264",
                    "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", main], check=True)

    families = QFontDatabase.families()
    have = next((f for f in ("WenQuanYi Zen Hei", "Noto Sans CJK TC", "DejaVu Sans") if f in families), families[0])
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "dark"
    cfg["subtitle_style"] = {"position_x": 0.5, "position_y": 0.88, "font_family": have, "font_size": 26,
                             "text_color": "#ffffff", "stroke_color": "#000000", "stroke_width": 2,
                             "emphasis_enabled": False, "emphasis_color": "#FFD700", "emphasis_words": "今天",
                             "dynamic_mode": "off"}
    ed.apply_initial_theme(app, "dark")

    # ----- 6（先驗：還沒開影片）-----
    win0 = ed.EditorWindow(copy.deepcopy(cfg))
    win0.show()
    wait(50)
    win0.player_panel._ask_discard = lambda *a, **k: "discard"
    win0.player_panel._ask_project_discard = lambda *a, **k: "discard"
    dlg0 = win0.cue_panel.open_style()
    plain = stq.plain_background()
    check("沒開影片：縮圖用灰底", dlg0.template_strip.backdrop is None
          and not dlg0.template_strip.buttons["classic"].icon().isNull())
    dlg0.apply_template("cinema")
    check("沒開影片：照樣能套", win0.player_panel._config["subtitle_style"]["font_size"] == 22)
    dlg0.close()
    win0.close()

    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    panel = win.player_panel
    panel._ask_discard = lambda *a, **k: "discard"
    panel._ask_project_discard = lambda *a, **k: "discard"
    panel.open_video(main)
    wait_until(lambda: panel.player.duration() > 0)
    panel.set_cues([{"start": 0.0, "end": 6.0, "text": "大家好今天聊剪輯"}])
    panel.player.setPosition(1000)
    wait_until(lambda: panel.player.position() == 1000, 5000)
    wait(200)
    item = panel.subtitle_item

    # ----- 1 -----
    QTest.mouseClick(win.cue_style_btn, Qt.LeftButton)
    wait(150)
    dlg = win.cue_panel.style_dialog
    strip = dlg.template_strip
    check("最上面一排模板", strip.isVisible() and len(strip.buttons) == len(styletemplates.TEMPLATES)
          and strip.title() == "樣式模板")
    check("每顆都有縮圖、名稱、說明", all(not b.icon().isNull() and b.text() and "：" in b.toolTip()
                                 for b in strip.buttons.values()))
    check("現在的樣式＝白字黑邊：那一顆亮", strip.buttons["classic"].isChecked()
          and sum(b.isChecked() for b in strip.buttons.values()) == 1)
    check("光是打開不動到樣式", cfg["subtitle_style"]["text_color"] == "#ffffff")

    # ----- 2 -----
    back = strip.backdrop
    check("縮圖用影片畫面當底（綠色）", back is not None and QColor(back.pixel(4, 4)).green() > 100
          and QColor(back.pixel(4, 4)).red() < 80, str(back and QColor(back.pixel(4, 4)).getRgb()))
    thumb = stq.render(styletemplates.preview_style("classic", dlg.current()), back)
    rows = bright_rows(thumb)
    check("字真的畫上去、在下方", rows and min(rows) > thumb.height() * 0.5, str(rows[:3]))
    top_rows = bright_rows(stq.render(styletemplates.preview_style("top", dlg.current()), back))
    check("頂部模板的字在上面", top_rows and max(top_rows) < thumb.height() * 0.5, str(top_rows[-3:]))
    check("沒有底的縮圖不是影片色", QColor(plain.pixel(4, 4)).green() < 120)

    # ----- 3 -----
    small = item.mapRectToScene(item.boundingRect()).height()
    QTest.mouseClick(strip.buttons["variety"], Qt.LeftButton)
    wait(80)
    style = panel._config["subtitle_style"]
    check("套用：設定換成模板的", style["font_size"] == 34 and style["text_color"] == "#FFE14D"
          and style["emphasis_enabled"] and style["emphasis_color"] == "#FF4040")
    check("播放器上的字立刻變大", item.mapRectToScene(item.boundingRect()).height() > small * 1.15
          and panel._style["font_size"] == 34)
    check("控件跟著擺好", dlg.size_spin.value() == 34 and dlg.stroke_spin.value() == 5 and dlg.emphasis_box.isChecked()
          and "#FFE14D" in dlg.color_buttons["text_color"].text())
    check("字型、重點字詞沒被換掉", style["font_family"] == have and style["emphasis_words"] == "今天"
          and dlg.emphasis_edit.text() == "今天")
    check("那一顆亮、別的不亮", strip.buttons["variety"].isChecked() and not strip.buttons["classic"].isChecked())

    # ----- 4 -----
    dlg.size_spin.setValue(35)
    wait(30)
    check("微調過：一個都不亮", not any(b.isChecked() for b in strip.buttons.values()))
    check("微調照樣寫進設定", panel._config["subtitle_style"]["font_size"] == 35)
    QTest.mouseClick(strip.buttons["variety"], Qt.LeftButton)
    check("再按一次：回到模板的", panel._config["subtitle_style"]["font_size"] == 34 and strip.buttons["variety"].isChecked())

    # ----- 5 -----
    box = dlg.preset_box
    box._ask_name = lambda *a, **k: "我的綜藝"
    box.save_new_btn.click()
    QTest.mouseClick(strip.buttons["classic"], Qt.LeftButton)
    check("套回白字黑邊", panel._config["subtitle_style"]["font_size"] == 26)
    saved = panel._config.get("presets", {}).get("我的綜藝")
    check("存成習慣設定（沿用現有的）", saved is not None and saved["subtitle_style"]["font_size"] == 34
          and saved["subtitle_style"]["text_color"] == "#FFE14D", str(saved and saved["subtitle_style"]))

    # ----- 7 -----
    win.toggle_theme()
    wait(50)
    dlg.reload()
    check("換主題、重開不出錯", dlg.isVisible() and not strip.buttons["classic"].icon().isNull())
    dlg.close()
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("字幕樣式模板（E-13b1）介面測試全數通過。")

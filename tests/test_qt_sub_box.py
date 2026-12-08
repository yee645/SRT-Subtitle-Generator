# -*- coding: utf-8 -*-
"""
剪輯器 E-13b2：字幕底條的介面（字幕樣式視窗「底條」那一列、播放器預覽）。規則與真的燒在 test_subbox.py。

1. 字幕外觀裡有「底條」：預設沒勾、顏色／不透明／留邊不能改；樣式不寫底條欄位。
2. 勾起來：樣式記下四個欄位；顏色、不透明、留邊能改；選色取消不變、選了就換。
3. 預覽：一行一塊底條（含留邊，照 1080 高等比縮放）、顏色含透明度；開了底條字不畫邊框；位置跟沒底條時一樣。
4. 兩行字：兩塊，上面短的那一塊比較窄。
5. 存專案再開照樣；〔還原成打開時的樣式〕回到沒底條、預覽不畫。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過字幕底條的介面（規則在 test_subbox.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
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
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x208040:size=640x360:rate=30:d=6",
                    "-f", "lavfi", "-i", "sine=frequency=150:sample_rate=48000:d=6", "-c:v", "libx264",
                    "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", main], check=True)

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "dark"
    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"
    p.open_video(main)
    wait_until(lambda: p.player.duration() > 0)
    wait(100)
    p.set_cues([{"start": 1.0, "end": 3.0, "text": "字幕重點測試"}, {"start": 4.0, "end": 5.5, "text": "短\n比較長的第二行"}])
    item = p.subtitle_item
    p._show_at(2000)
    plain_pos = item.pos()
    plain_rect = item.text_rect()

    # ----- 1 -----
    dlg = win.cue_panel.open_style()
    check("字幕外觀裡有底條", dlg.look_box.isAncestorOf(dlg.box_check) and dlg.box_check.text() == "底條")
    check("預設沒勾、其他不能改", not dlg.box_check.isChecked() and not dlg.box_color_btn.isEnabled()
          and not dlg.box_opacity_spin.isEnabled() and not dlg.box_padding_spin.isEnabled())
    check("樣式不寫底條欄位", not any(k.startswith("box_") for k in p._config["subtitle_style"]))
    check("預覽沒底條、有邊框", item.box() is None and item.line_boxes() == [])

    # ----- 2 -----
    dlg.box_check.setChecked(True)
    style = p._config["subtitle_style"]
    check("勾起來：記下四個欄位（預設黑、60%、留邊 10）",
          (style.get("box_enabled"), style.get("box_color"), style.get("box_opacity"), style.get("box_padding"))
          == (True, "#000000", 60, 10), str(style))
    check("顏色、不透明、留邊能改", dlg.box_color_btn.isEnabled() and dlg.box_opacity_spin.isEnabled()
          and dlg.box_padding_spin.isEnabled())
    dlg._ask_color = lambda current, title: None
    check("選色取消：不變", dlg.choose_box_color() is None and p._config["subtitle_style"]["box_color"] == "#000000")
    dlg._ask_color = lambda current, title: "#1a2b3c"
    check("選了就換（大寫）", dlg.choose_box_color() == "#1A2B3C"
          and p._config["subtitle_style"]["box_color"] == "#1A2B3C" and "#1A2B3C" in dlg.box_color_btn.text())
    dlg.box_opacity_spin.setValue(80)
    check("改不透明馬上記下來", p._config["subtitle_style"]["box_opacity"] == 80)
    dlg.box_padding_spin.setValue(20)
    check("不透明、留邊記下來", p._config["subtitle_style"]["box_opacity"] == 80
          and p._config["subtitle_style"]["box_padding"] == 20)

    # ----- 3 -----
    p._show_at(2000)
    color, pad = item.box()
    h = p._video_rect().height()
    check("預覽：顏色含透明度", color.name().upper() == "#1A2B3C" and abs(color.alphaF() - 0.8) < 0.01,
          f"{color.name()} {color.alphaF()}")
    check("預覽：留邊照 1080 高等比縮放", abs(pad - 20 * h / 1080) < 1e-6, f"{pad} {h}")
    boxes = item.line_boxes()
    check("預覽：一行一塊、比字多出留邊", len(boxes) == 1 and boxes[0].width() > item.text_rect().width()
          and abs(boxes[0].left() - (item.text_rect().left() - pad)) < 1.0, str(boxes))
    check("預覽：位置跟沒底條時一樣", abs(item.text_rect().width() - plain_rect.width()) < 0.5
          and abs((item.pos().x() + item.text_rect().left()) - (plain_pos.x() + plain_rect.left())) < 0.5
          and abs((item.pos().y() + item.text_rect().bottom()) - (plain_pos.y() + plain_rect.bottom())) < 0.5,
          f"{item.pos()} {plain_pos}")
    def dark_pixels(it):
        """把字幕項目畫在白底上，數接近黑色（邊框色）的點。"""
        rect = it.boundingRect()
        img = QImage(int(rect.width()) + 2, int(rect.height()) + 2, QImage.Format_ARGB32)
        img.fill(QColor("#FFFFFF"))
        painter = QPainter(img)
        painter.translate(-rect.left() + 1, -rect.top() + 1)
        it.paint(painter, None)
        painter.end()
        return sum(1 for y in range(img.height()) for x in range(0, img.width(), 2)
                   if QColor(img.pixel(x, y)).lightness() < 30)

    dlg._ask_color = lambda current, title: "#ff0000"
    dlg.choose_box_color()
    p._show_at(2000)
    with_box = dark_pixels(item)
    dlg._ask_color = lambda current, title: "#1a2b3c"
    dlg.choose_box_color()
    dlg.box_check.setChecked(False)
    p._show_at(2000)
    without = dark_pixels(item)
    dlg.box_check.setChecked(True)
    p._show_at(2000)
    check("開了底條字不畫邊框（紅底條上沒有黑邊；沒底條時有）", with_box == 0 and without > 10, f"{with_box} {without}")
    image_box = item.boundingRect()
    check("預覽：範圍包住底條", all(image_box.contains(b) for b in boxes))

    # ----- 4 -----
    p._show_at(4500)
    two = item.line_boxes()
    check("兩行：兩塊、上面短的比較窄", len(two) == 2 and two[0].width() < two[1].width() * 0.6
          and two[0].bottom() <= two[1].top() + 2 * pad + 0.5, str(two))

    # ----- 5 -----
    state = p.project_state()
    check("專案記下底條", state["style"].get("box_enabled") is True and state["style"].get("box_opacity") == 80)
    win2 = ed.EditorWindow(copy.deepcopy(cfg))
    win2.show()
    wait(50)
    p2 = win2.player_panel
    p2._ask_discard = lambda *a, **k: "discard"
    p2._ask_project_discard = lambda *a, **k: "discard"
    p2.apply_project(copy.deepcopy(state))
    wait(50)
    dlg2 = win2.cue_panel.open_style()
    check("再開：照樣有底條", dlg2.box_check.isChecked() and dlg2.box_opacity_spin.value() == 80
          and dlg2.box_padding_spin.value() == 20 and "#1A2B3C" in dlg2.box_color_btn.text())
    dlg2.close()
    win2.close()
    dlg.reset()
    p._show_at(2000)
    check("還原：沒底條、預覽不畫、樣式不寫欄位", not dlg.box_check.isChecked() and item.box() is None
          and not any(k.startswith("box_") for k in p._config["subtitle_style"]))
    dlg.close()
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("字幕底條（E-13b2）介面測試全數通過。")

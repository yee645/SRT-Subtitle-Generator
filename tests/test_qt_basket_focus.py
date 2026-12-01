# -*- coding: utf-8 -*-
"""
剪輯器 E-11j2：切片籃每一段自己的直式焦點（在預覽上拖直式框）。

雙人 Podcast：左半紅（主持人）、右半藍（來賓）。切片籃三段：01 直式（主持人講）、02 直式（來賓講）、03 橫式。
1. 選 01、開直式框：框上寫「片段名」；往左拖到底放開 → 只有 01 的焦點變 0、清單寫〔直式 0.00〕、
   那一行寫「這段的焦點 0.00」；智慧剪輯的焦點與設定都不動。
2. 選 02：框回到共用的焦點、寫 02 的名字；「改回共用」不能按。改智慧剪輯的焦點數字成 1：02 的框跟著移
   （02 沒有自己的）；01 選回來框是 0（自己的）。
3. 選 03（橫式）：框改的是共用的焦點（拖了會改智慧剪輯）；焦點那一行藏起來。版式模糊背景時選直式段落也改共用的（拖不動）。
4. 真的輸出：01 全紅（自己的焦點 0）、02 全藍（共用的焦點 1）。
5. 存專案再開：01 的焦點還在。〔改回共用〕：01 改回用共用的，清單回〔直式〕。改回橫式：焦點一起拿掉。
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
    from PySide6.QtCore import QEventLoop, QPointF, Qt, QTimer  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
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

    def wait_until(cond, timeout_ms=30000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    main = os.path.join(tmp, "雙人.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=320x180:r=25:d=6",
                    "-f", "lavfi", "-i", "color=c=blue:s=160x180:r=25:d=6",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
                    "-filter_complex", "[0][1]overlay=x=160:y=0,format=yuv420p[v]", "-map", "[v]", "-map", "2",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", main], check=True)

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["shorts"] = dict(cfg.get("shorts") or {}, mode="crop", focus_x=0.5)
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p._show_project_message = lambda *a: None
    p._show_track_error = lambda *a: None
    rp, bl, item = win.review_panel, win.basket_list, p.vertical_frame

    p.open_video(main)
    check("影片有畫面", wait_until(lambda: not p.video_item.nativeSize().isEmpty()))
    wait_until(lambda: p.timeline.duration > 5.5)
    wait(100)
    p._set_basket([{"start": 0.5, "end": 2.0, "name": "主持人", "vertical": True},
                   {"start": 2.5, "end": 4.0, "name": "來賓", "vertical": True},
                   {"start": 4.0, "end": 5.5, "name": "橫的"}])
    wait(20)
    win.vertical_frame_action.setChecked(True)
    wait(20)

    def drag_frame(dx_ratio):
        """按在框中間、往右拖 dx_ratio×可移範圍、放開（走真的滑鼠事件那條路）。"""
        rect = item.frame_rect()
        video = p._video_rect()
        room = (1 - rect.width() / video.width()) * video.width()

        class Ev:
            def __init__(self, x):
                self._pos, self.accepted = QPointF(x, rect.center().y()), None

            def pos(self):
                return self._pos

            def accept(self):
                self.accepted = True

            def ignore(self):
                self.accepted = False

        start = rect.center().x()
        item.mousePressEvent(Ev(start))
        item.mouseMoveEvent(Ev(start + room * dx_ratio * 0.5))
        item.mouseReleaseEvent(Ev(start + room * dx_ratio))
        wait(20)

    # ----- 1 -----
    bl.select(0)
    wait(20)
    check("選 01：框改的是 01、寫名字", p.frame_basket_index() == 0 and "主持人" in item.text(), item.text())
    check("選 01：焦點那一行看得到、寫共用、提示講怎麼改", bl.focus_label.isVisibleTo(win) and "共用" in bl.focus_label.text()
          and "顯示直式框" in bl.focus_label.toolTip(),
          bl.focus_label.text())
    check("選 01：還沒有自己的，〔改回共用〕不出現", not bl.focus_reset_btn.isEnabled() and not bl.focus_reset_btn.isVisibleTo(win))
    drag_frame(-1.0)
    check("拖到最左放開：只有 01 是 0", p.basket[0].get("focus_x") == 0.0 and "focus_x" not in p.basket[1], p.basket)
    check("智慧剪輯的焦點不動", rp.shorts_focus_spin.value() == 0.5 and p._config["shorts"]["focus_x"] == 0.5,
          (rp.shorts_focus_spin.value(), p._config["shorts"]))
    check("清單寫〔直式 0.00〕", bl.list.item(0).text().startswith("01　〔直式 0.00〕主持人"), bl.list.item(0).text())
    check("還是選著 01", bl.list.currentRow() == 0)
    check("那一行寫這段的焦點、〔改回共用〕可以按", bl.focus_label.text() == "這段的焦點 0.00" and bl.focus_reset_btn.isEnabled(),
          bl.focus_label.text())
    check("下面那一行講只改這一段", "只有這一段" in p.basket_note, p.basket_note)

    # ----- 2 -----
    bl.select(1)
    wait(20)
    check("選 02：框回到共用的焦點、寫 02", item.focus_x == 0.5 and "來賓" in item.text(), (item.focus_x, item.text()))
    check("選 02：〔改回共用〕不能按", not bl.focus_reset_btn.isEnabled())
    rp.shorts_focus_spin.setValue(1.0)
    wait(10)
    check("改智慧剪輯的焦點：02 的框跟著移", item.focus_x == 1.0)
    bl.select(0)
    wait(10)
    check("選回 01：框是自己的 0", item.focus_x == 0.0 and "主持人" in item.text())

    # ----- 3 -----
    bl.select(2)
    wait(20)
    check("選 03（橫式）：框改共用的", p.frame_basket_index() == -1 and item.focus_x == 1.0 and "主持人" not in item.text())
    check("選 03：焦點那一行藏起來", not bl.focus_label.isVisibleTo(win) and not bl.focus_reset_btn.isVisibleTo(win))
    drag_frame(-0.5)
    check("選橫式拖框：改智慧剪輯的焦點", rp.shorts_focus_spin.value() == 0.5 and p._config["shorts"]["focus_x"] == 0.5
          and p.basket[0]["focus_x"] == 0.0, rp.shorts_focus_spin.value())
    rp.shorts_focus_spin.setValue(1.0)
    blur = [rp.shorts_mode_box.itemData(i) for i in range(rp.shorts_mode_box.count())].index("blur")
    crop = [rp.shorts_mode_box.itemData(i) for i in range(rp.shorts_mode_box.count())].index("crop")
    rp.shorts_mode_box.setCurrentIndex(blur)
    bl.select(0)
    wait(10)
    check("模糊背景：選直式段落也不改那一段（拖不動）", p.frame_basket_index() == -1 and not item.draggable())
    rp.shorts_mode_box.setCurrentIndex(crop)
    wait(10)
    check("換回裁切：又是 01 自己的", p.frame_basket_index() == 0 and item.focus_x == 0.0)
    bl.select(-1)
    wait(10)
    check("沒選：框改共用的", p.frame_basket_index() == -1 and item.focus_x == 1.0)

    # ----- 4 -----
    out_dir = os.path.join(tmp, "切片")
    os.makedirs(out_dir)
    check("開始輸出", p.export_basket(out_dir))
    wait_until(lambda: not p.basket_busy(), 180000)
    wait(50)
    outs = p.last_basket_export or []

    def colors(path):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "0.7", "-i", path, "-frames:v", "1",
                              "-vf", "scale=40:8,format=rgb24", "-f", "rawvideo", "-"],
                             capture_output=True).stdout
        row = 4 * 40 * 3
        px = [tuple(raw[row + x * 3: row + x * 3 + 3]) for x in (2, 20, 37)] if len(raw) >= 40 * 8 * 3 else []
        return ["red" if c[0] > 150 and c[2] < 100 else "blue" if c[2] > 150 and c[0] < 100 else str(c) for c in px]

    check("三支", len(outs) == 3, str(outs) + p.basket_note)
    if len(outs) == 3:
        check("01（自己的焦點 0）：全紅", colors(outs[0]) == ["red"] * 3, colors(outs[0]))
        check("02（共用的焦點 1）：全藍", colors(outs[1]) == ["blue"] * 3, colors(outs[1]))

    # ----- 5 -----
    proj = os.path.join(tmp, "雙人.srtproj")
    check("存專案", p.save_project(proj))
    p._set_basket([])
    p.open_project(proj)
    wait_until(lambda: len(p.basket) == 3, 10000)
    check("再開專案：01 的焦點還在", p.basket[0].get("focus_x") == 0.0 and "focus_x" not in p.basket[1], p.basket)
    bl.select(0)
    wait(10)
    QTest.mouseClick(bl.focus_reset_btn, Qt.LeftButton)
    wait(20)
    check("〔改回共用〕：01 沒有自己的焦點、清單回〔直式〕", "focus_x" not in p.basket[0]
          and bl.list.item(0).text().startswith("01　〔直式〕"), p.basket[0])
    check("〔改回共用〕：框回到共用的", item.focus_x == 1.0 and not bl.focus_reset_btn.isEnabled())
    p.set_basket_focus(0, 0.2)
    bl.vertical_box.setChecked(False)
    wait(10)
    check("改回橫式：焦點一起拿掉", "focus_x" not in p.basket[0] and "vertical" not in p.basket[0], p.basket[0])
    check("橫式段落不能設焦點", not p.set_basket_focus(0, 0.3) and "focus_x" not in p.basket[0])

    win.close()
    wait(50)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

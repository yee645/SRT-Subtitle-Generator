# -*- coding: utf-8 -*-
"""
剪輯器版面 E-17e：帶選單的文字按鈕（屬性面板〔更多轉場…〕）看起來跟其他按鈕一樣。

之前它是沒有外框的工具按鈕，下拉箭頭掉在右下角，看起來像一行字。
1. 〔更多轉場…〕是 role="menu"，樣式表有這一種按鈕的外框與箭頭位置。
2. 畫出來（深淺兩色）：左邊有外框（框線顏色跟面板底色不同）；下拉箭頭在右邊、上下置中（±3px）。
3. 點了照樣跳出轉場選單（選單還在、項目沒少）。
"""
import copy
import os
import shutil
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過帶選單的按鈕")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtGui import QColor  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import theme  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def differs(a, b, limit=24):
        return max(abs(a.red() - b.red()), abs(a.green() - b.green()), abs(a.blue() - b.blue())) > limit

    for name in ("light", "dark"):
        ed.apply_initial_theme(app, name)
        win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
        win.resize(1440, 900)
        win.show()
        p = win.player_panel
        p.timeline.set_duration(30)  # 屬性面板的專案頁要有片長才露出控制項（E-17b）
        win.inspector_stack.setCurrentWidget(win.inspector_pages["project"])
        wait(80)
        btn = p.seam_more_btn
        btn.setEnabled(True)
        wait(30)
        # ----- 1 -----
        if name == "light":
            check("〔更多轉場…〕是 role=menu", btn.property("role") == "menu")
            sheet = theme.stylesheet(name)
            check("樣式表有帶選單按鈕的外框與箭頭位置", 'QToolButton[role="menu"]' in sheet
                  and 'QToolButton[role="menu"]::menu-indicator' in sheet and "center right" in sheet)
        # ----- 2 -----
        img = btn.grab().toImage()
        w, h = img.width(), img.height()
        dpr = img.devicePixelRatio() or 1
        mid = h // 2
        panel = QColor(theme.tokens(name)["bg.panel"])
        fill = img.pixelColor(w // 2, int(3 * dpr))
        edge = [img.pixelColor(x, mid) for x in range(0, int(3 * dpr))]
        check(f"{name}：左邊有外框", any(differs(c, fill, 8) for c in edge) or any(differs(c, panel, 8) for c in edge),
              [c.name() for c in edge])
        # 箭頭：右邊 30px 裡跟按鈕底色差很多的像素
        ink = [(x, y) for x in range(w - int(30 * dpr), w - int(3 * dpr)) for y in range(int(3 * dpr), h - int(3 * dpr))
               if differs(img.pixelColor(x, y), fill, 60)]
        check(f"{name}：右邊有下拉箭頭", len(ink) >= 4, len(ink))
        if ink:
            cy = (min(y for _x, y in ink) + max(y for _x, y in ink)) / 2
            check(f"{name}：下拉箭頭上下置中（±3px）", abs(cy - h / 2) <= 3 * dpr, f"{cy} vs {h / 2}")
        # ----- 3 -----
        if name == "light":
            check("選單還在、項目沒少", btn.menu() is p.seam_menu and len(p.seam_menu.actions()) >= 8,
                  len(p.seam_menu.actions()))
        p._ask_discard = lambda *a: "discard"
        p._ask_project_discard = lambda *a: "discard"
        p.shutdown()
        win.close()
        wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("帶選單的按鈕（E-17e）測試全數通過。")

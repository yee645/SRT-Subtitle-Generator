# -*- coding: utf-8 -*-
"""
E-32a：四頁籤的提示列與「找不到 ffmpeg」提醒字跟著主題換色（以前寫死淺色色碼）。

1. 四頁籤主視窗：淺色、深色開啟時，ffmpeg 提示列的底是該主題的 warning.bg、有新版提示列的底是 accent.soft。
2. 〔切換為深色〕之後兩條提示列跟著換；再切回淺色也換回來。
3. 剪輯器：提示列顏色仍來自整份樣式表（兩條都是 warning.bg），切換主題不被四頁籤的樣式蓋掉。
4. 音訊轉影片、系列健檢的「找不到 ffmpeg」字是該主題的 warning；主題換過後再打開也跟著換。
5. 這幾個檔案不再寫死那幾個色碼；字×底組合都在 TEXT_PAIRS 裡（對比由 test_designtokens 量）。
"""
import copy
import os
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

if PySide6 is None:
    print("SKIP 這個環境沒有 PySide6")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtGui import QPalette  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import app as qt_app  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import designtokens as dt  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    T = dt.TOKENS

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def bg(widget):
        img = widget.grab().toImage()
        return img.pixelColor(2, img.height() // 2).name()

    def text_color(label):
        label.ensurePolished()
        return label.palette().color(QPalette.ColorRole.WindowText).name()

    def window(kind, theme):
        cfg = copy.deepcopy(config.DEFAULT_CONFIG)
        cfg["theme"] = theme
        if kind == "editor":
            ed.apply_initial_theme(app, theme)
            w = ed.EditorWindow(cfg)
        else:
            qt_app.apply_theme(app, theme)
            w = qt_app.MainWindow(cfg)
        w.resize(1200, 700)
        w.show()
        w.ffmpeg_banner.setVisible(True)
        w.update_banner.setVisible(True)
        wait(120)
        return w

    def banners(w):
        return bg(w.ffmpeg_banner), bg(w.update_banner)

    # ----- 1 -----
    for theme in ("light", "dark"):
        w = window("tabs", theme)
        f, u = banners(w)
        check(f"四頁籤 {theme}：ffmpeg 提示列底＝warning.bg", f == T[theme]["warning.bg"], f)
        check(f"四頁籤 {theme}：有新版提示列底＝accent.soft", u == T[theme]["accent.soft"], u)
        label = w.ffmpeg_banner.findChild(qt_app.QLabel)
        check(f"四頁籤 {theme}：ffmpeg 提示字＝warning", text_color(label) == T[theme]["warning"], text_color(label))
        check(f"四頁籤 {theme}：有新版提示字＝text.primary",
              text_color(w.update_label) == T[theme]["text.primary"], text_color(w.update_label))
        w.close()

    # ----- 2 -----
    w = window("tabs", "light")
    w.toggle_theme()
    wait(120)
    f, u = banners(w)
    check("切換為深色：ffmpeg 提示列跟著換", f == T["dark"]["warning.bg"], f)
    check("切換為深色：有新版提示列跟著換", u == T["dark"]["accent.soft"], u)
    w.toggle_theme()
    wait(120)
    f, u = banners(w)
    check("再切回淺色：兩條都換回來", (f, u) == (T["light"]["warning.bg"], T["light"]["accent.soft"]), f"{f} {u}")
    w.close()

    # ----- 3 -----
    w = window("editor", "light")
    check("剪輯器淺色：兩條都是 warning.bg", banners(w) == (T["light"]["warning.bg"],) * 2, str(banners(w)))
    w.toggle_theme()
    wait(120)
    check("剪輯器切成深色：兩條都是深色 warning.bg（沒被四頁籤樣式蓋掉）",
          banners(w) == (T["dark"]["warning.bg"],) * 2, str(banners(w)))
    check("剪輯器：提示列本身沒有另外的樣式", w.ffmpeg_banner.styleSheet() == "" and w.update_banner.styleSheet() == "")
    w.close()

    # ----- 4 -----
    openers = {"open_audiovis": lambda w: w.open_audiovis(), "open_series": lambda w: w.health_panel.open_series()}
    for opener, open_it in openers.items():
        w = window("tabs", "light")
        dlg = open_it(w)
        wait(80)
        check(f"{opener} 淺色：提醒字＝warning", text_color(dlg.ffmpeg_label) == T["light"]["warning"],
              text_color(dlg.ffmpeg_label))
        dlg.close()
        w.toggle_theme()
        dlg = open_it(w)
        wait(80)
        check(f"{opener} 換深色後再打開：提醒字＝深色 warning", text_color(dlg.ffmpeg_label) == T["dark"]["warning"],
              text_color(dlg.ffmpeg_label))
        dlg.close()
        w.close()

    # ----- 5 -----
    for rel in ("gui_qt/app.py", "gui_qt/audiovis_dialog.py", "gui_qt/series_dialog.py"):
        with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
            src = fh.read().lower()
        left = [c for c in ("#fdf3d7", "#8a5a00", "#e3effd", "#1a4f8a", "#b35c00") if c in src]
        check(f"{rel} 沒有寫死提示色碼", not left, str(left))
    check("有新版提示列的字×底在 TEXT_PAIRS", ("text.primary", "accent.soft") in dt.TEXT_PAIRS)
    check("ffmpeg 提示列的字×底在 TEXT_PAIRS", ("warning", "warning.bg") in dt.TEXT_PAIRS)

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

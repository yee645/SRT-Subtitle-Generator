# -*- coding: utf-8 -*-
"""
剪輯器版面 E-18i：字級放大後左側面板跟著放寬。

之前第一次顯示時左側照字級放寬，但一切頁（媒體、文字…）又照標準字級的寬度擺——
「特大」時媒體、文字頁出現橫捲軸、〔匯入素材…〕〔移除〕被切。
1. 1366×768 打開後改成「特大」：不切頁時媒體頁沒有橫捲軸（對照）；切到媒體、文字、效果頁都沒有橫捲軸，
   左側至少 SECTION_WIDTH×1.3（放得下時）。
2. 設定裡本來就是「特大」：打開後切頁一樣沒有橫捲軸。
3. 標準字級照舊：媒體頁左側是 SECTION_WIDTH["media"]。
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

if PySide6 is None:
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過字級與左側寬度")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from subtitle import designtokens  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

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

    def hbar(win, sec):
        page = win.left_pages[sec]
        areas = [page] if isinstance(page, QScrollArea) else page.findChildren(QScrollArea)
        area = max(areas, key=lambda a: a.width())
        return area.horizontalScrollBar().maximum()

    def editor(scale=None):
        cfg = copy.deepcopy(config.DEFAULT_CONFIG)
        if scale:
            cfg["qt_font_scale"] = scale
        win = ed.EditorWindow(cfg)
        win.resize(1366, 768)
        win.show()
        wait(150)
        return win

    def close(win):
        p = win.player_panel
        p._ask_discard = lambda *a: "discard"
        p._ask_project_discard = lambda *a: "discard"
        p.shutdown()
        win.close()
        wait(30)

    factor = designtokens.font_scale("xlarge")
    ed.apply_initial_theme(app, "light")
    # ----- 1 -----
    win = editor()
    win.set_font_scale("xlarge")
    wait(150)
    check("（準備）一打開在媒體頁", win.current_section() == "media")
    bar = hbar(win, "media")
    check("不切頁、直接改成特大：媒體頁也沒有橫捲軸", bar == 0, bar)
    for sec in ("media", "text", "effects"):
        win.show_section(sec)
        wait(80)
        bar = hbar(win, sec)
        check(f"改成特大後「{sec}」頁沒有橫捲軸", bar == 0, bar)
        left = win.hsplit.sizes()[0]
        check(f"改成特大後「{sec}」頁左側放寬", left >= int(ed.SECTION_WIDTH[sec] * factor) - 2, left)
    close(win)
    # ----- 2 -----
    win = editor("xlarge")
    for sec in ("text", "media"):
        win.show_section(sec)
        wait(80)
        bar = hbar(win, sec)
        check(f"設定是特大：切到「{sec}」頁沒有橫捲軸", bar == 0, bar)
    close(win)
    # ----- 3 -----
    win = editor()
    win.show_section("text")
    wait(50)
    win.show_section("media")
    wait(50)
    check("標準字級照舊：媒體頁左側 SECTION_WIDTH", abs(win.hsplit.sizes()[0] - ed.SECTION_WIDTH["media"]) <= 1,
          win.hsplit.sizes())
    close(win)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("字級與左側寬度（E-18i）測試全數通過。")

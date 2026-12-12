# -*- coding: utf-8 -*-
"""
剪輯器版面 E-18c：對話框的主要按鈕（editor-ui-review 清單第 2 條：一個畫面只有一顆強調色實心按鈕）。

1. 匯出視窗：〔完成輸出（依輸出設定）〕是主要按鈕，而且是這個視窗唯一一顆；深淺兩色量像素是強調色。
2. 輸出中（按鈕停用）：不再是強調色（看得出按不了）。
3. 版面介紹：〔開始使用〕是主要按鈕、唯一一顆，量像素是強調色。
4. 四頁籤④的〔完成輸出〕照舊（不是主要按鈕）。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過對話框主要按鈕")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from PySide6.QtGui import QColor  # noqa: E402
    from PySide6.QtWidgets import QPushButton  # noqa: E402

    from gui_qt import app as qt_app  # noqa: E402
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

    def wait_until(cond, limit=20000):
        waited = 0
        while not cond() and waited < limit:
            wait(50)
            waited += 50
        return cond()

    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25", "-t", "6",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", main], check=True)

    def primaries(root):
        return [b for b in root.findChildren(QPushButton) if b.property("role") == "primary" and b.isVisible()]

    def fill(btn):
        """按鈕底色：取左邊往內 4px、上下置中那一點（字不會蓋到）。"""
        img = btn.grab().toImage()
        return img.pixelColor(4, img.height() // 2)

    def near(c, hex_color, tol=24):
        h = QColor(hex_color)
        return max(abs(c.red() - h.red()), abs(c.green() - h.green()), abs(c.blue() - h.blue())) <= tol

    for name in ("dark", "light"):
        ed.apply_initial_theme(app, name)
        t = theme.tokens(name)
        win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
        win.apply_editor_theme(name)
        win.resize(1440, 900)
        win.show()
        wait(80)
        # ----- 1 -----
        dialog = win.open_export()
        wait(80)
        fin = win.output_panel.finish_btn
        check(f"{name}：匯出視窗唯一的主要按鈕是〔完成輸出〕", primaries(dialog) == [fin],
              [b.text() for b in primaries(dialog)])
        c = fill(fin)
        check(f"{name}：〔完成輸出〕是強調色", near(c, t["accent"]), c.name())
        # ----- 2 -----
        fin.setEnabled(False)
        wait(20)
        c = fill(fin)
        check(f"{name}：停用時不是強調色", not near(c, t["accent"], 40) and near(c, t["bg.raised"]), c.name())
        fin.setEnabled(True)
        dialog.hide()
        # ----- 3 -----
        guide = win.open_guide()
        wait(80)
        check(f"{name}：版面介紹唯一的主要按鈕是〔開始使用〕", primaries(guide) == [guide.start_btn],
              [b.text() for b in primaries(guide)])
        c = fill(guide.start_btn)
        check(f"{name}：〔開始使用〕是強調色", near(c, t["accent"]), c.name())
        guide.hide()
        win.player_panel._ask_discard = lambda *a: "discard"
        win.player_panel._ask_project_discard = lambda *a: "discard"
        win.player_panel.shutdown()
        win.close()
        wait(30)

    # ----- 4 -----
    tabs = qt_app.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    check("四頁籤：④的〔完成輸出〕照舊不是主要按鈕", tabs.output_panel.finish_btn.property("role") != "primary")
    tabs.player_panel._ask_discard = lambda *a: "discard"
    tabs.player_panel._ask_project_discard = lambda *a: "discard"
    tabs.player_panel.shutdown()
    tabs.close()
    wait(30)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("對話框主要按鈕（E-18c）測試全數通過。")

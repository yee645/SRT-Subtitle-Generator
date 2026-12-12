# -*- coding: utf-8 -*-
"""
剪輯器版面 E-18g：素材庫選取時整格框起來。

之前選了一個素材只有名字那一小塊變色，縮圖沒有任何記號，看不出選了哪一個（尤其選了好幾個時）。
1. 深淺兩色：選取的那一格四邊（縮圖旁邊也算）是強調色 accent 的框；沒選的那一格邊上不是。
2. 框住後名字＋長度兩行照樣放得下（格子高度 ≥ 縮圖＋兩行字＋框）。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過素材庫選取框")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from PySide6.QtGui import QColor  # noqa: E402

    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import media_bin as mb  # noqa: E402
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

    clip = os.path.join(tmp, "空拍.mp4")
    song = os.path.join(tmp, "配樂.m4a")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25", "-t", "3",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", clip], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=220", "-t", "3",
                    "-c:a", "aac", song], check=True)

    def near(c, hex_color, tol=16):
        h = QColor(hex_color)
        return max(abs(c.red() - h.red()), abs(c.green() - h.green()), abs(c.blue() - h.blue())) <= tol

    def item_for(bin_, path):
        for row in range(bin_.list.count()):
            it = bin_.list.item(row)
            if it.data(256) == path:
                return it
        return None

    win = None
    for name in ("light", "dark"):
        ed.apply_initial_theme(app, name)
        t = theme.tokens(name)
        win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
        win.apply_editor_theme(name)
        win.resize(1440, 900)
        win.show()
        wait(80)
        bin_ = win.media_bin
        bin_.add_files([clip, song])
        wait_until(lambda: item_for(bin_, song) is not None and item_for(bin_, clip) is not None)
        wait_until(lambda: bool(bin_.info.get(clip, {}).get("thumb")))
        bin_._refresh()
        wait(50)
        lst = bin_.list
        chosen, other = item_for(bin_, clip), item_for(bin_, song)
        lst.clearSelection()
        chosen.setSelected(True)
        wait(50)
        img = lst.viewport().grab().toImage()
        ratio = img.width() / max(lst.viewport().width(), 1)

        def edge_colors(it):
            r = lst.visualItemRect(it)
            mid_y = int((r.top() + r.height() * 0.3) * ratio)  # 縮圖那一段的高度
            mid_x = int(r.center().x() * ratio)
            return [img.pixelColor(int((r.left() + 1) * ratio), mid_y), img.pixelColor(int((r.right() - 1) * ratio), mid_y),
                    img.pixelColor(mid_x, int((r.top() + 1) * ratio)), img.pixelColor(mid_x, int((r.bottom() - 1) * ratio))]

        sel = edge_colors(chosen)
        check(f"{name}：選取的那一格四邊是強調色的框", all(near(c, t["accent"]) for c in sel), [c.name() for c in sel])
        unsel = edge_colors(other)
        check(f"{name}：沒選的那一格邊上不是強調色", not any(near(c, t["accent"]) for c in unsel),
              [c.name() for c in unsel])
        # ----- 2 -----
        metrics = lst.fontMetrics()
        need = mb.THUMB_SIZE.height() + 2 * metrics.lineSpacing() + 4 + 6
        check(f"{name}：框住後名字＋長度兩行放得下", lst.gridSize().height() >= need, (lst.gridSize().height(), need))
        check(f"{name}：（對照）影片那一格的字是兩行", "\n" in chosen.text(), chosen.text())
        p = win.player_panel
        p._ask_discard = lambda *a: "discard"
        p._ask_project_discard = lambda *a: "discard"
        p.shutdown()
        win.close()
        wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("素材庫選取框（E-18g）測試全數通過。")

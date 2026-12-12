# -*- coding: utf-8 -*-
"""
剪輯器版面 E-18d：素材庫裡的聲音素材跟影片、圖片對齊。

之前影片、圖片是 16:9 縮圖，聲音只有一個小音符浮在格子中間，名字與長度比旁邊的低一截。
1. 聲音素材的圖示跟縮圖一樣大（THUMB_SIZE），四角內側是色票 bg.raised 的底色塊，中間畫了音符（text.secondary）。
2. 換主題：底色塊跟著換成另一套色票的 bg.raised。
3. 影片素材照舊用自己的縮圖（不是底色塊）。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過聲音素材的底色塊")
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

    def near(c, hex_color, tol=10):
        h = QColor(hex_color)
        return max(abs(c.red() - h.red()), abs(c.green() - h.green()), abs(c.blue() - h.blue())) <= tol

    def item_for(bin_, path):
        for row in range(bin_.list.count()):
            it = bin_.list.item(row)
            if it.data(256) == path:  # Qt.UserRole
                return it
        return None

    def tile_image(it):
        return it.icon().pixmap(mb.THUMB_SIZE).toImage()

    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.apply_editor_theme("light")
    win.resize(1440, 900)
    win.show()
    wait(80)
    bin_ = win.media_bin
    bin_.add_files([clip, song])
    wait_until(lambda: item_for(bin_, song) is not None and item_for(bin_, clip) is not None)
    wait_until(lambda: bool(bin_.info.get(clip, {}).get("thumb")))
    bin_._refresh()
    wait(50)

    # ----- 1 -----
    for name in ("light", "dark"):
        if name == "dark":
            win.apply_editor_theme("dark")  # ----- 2 -----
            wait(50)
        t = theme.tokens(name)
        it = item_for(bin_, song)
        img = tile_image(it)
        check(f"{name}：聲音素材的圖示跟縮圖一樣大", img.width() >= mb.THUMB_SIZE.width()
              and img.height() >= mb.THUMB_SIZE.height() and abs(img.width() / img.height() - 16 / 9) < 0.05,
              (img.width(), img.height()))
        w, h = img.width(), img.height()
        corners = [img.pixelColor(x, y) for x, y in ((6, 6), (w - 7, 6), (6, h - 7), (w - 7, h - 7))]
        check(f"{name}：四角內側是 bg.raised 的底色塊", all(near(c, t["bg.raised"]) for c in corners),
              [c.name() for c in corners])
        middle = [img.pixelColor(x, y) for x in range(w // 3, 2 * w // 3) for y in range(h // 4, 3 * h // 4)]
        check(f"{name}：中間畫了音符（text.secondary）", any(near(c, t["text.secondary"], 40) for c in middle))

    # ----- 3 -----
    img = tile_image(item_for(bin_, clip))
    t = theme.tokens("dark")
    mid = img.pixelColor(img.width() // 2, img.height() // 2)
    check("影片素材照舊是自己的縮圖（不是底色塊）", not near(mid, t["bg.raised"]), mid.name())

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
print("聲音素材的底色塊（E-18d）測試全數通過。")

# -*- coding: utf-8 -*-
"""
剪輯器 E-12d：時間軸上的疊加塊看得到淡入淡出與不透明度。

1. 沒有淡入淡出：塊上沒有斜角；標籤只有檔名。
2. 淡入 1 秒、淡出 2 秒：塊的頭尾各一個斜角，寬度照秒數（px_per_sec）；斜角那一角真的蓋了軌道底色（畫出來看像素）、
   中間還是素材的顏色；提示與標籤寫「淡入 1.0 秒、淡出 2.0 秒」。
3. 不透明度 50%：標籤寫「不透明度 50%」。
4. 換主題：斜角跟著換色票。
5. 屬性面板：淡入、淡出整顆看得到（沒有被擠出面板）；選音樂時藏起來；在兩段疊加之間換選取不會多記復原。
剪輯器 E-12d：時間軸上的疊加塊看得到淡入淡出與不透明度。

1. 沒有淡入淡出：塊上沒有斜角；標籤只有檔名。
2. 淡入 1 秒、淡出 2 秒：塊的頭尾各一個斜角，寬度照秒數（px_per_sec）；斜角那一角真的蓋了軌道底色（畫出來看像素）、
   中間還是素材的顏色；提示與標籤寫「淡入 1.0 秒、淡出 2.0 秒」。
3. 不透明度 50%：標籤寫「不透明度 50%」。
4. 換主題：斜角跟著換色票。
5. 屬性面板：淡入、淡出整顆看得到（沒有被擠出面板）；選音樂時藏起來；在兩段疊加之間換選取不會多記復原。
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
    from PySide6.QtCore import QEventLoop, QPoint, QRectF, Qt, QTimer  # noqa: E402
    from PySide6.QtGui import QImage, QPainter  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import player as player_mod  # noqa: E402
    from gui_qt import theme  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import assemble  # noqa: E402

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

    main = os.path.join(tmp, "主片.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x0000ff:s=320x180:r=25:d=6",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-c:v", "libx264", "-preset",
                    "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", main], check=True)
    red = os.path.join(tmp, "紅.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=320x180", "-frames:v", "1",
                    red], check=True)
    music = os.path.join(tmp, "歌.m4a")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=660:duration=2", music],
                   check=True)

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p._show_project_message = lambda *a: None
    errors = []
    p._show_track_error = errors.append
    fin, fout, tv = p.fade_in_spin, p.fade_out_spin, p.timeline

    p.open_video(main)
    check("（準備）影片有畫面", wait_until(lambda: not p.video_item.nativeSize().isEmpty()))
    wait_until(lambda: p.media_duration() > 5.5)
    check("（準備）加入紅色圖片（蓋滿）與一段音樂", p.add_track("overlays", red, at=1.0) and p.add_track("overlays", red, at=4.0)
          and p.add_track("music", music, at=0.0) and not errors, str(errors))
    p.player.setPosition(1000)
    wait(50)

    # ----- 1 -----
    tv.select_track_item("overlays", 0, seek=False)
    wait(30)

    def block(index=0):
        return tv.track_items["overlays"][index]

    def label_of(index=0):
        texts = [c.text() for c in block(index).childItems() if hasattr(c, "text")]
        return texts[0] if texts else ""

    check("沒有淡入淡出：沒有斜角", block().data(0) == ())
    check("沒有淡入淡出：標籤沒寫", "淡入" not in label_of() and "淡入" not in block().toolTip(), label_of())

    # ----- 2 -----
    fin.setValue(1.0)
    p.history.end_merge()
    fout.setValue(2.0)
    p.history.end_merge()
    wait(30)
    b = block()
    check("頭尾各一個斜角", b.data(0) == ("fade_in", "fade_out"), b.data(0))
    shades = {c.data(0): c for c in b.childItems() if c.data(0) in ("fade_in", "fade_out")}
    rect = b.rect()
    pps = tv.px_per_sec
    widths = {k: round(s.path().boundingRect().width(), 1) for k, s in shades.items()}
    check("斜角的寬度照秒數", abs(widths["fade_in"] - 1.0 * pps) < 0.6 and abs(widths["fade_out"] - 2.0 * pps) < 0.6,
          (widths, pps))
    check("淡入在左邊、淡出在右邊", abs(shades["fade_in"].path().boundingRect().left() - rect.left()) < 0.6
          and abs(shades["fade_out"].path().boundingRect().right() - rect.right()) < 0.6)
    check("提示寫淡入淡出", "淡入 1.0 秒" in b.toolTip() and "淡出 2.0 秒" in b.toolTip(), b.toolTip())

    def scene_pixel(x, y):
        image = QImage(4, 4, QImage.Format_RGB32)
        image.fill(0)
        painter = QPainter(image)
        tv.scene_.render(painter, QRectF(0, 0, 4, 4), QRectF(x - 2, y - 2, 4, 4))
        painter.end()
        return image.pixelColor(2, 2)

    corner = scene_pixel(rect.left() + 3, rect.top() + 3)
    middle = scene_pixel(rect.center().x(), rect.bottom() - 3)
    overlay_color = tv.colors["overlays"]
    check("斜角那一角蓋了軌道底色（跟素材的顏色分得開）",
          abs(corner.red() - overlay_color.red()) + abs(corner.green() - overlay_color.green())
          + abs(corner.blue() - overlay_color.blue()) > 60, (corner.name(), overlay_color.name()))
    check("中間的下緣還是素材的顏色", abs(middle.red() - overlay_color.red()) < 8
          and abs(middle.blue() - overlay_color.blue()) < 8, (middle.name(), overlay_color.name()))

    # ----- 3 -----
    p.opacity_spin.setValue(50)
    p.history.end_merge()
    wait(30)
    check("標籤寫不透明度", "不透明度 50%" in block().toolTip(), block().toolTip())

    # ----- 4 -----
    win.apply_editor_theme("dark")
    wait(50)
    dark_fade = tv.colors["fade"].name()
    win.apply_editor_theme("light")
    wait(50)
    light_fade = tv.colors["fade"].name()
    check("換主題：斜角換色票", dark_fade != light_fade and theme.tokens("light")["bg.raised"].lower() == light_fade
          and theme.tokens("dark")["bg.raised"].lower() == dark_fade,
          (dark_fade, light_fade))
    win.apply_editor_theme("dark")
    wait(30)

    # ----- 5 -----
    tv.select_track_item("overlays", 0, seek=False)
    wait(30)
    view = next(a for a in win.inspector_panel.findChildren(QScrollArea) if a.isAncestorOf(fin))
    edges = [w.mapTo(view.viewport(), QPoint(w.width(), 0)).x() for w in (fin, fout, p.opacity_spin)]
    check("淡入、淡出、不透明度整顆在屬性面板裡（沒有被擠出去）", max(edges) <= view.viewport().width()
          and not view.horizontalScrollBar().isVisible(), (edges, view.viewport().width()))
    tv.select_track_item("music", 0, seek=False)
    wait(20)
    check("選音樂：淡入淡出藏起來", not fin.isVisible() and not fout.isVisible())
    depth = len(p.history._done)
    tv.select_track_item("overlays", 1, seek=False)
    wait(20)
    check("換選到沒淡的那段：顯示 0", fin.value() == 0 and fout.value() == 0, (fin.value(), fout.value()))
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)
    check("換選回來：顯示 1、2 秒", fin.value() == 1.0 and fout.value() == 2.0, (fin.value(), fout.value()))
    check("換選取不會多記復原、不改素材", len(p.history._done) == depth
          and p.tracks["overlays"][1].get("fade_in") is None and p.tracks["overlays"][0].get("fade_out") == 2.0,
          (len(p.history._done), depth, p.tracks["overlays"]))

    win.close()
    wait(50)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

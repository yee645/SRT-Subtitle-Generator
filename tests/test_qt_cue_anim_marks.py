# -*- coding: utf-8 -*-
"""
剪輯器 E-13d3a：時間軸字幕塊上標出「這句有自己的動畫」。

時間軸每秒 40px；四句字幕：第一句沒寫、第二句自己的入場（浮出）、第三句自己的出場「無」（這句不要出場）、
第四句入出場都有但只有 0.25 秒（10px，太窄）。

1. 有自己入場的塊：左上角一個小三角（塊上的字色）；有自己出場的：右上角；沒寫的：沒有。
2. 「無」也算自己的（跟整份不一樣），照樣標。
3. 太窄的塊不畫三角、只寫提示；提示寫出哪一邊、什麼動畫。
4. 不認得的種類不標。深淺主題換了，三角跟著換色。
5. 剪輯器裡：屬性面板改了那句，時間軸馬上標；復原拿掉。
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
    from PySide6.QtCore import QEventLoop, QPointF, QTimer  # noqa: E402
    from PySide6.QtGui import QColor  # noqa: E402
    from PySide6.QtWidgets import QApplication, QGraphicsPolygonItem  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import designtokens  # noqa: E402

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

    ed.apply_initial_theme(app, "dark")
    view = tl.TimelineView()
    view.resize(900, view.height())
    view.show()
    wait(50)
    view.set_duration(12)
    view.set_zoom(40, 0, 0)
    view.set_cues([{"start": 1.0, "end": 3.0, "text": "沒寫"},
                   {"start": 4.0, "end": 6.0, "text": "浮出", "anim_in": "rise"},
                   {"start": 7.0, "end": 9.0, "text": "不要出場", "anim_out": "none"},
                   {"start": 10.0, "end": 10.25, "text": "窄", "anim_in": "pop", "anim_out": "fade"}])

    def tris(k):
        item = view.cue_items[k][0]
        return {c.data(0): c for c in item.childItems() if isinstance(c, QGraphicsPolygonItem)}

    def pixel(scene_x, scene_y):
        img = view.viewport().grab().toImage()
        pt = view.mapFromScene(QPointF(scene_x, scene_y))
        return QColor(img.pixel(pt.x(), pt.y()))

    def close(a, b, tol=40):
        return abs(a.red() - b.red()) + abs(a.green() - b.green()) + abs(a.blue() - b.blue()) <= tol

    # ----- 1 -----
    check("標了哪幾邊", view.cue_anim_sides() == [(), ("in",), ("out",), ("in", "out")], view.cue_anim_sides())
    check("沒寫的那句：沒有三角", tris(0) == {})
    check("自己的入場：只有左上角一個", set(tris(1)) == {"anim_in"})
    r1 = view.cue_rects()[1]
    poly = tris(1)["anim_in"].polygon()
    check("左上角：貼著塊的左邊與上緣、6px", poly.boundingRect().left() >= r1.left()
          and poly.boundingRect().right() <= r1.left() + 8 and poly.boundingRect().top() >= r1.top()
          and poly.boundingRect().bottom() <= r1.top() + 8 and poly.boundingRect().width() >= 5)
    dark = designtokens.TOKENS["dark"]
    view.viewport().repaint()
    check("畫面上：左上角是塊上的字色", close(pixel(r1.left() + 2.2, r1.top() + 2.2), QColor(dark["track.text"])),
          pixel(r1.left() + 2.2, r1.top() + 2.2).name())
    check("畫面上：右上角還是字幕塊的顏色", close(pixel(r1.right() - 2.2, r1.top() + 2.2),
                                              QColor(dark["track.subtitle"])),
          pixel(r1.right() - 2.2, r1.top() + 2.2).name())

    # ----- 2 -----
    r2 = view.cue_rects()[2]
    poly = tris(2).get("anim_out")
    check("「無」也算自己的：右上角", set(tris(2)) == {"anim_out"}
          and poly.polygon().boundingRect().right() <= r2.right() and poly.polygon().boundingRect().left() >= r2.right() - 8)
    check("畫面上：右上角是字色", close(pixel(r2.right() - 2.2, r2.top() + 2.2), QColor(dark["track.text"])))
    tip = view.cue_items[2][0].toolTip()
    check("提示：字＋這句自己的出場：無", tip.startswith("不要出場") and "這句自己的出場：無" in tip, tip)
    check("提示：沒寫的那句只有字", view.cue_items[0][0].toolTip() == "沒寫")

    # ----- 3 -----
    check("太窄（10px）：不畫三角", tris(3) == {})
    tip = view.cue_items[3][0].toolTip()
    check("太窄：提示照樣寫兩邊", "這句自己的入場：放大彈出" in tip and "這句自己的出場：淡出" in tip, tip)

    # ----- 4 -----
    view.set_cues([{"start": 1.0, "end": 3.0, "text": "怪", "anim_in": "spin", "anim_out": 3}])
    check("不認得的種類：不標", view.cue_anim_sides() == [()] and tris(0) == {}
          and view.cue_items[0][0].toolTip() == "怪")
    view.set_cues([{"start": 1.0, "end": 3.0, "text": "a", "anim_in": "fade"}])
    ed.apply_initial_theme(app, "light")
    wait(50)
    light = designtokens.TOKENS["light"]
    check("換淺色：三角換成淺色的字色", tris(0)["anim_in"].brush().color() == QColor(light["track.text"]),
          tris(0)["anim_in"].brush().color().name())
    view.close()

    # ----- 5 -----
    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x208040:size=640x360:rate=30:d=8",
                    "-f", "lavfi", "-i", "sine=frequency=150:sample_rate=48000:d=8", "-c:v", "libx264",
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
    p.set_cues([{"start": 1.0, "end": 3.0, "text": "第一句"}, {"start": 4.0, "end": 6.0, "text": "第二句"}])
    p.timeline.select_cue(1, seek=False)
    win.sync_inspector()
    check("（準備）一開始都沒標", p.timeline.cue_anim_sides() == [(), ()])
    win.cue_anim_out_combo.setCurrentIndex(win.cue_anim_out_combo.findData("shrink"))
    check("屬性面板改出場：時間軸第二句馬上標右上角", p.timeline.cue_anim_sides() == [(), ("out",)],
          p.timeline.cue_anim_sides())
    check("還選著第二句", p.timeline.selected == 1)
    p.undo()
    check("復原：拿掉", p.timeline.cue_anim_sides() == [(), ()], p.timeline.cue_anim_sides())
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("時間軸標出每一句自己的動畫（E-13d3a）測試全數通過。")

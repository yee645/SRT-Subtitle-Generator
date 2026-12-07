# -*- coding: utf-8 -*-
"""
剪輯器 E-12m：拖曳時吸到東西，在吸附點畫吸附線（照剪映、Premiere）。

時間軸每秒 40px、吸附 8px（0.2 秒）；播放頭在第 6 秒、一句字幕 13～14 秒、一張疊加圖 2～5 秒、
一段剪點 8.5～10 秒、主片兩段 0～7、7～20 秒。

1. 拖疊加整塊：頭靠近播放頭 → 拖的時候吸附線在第 6 秒、貫穿尺規到最下面一列；放開就收起來。
2. 尾巴吸到字幕的開頭（13 秒）：吸附線畫在尾巴吸到的地方。離什麼都遠：沒有吸附線。
3. 修疊加的尾、修剪點的邊、修主片段的邊、拖字幕的邊與整句：吸到播放頭都有吸附線。
4. 拖到一半按 Esc：吸附線收起來。關掉吸附：拖到同一個地方也沒有吸附線。
5. 樣子：虛線、塊上的字色（跟強調色實線的播放頭分得開）、在播放頭上面。
"""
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

if PySide6 is None:
    print("SKIP 這個環境沒有 PySide6")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QPoint, Qt, QTimer  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = tmp
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    view = tl.TimelineView()
    view.resize(1000, view.height())
    view.show()
    wait(50)
    view.set_duration(20)
    view.set_zoom(40, 0, 0)
    view.set_position(6000, follow=False)
    view.set_cues([{"start": 13, "end": 14, "text": "一句"}])
    pic = {"path": os.path.join(tmp, "logo.png"), "at": 2.0, "duration": 3.0}
    view.set_tracks([pic], [])
    view.set_cut_marks([{"source": "manual", "start": 8.5, "end": 10.0, "reasons": [], "key": "m", "enabled": True}])
    view.set_main_segments([(0.0, 7.0), (7.0, 20.0)])
    vp = view.viewport()

    def px(sec):
        return int(round(sec * view.px_per_sec)) - view.horizontalScrollBar().value()

    def y(row):
        return int(view.row_y[row] + view.row_h[row] / 2)

    def hold(x0, row, x1):
        """按住從 x0 拖到 x1（不放開）。"""
        QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, QPoint(x0, y(row)))
        for k in range(1, 9):
            QTest.mouseMove(vp, QPoint(x0 + (x1 - x0) * k // 8, y(row)))
            wait(5)

    def release(x1, row):
        QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, QPoint(x1, y(row)))
        wait(20)

    def line_ok(sec):
        line = view.snap_line.line()
        return (view.snap_line.isVisible() and view.snap_line_at == sec
                and abs(line.x1() - sec * view.px_per_sec) < 0.01 and line.x1() == line.x2()
                and line.y1() <= view.row_y["ruler"] and line.y2() >= view.total_h - 1)

    check("（準備）一開始沒有吸附線", not view.snap_line.isVisible() and view.snap_line_at is None)

    # ----- 1 -----
    # 疊加的頭在 2 秒、按在 3.5 秒；往右拖 3.9 秒＝頭到 5.9 秒，離播放頭 0.1 秒（4px）
    hold(px(3.5), "overlays", px(3.5 + 3.9))
    check("拖疊加：頭吸到播放頭、吸附線在第 6 秒、貫穿各列", line_ok(6.0) and view.tracks["overlays"][0]["at"] == 6.0,
          (view.snap_line_at, view.snap_line.line(), view.tracks["overlays"][0]))
    release(px(3.5 + 3.9), "overlays")
    check("放開：吸附線收起來、素材停在吸到的地方", not view.snap_line.isVisible() and view.snap_line_at is None
          and view.tracks["overlays"][0]["at"] == 6.0)

    # ----- 2 -----
    # 頭在 6 秒、按在 7.5 秒；往右拖 3.9 秒＝頭 9.9、尾巴 12.9，離字幕開頭 13 秒 0.1 秒
    hold(px(7.5), "overlays", px(7.5 + 3.9))
    check("尾巴吸到字幕開頭：吸附線在 13 秒（尾巴那邊）", line_ok(13.0) and view.tracks["overlays"][0]["at"] == 10.0,
          (view.snap_line_at, view.tracks["overlays"][0]))
    QTest.mouseMove(vp, QPoint(px(7.5 + 1.5), y("overlays")))
    wait(10)
    check("拖到離什麼都遠的地方：吸附線收起來", not view.snap_line.isVisible(), view.snap_line_at)
    release(px(7.5 + 1.5), "overlays")
    view.set_tracks([dict(pic, at=2.0)], [])
    wait(20)

    # ----- 3 -----
    hold(px(5.0) - 1, "overlays", px(5.9))
    check("修疊加的尾：吸到播放頭有吸附線", line_ok(6.0), (view.snap_line_at, view.tracks["overlays"][0]))
    release(px(5.9), "overlays")
    check("（修尾）放開就收起來", not view.snap_line.isVisible())
    view.set_tracks([dict(pic, at=2.0)], [])
    wait(20)
    hold(px(8.5) + 1, "cuts", px(6.1))
    check("修剪點的頭：吸到播放頭有吸附線", line_ok(6.0), (view.snap_line_at, view.cut_marks[0]))
    release(px(6.1), "cuts")
    check("（剪點）放開就收起來", not view.snap_line.isVisible())
    hold(px(7.0) - 1, "thumbs", px(6.1))
    check("修主片段的尾：吸到播放頭有吸附線", line_ok(6.0), (view.snap_line_at, view.main_segments))
    release(px(6.1), "thumbs")
    check("（主片段）放開就收起來", not view.snap_line.isVisible())
    view.set_position(15000, follow=False)
    hold(px(14.0) - 1, "cues", px(14.9))
    check("拖字幕的尾：吸到播放頭（15 秒）有吸附線", line_ok(15.0), (view.snap_line_at, view._drag_times))
    release(px(14.9), "cues")
    check("（字幕）放開就收起來", not view.snap_line.isVisible())
    view.set_cues([{"start": 13, "end": 14, "text": "一句"}])
    view.set_position(13000, follow=False)
    hold(px(13.5), "cues", px(13.5 + 1.1))  # 整句往右 1.1 秒：頭 14.1、尾 15.1；播放頭 13 秒都離很遠
    check("拖整句、離播放頭很遠：沒有吸附線", not view.snap_line.isVisible(), (view.snap_line_at, view._drag_times))
    release(px(13.5 + 1.1), "cues")
    view.set_cues([{"start": 13, "end": 14, "text": "一句"}])
    view.set_position(15000, follow=False)
    hold(px(13.5), "cues", px(13.5 + 0.9))  # 整句往右 0.9 秒：頭 13.9、尾 14.9 → 尾巴吸到 15
    check("拖整句：尾巴吸到播放頭有吸附線", line_ok(15.0), (view.snap_line_at, view._drag_times))
    release(px(13.5 + 0.9), "cues")
    view.set_cues([{"start": 13, "end": 14, "text": "一句"}])
    view.set_position(6000, follow=False)

    # ----- 4 -----
    view.set_tracks([dict(pic, at=2.0)], [])
    wait(20)
    hold(px(3.5), "overlays", px(3.5 + 3.9))
    check("（準備）拖到一半有吸附線", view.snap_line.isVisible())
    QTest.keyClick(view, Qt.Key_Escape)
    wait(10)
    check("按 Esc：吸附線收起來", not view.snap_line.isVisible() and view.snap_line_at is None)
    release(px(3.5 + 3.9), "overlays")
    view.set_tracks([dict(pic, at=2.0)], [])
    view.set_snap(False)
    wait(20)
    hold(px(3.5), "overlays", px(3.5 + 3.9))
    check("關掉吸附：拖到同一個地方沒有吸附線、也不吸", not view.snap_line.isVisible()
          and abs(view.tracks["overlays"][0]["at"] - 5.9) < 0.05, view.tracks["overlays"][0])
    release(px(3.5 + 3.9), "overlays")
    view.set_snap(True)

    # ----- 5 -----
    pen = view.snap_line.pen()
    check("樣子：虛線、塊上的字色（text.primary），跟播放頭的顏色不一樣",
          pen.style() == Qt.DashLine and pen.color() == view.colors["snap_line"]
          and pen.color() != view.playhead.pen().color(), (pen.style(), pen.color().name()))
    check("在播放頭上面", view.snap_line.zValue() > view.playhead.zValue())

    view.close()
    wait(20)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

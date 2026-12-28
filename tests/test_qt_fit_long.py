# -*- coding: utf-8 -*-
"""
E-33g：長片按〔整支〕看得到全片（`gui_qt/timeline.py`）。

原本縮放下限 2 像素／秒，40 分鐘的片要 4800 像素寬，〔整支〕只塞得進一部分。
1. 40 分鐘：〔整支〕後場景寬剛好等於視窗寬、最後一秒看得到、刻度標籤不擠在一起。
2. 長片時拉遠不會低於〔整支〕、拉近從〔整支〕往上一格（不會一下子跳到 2 像素／秒）。
3. 短片：縮放下限照舊是 2 像素／秒；超長片（10 小時）最低只到 FIT_MIN_PX_PER_SEC。
4. 剪輯器：〔整支〕後縮放滑桿停在最左邊。
"""
import copy
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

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
    from PySide6.QtWidgets import QApplication  # noqa: E402

    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    view = tl.TimelineView()
    view.resize(1100, view.height())
    view.show()
    app.processEvents()
    width = view.viewport().width()

    # ----- 1 -----
    view.set_duration(40 * 60)
    view.zoom_to_fit()
    app.processEvents()
    check("40 分鐘：〔整支〕場景寬剛好塞滿視窗", abs(view.scene_width() - (width - 2)) < 1.5,
          f"{view.scene_width()} vs {width}")
    check("40 分鐘：〔整支〕低於平常的下限", view.px_per_sec < tl.MIN_PX_PER_SEC, str(view.px_per_sec))
    left, right = view.visible_range()
    check("40 分鐘：最後一秒看得到", left <= 0.5 and right >= 40 * 60 - 0.5, f"{left}～{right}")
    step = tl.tick_step(view.px_per_sec)
    check("40 分鐘：刻度標籤間距夠寬", step * view.px_per_sec >= tl.MIN_LABEL_PX, f"{step} 秒")

    # ----- 2 -----
    fit = view.px_per_sec
    view.zoom_out()
    check("長片：拉遠不會低於〔整支〕", abs(view.px_per_sec - fit) < 1e-9, str(view.px_per_sec))
    view.zoom_to_fit()
    view.zoom_in()
    check("長片：拉近從〔整支〕往上一格", abs(view.px_per_sec - fit * tl.ZOOM_STEP) < 1e-6,
          f"{view.px_per_sec} vs {fit * tl.ZOOM_STEP}")
    view.set_zoom(0.0001)
    check("長片：直接設很小也只到〔整支〕", abs(view.px_per_sec - fit) < 1e-9, str(view.px_per_sec))

    # ----- 3 -----
    view.set_duration(20)
    view.set_zoom(0.001)
    check("短片：下限照舊 2 像素／秒", view.px_per_sec == tl.MIN_PX_PER_SEC, str(view.px_per_sec))
    view.set_duration(10 * 3600)
    view.zoom_to_fit()
    check("10 小時：最低只到 FIT_MIN_PX_PER_SEC", view.px_per_sec == tl.FIT_MIN_PX_PER_SEC,
          str(view.px_per_sec))
    view.close()

    # ----- 4 -----
    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402

    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1366, 768)
    win.show()
    app.processEvents()
    t = win.player_panel.timeline
    t.set_duration(40 * 60)
    win.zoom_slider.setValue(50)
    t.zoom_to_fit()
    app.processEvents()
    check("剪輯器：〔整支〕後滑桿在最左邊", win.zoom_slider.value() == 0, str(win.zoom_slider.value()))
    check("剪輯器：40 分鐘〔整支〕塞滿", abs(t.scene_width() - (t.viewport().width() - 2)) < 1.5,
          f"{t.scene_width()} vs {t.viewport().width()}")
    win.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

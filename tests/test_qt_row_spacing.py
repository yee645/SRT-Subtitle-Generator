# -*- coding: utf-8 -*-
"""
E-32b：〔套到好幾句…〕視窗裡「第 [1] 句到第 [1] 句」那一排、〔這句以後〕〔全部〕那一排不再擠在一起。

原因：格線（QGridLayout）的水平、垂直間距設成不同值時，放進格線裡的一排（QHBoxLayout）沒自己設間距，
會拿到 0，字直接貼著數字框。

1. 兩排裡每兩個相鄰元件之間至少 ROW_SPACING（8px）；淺色、深色、特大字級都一樣。
2. 整個視窗裡所有水平排列的相鄰元件之間都 ≥ 4px（之後再加一排也會被抓到）。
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
    from PySide6.QtWidgets import QApplication, QBoxLayout, QWidget  # noqa: E402

    import config  # noqa: E402
    from gui_qt import cue_anim_range as car  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    MIN_GAP = 4

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def row_gaps(lay):
        """一排（水平 QBoxLayout）裡看得到的元件，相鄰兩個之間的空隙（px）。"""
        shown = [lay.itemAt(i).widget() for i in range(lay.count())]
        shown = [w for w in shown if w is not None and w.isVisible()]
        return [(b.geometry().left() - a.geometry().right() - 1, a, b) for a, b in zip(shown, shown[1:])]

    def all_rows(top):
        rows = []

        def walk(lay):
            if isinstance(lay, QBoxLayout) and lay.direction() == QBoxLayout.LeftToRight:
                rows.append(lay)
            for i in range(lay.count()):
                sub = lay.itemAt(i).layout()
                if sub is not None:
                    walk(sub)
        for w in [top] + top.findChildren(QWidget):
            if w.layout() is not None:
                walk(w.layout())
        return rows

    def label(w):
        return getattr(w, "text", lambda: "")() or type(w).__name__

    for theme, scale in (("light", "standard"), ("dark", "standard"), ("light", "xlarge")):
        ed.apply_initial_theme(app, theme)
        cfg = copy.deepcopy(config.DEFAULT_CONFIG)
        cfg["theme"] = theme
        win = ed.EditorWindow(cfg)
        win.resize(1366, 768)
        win.show()
        win.set_font_scale(scale)
        p = win.player_panel
        p.set_cues([{"start": i + 0.1, "end": i + 0.9, "text": f"第{i}句"} for i in range(8)])
        p.timeline.selected = 0
        dlg = win.open_cue_anim_range()
        wait(150)
        tag = f"{theme}／{scale}"
        # ----- 1 -----
        rows = [r for r in all_rows(dlg) if any(r.itemAt(i).widget() is dlg.first_spin for i in range(r.count()))]
        quick = [r for r in all_rows(dlg) if any(r.itemAt(i).widget() is dlg.after_btn for i in range(r.count()))]
        check(f"{tag}：找得到兩排", len(rows) == 1 and len(quick) == 1, f"{len(rows)} {len(quick)}")
        for name, lay in (("第幾句到第幾句", rows[0]), ("這句以後／全部", quick[0])):
            gaps = row_gaps(lay)
            small = [(g, label(a), label(b)) for g, a, b in gaps if g < car.ROW_SPACING]
            check(f"{tag}：「{name}」每兩個之間 ≥ {car.ROW_SPACING}px", gaps and not small, str(small))
        # ----- 2 -----
        tight = [(g, label(a), label(b)) for r in all_rows(dlg) for g, a, b in row_gaps(r) if g < MIN_GAP]
        check(f"{tag}：整個視窗沒有擠在一起的一排", not tight, str(tight))
        dlg.close()
        win.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

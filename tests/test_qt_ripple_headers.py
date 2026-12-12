# -*- coding: utf-8 -*-
"""
剪輯器版面 E-18f：剪後檢視的列名跟原片時間軸的軌道標頭同一個樣子。

之前剪後檢視左邊只寫一排灰字，原片時間軸每一軌是底色塊＋那一軌的顏色條。
1. 深淺兩色：每一列（畫面、字幕、文字、疊加、音樂）左邊有那一軌顏色（ROWS 的色票）的條；
   條與塊之間是底色塊 bg.raised（不是面板底色）。
2. 列名的顏色條跟原片時間軸 TrackHeader 用同一個色票（ROWS 與 timeline.TRACK_HEADERS 對得上）。
3. 列名沒被截：每一列的名字整個寫得進那一格。
"""
import os
import sys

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
    print("SKIP 這個環境沒有 PySide6：略過剪後檢視列名")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QColor, QFont, QFontMetrics  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    from gui_qt import ripple_view as rv  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import designtokens  # noqa: E402

    app = QApplication.instance() or QApplication([])

    def near(c, hex_color, tol=12):
        h = QColor(hex_color)
        return max(abs(c.red() - h.red()), abs(c.green() - h.green()), abs(c.blue() - h.blue())) <= tol

    model = {"length": 10.0, "main": [(0.0, 4.0, 0.0, 4.0), (4.0, 10.0, 6.0, 12.0)], "cues": [(1.0, 2.0, "大家好", 0)],
             "texts": [], "overlays": [], "music": [], "seams": [4.0]}
    for name in ("dark", "light"):
        t = designtokens.TOKENS[name]
        view = rv.RippleView()
        view.set_theme(name)
        view.set_model(model)
        view.resize(900, 260)
        img = view.grab().toImage()
        # ----- 1 -----
        for key, label, color, _h in rv.ROWS:
            r = view.row_rect(key)
            y = int(r.center().y())
            bar = img.pixelColor(5, y)
            check(f"{name}：「{label}」左邊是那一軌的顏色條", near(bar, t[color]), (bar.name(), t[color]))
            gap = img.pixelColor(10, int(r.top()) + 2)
            check(f"{name}：「{label}」那一格是底色塊", near(gap, t["bg.raised"]) and not near(gap, t["bg.panel"], 2),
                  gap.name())
        view.deleteLater()

    # ----- 2 -----
    headers = {label: color for _n, label, color in tl.TRACK_HEADERS}
    check("列名顏色跟原片時間軸同一個色票",
          all(headers.get(label) == color for _k, label, color, _h in rv.ROWS if label in headers),
          [(label, color, headers.get(label)) for _k, label, color, _h in rv.ROWS])
    # ----- 3 -----
    font = QFont(app.font())
    font.setPixelSize(11)
    metrics = QFontMetrics(font)
    room = rv.HEADER - 6 - 14
    check("列名整個寫得進那一格", all(metrics.horizontalAdvance(label) <= room for _k, label, _c, _h in rv.ROWS),
          [(label, metrics.horizontalAdvance(label), room) for _k, label, _c, _h in rv.ROWS])

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("剪後檢視列名（E-18f）測試全數通過。")

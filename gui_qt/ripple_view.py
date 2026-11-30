# -*- coding: utf-8 -*-
"""
剪輯器 E-10g：剪後檢視（時間軸的波紋檢視）。

時間軸照原片排：剪掉的地方還在原位、畫成紅色。剪後檢視把整條時間軸換成**剪後的座標**——剪掉的地方收起來、
片段照排序接在一起，字幕、疊加、音樂都跟著位移，跟輸出出來的樣子一樣（同一套 `assemble.cut_preview`：
`apply_cuts`、`cut_cues`，接縫轉場也算進去）。
- 一列一列：畫面（每段寫原片開頭時間）、字幕（寫字）、疊加、音樂；上面一條刻度（剪後的時間）。
- 播放頭照剪後的位置畫；點或拖：跳到那個剪後位置對應的原片秒數（不會落進剪掉的地方）。
- 只能看、點了跳過去：要拖曳改時間、選取、改剪點，切回原片時間軸（工具列〔剪後檢視〕再按一次）。
  I／O／X、Ctrl+B、M 這些照播放頭動作的鍵照樣能用。
顏色一律取色票名稱。
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from subtitle import designtokens

from gui_qt.cut_strip import short_clock

HEADER = 64  # 左邊列名那一欄
RULER = 22
ROWS = (("main", "畫面", "track.video", 44), ("cues", "字幕", "track.subtitle", 30),
        ("overlays", "疊加", "track.overlay", 24), ("music", "音樂", "track.audio", 24))
GAP = 4


class RippleView(QWidget):
    seekRequested = Signal(float)  # 原片的第幾秒

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("rippleView")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumHeight(RULER + sum(r[3] + GAP for r in ROWS) + 8)
        self.setCursor(Qt.PointingHandCursor)
        self.theme = "dark"
        self.model = {"length": 0.0, "main": [], "overlays": [], "music": [], "cues": [], "seams": []}
        self.position = 0.0  # 原片秒數
        self.error = ""
        self.setToolTip("<p>剪後檢視：整條時間軸換成剪後的座標（跟輸出一樣）。點或拖：跳到那裡。"
                        "要拖曳改時間或選取，切回原片時間軸。</p>")

    # ---- 對外 ----------------------------------------------------------

    def set_theme(self, theme):
        self.theme = theme
        self.update()

    def set_model(self, model, error=""):
        self.model = model or {"length": 0.0, "main": [], "overlays": [], "music": [], "cues": [], "seams": []}
        self.error = error
        self.update()

    def set_position(self, seconds):
        self.position = float(seconds)
        self.update()

    def after_position(self):
        """播放頭在剪後的第幾秒（在剪掉的地方：原片裡下一段的開頭；接縫有轉場時照那一段往前挪）。"""
        t = self.position
        pieces = self.model["main"]
        for a, b, s, e in pieces:
            if s - 0.001 <= t <= e + 0.001:
                return round(a + min(max(t - s, 0.0), e - s), 3)
        later = sorted((s, a) for a, _b, s, _e in pieces if s > t)
        if later:
            return later[0][1]
        return self.model["length"]

    def area(self):
        return QRectF(HEADER, 0, max(self.width() - HEADER - 8, 1), self.height())

    def x_for(self, after):
        area = self.area()
        length = self.model["length"] or 1.0
        return area.left() + area.width() * min(max(after / length, 0.0), 1.0)

    def source_at(self, x):
        """x → 原片秒數（落在哪一段就對到那段的原片；接縫轉場重疊的地方算後面那段）。"""
        area = self.area()
        after = min(max((x - area.left()) / area.width(), 0.0), 1.0) * self.model["length"]
        chosen = None
        for a, b, s, e in self.model["main"]:
            if a - 0.001 <= after <= b + 0.001:
                chosen = (a, s, e)  # 重疊時後面那段蓋過前面的
        if chosen is None:
            return 0.0
        a, s, e = chosen
        return round(min(max(s + (after - a), s), e), 3)

    def row_rect(self, key):
        y = RULER + 4
        for name, _label, _color, height in ROWS:
            if name == key:
                return QRectF(HEADER, y, self.area().width(), height)
            y += height + GAP
        raise KeyError(key)

    # ---- 畫 ------------------------------------------------------------

    def paintEvent(self, _event):  # noqa: N802
        t = {k: QColor(v) for k, v in designtokens.TOKENS[self.theme].items()}
        painter = QPainter(self)
        painter.fillRect(self.rect(), t["bg.panel"])
        font = QFont(self.font())
        font.setPixelSize(11)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        length = self.model["length"]
        # 刻度：大約每 80px 一格，取整齊的秒數
        if length > 0:
            painter.setPen(t["text.secondary"])
            steps = (0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600)
            per = self.area().width() / length
            step = next((s for s in steps if s * per >= 80), steps[-1])
            n = 0
            while n * step <= length + 1e-9:
                x = self.x_for(n * step)
                painter.drawLine(QPointF(x, RULER - 6), QPointF(x, RULER))
                label = short_clock(n * step)
                w = metrics.horizontalAdvance(label)
                # 最右邊放不下：字寫在刻度左邊（不截字）
                painter.drawText(QPointF(x + 3 if x + 3 + w <= self.width() - 2 else x - 3 - w, RULER - 8), label)
                n += 1
        for key, label, color, height in ROWS:
            rect = self.row_rect(key)
            painter.setPen(t["text.secondary"])
            painter.drawText(QRectF(8, rect.top(), HEADER - 12, rect.height()), Qt.AlignVCenter | Qt.AlignLeft, label)
            painter.fillRect(rect, t["bg.raised"])
            items = self.model[key]
            for i, item in enumerate(items):
                a, b = item[0], item[1]
                x0, x1 = self.x_for(a), self.x_for(b)
                block = QRectF(x0, rect.top() + 2, max(x1 - x0, 1.0), rect.height() - 4)
                fill = QColor(t[color])
                if key == "main" and i % 2:
                    fill = fill.darker(125) if self.theme == "dark" else fill.lighter(118)
                painter.fillRect(block, fill)
                text = short_clock(item[2]) if key == "main" else str(item[2])
                if block.width() > 28:
                    painter.setPen(t["text.primary"] if key == "main" else t["track.text"])
                    painter.drawText(block.adjusted(4, 0, -4, 0), Qt.AlignVCenter | Qt.AlignLeft,
                                     metrics.elidedText(text, Qt.ElideRight, int(block.width() - 8)))
        for seam in self.model["seams"]:  # 接點：跨過整條的剪點紅
            x = self.x_for(seam)
            painter.fillRect(QRectF(x - 1, RULER, 2, self.height() - RULER), t["track.cut"])
        if self.error:
            painter.setPen(t["text.secondary"])
            painter.drawText(self.area(), Qt.AlignCenter, self.error)
        if length > 0:
            x = self.x_for(self.after_position())
            painter.setPen(QPen(t["accent"], 2))
            painter.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        painter.end()

    # ---- 滑鼠 ----------------------------------------------------------

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.LeftButton and self.model["length"] > 0 and event.position().x() >= HEADER:
            self.seekRequested.emit(self.source_at(event.position().x()))
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802
        if event.buttons() & Qt.LeftButton and self.model["length"] > 0:
            self.seekRequested.emit(self.source_at(event.position().x()))
            event.accept()
            return
        super().mouseMoveEvent(event)

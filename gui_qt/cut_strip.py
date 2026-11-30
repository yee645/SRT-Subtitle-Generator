# -*- coding: utf-8 -*-
"""
剪輯器 E-10d：剪後條（剪後時間軸）。

時間軸照原片排（剪掉的地方畫成紅色、還在原位），看不出「剪完接起來」是什麼樣子。剪後條把剪掉的地方收起來、
保留片段接在一起，一眼看出剪完多長、接了幾刀、播放頭在剪後的哪裡：
- 每段保留片段一塊（深淺交錯），塊與塊之間一條縫＝一個接點。
- 播放頭照剪後的位置畫；播放頭在剪掉的地方時畫在接縫上（虛線）。
- 左邊寫「剪後 0:12.3／0:24.0　剪掉 5.5 秒・3 個接點」（字多寬就留多寬，不截字）。
- 點：跳到剪後那個位置對應的原片秒數（`cutmarks.unmap_time`）。
- E-10e：拖一塊左右移、放開就換順序（`segmentMoved`；拖的時候畫插入線），右鍵〔照時間排回〕；塊上寫它在原片的
  開頭時間（重排後認得出是哪一段）。播放頭與換算照重排後的順序（`cutmarks.remap_ordered`）。
沒有剪點也沒切開時整條藏起來（跟原片一樣，不用看）。顏色一律取色票名稱。
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QMenu, QSizePolicy, QWidget

from subtitle import cutmarks, designtokens

HEIGHT = 22
LABEL_PX = 11  # 左邊那段字的字級
LABEL_GAP = 10  # 字與條之間
DRAG_PX = 6  # 按下後移動超過這麼多像素才算拖曳（不然是點）
BLOCK_LABEL_MIN = 44  # 塊比這寬才寫開頭時間


def short_clock(seconds):
    """0:12.3 這種短寫法（分:秒.十分之一秒；一小時以上寫 1:02:03.4）。"""
    tenths = int(round(max(float(seconds), 0.0) * 10))
    minutes, rest = divmod(tenths, 600)
    hours, minutes = divmod(minutes, 60)
    sec = f"{rest // 10:02d}.{rest % 10}"
    return f"{hours}:{minutes:02d}:{sec}" if hours else f"{minutes}:{sec}"


class CutStrip(QWidget):
    seekRequested = Signal(float)  # 原片的第幾秒
    segmentMoved = Signal(int, int)  # E-10e：剪後第幾段搬到第幾個
    resetOrderRequested = Signal()  # E-10e：右鍵〔照時間排回〕

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(HEIGHT)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.theme = "dark"
        self.view = {"segments": [], "length": 0.0, "removed": 0.0}
        self.keep = []
        self.position = 0.0  # 原片的秒數
        self._press = None  # (按下的 x, 第幾段)
        self.drag_target = -1  # 拖曳中：放開會搬到第幾個（-1＝沒在拖）
        self.setToolTip("<p>剪後條：剪掉的地方收起來、保留片段接在一起（每一條縫是一個接點）。"
                        "點：跳到剪後那個位置。拖一塊左右移：換片段的順序（Ctrl+Z 可復原）；右鍵：照時間排回。</p>")
        self.setVisible(False)

    # ---- 對外 ----------------------------------------------------------

    def set_theme(self, theme):
        self.theme = theme
        self.update()

    def set_cuts(self, keep, duration, has_cuts):
        """換保留片段。has_cuts 是 False（沒有啟用中的剪點）時整條藏起來。"""
        self.keep = [(float(a), float(b)) for a, b in (keep or ())]
        self.view = cutmarks.cut_view(self.keep, duration)
        self.setVisible(bool(has_cuts) and self.view["length"] > 0)
        self.update()

    def set_position(self, seconds):
        self.position = float(seconds)
        if self.isVisible():
            self.update()

    def after_position(self):
        """播放頭在剪後的第幾秒，以及是不是落在剪掉的地方。"""
        t = self.position
        inside = not self.keep or any(a - 0.001 <= t <= b + 0.001 for a, b in self.keep)
        return cutmarks.remap_ordered(t, self.keep) if self.keep else t, not inside

    def label_text(self):
        after, _cut = self.after_position()
        joins = max(len(self.view["segments"]) - 1, 0)
        return (f"剪後 {short_clock(after)}／{short_clock(self.view['length'])}"
                f"　剪掉 {self.view['removed']:.1f} 秒・{joins} 個接點" + ("・已重排" if self.reordered() else ""))

    def reordered(self):
        """保留片段不是照時間排的（E-10e）。"""
        starts = [a for a, _b in self.keep]
        return starts != sorted(starts)

    def segment_at(self, x):
        """剪後條上的 x 落在第幾段（不在條上：-1）。"""
        bar = self.bar_rect()
        if not bar.left() <= x <= bar.right():
            return -1
        for i, (a, b, _s, _e) in enumerate(self.view["segments"]):
            if self.x_for(a) <= x <= self.x_for(b):
                return i
        return len(self.view["segments"]) - 1 if self.view["segments"] else -1

    def drop_index(self, x):
        """拖到 x 放開時插在第幾個縫（0～段數）：看 x 比較靠近哪一條縫。"""
        segs = self.view["segments"]
        edges = [self.x_for(a) for a, _b, _s, _e in segs] + ([self.x_for(segs[-1][1])] if segs else [])
        return min(range(len(edges)), key=lambda i: abs(edges[i] - x)) if edges else -1

    def target_for(self, index, x):
        """拖第 index 段到 x：搬完後它在第幾個（放在原位就是 index）。"""
        gap = self.drop_index(x)
        return gap - 1 if gap > index else gap

    def label_font(self):
        font = QFont(self.font())
        font.setPixelSize(LABEL_PX)
        return font

    def label_width(self):
        """左邊那段字要多寬：照目前的字量（字不會被截掉），最多佔一半寬。"""
        width = QFontMetrics(self.label_font()).horizontalAdvance(self.label_text()) + LABEL_GAP
        return min(width, self.width() // 2)

    def bar_rect(self):
        left = self.label_width()
        return QRectF(left, 3, max(self.width() - left - 2, 1), self.height() - 6)

    def x_for(self, after_seconds):
        bar = self.bar_rect()
        length = self.view["length"] or 1.0
        return bar.left() + bar.width() * min(max(after_seconds / length, 0.0), 1.0)

    def seconds_at(self, x):
        """剪後條上的 x → 原片的秒數。"""
        bar = self.bar_rect()
        frac = min(max((x - bar.left()) / bar.width(), 0.0), 1.0)
        return cutmarks.unmap_time(frac * self.view["length"], self.keep)

    # ---- 畫 ------------------------------------------------------------

    def paintEvent(self, _event):  # noqa: N802
        t = {k: QColor(v) for k, v in designtokens.TOKENS[self.theme].items()}
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setFont(self.label_font())
        painter.setPen(t["text.secondary"])
        painter.drawText(QRectF(0, 0, self.label_width() - LABEL_GAP + 2, self.height()),
                         Qt.AlignVCenter | Qt.AlignLeft, self.label_text())
        bar = self.bar_rect()
        painter.fillRect(bar, t["bg.raised"])
        for i, (a, b, _s, _e) in enumerate(self.view["segments"]):
            x0, x1 = self.x_for(a), self.x_for(b)
            color = QColor(t["track.video"])
            if i % 2:
                color = color.darker(125) if self.theme == "dark" else color.lighter(118)
            painter.fillRect(QRectF(x0, bar.top(), max(x1 - x0, 1.0), bar.height()), color)
            if i:
                painter.fillRect(QRectF(x0 - 1, bar.top() - 2, 2, bar.height() + 4), t["track.cut"])  # 接點
            if x1 - x0 >= BLOCK_LABEL_MIN:  # 塊上寫它在原片的開頭（重排後認得出是哪一段）
                painter.setPen(t["text.primary"])
                painter.drawText(QRectF(x0 + 4, bar.top(), x1 - x0 - 8, bar.height()), Qt.AlignVCenter | Qt.AlignLeft,
                                 short_clock(_s))
        if self.drag_target >= 0 and self._press is not None:  # 拖曳中：放開會插進去的那條縫
            gap = self.drop_index(self._drag_x)
            gx = self.x_for(self.view["segments"][gap][0]) if gap < len(self.view["segments"]) else bar.right()
            painter.fillRect(QRectF(gx - 1.5, 0, 3, self.height()), t["accent"])
        after, in_cut = self.after_position()
        x = self.x_for(after)
        pen = QPen(t["accent"], 2, Qt.DashLine if in_cut else Qt.SolidLine)
        painter.setPen(pen)
        painter.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        painter.end()

    # ---- 滑鼠 ----------------------------------------------------------

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.LeftButton and self.view["length"] > 0:
            x = event.position().x()
            self._press = (x, self.segment_at(x))
            self._drag_x = x
            self.drag_target = -1
            self.seekRequested.emit(self.seconds_at(x))
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802
        if event.buttons() & Qt.LeftButton and self._press is not None:
            x0, index = self._press
            x = event.position().x()
            if index >= 0 and len(self.view["segments"]) > 1 and (self.drag_target >= 0 or abs(x - x0) > DRAG_PX):
                self._drag_x = x
                self.drag_target = self.target_for(index, x)
                self.setCursor(Qt.ClosedHandCursor)
                self.update()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        if event.button() == Qt.LeftButton and self._press is not None:
            index, target = self._press[1], self.drag_target
            self._press, self.drag_target = None, -1
            self.setCursor(Qt.PointingHandCursor)
            self.update()
            if target >= 0 and target != index:
                self.segmentMoved.emit(index, target)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() == Qt.Key_Escape and self.drag_target >= 0:  # 拖到一半反悔
            self._press, self.drag_target = None, -1
            self.setCursor(Qt.PointingHandCursor)
            self.update()
            event.accept()
            return
        super().keyPressEvent(event)

    def context_menu(self):
        """右鍵選單（測試直接拿來看）。"""
        menu = QMenu(self)
        action = menu.addAction("照時間排回")
        action.setEnabled(self.reordered())
        action.triggered.connect(self.resetOrderRequested.emit)
        return menu

    def contextMenuEvent(self, event):  # noqa: N802
        self.context_menu().exec(event.globalPos())

# -*- coding: utf-8 -*-
"""
剪輯器 E-10g：剪後檢視（時間軸的波紋檢視）。

時間軸照原片排：剪掉的地方還在原位、畫成紅色。剪後檢視把整條時間軸換成**剪後的座標**——剪掉的地方收起來、
片段照排序接在一起，字幕、疊加、音樂都跟著位移，跟輸出出來的樣子一樣（同一套 `assemble.cut_preview`：
`apply_cuts`、`cut_cues`，接縫轉場也算進去）。
- 一列一列：畫面（每段寫原片開頭時間）、字幕（寫字）、文字（E-17f）、疊加、音樂；上面一條刻度（剪後的時間）。
- 播放頭照剪後的位置畫；點或拖：跳到那個剪後位置對應的原片秒數（不會落進剪掉的地方）。
- E-10g2：點字幕、疊加、音樂的塊＝選取（時間軸那邊跟著選、屬性面板跟著換）；左右拖＝改時間：放開時把剪後
  移了幾秒換算回原片（`source_for_after`），送 `itemMoved(哪一列, 第幾個, 原片移了幾秒)`，由剪輯器照原本的
  時間軸拖曳那條路寫回（可以 Ctrl+Z）。拖曳中按 Esc 反悔；一段素材被剪成兩截時，拖哪一截都是整段一起動。
  點畫面列或空的地方：跳過去（拖＝一路跳）。改剪點、修頭尾還是在原片時間軸上做（工具列〔剪後檢視〕再按一次）。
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
        ("texts", "文字", "track.title", 24),  # E-17f：文字軌（原片時間軸有、剪後檢視原本漏了）
        ("overlays", "疊加", "track.overlay", 24), ("music", "音樂", "track.audio", 24))
GAP = 4
DRAG_PX = 4  # 按著移動超過這麼多像素才算拖曳
ITEM_ROWS = ("cues", "texts", "overlays", "music")  # 可以選、可以拖的列


class RippleView(QWidget):
    seekRequested = Signal(float)  # 原片的第幾秒
    itemSelected = Signal(str, int)  # E-10g2：哪一列（"cues"／"texts"／"overlays"／"music"）、原本清單的第幾個
    itemMoved = Signal(str, int, float)  # E-10g2：哪一列、第幾個、原片時間移了幾秒

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("rippleView")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumHeight(RULER + sum(r[3] + GAP for r in ROWS) + 8)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.ClickFocus)  # 拖曳中按 Esc 反悔要收得到鍵
        self.theme = "dark"
        self.text_scale = 1.0  # E-18j：剪輯器的字級倍數
        self.model = {"length": 0.0, "main": [], "overlays": [], "music": [], "texts": [], "cues": [], "seams": []}
        self.position = 0.0  # 原片秒數
        self.error = ""
        self.selected = None  # (哪一列, 原本清單的第幾個)
        self._press = None  # (按下的 x, 哪一列, 第幾塊)
        self.drag_dx = 0.0  # 拖曳中移了幾像素（0＝沒在拖）
        self.setToolTip("<p>剪後檢視：整條時間軸換成剪後的座標（跟輸出一樣）。點畫面列：跳到那裡；"
                        "點字幕或素材：選取，左右拖：改時間（Ctrl+Z 復原、拖到一半 Esc 反悔）。"
                        "改剪點、修頭尾請切回原片時間軸。</p>")

    # ---- 對外 ----------------------------------------------------------

    def set_theme(self, theme):
        self.theme = theme
        self.update()

    def set_model(self, model, error=""):
        self.model = model or {"length": 0.0, "main": [], "overlays": [], "music": [], "texts": [], "cues": [], "seams": []}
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

    def after_at(self, x):
        area = self.area()
        return min(max((x - area.left()) / area.width(), 0.0), 1.0) * self.model["length"]

    def source_at(self, x):
        """x → 原片秒數（落在哪一段就對到那段的原片；接縫轉場重疊的地方算後面那段）。"""
        return self.source_for_after(self.after_at(x))

    def source_for_after(self, after):
        """剪後第幾秒 → 原片秒數（超出剪後片長的夾在頭尾）。"""
        after = min(max(float(after), 0.0), self.model["length"])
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

    def hit_test(self, x, y):
        """(x, y) 落在哪一塊：(哪一列, 第幾塊)；不在可以選的塊上：None。"""
        for key in ITEM_ROWS:
            rect = self.row_rect(key)
            if not rect.top() <= y <= rect.bottom():
                continue
            for i, item in enumerate(self.model.get(key) or []):
                if self.x_for(item[0]) <= x <= self.x_for(item[1]):
                    return key, i
        return None

    def index_of(self, key, block):
        """第幾塊 → 原本清單的第幾個。"""
        indexes = self.model.get("cue_index" if key == "cues" else f"{key}_index") or []
        return indexes[block] if 0 <= block < len(indexes) else -1

    def select(self, key, index):
        """選取（剪輯器從時間軸那邊同步過來時也叫這個；index -1＝取消）。不送訊號。"""
        self.selected = (key, index) if key and index >= 0 else None
        self.update()

    def _moved_source_seconds(self, key, block, dx):
        """第幾塊往右拖 dx 像素：它的開頭在原片移了幾秒。"""
        a = self.model[key][block][0]
        per = self.model["length"] / max(self.area().width(), 1.0)
        return round(self.source_for_after(a + dx * per) - self.source_for_after(a), 3)

    # ---- 畫 ------------------------------------------------------------

    def paintEvent(self, _event):  # noqa: N802
        t = {k: QColor(v) for k, v in designtokens.TOKENS[self.theme].items()}
        painter = QPainter(self)
        painter.fillRect(self.rect(), t["bg.panel"])
        font = QFont(self.font())
        font.setPixelSize(max(1, int(round(11 * self.text_scale))))  # E-18j：跟著字級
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
            # E-18f：列名跟原片時間軸的軌道標頭同一個樣子（底色塊＋左邊那一軌的顏色條），一眼對上哪一條是哪一條
            cell = QRectF(0, rect.top(), HEADER - 6, rect.height())
            painter.save()
            painter.setRenderHint(QPainter.Antialiasing, True)
            painter.setPen(Qt.NoPen)
            painter.setBrush(t["bg.raised"])
            painter.drawRoundedRect(cell, designtokens.RADIUS["clip"], designtokens.RADIUS["clip"])
            painter.setBrush(t[color])
            painter.drawRoundedRect(QRectF(cell.left() + 4, cell.top() + 4, 3, max(cell.height() - 8, 2)), 1.5, 1.5)
            painter.restore()
            painter.setPen(t["text.secondary"])
            painter.drawText(cell.adjusted(14, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, label)
            painter.fillRect(rect, t["bg.raised"])
            items = self.model.get(key) or []
            for i, item in enumerate(items):
                a, b = item[0], item[1]
                x0, x1 = self.x_for(a), self.x_for(b)
                block = QRectF(x0, rect.top() + 2, max(x1 - x0, 1.0), rect.height() - 4)
                fill = QColor(t[color])
                if key == "main" and i % 2:
                    fill = fill.darker(125) if self.theme == "dark" else fill.lighter(118)
                is_selected = (self.selected is not None and key == self.selected[0]
                               and self.index_of(key, i) == self.selected[1])
                if is_selected and self.drag_dx:  # 拖曳中：選的那段畫在拖到的位置
                    block.translate(self.drag_dx, 0)
                painter.fillRect(block, fill)
                if is_selected:
                    painter.setPen(QPen(t["text.primary"], 2))
                    painter.drawRect(block.adjusted(1, 1, -1, -1))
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
            x, y = event.position().x(), event.position().y()
            hit = self.hit_test(x, y)
            self.drag_dx = 0.0
            if hit is not None:  # 點在字幕／素材上：選取（拖了才改時間）
                key, block = hit
                self._press = (x, key, block)
                self.select(key, self.index_of(key, block))
                self.itemSelected.emit(key, self.selected[1])
            else:
                self._press = (x, None, -1)
                self.select(None, -1)  # 點畫面列或空的地方：剪後檢視不再框著（時間軸那邊的選取不動）
                self.seekRequested.emit(self.source_at(x))
            self.setFocus()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802
        if event.buttons() & Qt.LeftButton and self._press is not None and self.model["length"] > 0:
            x0, key, _block = self._press
            x = event.position().x()
            if key is None:
                self.seekRequested.emit(self.source_at(x))
            elif self.drag_dx or abs(x - x0) > DRAG_PX:
                self.drag_dx = x - x0
                self.setCursor(Qt.ClosedHandCursor)
                self.update()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        if event.button() == Qt.LeftButton and self._press is not None:
            _x0, key, block = self._press
            dx, self._press, self.drag_dx = self.drag_dx, None, 0.0
            self.setCursor(Qt.PointingHandCursor)
            self.update()
            if key is not None and dx:
                delta = self._moved_source_seconds(key, block, dx)
                if delta:
                    self.itemMoved.emit(key, self.index_of(key, block), delta)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() == Qt.Key_Escape and self.drag_dx:  # 拖到一半反悔
            self._press, self.drag_dx = None, 0.0
            self.setCursor(Qt.PointingHandCursor)
            self.update()
            event.accept()
            return
        super().keyPressEvent(event)

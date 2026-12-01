# -*- coding: utf-8 -*-
"""
剪輯器 E-11k2：選了疊加畫面時，預覽上畫它的框與四個角的把手（`subtitle/overlaydrag.py` 算位置）。

按住框裡面拖＝搬位置，拉四個角＝改大小（對角不動）；拖的時候只重畫框，放開才寫回那段素材的 rect
（走播放器的 set_track_props：同一疊復原、輸出照新的位置）。搬到離畫布邊很近時貼齊邊。
顏色只用色票：框是 accent 的虛線，把手 accent 填色配 accent.text 描邊（兩套色票都看得清楚）。
"""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QGraphicsObject

from gui_qt import theme
from subtitle import overlaydrag

HANDLE_PX = 10  # 把手方塊的邊長（像素）
CURSORS = {"tl": Qt.SizeFDiagCursor, "br": Qt.SizeFDiagCursor, "tr": Qt.SizeBDiagCursor, "bl": Qt.SizeBDiagCursor,
           "move": Qt.SizeAllCursor}


class OverlayHandlesItem(QGraphicsObject):
    """疊加畫面的框與把手。rectDragged：拖的時候（只重畫）；rectCommitted：放開（寫回）。"""

    rectDragged = Signal(list)
    rectCommitted = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._video = QRectF()
        self.rect = None  # 畫布比例 [x, y, w, h]；None＝不畫
        self._drag = None  # (按在哪：角或 "move", 按下的比例座標, 按下時的 rect)
        self._colors = theme.tokens("dark")
        self.setZValue(25)  # 在直式框（20）上面：選了一段疊加時拖的是它
        self.setVisible(False)
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self.setAcceptHoverEvents(True)

    # ----- 設定 -----
    def set_theme(self, name):
        self._colors = theme.tokens(name)
        self.update()

    def set_geometry(self, video_rect):
        self.prepareGeometryChange()
        self._video = QRectF(video_rect)
        self.update()

    def set_rect(self, rect):
        """要畫的位置；None 不畫。拖到一半時不讓外面蓋掉（放開才算）。"""
        if self._drag is not None:
            return
        self.rect = overlaydrag.clean(rect) if rect is not None else None
        self.setVisible(self.rect is not None and not self._video.isEmpty())
        self.update()

    def box(self):
        """框在場景裡的矩形。"""
        if self.rect is None or self._video.isEmpty():
            return QRectF()
        v, (x, y, w, h) = self._video, self.rect
        return QRectF(v.x() + x * v.width(), v.y() + y * v.height(), w * v.width(), h * v.height())

    def to_canvas(self, point):
        """場景座標 → 畫布比例。"""
        v = self._video
        if v.width() <= 0 or v.height() <= 0:
            return 0.0, 0.0
        return (point.x() - v.x()) / v.width(), (point.y() - v.y()) / v.height()

    def part_at(self, point):
        """場景座標上按到哪裡：角、"move"、None。"""
        if self.rect is None or self._video.isEmpty():
            return None
        x, y = self.to_canvas(QPointF(point))
        handle = HANDLE_PX / max(min(self._video.width(), self._video.height()), 1.0)
        return overlaydrag.hit(self.rect, x, y, handle)

    # ----- 畫 -----
    def boundingRect(self):  # noqa: N802 —— Qt 的命名
        return QRectF(self._video).adjusted(-HANDLE_PX, -HANDLE_PX, HANDLE_PX, HANDLE_PX)

    def paint(self, painter, _option, _widget=None):
        box = self.box()
        if box.isEmpty():
            return
        pen = QPen(QColor(self._colors["accent"]), 2, Qt.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(box.adjusted(1, 1, -1, -1))
        painter.setPen(QPen(QColor(self._colors["accent.text"]), 1))
        painter.setBrush(QColor(self._colors["accent"]))
        half = HANDLE_PX / 2.0
        for corner in (box.topLeft(), box.topRight(), box.bottomLeft(), box.bottomRight()):
            painter.drawRect(QRectF(corner.x() - half, corner.y() - half, HANDLE_PX, HANDLE_PX))

    # ----- 拖 -----
    def hoverMoveEvent(self, event):  # noqa: N802
        part = self.part_at(event.pos())
        if part in CURSORS:
            self.setCursor(CURSORS[part])
        else:
            self.unsetCursor()

    def mousePressEvent(self, event):  # noqa: N802
        part = self.part_at(event.pos())
        if part is None:
            event.ignore()
            return
        self._drag = (part, self.to_canvas(event.pos()), list(self.rect))
        event.accept()

    def mouseMoveEvent(self, event):  # noqa: N802
        if self._drag is not None:
            self.drag_to(event.pos())

    def mouseReleaseEvent(self, event):  # noqa: N802
        if self._drag is None:
            return
        self.drag_to(event.pos())
        part, _start, before = self._drag
        self._drag = None
        if part == "move":
            self.rect = overlaydrag.snap(self.rect)
            self.update()
        if self.rect != overlaydrag.clean(before):
            self.rectCommitted.emit(list(self.rect))

    def drag_to(self, point):
        """拖到場景的 point（測試也用）：照按下時的 rect 算新的、重畫、送 rectDragged。"""
        part, (sx, sy), before = self._drag
        x, y = self.to_canvas(QPointF(point))
        dx, dy = x - sx, y - sy
        new = overlaydrag.move(before, dx, dy) if part == "move" else overlaydrag.resize(before, part, dx, dy)
        if new != self.rect:
            self.rect = new
            self.update()
            self.rectDragged.emit(list(new))

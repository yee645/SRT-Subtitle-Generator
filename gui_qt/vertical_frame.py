# -*- coding: utf-8 -*-
"""
剪輯器 E-11j1：預覽上的 9:16 直式框（`subtitle/verticalframe.py` 算位置）。

框外面調暗、框用強調色描邊、框上寫「直式 9:16｜偏左（焦點 0.30）」；按住框左右拖改焦點，放開才寫回設定
（拖的時候只重畫，不一直寫設定）。模糊背景版式整個畫面都會放進去、用不到焦點：不調暗、虛線框住整個畫面、
拖不動，字寫明。
顏色只用色票：框外 preview.bg 半透明、框 accent；框上的字是 accent 底配 accent.text（兩套色票都量過 ≥ 4.5:1）。
"""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsObject

from gui_qt import theme
from subtitle import verticalframe

SHADE_ALPHA = 150
BLUR_NOTE = "模糊背景版式：整個畫面都會放進去，不用焦點"


class VerticalFrameItem(QGraphicsObject):
    """直式框。focusDragged：拖的時候（只重畫）；focusCommitted：放開（寫回設定）。"""

    focusDragged = Signal(float)
    focusCommitted = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._video = QRectF()
        self._src = (0, 0)
        self.focus_x = 0.5
        self.mode = "crop"
        self.scope = ""  # 在改哪一段（E-11j2：切片籃選的直式段落）；空的＝大家共用的焦點
        self._drag = None  # (按下的 x, 按下時的焦點)
        self._colors = theme.tokens("dark")
        self.setZValue(20)
        self.setVisible(False)
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self.setCursor(Qt.SizeHorCursor)

    # ----- 設定 -----
    def set_theme(self, name):
        self._colors = theme.tokens(name)
        self.update()

    def set_geometry(self, video_rect, src_w, src_h):
        self.prepareGeometryChange()
        self._video = QRectF(video_rect)
        self._src = (int(src_w or 0), int(src_h or 0))
        self.update()

    def set_focus(self, focus_x, mode="crop", scope=""):
        self.focus_x = float(focus_x)
        self.mode = mode if mode in ("crop", "blur") else "crop"
        self.scope = scope or ""
        self.setCursor(Qt.SizeHorCursor if self.draggable() else Qt.ArrowCursor)
        self.update()

    def draggable(self):
        return self.mode == "crop" and verticalframe.movable(*self._src) > 1e-9

    def frame_rect(self):
        """框在場景裡的矩形；量不到尺寸回傳空的。模糊背景是整個畫面。"""
        f = verticalframe.frame(*self._src, self.focus_x)
        if f is None or self._video.isEmpty():
            return QRectF()
        if self.mode == "blur":
            return QRectF(self._video)
        v = self._video
        return QRectF(v.x() + f[0] * v.width(), v.y() + f[1] * v.height(), f[2] * v.width(), f[3] * v.height())

    def text(self):
        return BLUR_NOTE if self.mode == "blur" else verticalframe.label(self.focus_x, self.scope)

    # ----- 畫 -----
    def boundingRect(self):  # noqa: N802 —— Qt 的命名
        return QRectF(self._video).adjusted(-2, -2, 2, 2)

    def paint(self, painter, _option, _widget=None):
        rect = self.frame_rect()
        if rect.isEmpty():
            return
        if self.mode != "blur":
            shade = QColor(self._colors["preview.bg"])
            shade.setAlpha(SHADE_ALPHA)
            outside = QPainterPath()
            outside.addRect(self._video)
            inner = QPainterPath()
            inner.addRect(rect)
            painter.fillPath(outside.subtracted(inner), QBrush(shade))
        pen = QPen(QColor(self._colors["accent"]), 2)
        if self.mode == "blur":
            pen.setStyle(Qt.DashLine)
        painter.setPen(pen)
        painter.drawRect(rect.adjusted(1, 1, -1, -1))
        font = QFont(painter.font())
        font.setPixelSize(max(10, min(13, int(rect.width() / 14))))
        painter.setFont(font)
        tag = QRectF(rect.x() + 4, rect.y() + 4, rect.width() - 8, 40)
        bounds = painter.boundingRect(tag, Qt.AlignLeft | Qt.TextWordWrap, self.text())
        painter.fillRect(bounds.adjusted(-3, -2, 3, 2), QColor(self._colors["accent"]))
        painter.setPen(QColor(self._colors["accent.text"]))
        painter.drawText(tag, Qt.AlignLeft | Qt.TextWordWrap, self.text())

    # ----- 拖 -----
    def mousePressEvent(self, event):  # noqa: N802
        if not self.draggable() or not self.frame_rect().contains(event.pos()):
            event.ignore()
            return
        self._drag = (event.pos().x(), self.focus_x)
        event.accept()

    def mouseMoveEvent(self, event):  # noqa: N802
        if self._drag is None:
            return
        self.drag_to(event.pos().x())

    def mouseReleaseEvent(self, event):  # noqa: N802
        if self._drag is None:
            return
        self.drag_to(event.pos().x())
        self._drag = None
        self.focusCommitted.emit(self.focus_x)

    def drag_to(self, x):
        """拖到場景的 x（測試也用）：照拖的距離換算焦點、重畫、送 focusDragged。"""
        start_x, start_focus = self._drag
        dx = (x - start_x) / self._video.width() if self._video.width() > 0 else 0.0
        new = verticalframe.drag(start_focus, dx, *self._src)
        if new != self.focus_x:
            self.focus_x = new
            self.update()
            self.focusDragged.emit(new)

    def contains_point(self, point):
        return self.frame_rect().contains(QPointF(point))

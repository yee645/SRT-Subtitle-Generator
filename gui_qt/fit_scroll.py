# -*- coding: utf-8 -*-
"""
放不下才捲動的區域（E-24c 在即時查譯先做，E-27a 抽出來給字幕樣式視窗共用）。

FitPage：放在捲動區域裡的頁面，回報「這個寬度最少要多高」（會換行的說明照寬度算行數）。
FitScroll：建議大小＝頁面最少需要的大小——對話框照它長大（最高到螢幕可用的高度，E-20c 的 dialog_fit），
還放不下（矮螢幕、字級特大）才出現捲軸，欄位不被壓扁、說明不被切掉。
"""
from PySide6.QtCore import QSize
from PySide6.QtWidgets import QFrame, QScrollArea, QWidget


class FitPage(QWidget):
    def heightForWidth(self, width):  # noqa: N802
        layout = self.layout()
        return layout.minimumHeightForWidth(width) if layout is not None else super().heightForWidth(width)

    def minimumSizeHint(self):  # noqa: N802
        hint = super().minimumSizeHint()
        layout = self.layout()
        if layout is None or not layout.hasHeightForWidth():
            return hint
        return QSize(hint.width(), max(hint.height(), layout.minimumHeightForWidth(max(self.width(), hint.width()))))


class FitScroll(QScrollArea):
    def __init__(self, page=None, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        if page is not None:
            self.setWidget(page)

    def sizeHint(self):  # noqa: N802
        page = self.widget()
        if page is None:
            return super().sizeHint()
        need = page.minimumSizeHint()
        return QSize(need.width() + self.verticalScrollBar().sizeHint().width(), need.height() + 2 * self.frameWidth())

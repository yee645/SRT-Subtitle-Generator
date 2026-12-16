# -*- coding: utf-8 -*-
"""
頂列的專案名稱（E-25a）：名稱太長時從中間省略，狀態一定留著。

檔名很長時 QLabel 會直接切在半個字，後面的「•」（有變更還沒存）與「（還沒存成專案）」
跟著被擠掉。這個標籤把文字分成「名稱」與「狀態」兩段：放得下照原樣畫；放不下時
名稱從中間省略成「…」（副檔名留著），狀態照樣接在後面；滑鼠停上去看完整路徑。
text() 仍是完整的文字，呼叫端與測試不用改。
"""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPainter, QPalette
from PySide6.QtWidgets import QLabel, QSizePolicy

MIN_NAME_CHARS = 6  # 再窄也至少留幾個字寬給名稱（頂列很擠時不縮到只剩狀態）


class ProjectNameLabel(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._name = ""
        self._suffix = ""
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)

    def set_name(self, name, suffix="", full_path=""):
        """名稱、接在後面一定要看得到的狀態、滑鼠停上去顯示的完整路徑（空的就不顯示）。"""
        self._name, self._suffix = name or "", suffix or ""
        self.setToolTip(full_path or "")
        self.setText(self._name + self._suffix)
        self.update()

    def minimumSizeHint(self):  # noqa: N802
        metrics = self.fontMetrics()
        width = metrics.horizontalAdvance(self._suffix) + metrics.averageCharWidth() * MIN_NAME_CHARS
        return QSize(min(width, super().sizeHint().width()), super().minimumSizeHint().height())

    def shown_text(self):
        """照目前寬度實際畫出來的文字。"""
        metrics = self.fontMetrics()
        width = self.contentsRect().width()
        full = self._name + self._suffix
        if metrics.horizontalAdvance(full) <= width:
            return full
        room = max(width - metrics.horizontalAdvance(self._suffix), 0)
        return metrics.elidedText(self._name, Qt.ElideMiddle, room) + self._suffix

    def paintEvent(self, _event):  # noqa: N802
        painter = QPainter(self)
        self.style().drawItemText(painter, self.contentsRect(), int(self.alignment()) | int(Qt.AlignVCenter),
                                  self.palette(), self.isEnabled(), self.shown_text(), QPalette.WindowText)

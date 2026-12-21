# -*- coding: utf-8 -*-
"""
剪輯器 E-28b：放不下時尾端以「…」省略的勾選框。

AI 建議剪點、找精華片段、推薦配樂與音效每一條建議是一個勾選框（文字是第幾句、幾秒、原因）加一顆〔聽聽看〕。
QCheckBox 的最小寬度就是整段文字的寬度，原因寫得長或字級放大時，清單出現水平捲軸、〔聽聽看〕被推到看不到的地方。
`ElidedCheckBox` 的最小寬度只留勾選框與幾個字，畫的時候照實際寬度在尾端省略；`text()` 仍是完整文字，
提示文字（tooltip）也是完整文字，滑過去看得到全文。
"""
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QCheckBox, QSizePolicy, QStyle, QStyleOptionButton, QStylePainter

MIN_CHARS = 6   # 最窄也留幾個字的寬度


class ElidedCheckBox(QCheckBox):
    """文字放不下時尾端省略的 QCheckBox；完整文字同時放進提示文字。"""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setToolTip(text)
        # QCheckBox 預設寬度固定成整段文字；改成可以縮到 minimumSizeHint
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

    def minimumSizeHint(self):
        full = super().minimumSizeHint()
        text_w = self.fontMetrics().horizontalAdvance(self.text())
        room = self.fontMetrics().horizontalAdvance("字" * MIN_CHARS)
        return QSize(max(0, full.width() - text_w) + min(text_w, room), full.height())

    def shown_text(self):
        """現在畫出來的文字（放得下就是完整文字）。"""
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        rect = self.style().subElementRect(QStyle.SE_CheckBoxContents, opt, self)
        return self.fontMetrics().elidedText(self.text(), Qt.ElideRight, max(0, rect.width()))

    def paintEvent(self, _event):
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        opt.text = self.shown_text()
        QStylePainter(self).drawControl(QStyle.CE_CheckBox, opt)

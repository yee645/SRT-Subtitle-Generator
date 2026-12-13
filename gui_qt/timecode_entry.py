# -*- coding: utf-8 -*-
"""
剪輯器 E-19g：預覽下方的時間碼可以輸入跳轉（Premiere 點時間碼打字的做法）。

- `ClickableTimecode`：原本的時間碼標籤（QLabel），點一下送 `clicked`。
- `TimecodeEdit`：點了之後在同一個位置換成輸入框；Enter 送 `submitted(文字)`，Esc 或點到別處送 `cancelled`。

時間怎麼解讀在 `subtitle/playhead.parse_timecode`（時:分:秒、分:秒、秒）；換成輸入框、跳過去、看不懂時講原因
在 `gui_qt/editor.py`（`start_timecode_entry`）。
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QLineEdit


class ClickableTimecode(QLabel):
    """點一下送 clicked（左鍵）；游標換成文字游標，看得出可以打字。"""

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.IBeamCursor)

    def mousePressEvent(self, event):  # noqa: N802 —— Qt 的命名
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class TimecodeEdit(QLineEdit):
    """輸入時間的框：Enter 送 submitted，Esc 或失去焦點送 cancelled（各送一次）。"""

    submitted = Signal(str)
    cancelled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText("時:分:秒 或 秒")
        self.returnPressed.connect(lambda: self.submitted.emit(self.text()))

    def keyPressEvent(self, event):  # noqa: N802 —— Qt 的命名
        if event.key() == Qt.Key_Escape:
            self.cancelled.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event):  # noqa: N802 —— Qt 的命名
        super().focusOutEvent(event)
        if self.isVisible():
            self.cancelled.emit()

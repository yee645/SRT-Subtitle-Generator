# -*- coding: utf-8 -*-
"""
左側「效果」區（剪輯器 E-13c3a）：轉場清單。拖到時間軸上兩段之間的接縫＝只改那一個接縫；
不想拖的話，選好按〔套到播放頭這一段〕（播放頭停在哪一段，就改那一段進場的接縫）或〔整支都用這個〕
（同屬性面板接縫那一列）。

規則在 `subtitle/effectdrop.py`；拖放在 gui_qt/timeline.py、套用在 editor。
"""
from PySide6.QtCore import QMimeData, Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget

from subtitle import effectdrop

HINT = "拖到時間軸上兩段之間的接縫，只改那一個接縫；或選好按下面的按鈕。先要有剪點才有接縫。"
HERE_TIP = "播放頭停在第二段以後時，改那一段進場的接縫（其他接縫不變）"
ALL_TIP = "整支每個接縫都用這個（同屬性面板「接縫」那一列；個別改過的接縫照留）"


class _EffectList(QListWidget):
    """拖出去的是 effectdrop 的資料（自己的 MIME 型別），別的程式不會當成檔案。"""

    def mimeData(self, items):  # noqa: N802
        data = QMimeData()
        if items:
            data.setData(effectdrop.MIME, effectdrop.encode("transition", items[0].data(Qt.UserRole)))
        return data

    def mimeTypes(self):  # noqa: N802
        return [effectdrop.MIME]


class EffectsPanel(QWidget):
    """效果區。applyHere／applyAll 帶轉場代號（"" 是硬切），editor 接去改接縫。"""

    applyHere = Signal(str)
    applyAll = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.hint = QLabel(HINT)
        self.hint.setWordWrap(True)
        self.hint.setProperty("secondary", True)
        self.list = _EffectList()
        self.list.setObjectName("transitionList")
        self.list.setDragEnabled(True)
        self.list.setDragDropMode(QAbstractItemView.DragOnly)
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.setSpacing(2)
        for code, name, tip in effectdrop.TRANSITION_ITEMS:
            item = QListWidgetItem(name)
            item.setData(Qt.UserRole, code)
            item.setToolTip(tip)
            self.list.addItem(item)
        self.list.setCurrentRow(1)  # 溶接：最常用
        self.here_btn = QPushButton("套到播放頭這一段")
        self.here_btn.setToolTip(HERE_TIP)
        self.here_btn.clicked.connect(lambda: self.applyHere.emit(self.current_code()))
        self.all_btn = QPushButton("整支都用這個")
        self.all_btn.setToolTip(ALL_TIP)
        self.all_btn.clicked.connect(lambda: self.applyAll.emit(self.current_code()))
        self.list.itemDoubleClicked.connect(lambda _i: self.here_btn.click() if self.here_btn.isEnabled() else None)
        row = QHBoxLayout()
        row.addWidget(self.here_btn)
        row.addWidget(self.all_btn)
        row.addStretch(1)
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(6)
        col.addWidget(self.hint)
        col.addWidget(self.list, 1)
        col.addLayout(row)

    def current_code(self):
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item is not None else ""

    def select(self, code):
        """選某一種（測試與鍵盤用）。回傳有沒有找到。"""
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.UserRole) == code:
                self.list.setCurrentRow(i)
                return True
        return False

    def set_state(self, has_media, here_ok):
        """沒開影片整區不能用；播放頭不在接縫後的片段裡〔套到播放頭這一段〕不能按。"""
        self.list.setEnabled(has_media)
        self.all_btn.setEnabled(has_media)
        self.here_btn.setEnabled(has_media and here_ok)

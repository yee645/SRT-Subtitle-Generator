# -*- coding: utf-8 -*-
"""
左側「效果」區（剪輯器 E-13c3a）：轉場清單。拖到時間軸上兩段之間的接縫＝只改那一個接縫；
不想拖的話，選好按〔套到播放頭這一段〕（播放頭停在哪一段，就改那一段進場的接縫）或〔整支都用這個〕
（同屬性面板接縫那一列）。

E-13e2b：下面多一份畫面特效清單。拖到畫面軌（主片）＝加到主片、拖到疊加軌的某一段＝加到那一段；
或選好按〔加到主片〕〔加到選取的疊加〕。已經有的特效再加一次不會變（強度照原本的），強度在屬性面板調。

規則在 `subtitle/effectdrop.py`；拖放在 gui_qt/timeline.py、套用在 editor。
"""
from PySide6.QtCore import QMimeData, Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget

from subtitle import effectdrop

HINT = "拖到時間軸上兩段之間的接縫，只改那一個接縫；或選好按下面的按鈕。先要有剪點才有接縫。"
VFX_HINT = "拖到畫面軌（主片）或疊加軌的某一段上；強度在右邊屬性面板的「畫面特效」調。"
MAIN_TIP = "把選的特效加到主片（整支；已經有就不變）"
OVERLAY_TIP = "把選的特效加到時間軸上選取的那段疊加（先在疊加軌點一段）"
HERE_TIP = "播放頭停在第二段以後時，改那一段進場的接縫（其他接縫不變）"
ALL_TIP = "整支每個接縫都用這個（同屬性面板「接縫」那一列；個別改過的接縫照留）"


class _EffectList(QListWidget):
    """拖出去的是 effectdrop 的資料（自己的 MIME 型別），別的程式不會當成檔案。"""

    def __init__(self, kind, entries, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragOnly)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setSpacing(2)
        for code, name, tip in entries:
            item = QListWidgetItem(name)
            item.setData(Qt.UserRole, code)
            item.setToolTip(tip)
            self.addItem(item)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

    def fit_height(self):
        """整份清單攤開不捲（幾項而已，捲來捲去反而找不到）；效果區整頁放在可以捲的區塊裡。"""
        rows = sum(self.sizeHintForRow(i) + 2 * self.spacing() for i in range(self.count()))
        self.setFixedHeight(rows + 2 * self.frameWidth() + 4)

    def mimeData(self, items):  # noqa: N802
        data = QMimeData()
        if items:
            data.setData(effectdrop.MIME, effectdrop.encode(self.kind, items[0].data(Qt.UserRole)))
        return data

    def mimeTypes(self):  # noqa: N802
        return [effectdrop.MIME]


class EffectsPanel(QWidget):
    """效果區。applyHere／applyAll 帶轉場代號（"" 是硬切），editor 接去改接縫。"""

    applyHere = Signal(str)
    applyAll = Signal(str)
    vfxToMain = Signal(str)      # E-13e2b
    vfxToOverlay = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.hint = QLabel(HINT)
        self.hint.setWordWrap(True)
        self.hint.setProperty("secondary", True)
        self.list = _EffectList("transition", effectdrop.TRANSITION_ITEMS)
        self.list.setObjectName("transitionList")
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
        # 畫面特效（E-13e2b）
        self.vfx_title = QLabel("畫面特效")
        self.vfx_title.setObjectName("sectionTitle")
        self.vfx_hint = QLabel(VFX_HINT)
        self.vfx_hint.setWordWrap(True)
        self.vfx_hint.setProperty("secondary", True)
        self.vfx_list = _EffectList("vfx", effectdrop.VFX_ITEMS)
        self.vfx_list.setObjectName("vfxList")
        self.vfx_list.setCurrentRow(0)
        self.main_btn = QPushButton("加到主片")
        self.main_btn.setToolTip(MAIN_TIP)
        self.main_btn.clicked.connect(lambda: self.vfxToMain.emit(self.current_vfx()))
        self.overlay_btn = QPushButton("加到選取的疊加")
        self.overlay_btn.setToolTip(OVERLAY_TIP)
        self.overlay_btn.clicked.connect(lambda: self.vfxToOverlay.emit(self.current_vfx()))
        vfx_row = QHBoxLayout()
        vfx_row.addWidget(self.main_btn)
        vfx_row.addWidget(self.overlay_btn)
        vfx_row.addStretch(1)
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(6)
        col.addWidget(self.hint)
        col.addWidget(self.list)
        col.addLayout(row)
        col.addSpacing(6)
        col.addWidget(self.vfx_title)
        col.addWidget(self.vfx_hint)
        col.addWidget(self.vfx_list)
        col.addLayout(vfx_row)
        col.addStretch(1)
        self.list.fit_height()
        self.vfx_list.fit_height()

    def current_code(self):
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item is not None else ""

    def current_vfx(self):
        item = self.vfx_list.currentItem()
        return item.data(Qt.UserRole) if item is not None else ""

    def select_vfx(self, code):
        """選某一種畫面特效。回傳有沒有找到。"""
        for i in range(self.vfx_list.count()):
            if self.vfx_list.item(i).data(Qt.UserRole) == code:
                self.vfx_list.setCurrentRow(i)
                return True
        return False

    def select(self, code):
        """選某一種（測試與鍵盤用）。回傳有沒有找到。"""
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.UserRole) == code:
                self.list.setCurrentRow(i)
                return True
        return False

    def set_state(self, has_media, here_ok, overlay_ok=False):
        """
        沒開影片整區不能用；播放頭不在接縫後的片段裡〔套到播放頭這一段〕不能按；
        沒選疊加（或疊加軌鎖住）〔加到選取的疊加〕不能按。
        """
        self.list.setEnabled(has_media)
        self.all_btn.setEnabled(has_media)
        self.here_btn.setEnabled(has_media and here_ok)
        self.vfx_list.setEnabled(has_media)
        self.main_btn.setEnabled(has_media)
        self.overlay_btn.setEnabled(has_media and overlay_ok)

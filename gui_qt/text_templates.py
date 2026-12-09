# -*- coding: utf-8 -*-
"""
左側「文字」區（剪輯器 E-13f2；剪映的「文字」分頁）：〔加文字〕與文字模板清單。

- 清單：內建六個（標題卡、下方字條、章節標題、重點標註、片尾感謝、字卡）＋自己存的（★）。選了一個，下面一行一項
  寫它會放成什麼樣子；選取的那段文字正好是哪一個模板，清單上標「（目前）」。
- 拖到時間軸的文字列＝在那一秒放一段；或按〔放到播放頭〕（雙擊清單也一樣）。
- 〔套用到選取的文字〕：時間軸上選的那段文字換成這個樣子（字、時間照留）。
- 〔把選取的文字存成模板…〕：存成自己的（設定檔 `qt_text_templates`，關程式時寫進 config.json）；〔刪除〕只刪自己的。

規則在 `subtitle/texttemplates.py`；拖放在 gui_qt/timeline.py、放上去與套用在 editor。
"""
from PySide6.QtCore import QMimeData, Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QGridLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QVBoxLayout, QWidget)

from subtitle import effectdrop, texttemplates

HINT = "拖到時間軸的「文字」列放上去，或選好按〔放到播放頭〕；放上去之後在右邊的屬性改字。"
NOW_MARK = "　（目前）"
USER_MARK = "★ "
ADD_TIP = "在播放頭放一段這個樣子的文字（雙擊清單也一樣）"
APPLY_TIP = "時間軸上選的那段文字換成這個樣子（字和時間不變；可以復原）"
SAVE_TIP = "把時間軸上選的那段文字的樣子（位置、大小、顏色、底板、動畫、預設的字與長度）存成自己的模板"
DELETE_TIP = "刪掉自己存的模板（內建的刪不掉）"


class _TemplateList(QListWidget):
    """拖出去的是 effectdrop 的資料（種類 "text"）。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragOnly)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setSpacing(2)

    def fit_height(self, most=10):
        """清單攤開不捲（最多 most 行，再多才捲）：內建六個一眼看完；文字區整頁放在可以捲的區塊裡。"""
        rows = [self.sizeHintForRow(i) + 2 * self.spacing() for i in range(min(self.count(), most))]
        self.setFixedHeight(sum(rows) + 2 * self.frameWidth() + 4)

    def mimeData(self, items):  # noqa: N802
        data = QMimeData()
        if items:
            data.setData(effectdrop.MIME, effectdrop.encode("text", items[0].data(Qt.UserRole)))
        return data

    def mimeTypes(self):  # noqa: N802
        return [effectdrop.MIME]


class TextTemplatesPanel(QWidget):
    """文字區（不含〔加文字〕那顆，那顆是播放器的，editor 放在最上面）。"""

    addRequested = Signal(str)
    applyRequested = Signal(str)
    saveRequested = Signal()
    deleteRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.templates = []
        self.current = ""
        self.hint = QLabel(HINT)
        self.hint.setWordWrap(True)
        self.hint.setProperty("secondary", True)
        self.list = _TemplateList()
        self.list.setObjectName("textTemplateList")
        self.detail = QLabel("")
        self.detail.setWordWrap(True)
        self.detail.setProperty("secondary", True)
        self.add_btn = QPushButton("放到播放頭")
        self.add_btn.setToolTip(ADD_TIP)
        self.apply_btn = QPushButton("套用到選取的文字")
        self.apply_btn.setToolTip(APPLY_TIP)
        self.save_btn = QPushButton("把選取的文字存成模板…")
        self.save_btn.setToolTip(SAVE_TIP)
        self.delete_btn = QPushButton("刪除")
        self.delete_btn.setToolTip(DELETE_TIP)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setProperty("secondary", True)
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(6)
        col.addWidget(self.hint)
        col.addWidget(self.list)
        col.addWidget(self.detail)
        grid = QGridLayout()
        grid.setSpacing(6)
        grid.addWidget(self.add_btn, 0, 0)
        grid.addWidget(self.apply_btn, 0, 1)
        grid.addWidget(self.save_btn, 1, 0)
        grid.addWidget(self.delete_btn, 1, 1)
        col.addLayout(grid)
        col.addWidget(self.note)
        self.add_btn.clicked.connect(lambda: self._emit(self.addRequested))
        self.apply_btn.clicked.connect(lambda: self._emit(self.applyRequested))
        self.save_btn.clicked.connect(self.saveRequested.emit)
        self.delete_btn.clicked.connect(lambda: self._emit(self.deleteRequested))
        self.list.itemDoubleClicked.connect(lambda _i: self.add_btn.click() if self.add_btn.isEnabled() else None)
        self.list.currentRowChanged.connect(lambda _r: self._show_detail())
        self._state = (False, False)
        self.set_templates(texttemplates.all_templates())
        self.list.setCurrentRow(0)

    def _emit(self, signal):
        code = self.current_code()
        if code:
            signal.emit(code)

    def current_code(self):
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item is not None else ""

    def select(self, code):
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.UserRole) == code:
                self.list.setCurrentRow(i)
                return True
        return False

    def names(self):
        """清單上的字（給測試用）。"""
        return [self.list.item(i).text() for i in range(self.list.count())]

    def set_templates(self, templates, current=""):
        """換一份模板清單（內建＋自己的）；current＝選取的那段文字正好是哪一個（標「目前」）。選取照留。"""
        keep = self.current_code()
        self.templates = list(templates)
        self.current = current
        self.list.blockSignals(True)
        self.list.clear()
        for t in self.templates:
            mine = t["code"].startswith(texttemplates.USER_PREFIX)
            item = QListWidgetItem((USER_MARK if mine else "") + t["name"] + (NOW_MARK if t["code"] == current else ""))
            item.setData(Qt.UserRole, t["code"])
            item.setToolTip(t["tip"] or "自己存的模板")
            self.list.addItem(item)
        self.list.blockSignals(False)
        self.list.fit_height()
        if not self.select(keep):
            self.list.setCurrentRow(0)
        self._show_detail()

    def _show_detail(self):
        code = self.current_code()
        t = next((x for x in self.templates if x["code"] == code), None)
        self.detail.setText("\n".join(texttemplates.describe(t)) if t else "")
        self._sync_buttons()

    def set_state(self, has_media, has_text):
        """沒開影片整區不能用；沒選文字不能套用、存成模板；〔刪除〕只有自己的能按。"""
        self._state = (bool(has_media), bool(has_text))
        self._sync_buttons()

    def _sync_buttons(self):
        has_media, has_text = self._state
        self.list.setEnabled(has_media)
        self.add_btn.setEnabled(has_media and bool(self.current_code()))
        self.apply_btn.setEnabled(has_media and has_text)
        self.save_btn.setEnabled(has_media and has_text)
        self.delete_btn.setEnabled(has_media and self.current_code().startswith(texttemplates.USER_PREFIX))

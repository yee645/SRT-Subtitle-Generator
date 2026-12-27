# -*- coding: utf-8 -*-
"""
剪輯器 E-11e1：切片籃（放在屬性面板的「專案」頁，審片標記下面）。

用 I、O 標好一段 → 〔加進切片籃〕（B），一段一段累積；點一段＝播放頭跳過去、入出點標回那一段；
下面那一欄改名字（Enter 存）；〔上移〕〔下移〕〔刪除〕；〔全部輸出…〕選資料夾，一次輸出成多支。
E-11e3：〔匯出 EDL…〕（Premiere／Resolve）。E-11e2：〔從標記加〕（審片標記之間的段落）、每段可勾〔直式（9:16）〕；智慧剪輯的段落清單也有〔加進切片籃〕。
E-11j2：直式段落可以有自己的焦點（選那段、在預覽上拖直式框），〔改回共用〕用回智慧剪輯的焦點。
資料在播放器（`PlayerPanel.basket`，存專案），規則在 `subtitle/clipbasket.py`。
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
                               QVBoxLayout, QWidget)

from subtitle import clipbasket

EMPTY_TEXT = "還沒有片段：用 I、O 標好一段，按〔加進切片籃〕（B）"
NAME_PLACEHOLDER = "選一段，在這裡取名字（Enter 存；輸出的檔名用它）"
ADD_TIP = ("入點到出點那一段加進切片籃（B）；加完入出點會清掉，好標下一段。"
           "只標了入點或出點的話，另一頭用播放頭")
MARKERS_TIP = ("審片標記（M）變成段落加進來：每個標記到下一個標記（最後一個到片尾），名字用標記的備註；"
               "已經在切片籃裡的不重複加")
VERTICAL_TIP = ("選取的這段輸出成 9:16 直式：照智慧剪輯「直式短片」那一頁的版式（裁切／模糊背景）、焦點、字幕安全區、"
                "響度；檔名後面加「_直式」。畫面調整（亮度等）只套在橫式")
FOCUS_TIP = ("直式的段落可以有自己的焦點（雙人 Podcast：這段講話的人在左邊、那段在右邊）。"
             "選這一段、開「檢視 → 顯示直式框（9:16）」左右拖框，就只改這一段；沒拖過的段落用智慧剪輯的焦點")
EDL_TIP = ("切片籃匯出成 CMX3600 EDL：一段一個事件、照切片籃的順序接起來，段名寫在註解；"
           "在 Premiere（檔案 → 匯入）或 Resolve（匯入時間軸）打開，來源指到主片就能接著細修")
EXPORT_TIP = ("切片籃每一段輸出成一支影片，照時間軸：段內啟用中的剪點（贅字、停頓）照樣剪掉，帶畫面調整，"
              "旁邊附對齊好的 .srt；勾了〔字幕燒進畫面〕就燒進去。直式的段落也套段內剪點（先剪好再轉直式）。"
              "檔名是「片名_段名.mp4」，已經有就加 _2，不蓋掉任何檔案")
TRACKS_TIP = ("切片籃輸出時，那一段裡的疊加畫面、文字、背景音樂與畫面比例照時間軸一起帶進去（音樂從段頭開始放）；"
              "不勾就只輸出主片那一段（段內的剪點照樣剪掉）。直式的段落不帶")


class BasketList(QWidget):
    def __init__(self, player, parent=None):
        super().__init__(parent)
        self.player = player
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        self.add_btn = QPushButton("加進切片籃")
        self.add_btn.setToolTip(ADD_TIP)
        self.markers_btn = QPushButton("從標記加")
        self.markers_btn.setToolTip(MARKERS_TIP)
        top = QHBoxLayout()
        top.setSpacing(4)
        top.addWidget(self.add_btn, 3)
        top.addWidget(self.markers_btn, 2)
        col.addLayout(top)
        self.empty_label = QLabel(EMPTY_TEXT)
        self.empty_label.setWordWrap(True)
        self.empty_label.setProperty("secondary", True)
        col.addWidget(self.empty_label)
        self.list = QListWidget()
        self.list.setMaximumHeight(168)  # 兩行一段：大約四段，多了捲
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)  # 窄的面板：長名字截成「…」
        self.list.setTextElideMode(Qt.ElideRight)
        self.list.setToolTip("點一段：播放頭跳過去，入出點標回那一段")
        col.addWidget(self.list)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(NAME_PLACEHOLDER)
        self.name_edit.setToolTip("這一段的名字（例如「開場」「Q&A」）；按 Enter 或離開這一欄就存")
        col.addWidget(self.name_edit)
        self.vertical_box = QCheckBox("這段輸出成直式（9:16）")
        self.vertical_box.setToolTip(VERTICAL_TIP)
        col.addWidget(self.vertical_box)
        # E-11j2：這段自己的焦點（在預覽上開直式框拖；沒拖過用智慧剪輯的焦點）
        focus_row = QHBoxLayout()
        focus_row.setContentsMargins(0, 0, 0, 0)
        self.focus_label = QLabel("")
        self.focus_label.setProperty("secondary", True)
        self.focus_label.setWordWrap(True)
        self.focus_label.setToolTip(FOCUS_TIP)
        focus_row.addWidget(self.focus_label, 1)
        self.focus_reset_btn = QPushButton("改回共用")
        self.focus_reset_btn.setToolTip("這段不用自己的焦點，改回用智慧剪輯「直式短片」的焦點")
        focus_row.addWidget(self.focus_reset_btn)
        col.addLayout(focus_row)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.up_btn = QPushButton("上移")
        self.up_btn.setToolTip("選取的那段往前排（輸出的順序、檔名不受影響）")
        self.down_btn = QPushButton("下移")
        self.down_btn.setToolTip("選取的那段往後排")
        self.remove_btn = QPushButton("刪除")
        self.remove_btn.setToolTip("從切片籃拿掉選取的那段（不動主片、不動已經輸出的檔）")
        for btn in (self.up_btn, self.down_btn, self.remove_btn):
            row.addWidget(btn)
        col.addLayout(row)
        self.export_btn = QPushButton("全部輸出…")
        self.export_btn.setToolTip(EXPORT_TIP)
        self.edl_btn = QPushButton("匯出 EDL…")
        self.edl_btn.setToolTip(EDL_TIP)
        # E-16d2：輸出照時間軸（段內剪點一定剪掉；素材軌可以選）
        self.tracks_box = QCheckBox("帶上疊加、文字、音樂")
        self.tracks_box.setToolTip(TRACKS_TIP)
        self.tracks_box.setChecked(player.basket_with_tracks())
        self.tracks_box.toggled.connect(player.set_basket_with_tracks)
        col.addWidget(self.tracks_box)
        # E-33d：字幕會不會燒進畫面，輸出前就看得到（跟著〔匯出〕那一格「字幕燒進畫面」）
        self.burn_label = QLabel("")
        self.burn_label.setWordWrap(True)
        self.burn_label.setProperty("secondary", True)
        self.burn_label.setToolTip(clipbasket.BURN_HOW)
        col.addWidget(self.burn_label)
        out_row = QHBoxLayout()
        out_row.setSpacing(4)
        out_row.addWidget(self.export_btn, 3)
        out_row.addWidget(self.edl_btn, 2)
        col.addLayout(out_row)
        self.note_label = QLabel("")
        self.note_label.setWordWrap(True)
        self.note_label.setProperty("secondary", True)
        col.addWidget(self.note_label)

        self.add_btn.clicked.connect(lambda _c=False: self.add())
        self.markers_btn.clicked.connect(lambda _c=False: self.player.add_markers_to_basket())
        self.vertical_box.toggled.connect(self._on_vertical)
        self.focus_reset_btn.clicked.connect(lambda _c=False: self.player.set_basket_focus(self.list.currentRow(), None))
        self.list.currentRowChanged.connect(self._on_row)
        self.list.itemClicked.connect(lambda item: self.player.go_to_basket(self.list.row(item)))
        self.name_edit.editingFinished.connect(self._save_name)
        self.up_btn.clicked.connect(lambda _c=False: self.move(-1))
        self.down_btn.clicked.connect(lambda _c=False: self.move(1))
        self.remove_btn.clicked.connect(lambda _c=False: self.remove_current())
        self.export_btn.clicked.connect(lambda _c=False: self.player.export_basket())
        self.edl_btn.clicked.connect(lambda _c=False: self.player.export_basket_edl())
        player.basketChanged.connect(self.refresh)
        player.burn_box.toggled.connect(lambda _on: self._sync_burn())
        player.inOutChanged.connect(self._sync_buttons)
        player.markersChanged.connect(self._sync_buttons)  # 〔從標記加〕有標記才能按
        self.refresh()

    def refresh(self):
        """照播放器的切片籃重排清單（選取盡量留在同一列）。"""
        items = self.player.basket
        current = self.list.currentRow()
        self.list.blockSignals(True)
        self.list.clear()
        for i in range(len(items)):
            item = QListWidgetItem(clipbasket.label(items, i, two_lines=True))  # 窄：時間另起一行才不會被截掉
            item.setToolTip(clipbasket.label(items, i))
            self.list.addItem(item)
        self.list.setCurrentRow(min(current, len(items) - 1) if items else -1)
        self.list.blockSignals(False)
        self.empty_label.setVisible(not items)
        self.list.setVisible(bool(items))
        self._sync_burn()
        self.note_label.setText(self.player.basket_note)
        self.note_label.setVisible(bool(self.player.basket_note))
        self._on_row(self.list.currentRow())

    def _sync_burn(self):
        burn = self.player.burn_style() is not None
        self.burn_label.setText(clipbasket.burn_note(burn))
        self.burn_label.setVisible(bool(self.player.basket))  # 籃子空的時候不多一行

    def _sync_buttons(self):
        items = self.player.basket
        row = self.list.currentRow()
        has = 0 <= row < len(items)
        busy = self.player.basket_busy()
        self.add_btn.setEnabled(bool(self.player.media_path) and self.player.marked_range() is not None)
        self.markers_btn.setEnabled(bool(self.player.media_path) and bool(self.player.markers))
        self.name_edit.setEnabled(has)
        self.vertical_box.setEnabled(has)
        self.up_btn.setEnabled(has and row > 0)
        self.down_btn.setEnabled(has and row < len(items) - 1)
        self.remove_btn.setEnabled(has and not busy)
        self.export_btn.setEnabled(bool(items) and not busy)
        self.edl_btn.setEnabled(bool(items))

    def _on_row(self, row):
        items = self.player.basket
        has = 0 <= row < len(items)
        self.name_edit.setText(items[row]["name"] if has else "")
        self.name_edit.setCursorPosition(0)  # 長名字從頭看起
        self.vertical_box.blockSignals(True)
        self.vertical_box.setChecked(has and bool(items[row].get("vertical")))
        self.vertical_box.blockSignals(False)
        if hasattr(self.player, "select_basket"):
            self.player.select_basket(row)
        self._sync_focus(row)
        self._sync_buttons()

    def _sync_focus(self, row):
        """直式段落那一行：用自己的焦點還是共用的（E-11j2）。"""
        items = self.player.basket
        vertical = 0 <= row < len(items) and bool(items[row].get("vertical"))
        own = vertical and items[row].get("focus_x") is not None
        if own:
            self.focus_label.setText(f"這段的焦點 {items[row]['focus_x']:.2f}")
        elif vertical:
            self.focus_label.setText("焦點：共用")
        self.focus_label.setVisible(vertical)
        self.focus_reset_btn.setVisible(own)  # 只有自己的焦點時才出現（窄的面板，字才不會被擠得折行）
        self.focus_reset_btn.setEnabled(own)

    def _on_vertical(self, on):
        row = self.list.currentRow()
        if self.player.set_basket_vertical(row, on):
            self.select(row)

    def select(self, index):
        self.list.setCurrentRow(index if 0 <= index < self.list.count() else -1)

    def add(self):
        index = self.player.add_to_basket()
        if index >= 0:
            self.select(index)
        return index

    def _save_name(self):
        row = self.list.currentRow()
        if 0 <= row < len(self.player.basket) and self.name_edit.text() != self.player.basket[row]["name"]:
            self.player.rename_basket(row, self.name_edit.text())
            self.select(row)

    def move(self, direction):
        row = self.list.currentRow()
        if self.player.move_basket(row, row + direction):
            self.select(max(0, min(row + direction, len(self.player.basket) - 1)))
            return True
        return False

    def remove_current(self):
        row = self.list.currentRow()
        if self.player.remove_from_basket(row):
            self.select(min(row, len(self.player.basket) - 1))
            return True
        return False

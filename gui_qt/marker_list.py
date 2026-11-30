# -*- coding: utf-8 -*-
"""
剪輯器 E-10c：審片標記清單（放在屬性面板的「專案」頁）。

審片時看到要處理的地方按 M 記下來（時間軸尺規上一面小旗子），這裡列出全部標記：
點一個＝播放頭跳過去；下面那一欄寫備註（按 Enter 或離開那一欄就存）；〔上一個〕〔下一個〕〔刪除〕。
資料在播放器（`PlayerPanel.markers`，存專案），規則在 `subtitle/playhead.py`。
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
                               QVBoxLayout, QWidget)

from subtitle import playhead

EMPTY_TEXT = "還沒有標記：審片時看到要處理的地方按 M"
NOTE_PLACEHOLDER = "選一個標記，在這裡寫備註（Enter 存）"


def marker_label(index, marker):
    """清單上的一行：「1　00:00:05.20　備註」（沒有備註就只寫時間）。"""
    time = playhead.format_timecode(int(round(float(marker["t"]) * 1000)))
    note = marker.get("note") or ""
    return f"{index + 1}　{time}" + (f"　{note}" if note else "")


CHAPTERS_TIP = ("審片標記變成 YouTube 章節文字，放進剪貼簿（貼到影片說明欄）：標題用備註，第一個標記在 10 秒內"
                "就當 0:00、不然補一章「開頭」；照 YouTube 的規則檢查（至少 3 章、每章至少 10 秒），不合的會講")
EDL_TIP = ("審片標記匯出成 DaVinci Resolve 的標記 EDL：在時間軸按右鍵「匯入 → 時間軸標記（從 EDL）」，"
           "每個標記帶備註（Resolve 時間軸預設從 01:00:00:00 開始）")


class MarkerList(QWidget):
    def __init__(self, player, parent=None):
        super().__init__(parent)
        self.player = player
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        self.empty_label = QLabel(EMPTY_TEXT)
        self.empty_label.setWordWrap(True)
        self.empty_label.setProperty("secondary", True)  # 次要字色（同剪輯器的 _secondary）
        col.addWidget(self.empty_label)
        self.list = QListWidget()
        self.list.setMaximumHeight(132)
        # 屬性面板窄：長備註在行尾截成「…」（滑鼠停著看全文），不要冒出橫捲軸
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.ElideRight)
        self.list.setToolTip("點一個標記：播放頭跳過去")
        col.addWidget(self.list)
        self.note_edit = QLineEdit()
        self.note_edit.setPlaceholderText(NOTE_PLACEHOLDER)
        self.note_edit.setToolTip("這個標記的備註（例如「這句講錯，要剪」）；按 Enter 或離開這一欄就存")
        col.addWidget(self.note_edit)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.prev_btn = QPushButton("上一個")
        self.prev_btn.setToolTip("播放頭跳到上一個標記（Ctrl+Shift+M）")
        self.next_btn = QPushButton("下一個")
        self.next_btn.setToolTip("播放頭跳到下一個標記（Shift+M）")
        self.remove_btn = QPushButton("刪除")
        self.remove_btn.setToolTip("拿掉選取的標記")
        for btn in (self.prev_btn, self.next_btn, self.remove_btn):
            row.addWidget(btn)
        col.addLayout(row)
        # E-11e3：標記變成 YouTube 章節（剪貼簿）、Resolve 的標記 EDL
        row = QHBoxLayout()
        row.setSpacing(4)
        self.chapters_btn = QPushButton("複製成章節")
        self.chapters_btn.setToolTip(CHAPTERS_TIP)
        self.edl_btn = QPushButton("匯出 EDL…")
        self.edl_btn.setToolTip(EDL_TIP)
        row.addWidget(self.chapters_btn)
        row.addWidget(self.edl_btn)
        col.addLayout(row)
        self.note_label = QLabel("")
        self.note_label.setWordWrap(True)
        self.note_label.setProperty("secondary", True)
        self.note_label.setVisible(False)
        col.addWidget(self.note_label)
        self.chapters_btn.clicked.connect(lambda _c=False: self.copy_chapters())
        self.edl_btn.clicked.connect(lambda _c=False: self.export_edl())
        self.list.currentRowChanged.connect(self._on_row)
        self.list.itemClicked.connect(lambda item: self.player.go_to_marker(self.list.row(item)))
        self.note_edit.editingFinished.connect(self._save_note)
        self.prev_btn.clicked.connect(lambda: self.step(-1))
        self.next_btn.clicked.connect(lambda: self.step(1))
        self.remove_btn.clicked.connect(self.remove_current)
        player.markersChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        """照播放器的標記重排清單（選取盡量留在同一個時間）。"""
        markers = self.player.markers
        current = self.list.currentRow()
        keep_t = None
        if 0 <= current < self.list.count():
            keep_t = self.list.item(current).data(Qt.UserRole)
        self.list.blockSignals(True)
        self.list.clear()
        for i, m in enumerate(markers):
            item = QListWidgetItem(marker_label(i, m))
            item.setData(Qt.UserRole, m["t"])
            item.setToolTip(m.get("note") or "（沒有備註）")
            self.list.addItem(item)
        row = playhead.marker_index_near(markers, keep_t) if keep_t is not None else -1
        self.list.setCurrentRow(row)
        self.list.blockSignals(False)
        empty = not markers
        self.empty_label.setVisible(empty)
        self.list.setVisible(not empty)
        self._on_row(row)

    def _on_row(self, row):
        markers = self.player.markers
        has = 0 <= row < len(markers)
        self.note_edit.setEnabled(has)
        self.note_edit.setText(markers[row]["note"] if has else "")
        self.remove_btn.setEnabled(has)
        self.prev_btn.setEnabled(bool(markers))
        self.next_btn.setEnabled(bool(markers))
        self.chapters_btn.setEnabled(bool(markers))
        self.edl_btn.setEnabled(bool(markers))

    def _show_note(self, note):
        self.note_label.setText(note)
        self.note_label.setVisible(bool(note))

    def copy_chapters(self):
        """〔複製成章節〕：回傳章節文字（沒有標記是 ""）。"""
        text, note = self.player.copy_marker_chapters()
        self._show_note(note)
        return text

    def export_edl(self, path=None):
        """〔匯出 EDL…〕：回傳寫好的檔（沒寫是 ""）。"""
        written, note = self.player.export_markers_edl(path)
        if note:
            self._show_note(note)
        return written

    def select(self, index):
        """選第 index 個標記（-1＝取消），不移動播放頭。"""
        self.list.setCurrentRow(index if 0 <= index < self.list.count() else -1)

    def _save_note(self):
        row = self.list.currentRow()
        if 0 <= row < len(self.player.markers):
            self.player.set_marker_note(row, self.note_edit.text())

    def step(self, direction):
        """跳到上一個／下一個標記並選它，回傳第幾個（沒有了 -1）。"""
        index = self.player.step_marker(direction)
        if index >= 0:
            self.select(index)
        return index

    def remove_current(self):
        row = self.list.currentRow()
        if self.player.remove_marker(row):
            self.select(min(row, len(self.player.markers) - 1))

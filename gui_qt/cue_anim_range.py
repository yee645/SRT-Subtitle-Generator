# -*- coding: utf-8 -*-
"""
剪輯器 E-13d3b：好幾句一起改字幕動畫（屬性面板「動畫」底下〔套到好幾句…〕）。

從第幾句到第幾句（預設是選著的那一句；〔這句以後〕〔全部〕快速選），入場、出場各一個下拉：
「不改」（預設）、「跟著整份」、或任一種（含「無」）。下面那行寫會改幾句；〔套用〕一步就能復原
（`player.set_cues_anim` → `cueanim.with_range`）。顏色只用色票名稱（樣式表照主題）。
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout

from subtitle import cueanim
from subtitle.designtokens import SPACING

ROW_SPACING = SPACING[1]  # 8px：一排裡的字、數字框、按鈕之間


class CueAnimRangeDialog(QDialog):
    applied = Signal(int, str)  # 改了幾句、狀態列要寫的話

    def __init__(self, player_panel, index, parent=None):
        super().__init__(parent)
        self.player_panel = player_panel
        self.setWindowTitle("好幾句一起改動畫")
        self.setMinimumWidth(380)
        self.setModal(False)
        count = len(player_panel.cues)

        self.first_spin = QSpinBox()
        self.last_spin = QSpinBox()
        for spin in (self.first_spin, self.last_spin):
            spin.setRange(1, max(count, 1))
            spin.setValue(index + 1)
            spin.valueChanged.connect(lambda _v: self._refresh())
        self.first_spin.setToolTip("從第幾句開始（含）")
        self.last_spin.setToolTip("到第幾句結束（含）")
        self.after_btn = QPushButton("這句以後")
        self.after_btn.setToolTip("從選著的那一句到最後一句")
        self.after_btn.clicked.connect(lambda _c=False: self.set_range(index, count - 1))
        self.all_btn = QPushButton("全部")
        self.all_btn.setToolTip("第一句到最後一句")
        self.all_btn.clicked.connect(lambda _c=False: self.set_range(0, count - 1))

        self.in_combo = QComboBox()
        self.out_combo = QComboBox()
        for combo, kinds, tips in ((self.in_combo, cueanim.IN_KINDS, cueanim.IN_TIPS),
                                   (self.out_combo, cueanim.OUT_KINDS, cueanim.OUT_TIPS)):
            combo.addItem("不改", cueanim.KEEP)
            combo.setItemData(0, "這幾句這一邊維持原樣", Qt.ToolTipRole)
            combo.addItem("跟著整份", None)
            combo.setItemData(1, "拿掉這幾句自己的，用字幕樣式視窗〔動畫〕的設定", Qt.ToolTipRole)
            for key, label in kinds.items():
                combo.addItem(label, key)
                combo.setItemData(combo.count() - 1, tips[key], Qt.ToolTipRole)
            combo.currentIndexChanged.connect(lambda _i: self._refresh())

        grid = QGridLayout()
        grid.setHorizontalSpacing(ROW_SPACING)
        grid.setVerticalSpacing(6)
        span = QHBoxLayout()
        span.setSpacing(ROW_SPACING)  # E-32b：格線的水平、垂直間距不同時，放進去的一排不設會變成 0（字貼著數字框）
        span.addWidget(QLabel("第"))
        span.addWidget(self.first_spin)
        span.addWidget(QLabel("句到第"))
        span.addWidget(self.last_spin)
        span.addWidget(QLabel("句"))
        span.addStretch(1)
        quick = QHBoxLayout()
        quick.setSpacing(ROW_SPACING)
        quick.addWidget(self.after_btn)
        quick.addWidget(self.all_btn)
        quick.addStretch(1)
        grid.addLayout(span, 0, 0, 1, 2)
        grid.addLayout(quick, 1, 0, 1, 2)
        grid.addWidget(QLabel("入場"), 2, 0)
        grid.addWidget(self.in_combo, 2, 1)
        grid.addWidget(QLabel("出場"), 3, 0)
        grid.addWidget(self.out_combo, 3, 1)
        grid.setColumnStretch(1, 1)

        self.summary = QLabel("")
        self.summary.setProperty("secondary", True)
        self.summary.setWordWrap(True)
        self.apply_btn = QPushButton("套用")
        self.apply_btn.setDefault(True)
        self.apply_btn.clicked.connect(self.apply)
        close_btn = QPushButton("關閉")
        close_btn.clicked.connect(self.close)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.apply_btn)
        row.addWidget(close_btn)
        layout = QVBoxLayout(self)
        layout.addLayout(grid)
        layout.addWidget(self.summary)
        layout.addLayout(row)
        # 字幕樣式（逐字動態字幕）或字幕本身變了：那一行與〔套用〕跟著；句數變了範圍上限也跟著
        player_panel.styleChanged.connect(self._refresh)
        player_panel.cuesChanged.connect(self._on_cues_changed)
        self._refresh()

    def _on_cues_changed(self):
        count = max(len(self.player_panel.cues), 1)
        for spin in (self.first_spin, self.last_spin):
            spin.blockSignals(True)
            spin.setMaximum(count)
            spin.blockSignals(False)
        self._refresh()

    def set_range(self, first, last):
        """設定範圍（從 0 算）。"""
        for spin, value in ((self.first_spin, first), (self.last_spin, last)):
            spin.blockSignals(True)
            spin.setValue(value + 1)
            spin.blockSignals(False)
        self._refresh()

    def span(self):
        """現在的範圍（從 0 算）；開始比結束後面就對調。"""
        a, b = self.first_spin.value() - 1, self.last_spin.value() - 1
        return (a, b) if a <= b else (b, a)

    def _plan(self):
        cues = self.player_panel.cues
        if not cues:
            return None
        first, last = self.span()
        if last >= len(cues):
            return None
        return cueanim.with_range(cues, first, last, self.in_combo.currentData(), self.out_combo.currentData())

    def _refresh(self):
        dynamic = str(self.player_panel._style.get("dynamic_mode") or "off") != "off"
        plan = None if dynamic else self._plan()
        first, last = self.span()
        if dynamic:
            text = "逐字動態字幕開著時不能改動畫"
        elif plan is None:
            text = "沒有字幕可以改"
        elif self.in_combo.currentData() == cueanim.KEEP and self.out_combo.currentData() == cueanim.KEEP:
            text = "入場、出場都選「不改」"
        elif not plan[0]:
            text = f"第 {first + 1}～{last + 1} 句本來就是這樣"
        else:
            text = f"會改第 {first + 1}～{last + 1} 句裡的 {len(plan[0])} 句（一步就能復原）"
        self.summary.setText(text)
        self.apply_btn.setEnabled(bool(plan and plan[0]))

    def apply(self):
        """套用；回傳改了幾句。"""
        if not self.apply_btn.isEnabled():
            return 0
        first, last = self.span()
        try:
            count = self.player_panel.set_cues_anim(first, last, self.in_combo.currentData(),
                                                    self.out_combo.currentData())
        except ValueError as exc:
            self.summary.setText(str(exc))
            return 0
        message = f"第 {first + 1}～{last + 1} 句改了 {count} 句的動畫（可以復原）"
        self._refresh()
        self.summary.setText(message)
        self.applied.emit(count, message)
        return count

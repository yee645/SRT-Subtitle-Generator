# -*- coding: utf-8 -*-
"""
剪輯器 E-13e1：畫面特效的控件（屬性面板「畫面特效」那一節）。

每一種特效一列：勾選框（名稱，提示寫這一種做什麼）＋強度（1～100%）。勾了就套、沒勾就不套（清單裡沒有它）；
強度只有勾著時能改。每動一下就交給 apply（播放器的 `set_main_effects`），它回傳收下的清單，控件照它填回去。
專案裡記成「關著」（`on: False`）的那一項顯示成沒勾、強度照記的；之後改了任何一項，就照畫面上勾的重記
（關著的那一項不再留著）。

規則都在 `subtitle/vfx.py`（種類、名稱、提示、預設強度）；這裡只排版。
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QGridLayout, QPushButton, QSpinBox, QWidget

from subtitle import vfx


class EffectControls(QWidget):
    """畫面特效：一種一列（勾選＋強度）與〔全部拿掉〕。"""

    def __init__(self, apply, parent=None):
        super().__init__(parent)
        self._apply = apply
        self._filling = False
        self.checks, self.spins = {}, {}
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(4)
        for row, (kind, name) in enumerate(vfx.KINDS.items()):
            check = QCheckBox(name)
            tip = vfx.TIPS[kind]
            check.setToolTip(tip)
            spin = QSpinBox()
            spin.setRange(*vfx.AMOUNT_RANGE)
            spin.setSuffix(" %")
            spin.setValue(vfx.DEFAULT_AMOUNT[kind])
            spin.setKeyboardTracking(False)  # 打字打到一半不改
            spin.setToolTip(f"{name}的強度（{vfx.AMOUNT_RANGE[0]}～{vfx.AMOUNT_RANGE[1]}%，預設 {vfx.DEFAULT_AMOUNT[kind]}%）")
            spin.setEnabled(False)
            check.toggled.connect(lambda _on, k=kind: self._changed(k))
            spin.valueChanged.connect(lambda _v, k=kind: self._changed(k))
            grid.addWidget(check, row, 0)
            grid.addWidget(spin, row, 1)
            self.checks[kind], self.spins[kind] = check, spin
        grid.setColumnStretch(0, 1)
        self.clear_btn = QPushButton("全部拿掉")
        self.clear_btn.setToolTip("拿掉主片的所有畫面特效")
        self.clear_btn.clicked.connect(lambda _c=False: self._push([]))
        self.clear_btn.setEnabled(False)
        grid.addWidget(self.clear_btn, len(vfx.KINDS), 0, 1, 2, Qt.AlignLeft)

    def current(self) -> list:
        """控件現在代表的清單（整理過，跟 apply 收下的同一種格式）。"""
        items = [{"kind": kind, "amount": self.spins[kind].value()}
                 for kind in vfx.KINDS if self.checks[kind].isChecked()]
        return vfx.changes(items)

    def fill(self, effects):
        """照清單填（不觸發 apply）。"""
        items = {i["kind"]: i for i in vfx.normalize(effects)}
        self._filling = True
        try:
            for kind in vfx.KINDS:
                item = items.get(kind)
                self.checks[kind].setChecked(bool(item and item["on"]))
                self.spins[kind].setValue(item["amount"] if item else vfx.DEFAULT_AMOUNT[kind])
                self.spins[kind].setEnabled(bool(item and item["on"]))
            self.clear_btn.setEnabled(bool(items))
        finally:
            self._filling = False

    def _changed(self, kind):
        if self._filling:
            return
        self.spins[kind].setEnabled(self.checks[kind].isChecked())
        self._push(self.current())

    def _push(self, effects):
        accepted = self._apply(effects)
        self.fill(accepted if accepted is not None else effects)

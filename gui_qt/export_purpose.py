# -*- coding: utf-8 -*-
"""
剪輯器 E-19a：匯出視窗最上面的「用途」選單。

選一個用途（上傳 YouTube、社群短影音、傳 LINE 或手機、自己留存），一次設好匯出視窗裡分散在兩段的欄位：
「剪好的影片」的尺寸、幀率、品質、聲音與〔字幕燒進畫面〕，「一鍵完成輸出」的〔燒錄硬字幕影片〕與 SRT。
用途與規格的對照在 `subtitle/exportpurpose.py`。

反過來，使用者自己改了其中任何一欄，選單就照現在的設定重新對照，對不上任何用途就顯示「自訂」。
選單本身不存設定：它只是那幾個欄位的捷徑，欄位各自照原本的方式記住。
"""
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from subtitle import exportpurpose

PURPOSE_TIP = ("依這支影片要拿去哪裡，一次設好下面的尺寸、品質與字幕要不要壓進畫面。"
               "設好之後還是可以自己改任何一欄（選單會變成「自訂」）。")


class PurposeRow(QWidget):
    """「用途」下拉選單＋一句白話說明。player：播放器面板（規格與〔字幕燒進畫面〕）；output：輸出面板。"""

    def __init__(self, player, output, parent=None):
        super().__init__(parent)
        self.player = player
        self.output = output
        self._applying = False
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("用途"))
        self.combo = QComboBox()
        for key, label in exportpurpose.choices():
            self.combo.addItem(label, key)
        self.combo.setToolTip(PURPOSE_TIP)
        row.addWidget(self.combo)
        row.addStretch(1)
        col.addLayout(row)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setProperty("secondary", True)
        col.addWidget(self.note)

        self.combo.currentIndexChanged.connect(self._on_chosen)
        for box in player.spec_boxes.values():
            box.currentIndexChanged.connect(self.sync)
        for check in (player.burn_box, output.burn_box, output.format_boxes["srt"]):
            check.toggled.connect(self.sync)
        self.sync()

    def current(self):
        return self.combo.currentData()

    def _current_settings(self):
        """畫面上現在的設定；兩顆「燒進畫面」不一樣時當作不燒（對不上任何用途 → 自訂）。"""
        burn_cut = self.player.burn_box.isChecked()
        burn_finish = self.output.burn_box.isChecked()
        burn = burn_cut if burn_cut == burn_finish else None
        return self.player.output_spec(), burn, self.output.format_boxes["srt"].isChecked()

    def sync(self, *_args):
        """欄位被改了：重新對照用途，選單跟著變（不觸發套用）。"""
        if self._applying:
            return
        spec, burn, srt = self._current_settings()
        key = exportpurpose.CUSTOM if burn is None else exportpurpose.match(spec, burn, srt)
        self.combo.blockSignals(True)
        self.combo.setCurrentIndex(self.combo.findData(key))
        self.combo.blockSignals(False)
        self.note.setText(exportpurpose.note(key))

    def _on_chosen(self, _index):
        key = self.current()
        settings = exportpurpose.apply(key)
        self.note.setText(exportpurpose.note(key))
        if settings is None:  # 「自訂」：什麼都不改
            return
        self._applying = True
        try:
            for field, box in self.player.spec_boxes.items():
                box.setCurrentIndex(box.findData(settings["spec"][field]))
            self.player.burn_box.setChecked(settings["burn"])
            self.output.burn_box.setChecked(settings["burn"])
            self.output.format_boxes["srt"].setChecked(settings["srt"])
        finally:
            self._applying = False
        self.sync()

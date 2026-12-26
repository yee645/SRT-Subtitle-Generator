# -*- coding: utf-8 -*-
"""
剪輯器 E-22a：進階匯出設定視窗（匯出視窗「剪好的影片」的〔進階設定…〕）。

Xin：匯出要可以選大至檔案類型、小至採樣率等細節，參考 Adobe Premiere Pro。版面照 Premiere 匯出設定的順序：
最上面「格式」（檔案類型），下面「視訊」「音訊」兩塊，最下面是這份設定的一行摘要與預估檔案大小。

- 選項與規則都在 `subtitle/outputspec.py`（容器收哪些編碼器、Opus 只收 48 kHz…），這裡只負責排版與
  依目前選擇藏起用不到的欄位（例如只輸出聲音時整塊「視訊」藏起來、ProRes 沒有位元率）。
- 改的是一份暫存的設定：按〔套用〕才交回呼叫端（`PlayerPanel.set_output_spec`），按〔取消〕什麼都不變。
- 〔恢復預設〕回到 E-11f 的預設（MP4、H.264、CRF 20、AAC 192k），輸出跟以前一模一樣。

顏色一律走主題（次要文字用 `secondary` 屬性），不寫死顏色。
"""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from gui_qt.fit_scroll import FitPage, FitScroll
from subtitle import outputspec

TITLE = "匯出設定"
NOTE = "先選檔案類型，再細調視訊與音訊。選了「只有聲音」的檔案類型就只輸出聲音、不燒字幕。"
MIN_WIDTH = 560  # 選項文字（例：「10 位元（HDR、漸層較不易斷層）」）放得下一行
ESTIMATE_NOTE = "預估檔案大小（照目前影片長度）："
ESTIMATE_NO_MEDIA = "還沒開影片，無法估計"
ESTIMATE_UNKNOWN = "固定品質、ProRes、FLAC 的大小要看畫面內容，無法事先估計"
TIPS = {
    "resolution": "輸出的尺寸：2160p～480p 是短邊（直的片子是寬），照比例縮、原片比較小就不放大；自訂寬高可以填任何尺寸",
    "fps": "輸出的幀率：原本＝照原片；23.976、29.97、59.94 是電視與電影常用的幀率",
    "width": "輸出的寬（像素，取偶數）",
    "height": "輸出的高（像素，取偶數）",
    "container": "輸出檔的格式（副檔名）。MP4 最通用；MOV 給 Final Cut、ProRes；MKV 什麼編碼器都收；WebM 給網頁",
    "vcodec": "畫面的壓縮方式。H.264 哪裡都能播；H.265、AV1 同畫質檔案更小但編碼較慢；ProRes 給後製、檔案很大",
    "rate": ("固定品質（CRF）：畫質穩定、檔案大小看內容；變動位元率（VBR）：平均照目標、複雜的畫面多給；"
             "固定位元率（CBR）：每一秒都一樣，給直播或有頻寬限制的平台"),
    "quality": "固定品質時的畫質：高／標準（照以前）／檔案小",
    "vbitrate": "平均每秒多少百萬位元（Mbps）。1080p 30 格大約 8～12 Mbps，4K 大約 35～45 Mbps",
    "vmaxrate": "變動位元率時，最複雜的畫面最多可以用到多少 Mbps（不會小於目標位元率）",
    "speed": "編碼速度（preset）：越慢壓得越好、同畫質檔案越小；medium 照以前",
    "profile": "H.264 設定檔：Baseline 給很舊的手機；High 畫質最好（自動＝交給編碼器決定）",
    "level": "播放裝置要支援到的層級（解析度與位元率的上限）；不確定就選自動",
    "bitdepth": "10 位元的漸層比較不會一條一條（HDR 要用 10 位元）；有些舊裝置只播得了 8 位元",
    "prores": "ProRes 種類：Proxy、LT 檔案小給剪輯用；422 HQ 是常用的交片規格；4444 保留最多色彩",
    "keyint": "多久放一個關鍵影格；有些平台要求 2 秒一個，自動＝交給編碼器決定",
    "acodec": "聲音的壓縮方式。AAC 最通用；PCM、FLAC 不失真但檔案大；Opus 給 WebM",
    "samplerate": "每秒取樣幾次。影片一般用 48 kHz，音樂 CD 是 44.1 kHz",
    "channels": "單聲道、立體聲或 5.1 聲道；時間軸混好的聲音是立體聲",
    "audio": "聲音每秒多少千位元（kbps）；192k 照以前",
    "abits": "PCM、FLAC 每個取樣用幾位元；24 位元給後製",
}
VIDEO_ROWS = (("resolution", "尺寸"), ("size", "自訂寬高"), ("fps", "幀率"), ("vcodec", "編碼器"),
              ("rate", "位元率編碼"), ("quality", "品質"), ("vbitrate", "目標位元率"), ("vmaxrate", "最高位元率"),
              ("speed", "編碼速度"), ("profile", "設定檔"), ("level", "層級"), ("bitdepth", "色彩位元深度"),
              ("prores", "ProRes 種類"), ("keyint", "關鍵影格間隔"))
AUDIO_ROWS = (("acodec", "編碼器"), ("samplerate", "採樣率"), ("channels", "聲道"), ("audio", "位元率"),
              ("abits", "位元深度"))


def _size_text(size):
    if size is None:
        return ESTIMATE_UNKNOWN
    for unit, scale in (("GB", 1024 ** 3), ("MB", 1024 ** 2)):
        if size >= scale:
            return f"約 {size / scale:.1f} {unit}"
    return f"約 {max(1, round(size / 1024))} KB"


class ExportSettingsDialog(QDialog):
    """進階匯出設定：spec() 回傳 outputspec.normalize 過的設定。"""

    def __init__(self, spec, duration=0.0, parent=None):
        super().__init__(parent)
        self.setWindowTitle(TITLE)
        self.setMinimumWidth(MIN_WIDTH)
        self.duration = float(duration or 0.0)
        self._filling = False
        self.combos = {}
        self.numbers = {}
        # E-32c：欄位與說明放進「放不下才捲動」的區域（字級特大時要 750px，1366×768 筆電放不下），
        # 〔恢復預設〕〔套用〕〔取消〕留在外面，一直看得到
        page = FitPage()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        note = QLabel(NOTE)
        note.setWordWrap(True)
        note.setProperty("secondary", True)
        layout.addWidget(note)

        top = QFormLayout()
        top.addRow("檔案類型", self._combo("container"))
        layout.addLayout(top)

        self.video_box = QGroupBox("視訊")
        self.video_form = QFormLayout(self.video_box)
        for field, label in VIDEO_ROWS:
            self.video_form.addRow(label, self._size_row() if field == "size" else self._field(field))
        layout.addWidget(self.video_box)

        self.audio_box = QGroupBox("音訊")
        self.audio_form = QFormLayout(self.audio_box)
        for field, label in AUDIO_ROWS:
            self.audio_form.addRow(label, self._field(field))
        layout.addWidget(self.audio_box)

        self.summary_label = QLabel()
        self.summary_label.setWordWrap(True)
        layout.addWidget(self.summary_label)
        self.estimate_label = QLabel()
        self.estimate_label.setWordWrap(True)
        self.estimate_label.setProperty("secondary", True)
        layout.addWidget(self.estimate_label)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok_btn = buttons.button(QDialogButtonBox.Ok)
        self.ok_btn.setText("套用")
        self.ok_btn.setProperty("role", "primary")
        self.cancel_btn = buttons.button(QDialogButtonBox.Cancel)
        self.cancel_btn.setText("取消")
        self.reset_btn = QPushButton("恢復預設")
        self.reset_btn.setToolTip("回到預設：MP4、H.264、固定品質標準、AAC 192k（跟以前輸出的一樣）")
        self.reset_btn.clicked.connect(lambda _c=False: self.set_spec(outputspec.DEFAULT))
        buttons.addButton(self.reset_btn, QDialogButtonBox.ResetRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.buttons = buttons
        self.body_scroll = FitScroll(page)
        outer = QVBoxLayout(self)
        outer.addWidget(self.body_scroll, 1)
        outer.addWidget(buttons)
        self._fitted = False
        self.set_spec(spec)

    def showEvent(self, event):  # noqa: N802
        """第一次打開時套好樣式表、字級之後才量得準：那時才照內容定大小。"""
        super().showEvent(event)
        if not self._fitted:
            self._fitted = True
            QTimer.singleShot(0, self._fit_to_screen)

    def _fit_to_screen(self):
        """E-32c：照內容要的高度開，最高到螢幕可用的高度（放不下的捲動）；回傳 (寬, 高)。"""
        need = self.body_scroll.sizeHint()  # 最少要的大小＋直捲軸的寬
        page_height = max(self.body_scroll.widget().sizeHint().height(), need.height())  # 欄位照建議高度、不壓扁
        outer = self.layout()
        margins = outer.contentsMargins()
        buttons = self.buttons.sizeHint().height() + outer.spacing()
        width = max(need.width() + margins.left() + margins.right(), MIN_WIDTH, self.width())
        height = page_height + 2 * self.body_scroll.frameWidth() + buttons + margins.top() + margins.bottom()
        screen = self.screen()
        if screen is not None:
            room = screen.availableGeometry()
            width, height = min(width, room.width()), min(height, room.height())
        self.resize(width, height)
        return width, height

    # ----- 欄位 -----
    def _combo(self, field):
        box = QComboBox()
        box.setToolTip(TIPS.get(field, ""))
        box.currentIndexChanged.connect(lambda _i: self._changed())
        self.combos[field] = box
        return box

    def _number(self, field, decimals, suffix):
        default, low, high = outputspec.NUMBERS[field]
        box = QDoubleSpinBox() if decimals else QSpinBox()
        if decimals:
            box.setDecimals(decimals)
            box.setSingleStep(0.5)
        else:
            box.setSingleStep(2)
        box.setRange(low, high)
        box.setValue(default)
        box.setSuffix(suffix)
        box.setToolTip(TIPS.get(field, ""))
        box.valueChanged.connect(lambda _v: self._changed())
        self.numbers[field] = box
        return box

    def _field(self, field):
        if field in ("vbitrate", "vmaxrate"):
            return self._number(field, 1, " Mbps")
        return self._combo(field)

    def _size_row(self):
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._number("width", 0, " px"))
        lay.addWidget(QLabel("×"))
        lay.addWidget(self._number("height", 0, " px"))
        lay.addStretch(1)
        row.setToolTip("輸出的寬與高（取偶數）；比例不同時照比例縮進去、旁邊補黑邊")
        self.size_row = row
        return row

    def _choices(self, field, spec):
        if field == "vcodec":
            return outputspec.video_codecs(spec["container"])
        if field == "acodec":
            return outputspec.audio_codecs(spec["container"])
        table = outputspec.FIELDS.get(field) or outputspec.ADVANCED_CHOICES[field]
        rows = [(row[0], row[1]) for row in table]
        if field == "rate" and spec["vcodec"] == "av1":
            rows = [r for r in rows if r[0] != "cbr"]  # SVT-AV1 沒有固定位元率
        if field == "samplerate":
            allowed = next(r[4] for r in outputspec.AUDIO_CODECS if r[0] == spec["acodec"])
            rows = [r for r in rows if r[0] == "source" or not allowed or int(r[0]) in allowed]
        if field == "channels":
            most = next(r[5] for r in outputspec.AUDIO_CODECS if r[0] == spec["acodec"])
            rows = [r for r in rows if r[0] == "source" or int(r[0]) <= most]
        return rows

    # ----- 讀寫 -----
    def spec(self):
        """畫面上目前的設定（normalize 過：只放跟預設不同的進階欄位）。"""
        raw = {field: box.currentData() for field, box in self.combos.items() if box.currentData() is not None}
        raw.update({field: box.value() for field, box in self.numbers.items()})
        return outputspec.normalize(raw)

    def set_spec(self, spec):
        """把 spec 填進每一欄（選項清單照容器與編碼器重排），再依目前選擇藏起用不到的欄位。"""
        filled = outputspec.full(spec)
        self._filling = True
        try:
            for field, box in self.combos.items():
                box.blockSignals(True)
                box.clear()
                for key, label in self._choices(field, filled):
                    box.addItem(label, key)
                box.setCurrentIndex(max(0, box.findData(filled[field])))
                box.blockSignals(False)
            for field, box in self.numbers.items():
                box.blockSignals(True)
                box.setValue(filled[field])
                box.blockSignals(False)
        finally:
            self._filling = False
        self._update_rows(filled)

    def _changed(self):
        if self._filling:
            return
        self.set_spec(self.spec())  # 重新整理：換容器後編碼器清單、換編碼器後採樣率清單跟著變

    def _update_rows(self, filled):
        video = outputspec.has_video(filled)
        self.video_box.setVisible(video)
        codec, rate = filled["vcodec"], filled["rate"]
        prores = codec == "prores"
        show = {
            "size": filled["resolution"] == "custom",
            "rate": not prores, "quality": not prores and rate == "crf",
            "vbitrate": not prores and rate != "crf", "vmaxrate": not prores and rate == "vbr" and codec != "av1",
            "speed": not prores, "profile": codec == "h264", "level": codec in ("h264", "h265"),
            "bitdepth": codec in ("h265", "av1", "vp9"), "prores": prores, "keyint": not prores,
        }
        for row, (field, _label) in enumerate(VIDEO_ROWS):
            self.video_form.setRowVisible(row, show.get(field, True))
        lossless = outputspec.is_lossless_audio(filled)
        for row, (field, _label) in enumerate(AUDIO_ROWS):
            visible = {"audio": not lossless, "abits": lossless}.get(field, True)
            self.audio_form.setRowVisible(row, visible)
        spec = outputspec.normalize(filled)
        self.summary_label.setText("這份設定：" + outputspec.summary(spec) + f"（副檔名 {outputspec.extension(spec)}）")
        if self.duration > 0:
            estimate = _size_text(outputspec.estimate_bytes(spec, self.duration))
        else:
            estimate = ESTIMATE_NO_MEDIA
        self.estimate_label.setText(ESTIMATE_NOTE + estimate)
        self.adjustSize()

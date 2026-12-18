# -*- coding: utf-8 -*-
"""
字幕樣式（3.0 第 11 項第四階段）：逐句校對的「字幕樣式…」打開這個小視窗，不擋住播放器，邊播邊調。

跟一般版的「字幕視覺調整」是同一份設定（config 的 subtitle_style）、同一套範圍；值先過
`subtitle/exporter.clean_style` 整理。改了立刻在播放器畫面上看得到（播放器照燒錄的規則畫）。

跟一般版不一樣的地方（都照燒錄實際的樣子）：

* **沒有水平位置滑桿**：燒錄時字幕一律水平置中，一般版的 X 滑桿拉了也不會變。值照樣留著不動。
* **垂直位置寫出會放在哪一段**：燒錄只分三段——上段字的頂邊對齊那條線、下段字的底邊對齊那條線、
  中段（34～65）一律放在正中間，拉了也不會動。滑桿旁邊寫出現在是哪一段，免得以為壞了。
* **寫進這次開啟的設定**：關掉 Qt 版時只把改過的區塊存回 config.json（一般版同時開著也不會互相蓋掉）。
  要留著就存專案：樣式會一起存進專案檔（第五階段），下次開專案就是這組。
  「還原」回到打開預覽版時的樣式；開過有記樣式的專案，就回到專案裡的樣式。

字型可以從清單選或自己打（按 Enter 或離開就套用）；電腦上沒有的字型，畫面用替代字型畫，
燒錄時也一樣是替代字型。

第三十一階段（第 19 列（四））：上面加「習慣設定（樣式組合）」、右邊加「斷句設定」（`gui_qt/preset_box.py`）。
一組習慣設定＝左邊的字幕外觀＋右邊的斷句設定，選一組兩邊一起換。
"""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDialog, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QGroupBox, QSlider, QSpinBox, QVBoxLayout,
)

from gui_qt.fit_scroll import FitPage, FitScroll
from gui_qt.preset_box import PresetBox, SegmentationBox
from gui_qt.style_templates import TemplateStrip, frame_background
from subtitle import cueanim, exporter, styletemplates, subbox

FONT_CHOICES = (
    "Microsoft JhengHei", "Microsoft JhengHei UI", "微軟正黑體", "Microsoft YaHei", "PMingLiU", "新細明體",
    "MingLiU", "細明體", "DFKai-SB", "標楷體", "KaiTi", "SimSun", "SimHei", "FangSong",
    "Noto Sans CJK TC", "Noto Serif CJK TC", "Arial", "Segoe UI", "Times New Roman", "Tahoma", "Verdana",
)
VERTICAL_PRESETS = (("頂部", 0.12), ("中部", 0.50), ("底部", 0.88))
DYNAMIC_LABELS = (("off", "無（整句）"), ("karaoke", "逐字上色（卡拉OK）"), ("word", "單字彈出"))
ZONE_NOTES = {
    "top": "上段：字的頂邊對齊這條線",
    "middle": "中段（34～65）：一律放在正中間",
    "bottom": "下段：字的底邊對齊這條線",
}
MIN_WIDTH, MIN_HEIGHT = 780, 640
COLOR_KEYS = (("text_color", "文字顏色"), ("stroke_color", "邊框顏色"), ("emphasis_color", "重點字顏色"))


class StyleDialog(QDialog):
    """字幕樣式的小視窗。player＝PlayerPanel（`set_style` 與這次開啟的設定 `_config` 都在那邊）。"""

    def __init__(self, player, parent=None):
        super().__init__(parent)
        self.setModal(False)
        self.setWindowTitle("字幕樣式")
        self.player = player
        self._filling = False
        self.opened_with = exporter.clean_style(player._config.get("subtitle_style"))

        self.y_slider = QSlider(Qt.Horizontal)
        self.y_slider.setRange(0, 100)
        self.y_slider.setMinimumWidth(220)
        self.y_value = QLabel()
        self.y_value.setMinimumWidth(32)
        self.zone_note = QLabel()
        self.preset_buttons = {}
        presets = QHBoxLayout()
        presets.addWidget(QLabel("快捷位置："))
        for label, value in VERTICAL_PRESETS:
            button = QPushButton(label)
            button.clicked.connect(lambda _c=False, v=value: self.y_slider.setValue(int(round(v * 100))))
            presets.addWidget(button)
            self.preset_buttons[label] = button
        presets.addStretch(1)

        self.font_box = QComboBox()
        self.font_box.setEditable(True)
        self.font_box.addItems(list(FONT_CHOICES))
        self.font_note = QLabel()
        self.font_note.setWordWrap(True)
        self.size_spin = QSpinBox()
        self.size_spin.setRange(*exporter.FONT_SIZE_RANGE)
        self.stroke_spin = QSpinBox()
        self.stroke_spin.setRange(*exporter.STROKE_WIDTH_RANGE)
        self.color_buttons = {}
        colors = QHBoxLayout()
        for key, label in COLOR_KEYS[:2]:
            button = QPushButton(label)
            button.clicked.connect(lambda _c=False, k=key: self.choose_color(k))
            colors.addWidget(button)
            self.color_buttons[key] = button
        colors.addStretch(1)
        self.emphasis_box = QCheckBox("重點字上色")
        emphasis_color = QPushButton(COLOR_KEYS[2][1])
        emphasis_color.clicked.connect(lambda _c=False: self.choose_color("emphasis_color"))
        self.color_buttons["emphasis_color"] = emphasis_color
        self.emphasis_edit = QLineEdit()
        self.emphasis_edit.setPlaceholderText("重點字詞：逗號或空白分隔")
        self.dynamic_combo = QComboBox()
        for value, label in DYNAMIC_LABELS:
            self.dynamic_combo.addItem(label, value)
        self.note = QLabel("改了馬上在播放器畫面上看得到。存專案時字幕外觀會一起存進專案檔，下次開專案就是這組；"
                           "關掉 Qt 版時也會存進設定（含習慣設定與斷句設定），一般版下次開啟用的就是這組。"
                           "燒錄時字幕一律水平置中，所以這裡沒有水平位置。")
        self.note.setWordWrap(True)
        self.reset_btn = QPushButton("還原成打開時的樣式")
        self.reset_btn.setToolTip("回到打開預覽版時的樣式；開過有記樣式的專案，就回到專案裡的樣式")
        self.close_btn = QPushButton("關閉")

        grid = QGridLayout()
        grid.addWidget(QLabel("垂直位置"), 0, 0)
        grid.addWidget(self.y_slider, 0, 1)
        grid.addWidget(self.y_value, 0, 2)
        grid.addWidget(self.zone_note, 1, 1, 1, 2)
        grid.addLayout(presets, 2, 0, 1, 3)
        grid.addWidget(QLabel("字型"), 3, 0)
        grid.addWidget(self.font_box, 3, 1, 1, 2)
        grid.addWidget(self.font_note, 4, 1, 1, 2)
        sizes = QHBoxLayout()
        sizes.addWidget(QLabel("字級"))
        sizes.addWidget(self.size_spin)
        sizes.addSpacing(16)
        sizes.addWidget(QLabel("邊框寬"))
        sizes.addWidget(self.stroke_spin)
        sizes.addStretch(1)
        grid.addLayout(sizes, 5, 0, 1, 3)
        grid.addLayout(colors, 6, 0, 1, 3)
        emphasis = QHBoxLayout()
        emphasis.addWidget(self.emphasis_box)
        emphasis.addWidget(emphasis_color)
        emphasis.addStretch(1)
        grid.addLayout(emphasis, 7, 0, 1, 3)
        grid.addWidget(self.emphasis_edit, 8, 0, 1, 3)
        grid.addWidget(QLabel("動態字幕"), 9, 0)
        grid.addWidget(self.dynamic_combo, 9, 1, 1, 2)
        grid.addLayout(self._build_box_row(), 10, 0, 1, 3)  # E-13b2：底條
        buttons = QHBoxLayout()
        buttons.addWidget(self.reset_btn)
        buttons.addStretch(1)
        buttons.addWidget(self.close_btn)
        self.look_box = QGroupBox("字幕外觀")
        self.look_box.setLayout(grid)
        self.segmentation_box = SegmentationBox(player._config)
        self.preset_box = PresetBox(player._config, self.profile, self.apply_profile)
        self.template_strip = TemplateStrip()  # E-13b1：樣式模板（一鍵套用，套完照樣能微調）
        self.template_strip.picked.connect(self.apply_template)
        self.anim_box = self._build_anim_box()  # E-13d1：入場、出場動畫
        columns = QHBoxLayout()
        columns.addWidget(self.look_box, 3)
        side = QVBoxLayout()
        side.addWidget(self.anim_box)
        side.addWidget(self.segmentation_box)
        side.addStretch(1)
        columns.addLayout(side, 2)
        # E-27a：內容放進「放不下才捲動」的區域：矮螢幕或字級特大時欄位不被壓扁、按鈕的字不被切掉；
        # 〔還原成打開時的樣式〕〔關閉〕留在捲動區外面，一直看得到
        page = FitPage()
        body = QVBoxLayout(page)
        body.setContentsMargins(0, 0, 0, 0)
        body.addWidget(self.template_strip)
        body.addWidget(self.preset_box)
        body.addLayout(columns)
        body.addWidget(self.note)
        self.body_scroll = FitScroll(page)
        layout = QVBoxLayout(self)
        layout.addWidget(self.body_scroll, 1)
        layout.addLayout(buttons)
        self._fitted = False
        self.resize(MIN_WIDTH, MIN_HEIGHT)
        self.segmentation_box.changed.connect(self.preset_box.refresh_state)
        # 在字詞欄、字型欄按 Enter 是「套用這一格」，不能順便按到某個按鈕（例如〔另存新樣式〕）
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
            button.setDefault(False)

        self.y_slider.valueChanged.connect(self._send)
        self.size_spin.valueChanged.connect(self._send)
        self.stroke_spin.valueChanged.connect(self._send)
        self.font_box.activated.connect(self._send)
        self.font_box.lineEdit().editingFinished.connect(self._send)
        self.emphasis_box.toggled.connect(self._send)
        self.emphasis_edit.editingFinished.connect(self._send)
        self.dynamic_combo.currentIndexChanged.connect(self._send)
        self.anim_in_combo.currentIndexChanged.connect(self._send)
        self.anim_out_combo.currentIndexChanged.connect(self._send)
        self.anim_spin.valueChanged.connect(self._send)
        self.box_check.toggled.connect(self._send)
        self.box_opacity_spin.valueChanged.connect(self._send)
        self.box_padding_spin.valueChanged.connect(self._send)
        self.box_color_btn.clicked.connect(self.choose_box_color)
        self.reset_btn.clicked.connect(self.reset)
        self.close_btn.clicked.connect(self.close)
        player.styleApplied.connect(self._on_project_style)
        self.template_strip.set_thumbnails(None, self.current())  # 灰底；reload 時換成影片畫面
        self.fill(self.current())
        self.preset_box.refresh_state()

    # ---- 對外 ----------------------------------------------------------

    def current(self):
        """播放器現在用的樣式（整理過）。"""
        return exporter.clean_style(self.player._config.get("subtitle_style"))

    def fill(self, style):
        """照 style 擺好每個控件（不送出）。"""
        style = exporter.clean_style(style)
        self._filling = True
        try:
            self._colors = {key: style[key] for key, _label in COLOR_KEYS}
            self.y_slider.setValue(int(round(style["position_y"] * 100)))
            self.font_box.setEditText(style["font_family"])
            self.size_spin.setValue(style["font_size"])
            self.stroke_spin.setValue(style["stroke_width"])
            self.emphasis_box.setChecked(style["emphasis_enabled"])
            self.emphasis_edit.setText(style["emphasis_words"])
            self.dynamic_combo.setCurrentIndex(self.dynamic_combo.findData(style["dynamic_mode"]))
            box = subbox.settings(style)
            self._box_color = box["color"]
            self.box_check.setChecked(box["enabled"])
            self.box_opacity_spin.setValue(box["opacity"])
            self.box_padding_spin.setValue(box["padding"])
            anim = cueanim.settings(style)
            self.anim_in_combo.setCurrentIndex(self.anim_in_combo.findData(anim["in"]))
            self.anim_out_combo.setCurrentIndex(self.anim_out_combo.findData(anim["out"]))
            self.anim_spin.setValue(anim["seconds"])
        finally:
            self._filling = False
        self._refresh_labels(style)

    def style(self):
        """控件上現在的樣式（其他欄位照播放器現在的，例如水平位置）。"""
        out = dict(self.current())
        out.update({
            "position_y": self.y_slider.value() / 100.0,
            "font_family": self.font_box.currentText(),
            "font_size": self.size_spin.value(),
            "stroke_width": self.stroke_spin.value(),
            "emphasis_enabled": self.emphasis_box.isChecked(),
            "emphasis_words": self.emphasis_edit.text(),
            "dynamic_mode": self.dynamic_combo.currentData(),
        })
        # E-13b2：有底條才記（沒開的樣式跟以前一模一樣）
        for key in subbox.KEYS:
            out.pop(key, None)
        out.update(subbox.style_fields({"enabled": self.box_check.isChecked(), "color": self._box_color,
                                        "opacity": self.box_opacity_spin.value(),
                                        "padding": self.box_padding_spin.value()}))
        # E-13d1：有動畫才記（沒動畫的樣式跟以前一模一樣：比對「有沒有改」、習慣設定照舊）
        for key in ("anim_in", "anim_out", "anim_seconds"):
            out.pop(key, None)
        if self.anim_in_combo.currentData() != "none" or self.anim_out_combo.currentData() != "none":
            out.update(anim_in=self.anim_in_combo.currentData(), anim_out=self.anim_out_combo.currentData(),
                       anim_seconds=round(self.anim_spin.value(), 2))
        out.update(self._colors)
        return exporter.clean_style(out)

    def reload(self):
        """重新打開時：三塊都照這次開啟的設定擺好（不送出）；模板縮圖換成現在的影片畫面。"""
        self.refresh_thumbnails()
        self.fill(self.current())
        self.segmentation_box.fill()
        self.preset_box.reload()

    def profile(self):
        """畫面上現在的一組：字幕外觀＋斷句設定（習慣設定比對、存檔用）。"""
        return {"subtitle_style": self.style(), "segmentation": self.segmentation_box.values()}

    def apply_profile(self, profile):
        """套用一組習慣設定：字幕外觀與斷句設定都換掉，播放器上立刻看得到。"""
        self.fill(profile["subtitle_style"])
        self._send()
        seg = dict(self.player._config.get("segmentation") or {})
        seg.update(profile["segmentation"])
        self.player._config["segmentation"] = seg
        self.segmentation_box.fill(seg)

    def apply_template(self, code):
        """套用樣式模板（E-13b1）：外觀換成模板的，字型與重點字詞照留；播放器上立刻看得到。回傳新樣式。"""
        style = styletemplates.apply(self.style(), code)
        self.fill(style)
        self._send()
        return style

    def refresh_thumbnails(self):
        """模板縮圖用播放頭那一格當底（還沒開影片用灰底）。"""
        player = self.player
        seconds = player.player.position() / 1000.0 if getattr(player, "player", None) is not None else 0.0
        background = frame_background(getattr(player, "media_path", ""), seconds)
        self.template_strip.set_thumbnails(background, self.current())

    def choose_color(self, key):
        """選色（文字／邊框／重點字）；取消就不變。回傳選到的顏色或 None。"""
        color = self._ask_color(self._colors[key], dict(COLOR_KEYS)[key])
        if not color:
            return None
        self._colors[key] = color.upper()
        self._send()
        return self._colors[key]

    def choose_box_color(self):
        """E-13b2：選底條的顏色；取消就不變。回傳選到的顏色或 None。"""
        color = self._ask_color(self._box_color, "底條顏色")
        if not color:
            return None
        self._box_color = color.upper()
        self._send()
        return self._box_color

    def reset(self):
        """還原成打開預覽版時的樣式。"""
        self.fill(self.opened_with)
        self._send()

    # ---- 內部 ----------------------------------------------------------

    def showEvent(self, event):  # noqa: N802
        """第一次打開時套好樣式表、字級之後才量得準：那時才照內容定大小。"""
        super().showEvent(event)
        if not self._fitted:
            self._fitted = True
            QTimer.singleShot(0, self._fit_to_screen)  # 等這一輪的字級、樣式都套好

    def _fit_to_screen(self):
        """E-27a：照內容要的大小開，最寬、最高到螢幕可用的範圍（放不下的捲動）；回傳 (寬, 高)。"""
        need = self.body_scroll.sizeHint()  # 頁面最少要的大小＋直捲軸的寬
        margins = self.layout().contentsMargins()
        buttons = self.layout().itemAt(1).sizeHint().height() + self.layout().spacing()
        width = max(need.width() + margins.left() + margins.right(), MIN_WIDTH)
        height = max(need.height() + buttons + margins.top() + margins.bottom(), MIN_HEIGHT)
        screen = self.screen()
        if screen is not None:
            room = screen.availableGeometry()
            width, height = min(width, room.width()), min(height, room.height())
        self.resize(width, height)
        return width, height

    def _build_box_row(self):
        """E-13b2：字幕底條（半透明的底，口播常用）。開了底條字就不畫邊框（燒錄的 ASS 底條就是這樣）。"""
        self._box_color = subbox.DEFAULTS["color"]
        self.box_check = QCheckBox("底條")
        self.box_color_btn = QPushButton()
        self.box_color_btn.setToolTip("底條的顏色")
        self.box_opacity_spin = QSpinBox()
        self.box_opacity_spin.setRange(*subbox.OPACITY_RANGE)
        self.box_opacity_spin.setSuffix(" %")
        self.box_opacity_spin.setToolTip("底條有多不透明：0% 全透明、100% 完全蓋住畫面")
        self.box_padding_spin = QSpinBox()
        self.box_padding_spin.setRange(*subbox.PADDING_RANGE)
        self.box_padding_spin.setToolTip("字跟底條邊緣留多少（跟邊框寬同一個單位）")
        row = QHBoxLayout()
        row.addWidget(self.box_check)
        row.addWidget(self.box_color_btn)
        row.addWidget(QLabel("不透明"))
        row.addWidget(self.box_opacity_spin)
        row.addWidget(QLabel("留邊"))
        row.addWidget(self.box_padding_spin)
        row.addStretch(1)
        return row

    def _build_anim_box(self):
        """E-13d1：整份字幕的入場、出場動畫（燒錄用 ASS 做，播放器上照同樣的時間畫）。"""
        self.anim_in_combo = QComboBox()
        for key, label in cueanim.IN_KINDS.items():
            self.anim_in_combo.addItem(label, key)
            self.anim_in_combo.setItemData(self.anim_in_combo.count() - 1, cueanim.IN_TIPS[key], Qt.ToolTipRole)
        self.anim_out_combo = QComboBox()
        for key, label in cueanim.OUT_KINDS.items():
            self.anim_out_combo.addItem(label, key)
            self.anim_out_combo.setItemData(self.anim_out_combo.count() - 1, cueanim.OUT_TIPS[key], Qt.ToolTipRole)
        self.anim_spin = QDoubleSpinBox()
        self.anim_spin.setRange(*cueanim.SECONDS_RANGE)
        self.anim_spin.setSingleStep(0.1)
        self.anim_spin.setDecimals(1)
        self.anim_spin.setSuffix(" 秒")
        self.anim_spin.setToolTip("入場、出場各花幾秒；短句最多占那一句的四成（打字機字多時會打久一點）")
        self.anim_note = QLabel()
        self.anim_note.setProperty("secondary", "true")
        self.anim_note.setWordWrap(True)
        box = QGroupBox("動畫")
        box.setToolTip("每一句字幕出現、消失的方式；燒進畫面與播放器預覽都照這個。逐字動態字幕開著時先不套")
        grid = QGridLayout(box)
        grid.addWidget(QLabel("入場"), 0, 0)
        grid.addWidget(self.anim_in_combo, 0, 1)
        grid.addWidget(QLabel("出場"), 1, 0)
        grid.addWidget(self.anim_out_combo, 1, 1)
        grid.addWidget(QLabel("長度"), 2, 0)
        grid.addWidget(self.anim_spin, 2, 1)
        grid.addWidget(self.anim_note, 3, 0, 1, 2)
        grid.setColumnStretch(1, 1)
        return box

    def _ask_color(self, current, title):
        """跳出選色視窗；回傳 "#RRGGBB" 或 None（取消）。測試換掉這一個。"""
        color = QColorDialog.getColor(QColor(current), self, f"選{title}")
        return color.name() if color.isValid() else None

    def _on_project_style(self):
        """開了有記樣式的專案：「還原」改成回到專案裡的樣式，控件照它擺。"""
        self.opened_with = self.current()
        self.fill(self.opened_with)
        self.preset_box.refresh_state()

    def _send(self, *_args):
        if self._filling:
            return
        style = self.style()
        # 寫進這次開啟的設定；關掉 Qt 版時存回 config.json
        self.player._config["subtitle_style"] = style
        self.player.set_style(style)
        self._refresh_labels(style)
        self.preset_box.refresh_state()

    def _refresh_labels(self, style):
        self.y_value.setText(str(int(round(style["position_y"] * 100))))
        self.zone_note.setText(ZONE_NOTES[exporter.vertical_zone(style["position_y"])])
        for key, label in COLOR_KEYS:
            color = QColor(self._colors[key])
            text = "#000000" if color.lightness() > 140 else "#FFFFFF"
            self.color_buttons[key].setText(f"{label} {self._colors[key]}")
            self.color_buttons[key].setStyleSheet(f"background-color: {self._colors[key]}; color: {text};")
        family = style["font_family"]
        if family in QFontDatabase.families():
            self.font_note.setText("")
        else:
            self.font_note.setText(f"這台電腦沒有「{family}」：畫面先用替代字型畫，燒錄時也會是替代字型。")
        self.emphasis_edit.setEnabled(style["emphasis_enabled"])
        self.color_buttons["emphasis_color"].setEnabled(style["emphasis_enabled"])
        self.template_strip.set_current(style)
        box = subbox.settings(style)
        for widget in (self.box_color_btn, self.box_opacity_spin, self.box_padding_spin):
            widget.setEnabled(box["enabled"])
        text = "#000000" if QColor(self._box_color).lightness() > 140 else "#FFFFFF"
        self.box_color_btn.setText(f"底色 {self._box_color}")
        self.box_color_btn.setStyleSheet(f"background-color: {self._box_color}; color: {text};")
        self.box_check.setToolTip(subbox.describe(style))
        anim = cueanim.settings(style)
        self.anim_spin.setEnabled(anim["in"] != "none" or anim["out"] != "none")
        self.anim_note.setText(cueanim.describe(style))

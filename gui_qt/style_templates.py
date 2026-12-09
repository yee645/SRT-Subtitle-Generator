# -*- coding: utf-8 -*-
"""
字幕樣式模板的縮圖列（剪輯器 E-13b1）：字幕樣式視窗最上面一排，每個模板一張縮圖，按了就套用。

縮圖用**現在的影片畫面**（播放頭那一格，ffmpeg 抽）當底，字照播放器同一套畫法
（`player.OutlinedText`＋`place_subtitle`，跟燒錄量過的那一套）畫上去；還沒開影片就用中性灰底。
縮圖很小，字級與邊框放大 ZOOM 倍才看得出樣子（位置照真的算）；真正的大小看播放器。
規則在 `subtitle/styletemplates.py`。
"""
from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import QButtonGroup, QGraphicsScene, QGroupBox, QHBoxLayout, QLabel, QToolButton, QVBoxLayout

from gui_qt import overlay_preview
from gui_qt.player import OutlinedText, place_subtitle
from subtitle import styletemplates

THUMB = QSize(88, 50)
# 真的比例畫，26 級的字在縮圖上只有 1～2 像素、看不出樣子：字級與邊框一起放大 ZOOM 倍（模板之間的大小關係不變）
ZOOM = 10.5
HINT = "按一下套用；套完照樣能在下面微調。要留著就存成習慣設定（〔另存新樣式〕）。字型與重點字詞不會被換掉。"
# 沒有影片時的底（縮圖內容，不是介面顏色：模擬一般影片畫面的中間灰，深淺主題都一樣）
PLAIN_TOP, PLAIN_BOTTOM = "#5A6470", "#2E343B"


def plain_background(size=THUMB):
    image = QImage(size, QImage.Format_RGB32)
    painter = QPainter(image)
    gradient = QLinearGradient(0, 0, 0, size.height())
    gradient.setColorAt(0.0, QColor(PLAIN_TOP))
    gradient.setColorAt(1.0, QColor(PLAIN_BOTTOM))
    painter.fillRect(image.rect(), gradient)
    painter.end()
    return image


def frame_background(path, seconds, size=THUMB, grabber=None):
    """影片 path 第 seconds 秒那一格，裁成縮圖大小（置中裁切）；抽不到回傳 None。"""
    if not path:
        return None
    data = (grabber or overlay_preview.grab_frame)(path, seconds, size.width() * 2)
    image = QImage.fromData(data) if data else QImage()
    if image.isNull():
        return None
    scaled = image.scaled(size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    x = (scaled.width() - size.width()) // 2
    y = (scaled.height() - size.height()) // 2
    return scaled.copy(x, y, size.width(), size.height()).convertToFormat(QImage.Format_RGB32)


def render(style, background, size=THUMB):
    """在 background（QImage）上照 style 畫一句示範字幕，回傳 QImage。逐字上色的模板畫成講到一半的樣子。"""
    image = QImage(background).convertToFormat(QImage.Format_RGB32).scaled(size)
    scene = QGraphicsScene(0, 0, size.width(), size.height())
    item = OutlinedText()
    text = styletemplates.SAMPLE_TEXT
    if style.get("dynamic_mode") == "karaoke":
        half = len(text) // 2
        item.set_segments([(text[:half], True), (text[half:], False)])
    else:
        item.setText(text)
    scene.addItem(item)
    look = dict(style, font_size=style["font_size"] * ZOOM, stroke_width=style["stroke_width"] * ZOOM)
    place_subtitle(item, QRectF(0, 0, size.width(), size.height()), look)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    scene.render(painter, QRectF(image.rect()), scene.sceneRect())
    painter.end()
    return image


class TemplateStrip(QGroupBox):
    """一排模板縮圖。picked(代號) 送出；set_current(樣式) 標出現在正好是哪一個。"""

    picked = Signal(str)

    def __init__(self, parent=None):
        super().__init__("樣式模板", parent)
        self.setObjectName("styleTemplates")
        self.buttons = {}
        self.group = QButtonGroup(self)
        self.group.setExclusive(False)  # 微調過就一個都不亮
        row = QHBoxLayout()  # 一排放得下七張（字幕樣式視窗最窄 780）
        row.setSpacing(4)
        for t in styletemplates.TEMPLATES:
            button = QToolButton()
            button.setText(t["name"])
            button.setToolTip(f"{t['name']}：{t['tip']}")
            button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            button.setIconSize(THUMB)
            button.setCheckable(True)
            button.setAutoRaise(True)
            button.clicked.connect(lambda _c=False, code=t["code"]: self.picked.emit(code))
            self.group.addButton(button)
            self.buttons[t["code"]] = button
            row.addWidget(button)
        row.addStretch(1)
        hint = QLabel(HINT)
        hint.setWordWrap(True)
        hint.setProperty("secondary", True)
        layout = QVBoxLayout(self)
        layout.addLayout(row)
        layout.addWidget(hint)
        self.backdrop = None  # 這一次縮圖用的底（測試看用的是影片畫面還是灰底）

    def set_thumbnails(self, background, current=None):
        """用 background（QImage；None＝灰底）重畫每張縮圖；字型照 current（使用者的字型）。"""
        self.backdrop = background
        base = background if background is not None else plain_background()
        for code, button in self.buttons.items():
            button.setIcon(QIcon(QPixmap.fromImage(render(styletemplates.preview_style(code, current), base))))

    def set_current(self, style):
        code = styletemplates.current_template(style)
        for c, button in self.buttons.items():
            button.setChecked(c == code)
        return code

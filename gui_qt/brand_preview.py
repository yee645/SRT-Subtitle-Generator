# -*- coding: utf-8 -*-
"""
剪輯器 E-23g：在預覽上看品牌套版的浮水印（第四次群體試用評估：浮水印只能輸出後才看得到位置）。

品牌套版那一塊勾「在預覽上看浮水印位置」：預覽上照 `branding.watermark_box`（跟輸出的 overlay 同一套算法）
把浮水印圖片畫在輸出畫面的同一個位置、同樣大小與透明度。只是看，不能拖；改位置、大小、透明度、邊距照舊在
品牌套版那一塊改，預覽跟著變。浮水印是套版最後一步疊上去的，所以畫在字幕、文字、疊加畫面上面。
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QGraphicsPixmapItem

from subtitle import branding

BRAND_Z = 1.5  # 字幕（1）上面：套版是在成品上疊浮水印


class BrandMark(QGraphicsPixmapItem):
    """預覽上的浮水印。settings 是 None＝不畫。"""

    def __init__(self):
        super().__init__()
        self.setZValue(BRAND_Z)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.setTransformationMode(Qt.SmoothTransformation)
        self.setVisible(False)
        self.settings = None
        self._source = ("", QPixmap())
        self.box = None  # 最近一次算出的 (x, y, 寬, 高)，影片像素（給測試用）

    def set_settings(self, settings):
        self.settings = dict(settings) if settings else None

    def _pixmap(self, path):
        if self._source[0] != path:
            self._source = (path, QPixmap(path) if path else QPixmap())
        return self._source[1]

    def place(self, frame_rect, frame_size):
        """frame_rect：輸出畫面在場景裡的矩形；frame_size：(寬, 高) 影片像素。回傳有沒有畫出來。"""
        settings = self.settings
        path = (settings or {}).get("watermark_path") or ""
        image = self._pixmap(path)
        self.box = None
        if settings and frame_size and frame_rect.width() > 0:  # 沒有圖片：寬高是 0，watermark_box 回傳 None
            self.box = branding.watermark_box(frame_size[0], frame_size[1], image.width(), image.height(), settings)
        if self.box is None:
            self.setVisible(False)
            return False
        factor = frame_rect.width() / float(frame_size[0])
        x, y, w, h = self.box
        self.setPixmap(image.scaled(max(int(w * factor), 1), max(int(h * factor), 1),
                                    Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
        self.setPos(frame_rect.x() + x * factor, frame_rect.y() + y * factor)
        self.setOpacity(float(settings["watermark_opacity"]))
        self.setVisible(True)
        return True

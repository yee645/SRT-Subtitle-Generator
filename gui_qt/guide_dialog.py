# -*- coding: utf-8 -*-
"""
新介面導覽（3.0 第 11 項第三十五階段，第 19 列（五））：一般版「新版介面速覽」（`gui/whatsnew_dialog.py`）的 Qt 版。

內容與「該不該跳」的規則在 `subtitle/qtguide.py`。這裡只是視窗：

* 第一次打開 Qt 版（`main()` 開好主視窗之後）跳一次；測試建的視窗、自檢模式不跳。
* 一段可以捲的純文字（E-18e：段落標題與每一項的名字加粗，純文字照舊）＋「不再顯示這個導覽」＋〔開始使用〕。關掉（按鈕、右上角的 ×、Esc）時把選擇回報給主視窗，
  主視窗寫進這次開啟的設定 `qt_guide_seen`（關掉 Qt 版時存）。
* 狀態列右邊〔新介面導覽…〕隨時可以再打開（這時勾不勾都照樣記）。
* 不擋住主視窗：邊看邊點得到它講的按鈕。
"""
from PySide6.QtCore import Signal
from PySide6.QtGui import QFont, QSyntaxHighlighter, QTextCharFormat, QTextFormat
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QPlainTextEdit, QPushButton, QVBoxLayout

from subtitle import qtguide
from updater import APP_VERSION


HEADING_MARK = "【"   # 段落標題：【版面】【快捷鍵】……
ITEM_MARK = "◆"       # 一項的名字：「◆ 左邊：…」粗體到冒號，「◆ 素材庫」整行粗體
HEADING_SCALE = 1.15


def item_title_span(line):
    """
    E-18e：這一行要加粗的範圍 (起點, 長度)；不用加粗傳回 None。純文字照舊（測試、複製出去都一樣），只是顯示時分層次。
    標題行整行；「◆ 名字：說明」到冒號為止（含冒號前的名字）；「◆ 名字」整行。
    """
    body = line.lstrip("　 ")
    start = len(line) - len(body)
    if body.startswith(HEADING_MARK):
        return start, len(body)
    if body.startswith(ITEM_MARK):
        cut = body.find("：")
        return start, (cut if cut > 0 else len(body))
    return None


class _GuideHighlighter(QSyntaxHighlighter):
    """段落標題放大加粗、每一項的名字加粗（只改字型，不改顏色：顏色照主題）。"""

    def highlightBlock(self, text):  # noqa: N802 —— Qt 的命名
        span = item_title_span(text)
        if span is None:
            return
        fmt = QTextCharFormat()
        fmt.setFontWeight(QFont.Bold)
        if text.lstrip("　 ").startswith(HEADING_MARK):
            font = self.document().defaultFont()
            if font.pointSizeF() > 0:
                fmt.setFontPointSize(font.pointSizeF() * HEADING_SCALE)
            elif font.pixelSize() > 0:  # 樣式表用 px 定字級時
                fmt.setProperty(QTextFormat.FontPixelSize, round(font.pixelSize() * HEADING_SCALE))
        self.setFormat(span[0], span[1], fmt)


class GuideDialog(QDialog):
    """新介面導覽。關掉時送出 closedWith(勾了「不再顯示」沒有)。"""

    closedWith = Signal(bool)

    def __init__(self, parent=None, body=None, title=None):
        """body／title 不給＝四頁籤的新介面導覽；剪輯器版面給自己的介紹（subtitle/editorguide.py，E-7b）。"""
        super().__init__(parent)
        self.setModal(False)
        self.setWindowTitle(title or "新介面導覽")
        self.body = QPlainTextEdit()
        self.body.setReadOnly(True)
        self.body.setPlainText(qtguide.body_text(APP_VERSION) if body is None else body)
        self.highlighter = _GuideHighlighter(self.body.document())  # E-18e：標題與每一項的名字加粗
        self.body.document().setDocumentMargin(12)
        self._align_tabs()
        self.never_box = QCheckBox("不再顯示這個導覽")
        self.start_btn = QPushButton("開始使用")
        self.start_btn.setDefault(True)
        self.start_btn.setProperty("role", "primary")  # E-18c：視窗裡唯一的按鈕＝主要按鈕
        row = QHBoxLayout()
        row.addWidget(self.never_box)
        row.addStretch(1)
        row.addWidget(self.start_btn)
        layout = QVBoxLayout(self)
        layout.addWidget(self.body, 1)
        layout.addLayout(row)
        self.resize(720, 620)
        self.setMinimumSize(600, 480)
        self.start_btn.clicked.connect(self.accept)
        # 按鈕（accept）、×（QDialog 的 closeEvent 會 reject）、Esc（reject）都走 finished，各一次；
        # 只接 closeEvent 的話 Esc 關掉不會記
        self.finished.connect(lambda _result: self.closedWith.emit(self.never_box.isChecked()))

    def _align_tabs(self):
        """有 Tab 的行（快捷鍵表）：Tab 停在最長那一個鍵後面再空一點，說明欄對齊（E-18e）。"""
        heads = [line.split("\t", 1)[0] for line in self.body.toPlainText().split("\n") if "\t" in line]
        if heads:
            metrics = self.body.fontMetrics()
            widest = max(metrics.horizontalAdvance(h) for h in heads)
            self.body.setTabStopDistance(widest + metrics.horizontalAdvance("　　"))

    def changeEvent(self, event):  # noqa: N802 —— 換主題、換字級時重量
        super().changeEvent(event)
        if hasattr(self, "body"):
            self._align_tabs()

    def showEvent(self, event):  # noqa: N802 —— Qt 的命名
        self.body.verticalScrollBar().setValue(0)  # 每次從頭看
        super().showEvent(event)

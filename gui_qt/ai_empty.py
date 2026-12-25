# -*- coding: utf-8 -*-
"""
剪輯器 E-28a：AI 對話框結果清單還是空的時候，清單位置寫一行說明。

AI 建議剪點、AI 找精華片段、AI 推薦配樂與音效、AI 校對字幕四個對話框，以及 AI 指令的步驟清單，
按〔開始〕之前中間是一大塊沒有框線的空白，看不出結果會出現在哪裡、出現後要做什麼。
現在空白處放一行灰字：還沒開始時說明按了之後會列什麼、勾選後要按哪顆按鈕；AI 回覆中改成「會陸續列在這裡」；
已經跑過一次（不論有沒有結果）就藏起來，結果與「沒找到」由狀態列說明，不重複。

E-31：四頁籤的系列一致性比對（影片清單）與批次一鍵完成（結果表）也用 `overlay`／`sync`。
"""
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QLabel

BUSY = "AI 正在看，找到的建議會一條一條列在這裡。"
COMMAND_BUSY = "AI 正在想要怎麼做，打算做的步驟會列在這裡。"


def _label(text, parent=None):
    label = QLabel(text, parent)
    label.setObjectName("aiEmptyHint")
    label.setWordWrap(True)
    label.setProperty("secondary", True)
    label.setAlignment(Qt.AlignCenter)
    return label


def install(list_lay, text):
    """在結果清單最上面放說明（列一加進來就在它下面，藏起來不佔位置）。回傳那個 QLabel。"""
    label = _label(text)
    label.setProperty("idle_text", text)
    list_lay.insertWidget(0, label)
    return label


def state_text(idle, busy_text, has_rows, busy, ran):
    """現在要寫什麼；回傳 "" 表示不顯示。"""
    if has_rows:
        return ""
    if busy:
        return busy_text
    if ran:
        return ""
    return idle


def sync(label, has_rows, busy, ran, busy_text=BUSY):
    """依清單有沒有列、是不是正在問、跑過沒有，決定說明顯示什麼。回傳顯示的文字。"""
    text = state_text(label.property("idle_text"), busy_text, has_rows, busy, ran)
    if text:
        label.setText(text)
    label.setVisible(bool(text))
    return text


class _Fill(QObject):
    """讓說明一直蓋滿清單的可視區域。"""

    def __init__(self, label, viewport):
        super().__init__(viewport)
        self.label = label
        viewport.installEventFilter(self)
        label.setGeometry(viewport.rect().adjusted(16, 16, -16, -16))

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize:
            self.label.setGeometry(obj.rect().adjusted(16, 16, -16, -16))
        return False


def overlay(list_widget, text):
    """QListWidget 用：說明畫在清單可視區域正中間（不是清單的一列，count() 不變）。回傳那個 QLabel。"""
    viewport = list_widget.viewport()
    label = _label(text, viewport)
    label.setProperty("idle_text", text)
    label.setAttribute(Qt.WA_TransparentForMouseEvents)
    label._fill = _Fill(label, viewport)
    return label

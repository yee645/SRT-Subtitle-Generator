# -*- coding: utf-8 -*-
"""
E-20c：對話框的高度照「這個寬度下內容實際要多高」撐開。

Qt 的頂層視窗只拿版面的最小尺寸當下限，不看會換行的文字（heightForWidth）；字級調成「特大」時，
換行的說明文字被壓扁、跟上面的欄位疊在一起。打開視窗時、字級或樣式變了時呼叫 `fit_height`。
"""


def needed_height(widget):
    """這個寬度下版面要多高；版面不支援依寬度算高度時回傳 0。"""
    layout = widget.layout()
    if layout is None or not layout.hasHeightForWidth():
        return 0
    return layout.totalHeightForWidth(widget.width())


def fit_height(widget):
    """比需要的矮就拉高（不縮小使用者拉大的視窗）；回傳調整後的高度。"""
    need = needed_height(widget)
    if need > widget.height():
        widget.resize(widget.width(), need)
    return widget.height()

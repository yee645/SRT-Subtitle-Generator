# -*- coding: utf-8 -*-
"""
E-20c／E-20d：對話框的高度照「這個寬度下內容實際要多高」撐開。

Qt 的頂層視窗只拿版面的最小尺寸當下限，不看會換行的文字（heightForWidth）；字級調成「特大」時，
換行的說明文字被壓扁、跟上面的欄位疊在一起。E-20c 先在轉寫設定視窗呼叫 `fit_height`；
E-20d 改成 `install` 在整個程式裝一個事件過濾器：任何對話框打開時、開著時字級或樣式變了，都照這個規則拉高，
最多拉到螢幕可用的高度。
"""
from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtWidgets import QApplication, QDialog

_FIT_EVENTS = (QEvent.Show, QEvent.FontChange, QEvent.StyleChange)


def needed_height(widget):
    """這個寬度下版面要多高；版面不支援依寬度算高度時回傳 0。"""
    layout = widget.layout()
    if layout is None or not layout.hasHeightForWidth():
        return 0
    return layout.totalHeightForWidth(widget.width())


def screen_height(widget):
    """視窗所在螢幕可用的高度（扣掉工作列）；拿不到時回傳 0（不設上限）。"""
    screen = widget.screen()
    return screen.availableGeometry().height() if screen is not None else 0


def fit_height(widget):
    """比需要的矮就拉高，最多拉到螢幕可用的高度；不縮小使用者拉大的視窗。回傳調整後的高度。"""
    need = needed_height(widget)
    limit = screen_height(widget)
    if limit:
        need = min(need, limit)
    if need > widget.height():
        widget.resize(widget.width(), need)
    return widget.height()


class DialogFitter(QObject):
    """看全程式的事件：對話框打開、字級或樣式變了，就排一次 `fit_height`（等版面先排好）。"""

    def eventFilter(self, watched, event):
        if event.type() in _FIT_EVENTS and isinstance(watched, QDialog) and watched.isVisible():
            QTimer.singleShot(0, lambda w=watched: _fit_if_alive(w))
        return False


def _fit_if_alive(dialog):
    try:
        if dialog.isVisible():
            fit_height(dialog)
    except RuntimeError:  # 對話框已經關掉、物件被刪了
        pass


def install(app=None):
    """裝在整個程式上（裝過就不再裝）；回傳那個過濾器。"""
    app = app or QApplication.instance()
    fitter = getattr(app, "_dialog_fitter", None)
    if fitter is None:
        fitter = DialogFitter(app)
        app.installEventFilter(fitter)
        app._dialog_fitter = fitter
    return fitter

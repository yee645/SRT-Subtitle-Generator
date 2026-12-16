# -*- coding: utf-8 -*-
"""
剪輯器 E-24a：AI 對話框裡的〔AI 助手設定…〕。

AI 沒開、那項功能關掉或設定不完整時，六個 AI 對話框以前只寫一行灰字叫人去「檔案 → AI 助手設定」，
要先關掉對話框再去選單找。現在灰字下面多一顆按鈕，直接打開同一個設定視窗（主視窗的 `open_ai_settings`），
存完回來對話框馬上重算能不能開始。「只限本機」、管理員停用這類不是 AI 設定改得了的，不顯示按鈕。
"""
from PySide6.QtWidgets import QPushButton

from subtitle import aiassist

LABEL = "AI 助手設定…"
TIP = "打開 AI 助手設定（同「檔案 → AI 助手設定」）；存好回來這裡就能開始"


def _opener(dialog):
    window = dialog.parent()
    opener = getattr(window, "open_ai_settings", None)
    return opener if callable(opener) else None


def button(dialog):
    """做一顆〔AI 助手設定…〕：按了打開設定，關掉設定後叫 dialog.refresh()。一開始藏著，由 sync 決定。"""
    btn = QPushButton(LABEL)
    btn.setToolTip(TIP)
    btn.setVisible(False)

    def run():
        opener = _opener(dialog)
        if opener is None:
            return
        opener()
        dialog.refresh()

    btn.clicked.connect(run)
    return btn


def sync(btn, dialog, feature, config):
    """原因是設定改得了的、而且找得到設定視窗才顯示。回傳有沒有顯示。"""
    show = aiassist.fixable_in_settings(feature, config) and _opener(dialog) is not None
    btn.setVisible(show)
    return show

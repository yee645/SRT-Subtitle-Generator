# -*- coding: utf-8 -*-
"""
剪輯器 E-13c3b2b：〔預覽這個轉場〕小視窗。

時間軸右鍵（播放頭在有轉場的接縫後）〔預覽這個轉場（第 N 段）〕：在背景用 ffmpeg 只產生那個接縫前後
一小段（`subtitle/seampreview.py`，種類與長度照那個接縫自己的、跟真的輸出一樣縮到放得下），好了就在
這個小視窗裡播，可以〔重播〕。產生的暫存檔關掉就刪。字幕、疊加素材、音樂不在預覽裡（只看轉場本身）。
顏色只用色票名稱（樣式表照主題）。
"""
from __future__ import annotations

import os
import shutil
import tempfile

from PySide6.QtCore import QRectF, Qt, QUrl
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QGraphicsVideoItem
from PySide6.QtWidgets import QDialog, QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from gui_qt.player import MainRenderWorker
from subtitle import assemble as assemble_mod
from subtitle import seampreview


class SeamPreviewDialog(QDialog):
    """一次預覽一個接縫；換接縫再呼叫 start()。關掉停播、刪暫存檔。"""

    def __init__(self, player_panel, parent=None):
        super().__init__(parent)
        self.player_panel = player_panel
        self.setWindowTitle("預覽這個轉場")
        self.setModal(False)
        self.resize(560, 400)
        self.path = ""
        self.info = None
        self._tmp = ""

        self.scene = QGraphicsScene(self)
        self.video_item = QGraphicsVideoItem()
        self.scene.addItem(self.video_item)
        self.view = QGraphicsView(self.scene)
        self.view.setObjectName("seamPreviewView")
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setMinimumHeight(180)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video_item)
        self.video_item.nativeSizeChanged.connect(lambda _s: self._fit())

        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.note = QLabel("只看轉場本身：字幕、疊加素材、音樂不在預覽裡")
        self.note.setProperty("secondary", True)
        self.replay_btn = QPushButton("重播")
        self.replay_btn.setToolTip("從頭再播一次")
        self.replay_btn.setEnabled(False)
        self.replay_btn.clicked.connect(self.replay)
        close_btn = QPushButton("關閉")
        close_btn.clicked.connect(self.close)
        row = QHBoxLayout()
        row.addWidget(self.replay_btn)
        row.addStretch(1)
        row.addWidget(close_btn)
        layout = QVBoxLayout(self)
        layout.addWidget(self.view, 1)
        layout.addWidget(self.status)
        layout.addWidget(self.note)
        layout.addLayout(row)

        self.worker = MainRenderWorker(self)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)

    @property
    def busy(self):
        return self.worker.busy

    def start(self, k):
        """
        預覽第 k 個接縫（keep[k] 進場的那一個）。回傳有沒有開始產生；不能預覽的原因寫在 status。
        """
        p = self.player_panel
        if self.worker.busy:
            self.status.setText("還在產生上一個預覽，請稍等")
            return False
        keep = assemble_mod.usable_keep(p._preview_keep) if p._preview_keep else []
        try:
            info = seampreview.preview_plan({"main": [p._main_clip()]}, keep, p.seam_transition(), k)
        except ValueError as exc:  # SeamPreviewError、AssembleError 都是 ValueError
            self.info = None
            self.replay_btn.setEnabled(False)
            self.status.setText(str(exc))
            return False
        self.player.stop()
        self.player.setSource(QUrl())
        self._drop_tmp()
        self._tmp = tempfile.mkdtemp(prefix="seam_preview_")
        self.path = os.path.join(self._tmp, "preview.mp4")
        self.info = dict(info, k=k)
        self.replay_btn.setEnabled(False)
        self.status.setText(f"正在產生第 {k + 1} 段的轉場預覽…")
        self.worker.start(info["timeline"], self.path)
        return True

    def describe(self):
        if not self.info:
            return ""
        name = assemble_mod.TRANSITIONS[self.info["type"]][0]
        return f"第 {self.info['k'] + 1} 段進場：{name} {self.info['seconds']:g} 秒（預覽 {self.info['length']:.1f} 秒）"

    def replay(self):
        if not self.path or not os.path.isfile(self.path):
            return
        self.player.setPosition(0)
        self.player.play()

    def _on_progress(self, ratio):
        if self.info:
            self.status.setText(f"正在產生第 {self.info['k'] + 1} 段的轉場預覽…{int(round(ratio * 100))}%")

    def _on_done(self, path):
        if path != self.path:
            return
        if not self.isVisible():  # 產生中就關掉了：不播，暫存檔現在才刪
            self._drop_tmp()
            return
        self.status.setText(self.describe())
        self.replay_btn.setEnabled(True)
        self.player.setSource(QUrl.fromLocalFile(path))
        self.player.play()

    def _on_failed(self, message):
        self.status.setText(f"預覽產生失敗：{message}")
        self.replay_btn.setEnabled(False)

    def _fit(self):
        size = self.video_item.nativeSize()
        if size.isValid() and not size.isEmpty():
            self.video_item.setSize(size)
            self.scene.setSceneRect(QRectF(0, 0, size.width(), size.height()))
            self.view.fitInView(self.video_item, Qt.KeepAspectRatio)

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._fit()

    def _drop_tmp(self):
        if self._tmp:
            shutil.rmtree(self._tmp, ignore_errors=True)
            self._tmp = ""
            self.path = ""

    def closeEvent(self, event):  # noqa: N802
        self.player.stop()
        self.player.setSource(QUrl())
        if not self.worker.busy:  # 還在產生的話留著，下次 start 或結束時再清
            self._drop_tmp()
        super().closeEvent(event)

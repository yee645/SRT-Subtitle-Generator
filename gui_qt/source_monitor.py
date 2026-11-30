# -*- coding: utf-8 -*-
"""
剪輯器 E-10f：來源監看（照 Premiere 的 Source Monitor、剪映的素材預覽）。

素材庫選一個影片或聲音按〔看素材〕：開一個小視窗播素材本身（不動主片），在裡面：
- Space 播／停、拖進度條、I／O 標入點出點（下面那行寫「入點 0:01.2　出點 0:04.0　用 2.8 秒」，Alt+X 清掉）；
- 〔放到畫面軌〕〔放到音樂軌〕：只用入點到出點那一段，放在主片時間軸的播放頭（照舊走 `add_track` 的檢查、
  可以 Ctrl+Z）。沒有畫面的檔不能放畫面軌、沒有聲音的不能放音樂軌（按鈕停用，提示寫原因）。
規則（入出點怎麼夾、標籤怎麼寫、只用一段）在 `subtitle/mediabin.py`。顏色只用色票名稱（樣式表照主題）。
"""
from __future__ import annotations

import os

from PySide6.QtCore import QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QGraphicsVideoItem
from PySide6.QtWidgets import (QDialog, QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel, QPushButton, QSlider,
                               QVBoxLayout)

from subtitle import assemble as assemble_mod
from subtitle import mediabin


def _clock(ms):
    tenths = int(round(max(ms, 0) / 100))
    minutes, rest = divmod(tenths, 600)
    return f"{minutes:02d}:{rest // 10:02d}.{rest % 10}"


class SourceMonitor(QDialog):
    """一次看一個素材；換素材用 load()。關掉只是藏起來（播放停掉）。"""

    def __init__(self, player_panel, parent=None):
        super().__init__(parent)
        self.player_panel = player_panel
        self.setWindowTitle("來源監看")
        self.setModal(False)
        self.resize(560, 420)
        self.path = ""
        self.length = 0.0
        self.has_video = self.has_audio = False
        self.mark_in = self.mark_out = None

        self.scene = QGraphicsScene(self)
        self.video_item = QGraphicsVideoItem()
        self.scene.addItem(self.video_item)
        self.view = QGraphicsView(self.scene)
        self.view.setObjectName("sourceView")
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setMinimumHeight(180)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video_item)
        self.video_item.nativeSizeChanged.connect(lambda _s: self._fit())

        self.name_label = QLabel("")
        self.name_label.setProperty("secondary", True)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 0)
        self.time_label = QLabel("00:00.0 / 00:00.0")
        self.play_btn = QPushButton("播放")
        self.play_btn.setToolTip("播放／暫停（Space）")
        self.in_btn = QPushButton("入點")
        self.in_btn.setToolTip("在目前位置標入點（I）")
        self.out_btn = QPushButton("出點")
        self.out_btn.setToolTip("在目前位置標出點（O）")
        self.clear_btn = QPushButton("清掉")
        self.clear_btn.setToolTip("清掉入出點＝用整段（Alt+X）")
        self.range_label = QLabel("")
        self.overlay_btn = QPushButton("放到畫面軌")
        self.music_btn = QPushButton("放到音樂軌")

        controls = QHBoxLayout()
        controls.setSpacing(8)
        for w in (self.play_btn, self.time_label):
            controls.addWidget(w)
        controls.addStretch(1)
        for w in (self.in_btn, self.out_btn, self.clear_btn):
            controls.addWidget(w)
        place = QHBoxLayout()
        place.setSpacing(8)
        place.addWidget(self.range_label, 1)
        place.addWidget(self.overlay_btn)
        place.addWidget(self.music_btn)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        layout.addWidget(self.name_label)
        layout.addWidget(self.view, 1)
        layout.addWidget(self.slider)
        layout.addLayout(controls)
        layout.addLayout(place)

        self.player.durationChanged.connect(self._on_duration)
        self.player.mediaStatusChanged.connect(self._on_media_status)
        self.player.positionChanged.connect(self._on_position)
        self.player.playbackStateChanged.connect(lambda _s: self._update_play())
        self.slider.sliderMoved.connect(self.player.setPosition)
        self.play_btn.clicked.connect(lambda _c=False: self.toggle_play())
        self.in_btn.clicked.connect(lambda _c=False: self.set_mark("in"))
        self.out_btn.clicked.connect(lambda _c=False: self.set_mark("out"))
        self.clear_btn.clicked.connect(lambda _c=False: self.clear_marks())
        self.overlay_btn.clicked.connect(lambda _c=False: self.place("overlays"))
        self.music_btn.clicked.connect(lambda _c=False: self.place("music"))
        for key, slot in (("Space", self.toggle_play), ("I", lambda: self.set_mark("in")),
                          ("O", lambda: self.set_mark("out")), ("Alt+X", self.clear_marks)):
            QShortcut(QKeySequence(key), self, activated=slot, context=Qt.WidgetWithChildrenShortcut)
        self._refresh()

    # ---- 對外 ----------------------------------------------------------

    def load(self, path):
        """換一個素材看。回傳是否開得起來（讀不出畫面也讀不出聲音、圖片：講原因、不開）。"""
        path = os.path.abspath(path)
        if mediabin.kind_of(path) not in ("video", "audio"):
            self.player_panel._show_track_error(f"{os.path.basename(path)} 不是影片或聲音：圖片直接〔加到播放頭〕")
            return False
        try:
            info = assemble_mod.probe_media(path)
            length = float(assemble_mod.probe_seconds(path) or 0.0)
        except (assemble_mod.AssembleError, OSError) as exc:
            self.player_panel._show_track_error(str(exc))
            return False
        self.player.stop()
        self.path, self.length = path, length
        self.has_video, self.has_audio = bool(info["video"]), bool(info["audio"])
        self.mark_in = self.mark_out = None
        self.name_label.setText(os.path.basename(path))
        self.setWindowTitle(f"來源監看：{os.path.basename(path)}")
        self.player.setSource(QUrl.fromLocalFile(path))
        self._refresh()
        return True

    def position(self):
        return self.player.position() / 1000.0

    def seek(self, seconds):
        self.player.setPosition(int(round(seconds * 1000)))

    def toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        elif self.path:
            self.player.play()

    def set_mark(self, which):
        """I／O：在目前位置標入點或出點（標到另一邊的外面：另一邊清掉，不會變成負的範圍）。"""
        if not self.path:
            return
        t = round(self.position(), 3)
        if which == "in":
            self.mark_in = t
            if self.mark_out is not None and self.mark_out <= t:
                self.mark_out = None
        else:
            self.mark_out = t
            if self.mark_in is not None and self.mark_in >= t:
                self.mark_in = None
        self._refresh()

    def clear_marks(self):
        self.mark_in = self.mark_out = None
        self._refresh()

    def span(self):
        return mediabin.source_range(self.mark_in, self.mark_out, self.length)

    def place(self, kind):
        """把入點到出點那一段放到主片的播放頭（kind："overlays"／"music"）。回傳是否放上去。"""
        span = self.span()
        if not self.path or span is None or not self._can(kind):
            return False
        at = self.player_panel.player.position() / 1000.0
        if not self.player_panel.add_track(kind, self.path, at=at, span=span):
            return False
        track = "畫面軌" if kind == "overlays" else "音樂軌"
        self.player_panel.window().statusBar().showMessage(
            f"{os.path.basename(self.path)} 的 {span[1] - span[0]:.1f} 秒放到{track}的 {_clock(at * 1000)}（Ctrl+Z 復原）",
            5000)
        return True

    # ---- 內部 ----------------------------------------------------------

    def _can(self, kind):
        return self.has_video if kind == "overlays" else self.has_audio

    def _fit(self):
        size = self.video_item.nativeSize()
        if size.isValid() and not size.isEmpty():
            self.video_item.setSize(size)
            self.scene.setSceneRect(QRectF(0, 0, size.width(), size.height()))
            self.view.fitInView(self.video_item, Qt.KeepAspectRatio)

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._fit()

    def closeEvent(self, event):  # noqa: N802
        self.player.pause()
        super().closeEvent(event)

    def _on_media_status(self, status):
        # 跟主片的播放器一樣：剛載入是「停止」，停止狀態下跳轉不出畫格（一片黑）。載入好就進「暫停」，
        # 第一格出現、之後拖進度條也看得到畫面。不在訊號裡直接暫停（setSource 還沒返回），排到下一輪。
        if (status == QMediaPlayer.MediaStatus.LoadedMedia
                and self.player.playbackState() == QMediaPlayer.PlaybackState.StoppedState):
            QTimer.singleShot(0, self._pause_if_stopped)

    def _pause_if_stopped(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.StoppedState and self.path:
            self.player.pause()

    def _on_duration(self, ms):
        self.slider.setRange(0, max(int(ms), 0))
        if ms > 0:
            self.length = ms / 1000.0
        self._refresh()

    def _on_position(self, ms):
        if not self.slider.isSliderDown():
            self.slider.setValue(int(ms))
        self.time_label.setText(f"{_clock(ms)} / {_clock(self.length * 1000)}")

    def _update_play(self):
        playing = self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        self.play_btn.setText("暫停" if playing else "播放")

    def _refresh(self):
        has = bool(self.path)
        for w in (self.play_btn, self.in_btn, self.out_btn, self.slider):
            w.setEnabled(has)
        self.clear_btn.setEnabled(has and (self.mark_in is not None or self.mark_out is not None))
        self.range_label.setText(mediabin.range_label(self.mark_in, self.mark_out, self.length) if has
                                 else "在素材庫選一個影片或聲音按〔看素材〕")
        ok = has and self.span() is not None
        self.overlay_btn.setEnabled(ok and self.has_video)
        self.music_btn.setEnabled(ok and self.has_audio)
        self.overlay_btn.setToolTip("入點到出點那一段疊在主片的播放頭（Ctrl+Z 復原）" if self.has_video or not has
                                    else "這個檔沒有畫面，不能放畫面軌")
        self.music_btn.setToolTip("入點到出點那一段放到音樂軌的播放頭（Ctrl+Z 復原）" if self.has_audio or not has
                                  else "這個檔沒有聲音，不能放音樂軌")
        self.time_label.setText(f"{_clock(self.player.position())} / {_clock(self.length * 1000)}")
        self._update_play()

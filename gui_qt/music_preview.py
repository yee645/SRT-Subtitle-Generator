# -*- coding: utf-8 -*-
"""
E-33h2：剪輯器預覽時放音樂軌（規則在 `subtitle/musicpreview.py`）。

每段聽得到的音樂一個播放器（QMediaPlayer＋QAudioOutput），跟著主片同步：
主片在播才放；位置照 `musicpreview.music_at` 算，差超過 RESYNC_SEC 才重新跳（每一刻都跳會斷音）；
音量照音量、關鍵影格與淡入淡出；音樂軌靜音（軌道標頭的喇叭）或段落已經放完就停。
講話時自動壓低音樂（閃避）預覽不模擬，只有輸出有。
"""
from __future__ import annotations

import os

from PySide6.QtCore import QObject, QUrl
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

from subtitle import musicpreview


class _Voice:
    """一段音樂的播放器。"""

    def __init__(self, parent, path):
        self.path = path
        self.player = QMediaPlayer(parent)
        self.audio = QAudioOutput(parent)
        self.player.setAudioOutput(self.audio)
        self.player.setSource(QUrl.fromLocalFile(path))

    def ready(self):
        """檔案讀好了才對時（還在讀的時候位置一直是 0，每一刻都跳會一直重來）。"""
        return self.player.mediaStatus() in (QMediaPlayer.MediaStatus.LoadedMedia,
                                             QMediaPlayer.MediaStatus.BufferingMedia,
                                             QMediaPlayer.MediaStatus.BufferedMedia)

    def close(self):
        self.player.stop()
        self.player.setSource(QUrl())
        self.player.deleteLater()
        self.audio.deleteLater()


class MusicPreview(QObject):
    """跟著 PlayerPanel 的主片播放器放音樂軌。sync() 在位置、播放狀態、素材軌、軌道開關改變時叫。"""

    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.voices = {}   # 音樂軌第幾段 → _Voice
        self.lengths = {}  # 檔案路徑 → 秒數（播放器讀到片長後記下來，循環整個檔案時用）
        panel.player.positionChanged.connect(lambda ms: self.sync(ms))
        panel.player.playbackStateChanged.connect(lambda _state: self.sync())

    def playing(self):
        return self.panel.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    def wanted(self, ms=None):
        """主片第 ms 毫秒（省略＝現在）該放哪幾段：`musicpreview.music_at` 的結果。主片沒在播是空的。"""
        p = self.panel
        if not self.playing() or not p.media_path:
            return []
        ms = p.player.position() if ms is None else ms
        return musicpreview.music_at(p.tracks.get("music", []), ms / 1000.0, p.media_duration(), self.lengths,
                                     muted="music" in p.tracks_off)

    def sync(self, ms=None):
        want = {x["index"]: x for x in self.wanted(ms)
                if x["path"] and os.path.exists(x["path"])}
        for index in list(self.voices):
            entry = want.get(index)
            if entry is None or entry["path"] != self.voices[index].path:
                self.voices.pop(index).close()
        for index, entry in want.items():
            voice = self.voices.get(index)
            if voice is None:
                voice = self.voices[index] = _Voice(self, entry["path"])
                voice.player.durationChanged.connect(
                    lambda d, _p=entry["path"]: d > 0 and self.lengths.__setitem__(_p, d / 1000.0))
                voice.player.setPosition(int(round(entry["offset"] * 1000)))
            elif voice.ready() and musicpreview.needs_resync(voice.player.position() / 1000.0, entry["offset"]):
                voice.player.setPosition(int(round(entry["offset"] * 1000)))
            voice.audio.setVolume(entry["volume"])
            if voice.player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                voice.player.play()

    def stop(self):
        """全部停掉（換影片、關視窗）。"""
        for index in list(self.voices):
            self.voices.pop(index).close()

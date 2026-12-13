# -*- coding: utf-8 -*-
"""
剪輯器 E-19b2：在背景聽整支片的聲音找靜音（`subtitle/silencecut.detect`），結果記在快取裡。

快取的鍵是（影片路徑, 靜音門檻 dB）：同一支片、同一個門檻只聽一次；改「最短停頓秒數」不必重聽
（silencecut 一律用最短可設的秒數偵測，再由 cut_plan 篩選）。同時只聽一支，換片或換門檻時舊的結果
晚到就只存進快取、不叫畫面重算。

`DETECT` 可以換掉（測試用假的偵測，不必等 ffmpeg）。
"""
import threading

from PySide6.QtCore import QObject, Signal

from subtitle import silencecut

DETECT = silencecut.detect
FAILED = "failed"  # 快取裡的值：聽不到（沒有 ffmpeg、沒有聲音軌、ffmpeg 失敗）


class SilenceWorker(QObject):
    """lookup() 有結果就回傳；沒有就在背景開始聽、回傳 None，聽完送 done（主執行緒收到）。"""

    done = Signal(object)  # 快取的鍵

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cache = {}
        self.running = None  # 正在聽的鍵
        self.done.connect(self._finish)

    @staticmethod
    def key(media_path, settings):
        return (str(media_path or ""), float(settings["noise_db"]))

    def lookup(self, media_path, settings, duration=None):
        """
        回傳 (狀態, 靜音清單)：("ready", [...])、("failed", None)、("pending", None)。
        沒有片子回傳 ("failed", None)。還沒聽過就開始聽（同時只聽一支）。
        """
        if not media_path:
            return FAILED, None
        key = self.key(media_path, settings)
        if key in self.cache:
            value = self.cache[key]
            return (FAILED, None) if value == FAILED else ("ready", value)
        if self.running is None:
            self.running = key
            threading.Thread(target=self._run, args=(key, media_path, dict(settings), duration), daemon=True).start()
        return "pending", None

    def _run(self, key, media_path, settings, duration):
        try:
            found = DETECT(media_path, settings, duration=duration)
        except Exception:  # noqa: BLE001 —— 背景執行緒的例外一律當成聽不到，畫面寫原因
            found = None
        self.cache[key] = FAILED if found is None else found
        self.done.emit(key)

    def _finish(self, key):
        if self.running == key:
            self.running = None

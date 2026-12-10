# -*- coding: utf-8 -*-
"""
錄電腦播出的聲音（剪輯器 E-15c2a）：遊戲聲、語音聊天，跟麥克風混成一軌。

ffmpeg 沒有 WASAPI 輸入（只有 dshow，系統聲音要有「立體聲混音」裝置才錄得到，很多電腦沒有），所以用
PyAudioWPatch（Xin 2026-12-10 核准的新套件，只有 Windows；沒裝就不能勾）讀 WASAPI loopback，
再把 PCM 從本機 TCP 餵給 ffmpeg：ffmpeg 多一個輸入 `tcp://127.0.0.1:埠?listen=1`，等我們連上。

- WASAPI loopback 在沒有聲音播放時**不給資料**；ffmpeg 那邊聲音停住、畫面照走，接起來會不同步。
  所以 `Feeder` 照牆上時鐘補靜音：落後超過 `MAX_LAG` 秒就補零。
- 有麥克風時用 amix 混成一軌（剪輯器播放、音量觸發、轉寫都只看第一軌）。

只放資料與純計算＋一條背景執行緒（零 GUI 依賴、不 import config）；讀聲音的那一層可以換掉（測試用）。
"""
import socket
import threading
import time

SAMPLE_WIDTH = 2              # s16le
DEFAULT_RATE = 48000
DEFAULT_CHANNELS = 2
CHUNK_SECONDS = 0.02          # 每次看一下有沒有新的聲音
MAX_LAG = 0.1                 # 落後牆上時鐘超過這麼多秒就補靜音
LISTEN_TIMEOUT_MS = 8000      # ffmpeg 等我們連上最多這麼久（連不上就結束，不會一直卡住）
PACKAGE = "pyaudiowpatch"
INSTALL_HINT = "要錄電腦的聲音，請先安裝 PyAudioWPatch（只有 Windows）：pip install PyAudioWPatch"


def available(importer=None):
    """裝了 PyAudioWPatch 嗎（只有 Windows 有）。importer 測試可以換。"""
    try:
        (importer or __import__)(PACKAGE)
    except Exception:  # noqa: BLE001 —— 沒裝、或裝壞了都當沒有
        return False
    return True


def stream_format(device):
    """loopback 裝置資訊 → (取樣率, 聲道數)；讀不到的用預設。聲道限 1～8。"""
    device = device if isinstance(device, dict) else {}
    rate = device.get("defaultSampleRate")
    rate = int(rate) if isinstance(rate, (int, float)) and not isinstance(rate, bool) and 8000 <= rate <= 384000 \
        else DEFAULT_RATE
    ch = device.get("maxInputChannels")
    ch = int(ch) if isinstance(ch, int) and not isinstance(ch, bool) and 1 <= ch <= 8 else DEFAULT_CHANNELS
    return rate, ch


def input_args(rate, channels, port):
    """ffmpeg 多的那一個輸入：本機 TCP 上的原始 PCM。"""
    return ["-f", "s16le", "-ar", str(int(rate)), "-ac", str(int(channels)), "-thread_queue_size", "1024",
            "-i", f"tcp://127.0.0.1:{int(port)}?listen=1&listen_timeout={LISTEN_TIMEOUT_MS}"]


def audio_plan(mic, system_index):
    """
    錄哪些聲音 → (filter_complex 要加的字串, -map 的參數)。mic：麥克風輸入的編號或 None；
    system_index：電腦聲音輸入的編號或 None。兩個都有就混成一軌 [aout]。
    """
    if mic is not None and system_index is not None:
        return f";[{mic}:a][{system_index}:a]amix=inputs=2:duration=longest:normalize=0[aout]", ["-map", "[aout]"]
    if mic is not None:
        return "", ["-map", f"{mic}:a"]
    if system_index is not None:
        return "", ["-map", f"{system_index}:a"]
    return "", []


def free_port():
    """找一個沒人用的本機埠（給 ffmpeg 聽）。"""
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
    finally:
        s.close()


class Feeder:
    """
    背景執行緒：連上 ffmpeg 聽的本機埠，把 loopback 的聲音一直餵過去；沒聲音時照時鐘補靜音。
    stream 要有 get_read_available() 與 read(frames)（PyAudio 的串流就是）；clock 測試可換。
    """

    def __init__(self, stream, rate, channels, clock=time.monotonic, sleep=time.sleep):
        self.stream = stream
        self.rate = int(rate)
        self.channels = int(channels)
        self.clock = clock
        self.sleep = sleep
        self.sent_frames = 0
        self.padded_frames = 0
        self.error = ""
        self._stop = threading.Event()
        self._thread = None
        self._sock = None

    @property
    def frame_bytes(self):
        return SAMPLE_WIDTH * self.channels

    def connect(self, port, timeout=LISTEN_TIMEOUT_MS / 1000.0):
        """ffmpeg 開好要一下子：一直試到連上或逾時。回傳 True／False。"""
        deadline = self.clock() + timeout
        while not self._stop.is_set():
            try:
                self._sock = socket.create_connection(("127.0.0.1", int(port)), timeout=2)
                return True
            except OSError:
                if self.clock() >= deadline:
                    self.error = "連不上錄影的 ffmpeg（電腦的聲音沒錄到）"
                    return False
                self.sleep(0.05)
        return False

    def step(self, started):
        """
        餵一次：有新的聲音就讀出來送；沒有、而且落後時鐘超過 MAX_LAG 就補靜音到跟上。回傳送了幾格。
        """
        avail = self.stream.get_read_available()
        data = b""
        if avail > 0:
            data = self.stream.read(avail)
            data = data[: len(data) - len(data) % self.frame_bytes]
        else:
            owed = int((self.clock() - started) * self.rate) - self.sent_frames
            if owed > int(MAX_LAG * self.rate):
                data = bytes(owed * self.frame_bytes)
                self.padded_frames += owed
        if data:
            self._sock.sendall(data)
            self.sent_frames += len(data) // self.frame_bytes
        return len(data) // self.frame_bytes

    def run(self, port):
        if not self.connect(port):
            return
        started = self.clock()
        try:
            while not self._stop.is_set():
                if not self.step(started):
                    self.sleep(CHUNK_SECONDS)
        except OSError as exc:  # ffmpeg 結束、連線斷了：停
            if not self._stop.is_set():
                self.error = f"電腦的聲音斷了（{exc}）"
        finally:
            self._close()

    def start(self, port):
        self._thread = threading.Thread(target=self.run, args=(port,), daemon=True)
        self._thread.start()

    def stop(self, wait=2.0):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(wait)
        self._close()

    def _close(self):
        sock, self._sock = self._sock, None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass


def open_loopback():
    """
    Windows：打開預設喇叭的 loopback 串流。回傳 (pyaudio 物件, 串流, 取樣率, 聲道數)；
    沒裝套件或打不開丟 RuntimeError（訊息是給使用者看的中文）。
    """
    try:
        import pyaudiowpatch as pyaudio  # noqa: PLC0415 — 只有 Windows、而且是選用的
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(INSTALL_HINT) from exc
    pa = pyaudio.PyAudio()
    try:
        device = pa.get_default_wasapi_loopback()
        rate, channels = stream_format(device)
        stream = pa.open(format=pyaudio.paInt16, channels=channels, rate=rate, input=True,
                         input_device_index=device["index"], frames_per_buffer=int(rate * CHUNK_SECONDS))
    except Exception as exc:  # noqa: BLE001
        pa.terminate()
        raise RuntimeError(f"打不開電腦聲音（WASAPI loopback）：{exc}") from exc
    return pa, stream, rate, channels

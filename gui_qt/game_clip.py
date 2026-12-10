# -*- coding: utf-8 -*-
"""
遊戲錄影（剪輯器 E-15a2）：檔案 →〔遊戲錄影…〕。

開著錄影時一直在背景錄最近幾十秒（循環緩衝，見 `subtitle/gameclip.py`）；按熱鍵（預設 Ctrl+Alt+F10，玩遊戲時
也有效）或對話框裡的〔存剛剛 N 秒〕，等目前那一小段寫完就把剛剛 N 秒無損接成一支 mp4，放進全域素材庫的
「遊戲精彩」分類。熱鍵連按：等的那幾秒裡再按一下＝同一支片段往後延長（不會存出好幾支重複的）。

- 錄的是畫面＋（選了的話）麥克風；只在這台電腦錄、存，不送任何東西出去。
- 只有 Windows 能錄（gfxcapture／ddagrab 是 Windows 的擷取）；其他系統對話框照開、講原因、〔開始錄影〕不能按。
  **開發環境沒有 Windows 螢幕：真的擷取與顯示卡編碼器沒有實測**；測試把 `COMMAND_FOR` 換成 lavfi 假畫面，
  其餘（QProcess 開關、熱鍵、等一段、接片段、進素材庫）走的是真的那一條。
- E-15b1：遊戲清單（內建常見的＋錄過的，`subtitle/gamewatch.py`）可以直接選；勾〔遊戲在前景就自動開始錄〕之後
  每 2 秒看一次前景程式，清單上的遊戲在前景就自動開始錄，自動開始的錄影在遊戲離開前景超過一分鐘後自動停
  （自己按開始的不自動停）。前景偵測只在 Windows 有；測試換 `FOREGROUND`、`CLOCK`。
- E-15c1：〔聲音突然變大就自動存〕＋敏感度＋每場上限：錄影中每秒看一次新寫完的小段，量音量餵給
  `gameloud.LoudTrigger`，觸發＝跟按熱鍵一樣存剛剛那段（`LOUD_COMPUTE` 測試可換）。
- E-15e2：勾〔有人笑就存〕＝每一小段寫完就用本機小模型聽有沒有笑聲（`gamelaugh`）；模型第一次用才下載
  （確切網址、sha256 對得上才用），推論套件與模型都沒有就講原因、勾不起來。
- E-15h2：再勾〔畫面也要很激烈〕＝同一小段也量畫面（`gamevisual`），聲音與畫面幾秒內都觸發才存
  （`gamevisual.Vote` 管冷卻與上限；`VISUAL_COMPUTE` 測試可換）。
- E-15f2：〔遊戲事件自動存（CS2／Dota 2）〕：錄影中在 127.0.0.1 開一個小伺服器（`GameEventServer`），收遊戲
  Game State Integration 推來的狀態（驗證碼不對的丟掉），`gamestate.EventTracker` 找出擊殺／多殺／勝利就存剛剛
  那段（標籤「遊戲事件」）。〔裝到遊戲…〕把設定檔寫進遊戲資料夾（`INSTALL_DIR` 測試可換）。
- E-15i2：〔做成精彩合輯〕旁的〔照興奮程度排〕：背景用本機 Whisper 轉寫每支片段（`HighlightScorer`，
  `TRANSCRIBE` 測試可換），`gamewords` 找興奮詞算分數，分數高的排前面。
- E-15c2b：〔錄電腦播出的聲音〕：錄影時打開 WASAPI loopback（`sysaudio`，要裝 PyAudioWPatch），
  `Feeder` 從本機 TCP 餵給 ffmpeg，跟麥克風混成一軌。第一次勾先提醒會錄到語音聊天裡別人的聲音。
  打不開就照樣錄（沒有電腦的聲音），狀態講原因。`SYSAUDIO_AVAILABLE`、`OPEN_LOOPBACK` 測試可換。
- 熱鍵用 `hotkey_qt.QtHotkey`，Windows 上註冊用另一個編號（`HOTKEY_ID`），不跟框選翻譯的熱鍵打架。
"""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import time
import datetime

from PySide6.QtCore import QObject, QProcess, QRectF, Qt, QTimer, Signal
from PySide6.QtNetwork import QHostAddress, QTcpServer
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QMenu, QMessageBox, QSystemTrayIcon, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox,
    QVBoxLayout,
)

from subtitle import autostart
from subtitle import designtokens
from subtitle import ffmpeg_setup
from subtitle import gameclip as gc
from subtitle import gamelaugh as glh
from subtitle import gameloud as gl
from subtitle import gamestate as gs
from subtitle import gamevisual as gv
from subtitle import gamewords as gwd
from subtitle import sysaudio as sa
from subtitle import gamewatch as gw
from subtitle import hotkey as hk

CONFIG_KEY = "game_clip"
HOTKEY_ID = 2                   # 框選翻譯的熱鍵用 1
FORCE_AVAILABLE = False         # 測試在 Linux 上也讓〔開始錄影〕能按
COMMAND_FOR = None              # 測試換成 (settings, folder) -> 命令；None＝真的錄（gameclip.record_command）
FOREGROUND = None               # 測試換成 () -> 執行檔名；None＝gamewatch.foreground_exe
CLOCK = time.monotonic          # 測試換成假時鐘（自動停要等一分鐘）
PICK_TEXT = "從清單選…"
LOUD_COMPUTE = None             # 測試可以換掉量音量的函式；None＝gameloud 預設（ffmpeg）
LOUD_POLL_MS = 1000
VISUAL_COMPUTE = None           # 測試換成 (path, start) -> [(時間, 動態, 閃光, 切畫面)]；None＝gamevisual（ffmpeg）
NO_MIC_LOUD = "（沒選麥克風：「聲音突然變大就自動存」聽不到聲音，不會動）"             # 多久看一次有沒有新寫完的小段
SYSAUDIO_AVAILABLE = None       # 測試換成 True／False；None＝看有沒有裝 PyAudioWPatch
OPEN_LOOPBACK = None            # 測試換成 () -> (pa, stream, 取樣率, 聲道)；None＝sysaudio.open_loopback
SYSTEM_AUDIO_WARNING = ("會錄到電腦播出的所有聲音：遊戲、音樂，還有語音聊天（Discord 等）裡別人的聲音。"
                        "片段要分享出去前，記得確認別人同意。")
LAUGH_AVAILABLE = None          # 測試換成 True／False；None＝看有沒有裝 onnxruntime
LAUGH_MODEL = None              # 測試換成假的模型來源；None＝gamelaugh.MODEL
LAUGH_FETCH = None              # 測試換成 (網址, 存到哪, progress) 假下載；None＝真的下載
LAUGH_INFER = None              # 測試換成 (模型檔) -> infer(波形)；None＝gamelaugh.onnx_infer
LAUGH_RUN = None                # 測試換成 (命令) -> (結束碼, 位元組)；None＝真的跑 ffmpeg
MODEL_DIR = ""                  # 測試換成暫存資料夾；空的＝使用者資料夾底下的 models
TRANSCRIBE = None               # 測試換成 (path, config) -> 逐字稿；None＝transcriber.transcribe（只走本機）
INSTALL_DIR = None              # 測試換成 () -> 遊戲資料夾；None＝問使用者
RUN_KEY = None                  # 測試換成假的 Run 機碼；None＝Windows 的（autostart.WindowsRunKey）
TRAY_STATES = {"recording": ("danger", "遊戲錄影：錄影中"), "watching": ("accent", "遊戲錄影：等遊戲出現"),
               "idle": ("text.muted", "遊戲錄影：沒在錄")}
HIDDEN_NOTE = "剪輯器縮到系統匣了，遊戲錄影照常。要結束程式：在系統匣的圖示按右鍵 →〔結束程式〕。"
BUFFER_ROOT = ""                # 測試換成暫存資料夾；空的＝系統暫存資料夾底下
NO_MIC = "不錄聲音"
UNAVAILABLE_TEXT = "遊戲錄影只能在 Windows 上用（要擷取遊戲畫面）。"
PRIVACY_NOTE = "只在這台電腦錄、存，不會上傳。錄影中背景會一直佔一點顯示卡；不用時按〔停止錄影〕。"
STATES = {"idle": "沒在錄", "recording": "錄影中", "saving": "存片段中…"}


def available():
    return FORCE_AVAILABLE or sys.platform == "win32"


def system_audio_available():
    return sa.available() if SYSAUDIO_AVAILABLE is None else bool(SYSAUDIO_AVAILABLE)


def laugh_model():
    return LAUGH_MODEL or glh.MODEL


def model_dir():
    return MODEL_DIR or os.path.join(ffmpeg_setup._user_data_dir(), "models")  # noqa: SLF001 —— 同一個使用者資料夾


def laugh_available():
    return glh.available() if LAUGH_AVAILABLE is None else bool(LAUGH_AVAILABLE)


def laugh_problem():
    """不能開〔有人笑就存〕的原因（給人看）；能開回傳空字串。"""
    if not laugh_available():
        return glh.INSTALL_HINT
    model = laugh_model()
    if not model.get("url") or not model.get("sha256"):
        return glh.NOT_CONFIGURED
    return ""


def model_host():
    return urllib.parse.urlsplit(laugh_model().get("url", "")).hostname or ""


def ffmpeg_path():
    return shutil.which("ffmpeg") or "ffmpeg"


def _run(cmd):
    """跑一次 ffmpeg（列編碼器、試壓、接片段）：回傳 (returncode, stdout＋stderr)；Windows 上不跳黑窗。"""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=flags, timeout=120)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def buffer_root():
    return BUFFER_ROOT or os.path.join(tempfile.gettempdir(), "srt_gameclip")


class HighlightScorer(QObject):
    """
    E-15i2：背景執行緒轉寫每支片段（一定走本機 Whisper：`gamewords.local_config`），算興奮詞分數。
    finished(場次標籤, {路徑: (分數或 None, [找到的詞])})；轉寫失敗的那支分數是 None（排序當 0）。
    """

    progress = Signal(str)
    finished = Signal(str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.busy = False

    def start(self, tag, paths, config):
        if self.busy:
            return False
        self.busy = True
        threading.Thread(target=self._run, args=(tag, list(paths), gwd.local_config(config)), daemon=True).start()
        return True

    def _run(self, tag, paths, config):
        results = {}
        for n, path in enumerate(paths, 1):
            self.progress.emit(f"正在聽第 {n}／{len(paths)} 支片段找興奮詞（本機轉寫）…")
            try:
                if TRANSCRIBE is not None:
                    words = TRANSCRIBE(path, config)
                else:
                    from subtitle import transcriber  # noqa: PLC0415 — 用到才載入（whisper 很大）
                    words = transcriber.transcribe(path, config)
                score, hits = gwd.score(words)
                results[path] = (score, [h[1] for h in hits])
            except Exception:  # noqa: BLE001 —— 轉寫不了（沒裝 whisper、沒有聲音軌）就當沒分數
                results[path] = (None, [])
        self.busy = False
        self.finished.emit(tag, results)


class LaughDownloader(QObject):
    """E-15e2：背景執行緒下載笑聲模型（gamelaugh.download：確切網址、雜湊對才用）。finished(路徑, 錯誤)。"""

    progress = Signal(str)
    finished = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.busy = False

    def start(self):
        if self.busy:
            return False
        self.busy = True
        threading.Thread(target=self._run, daemon=True).start()
        return True

    def _run(self):
        def tell(frac):
            self.progress.emit(f"正在下載笑聲辨識模型…{int(frac * 100)}%")
        try:
            path, error = glh.download(model_dir(), laugh_model(), fetch=LAUGH_FETCH, progress=tell), ""
        except glh.LaughError as exc:
            path, error = "", str(exc)
        self.busy = False
        self.finished.emit(path, error)


class GameEventServer(QObject):
    """
    E-15f2：收遊戲 Game State Integration 推來的狀態。只聽 127.0.0.1；每個連線收完一個 POST 就回應、關掉。
    驗證碼對的才發 stateReceived；壞的請求回 400、驗證碼不對回 403。
    """

    stateReceived = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.server = None
        self.token = ""
        self._buffers = {}

    @property
    def listening(self):
        return self.server is not None and self.server.isListening()

    def listen(self, port, token):
        """開始聽；回傳 "" 或給使用者看的原因（埠被占用之類）。"""
        self.close()
        self.token = token
        server = QTcpServer(self)
        if not server.listen(QHostAddress(QHostAddress.LocalHost), int(port)):
            reason = server.errorString()
            server.deleteLater()
            return f"收不到遊戲事件：本機埠 {port} 開不了（{reason}）"
        server.newConnection.connect(self._accept)
        self.server = server
        return ""

    def close(self):
        if self.server is not None:
            self.server.close()
            self.server.deleteLater()
            self.server = None
        for sock in list(self._buffers):
            sock.abort()
        self._buffers = {}

    def _accept(self):
        while self.server is not None and self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            self._buffers[sock] = b""
            sock.readyRead.connect(lambda s=sock: self._read(s))
            sock.disconnected.connect(lambda s=sock: self._drop(s))

    def _drop(self, sock):
        self._buffers.pop(sock, None)
        sock.deleteLater()

    def _read(self, sock):
        if sock not in self._buffers:
            return
        self._buffers[sock] += bytes(sock.readAll())
        status, result = gs.parse_request(self._buffers[sock])
        if status == "more":
            return
        payload = gs.read_payload(result[1], self.token) if status == "ok" else None
        code = 400 if status == "bad" else 403 if payload is None else 200
        self._buffers.pop(sock, None)
        sock.write(gs.response(code))
        sock.disconnectFromHost()
        if payload is not None:
            self.stateReceived.emit(payload)


class GameClipRecorder(QObject):
    """背景錄影＋存片段。stateChanged(狀態)；clipSaved(片段路徑)；failed(給人看的原因)。"""

    stateChanged = Signal(str)
    clipSaved = Signal(str)
    failed = Signal(str)
    loudTriggered = Signal(int)   # E-15c1：音量觸發了（這一場還能自動存幾支）
    eventTriggered = Signal(str)  # E-15f2：遊戲事件觸發了（說明，例如「三殺」）
    laughTriggered = Signal(int)  # E-15e2：聽到笑聲觸發了（這一場還能自動存幾支）

    def __init__(self, parent=None, run=_run):
        super().__init__(parent)
        self.run = run
        self.state = "idle"
        self.settings = gc.normalize_settings({})
        self.process = None
        self._stopping = False
        self._triggers = []
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self._do_save)
        self.loud = None             # 音量觸發（E-15c1）：錄影中、設定開著才有
        self.visual = self.vote = None    # E-15h2：畫面活躍度與投票（勾了〔畫面也要很激烈〕才有）
        self.laugh = None            # E-15e2：笑聲觸發器（勾了〔有人笑就存〕、模型開得起來才有）
        self._infer = None
        self.laugh_error = ""
        self.session = ""            # E-15d1：這一場的標籤（開始錄的時間）
        self._kinds = []             # 這一支片段是怎麼觸發的
        self.last_info = {}
        self._seen = set()
        self._loud_timer = QTimer(self)
        self._loud_timer.setInterval(LOUD_POLL_MS)
        self._loud_timer.timeout.connect(self.loud_tick)
        self.system = None            # E-15c2b：(取樣率, 聲道, 埠)；錄影中有開電腦聲音才有
        self.system_error = ""
        self._loopback = None         # (pa, stream)
        self.feeder = None
        self.events = GameEventServer(self)   # E-15f2：遊戲事件
        self.events.stateReceived.connect(self.on_game_state)
        self.tracker = gs.EventTracker()
        self.events_error = ""
        self.buffer = os.path.join(buffer_root(), "buffer")
        self.staging = os.path.join(buffer_root(), "clips")

    def _set(self, state):
        if state != self.state:
            self.state = state
            self.stateChanged.emit(state)

    @property
    def recording(self):
        return self.state in ("recording", "saving")

    def command(self, settings, encoder):
        if COMMAND_FOR is not None:
            return COMMAND_FOR(settings, self.buffer)
        return gc.record_command(ffmpeg_path(), settings, encoder, self.buffer, system=self.system)

    # ---- 電腦的聲音（E-15c2b）----
    def _open_system(self):
        """設定開著就打開 loopback、找埠；打不開不擋錄影，原因放 system_error。"""
        self.system, self.system_error, self._loopback = None, "", None
        if not self.settings["system_audio"]:
            return
        if not system_audio_available():
            self.system_error = sa.INSTALL_HINT
            return
        try:
            pa, stream, rate, channels = (OPEN_LOOPBACK or sa.open_loopback)()
        except RuntimeError as exc:
            self.system_error = str(exc)
            return
        self._loopback = (pa, stream)
        self.system = (rate, channels, sa.free_port())

    def _start_feeder(self):
        if self.system is None:
            return
        rate, channels, port = self.system
        self.feeder = sa.Feeder(self._loopback[1], rate, channels)
        self.feeder.start(port)

    def _close_system(self):
        feeder, self.feeder = self.feeder, None
        if feeder is not None:
            feeder.stop()
        loopback, self._loopback = self._loopback, None
        if loopback is not None:
            pa, stream = loopback
            for close in (getattr(stream, "stop_stream", None), getattr(stream, "close", None),
                          getattr(pa, "terminate", None)):
                try:
                    if close is not None:
                        close()
                except Exception:  # noqa: BLE001 —— 收尾失敗不影響錄好的片段
                    pass
        self.system = None

    def start(self, settings, encoder):
        """開始背景錄；回傳 True／False（不行時已經發 failed 講原因）。"""
        if self.recording:
            return True
        self.settings = gc.normalize_settings(settings)
        self._open_system()
        try:
            cmd = self.command(self.settings, encoder)
            os.makedirs(self.buffer, exist_ok=True)
            gc.clear_buffer(self.buffer)
        except (gc.GameClipError, OSError) as exc:
            self._close_system()
            self.failed.emit(str(exc))
            return False
        self._stopping = False
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        self.process.finished.connect(self._on_finished)
        self.process.errorOccurred.connect(self._on_error)
        self.process.start(cmd[0], cmd[1:])
        if not self.process.waitForStarted(5000):
            self._close_system()
            return False  # _on_error 已經講了
        self._start_feeder()
        self._start_loud()
        self.session = gc.session_tag(datetime.datetime.now())
        self._kinds = []
        self._set("recording")
        self._start_events()
        return True

    # ---- 遊戲事件（E-15f2）----
    def _start_events(self):
        """錄影開始時開伺服器（設定開著才開）。開不了不擋錄影：原因放 events_error，對話框接在狀態後面講。"""
        self.tracker = gs.EventTracker(self.settings["events_level"])
        self.events_error = ""
        if not self.settings["events"]:
            return
        if not self.settings["events_token"]:
            self.events_error = "收不到遊戲事件：還沒按〔裝到遊戲…〕"
            return
        self.events_error = self.events.listen(self.settings["events_port"], self.settings["events_token"])

    def on_game_state(self, payload):
        """遊戲推來一次狀態：有新的事件就存剛剛那段。回傳這次的事件。"""
        found = self.tracker.feed(payload)
        if found and self.recording:
            self.save_now("event")
            self.eventTriggered.emit("、".join(text for _kind, text in found))
        return found

    # ---- 音量觸發（E-15c1）----
    def _start_loud(self):
        self._seen = set()
        self.visual = self.vote = None
        if self.settings["loud"]:
            z = gl.SENSITIVITY_Z[self.settings["loud_level"]]
            if self.settings["loud_visual"]:
                # 投票：音量觸發器只負責「這一格大聲」，冷卻與上限交給投票（被畫面否決的不佔名額）
                self.loud = gl.LoudTrigger(z=z, cap=10 ** 9, cooldown=0.0)
                self.visual = gv.VisualTrigger()
                self.vote = gv.Vote(cooldown=gl.COOLDOWN, cap=self.settings["loud_cap"])
            else:
                self.loud = gl.LoudTrigger(z=z, cap=self.settings["loud_cap"])
        else:
            self.loud = None
        self._start_laugh()
        if self.loud is not None or self.laugh is not None:
            self._loud_timer.start()

    def _start_laugh(self):
        """勾了〔有人笑就存〕：開模型。開不了不擋錄影：原因放 laugh_error，對話框接在狀態後面講。"""
        self.laugh = self._infer = None
        self.laugh_error = ""
        if not self.settings["laugh"]:
            return
        problem = laugh_problem()
        if not problem and not glh.model_ready(model_dir(), laugh_model()):
            problem = "笑聲辨識的模型還沒下載好：在設定裡重勾一次〔有人笑就存〕"
        if problem:
            self.laugh_error = problem.rstrip("。")
            return
        try:
            self._infer = (LAUGH_INFER or glh.onnx_infer)(glh.model_path(model_dir(), laugh_model()))
        except Exception as exc:  # noqa: BLE001 —— 模型壞了、套件版本不合：不擋錄影
            self.laugh_error = f"笑聲辨識開不了（{exc}）"
            return
        self.laugh = glh.LaughTrigger(cap=self.settings["loud_cap"])

    def _stop_loud(self):
        self._loud_timer.stop()
        self.loud = self.visual = self.vote = None
        self.laugh = self._infer = None
        self.events.close()
        self._close_system()  # 停錄的地方都會叫這裡：遊戲事件也一起停

    def loud_tick(self):
        """看緩衝裡新寫完的小段（最後一段還在寫，不看），量音量、餵給觸發器；觸發了就存剛剛那段。回傳觸發幾次。"""
        if (self.loud is None and self.laugh is None) or self.process is None:
            return 0
        hits = laughs = 0
        for path, mtime, size in gc.segments(self.buffer)[:-1]:
            key = (path, mtime)
            if key in self._seen or size <= 0:
                continue
            self._seen.add(key)
            start = mtime - gc.SEGMENT_SECONDS
            if self.laugh is not None and self.laugh.feed(
                    glh.segment_laughs(ffmpeg_path(), path, start, self._infer, run=LAUGH_RUN)):
                laughs += 1
            if self.loud is None:
                continue
            levels = gl.segment_levels(path, start, compute=LOUD_COMPUTE)
            loud = self.loud.feed(levels)
            if self.vote is not None:
                cells = (VISUAL_COMPUTE(path, start) if VISUAL_COMPUTE is not None
                         else gv.segment_activity(ffmpeg_path(), path, start))
                loud = self.vote.feed(loud, self.visual.feed(cells))
            if loud:
                hits += 1
        if len(self._seen) > 200:  # 檔名循環使用：舊的記錄留著沒用
            self._seen = {k for k in self._seen if os.path.exists(k[0])}
        if hits:
            self.save_now("loud")
            self.loudTriggered.emit((self.vote or self.loud).remaining)
        if laughs:
            self.save_now("laugh")
            self.laughTriggered.emit(self.laugh.remaining)
        return hits + laughs

    def stop(self):
        """停止錄影：先請 ffmpeg 自己收尾（送 q），等不到才砍掉。等著存的片段照存。"""
        if self.process is None:
            return
        if self._save_timer.isActive():
            self._save_timer.stop()
            self._do_save()
        proc, self.process = self.process, None
        self._stopping = True
        self._stop_loud()
        if proc.state() != QProcess.NotRunning:
            proc.write(b"q")
            if not proc.waitForFinished(3000):
                proc.kill()
                proc.waitForFinished(2000)
        self._set("idle")

    def save_now(self, kind="hotkey"):
        """
        存剛剛 N 秒：等目前那一段寫完；等的時候再按＝同一支往後延長。kind＝怎麼觸發的（gameclip.TRIGGERS：熱鍵、
        聲音變大、手動存），記在片段的標籤上（E-15d1）。回傳 False＝沒在錄。
        """
        if not self.recording:
            return False
        self._triggers.append(time.monotonic())
        if kind not in self._kinds:
            self._kinds.append(kind)
        self._save_timer.start(int(gc.ready_delay() * 1000))
        self._set("saving")
        return True

    def _do_save(self):
        seconds = self._merged_seconds()
        kinds, self._kinds = self._kinds, []
        self._triggers = []
        game = self.settings.get("window_exe", "") if self.settings.get("source") == "window" else ""
        try:
            path = gc.save_clip(ffmpeg_path(), self.buffer, self.staging, datetime.datetime.now(), self.run,
                                seconds=seconds, game=game)
        except gc.GameClipError as exc:
            path = None
            message = str(exc)
        if self.process is not None:
            self._set("recording")  # 先回到錄影中，下面講存好了／失敗的那一句才不會被「錄影中」蓋掉
        if path is None:
            self.failed.emit(message)
        else:
            self.last_info = {"session": self.session, "game": game, "triggers": kinds}
            self.clipSaved.emit(path)

    def _merged_seconds(self):
        """連按的話：從第一下往前 N 秒存到最後一下（同一支，不存好幾支重複的），最多 KEEP_RANGE 的上限。"""
        keep = self.settings["keep"]
        if len(self._triggers) < 2:
            return keep
        span = self._triggers[-1] - self._triggers[0]
        return min(gc.KEEP_RANGE[1], keep + span)

    def _on_finished(self, code, _status):
        proc = self.sender()
        if self._stopping or proc is not self.process:
            return
        text = bytes(proc.readAll()).decode("utf-8", "replace").strip().splitlines()
        self.process = None
        self._save_timer.stop()
        self._stop_loud()
        self._triggers = []
        self._set("idle")
        self.failed.emit("錄影停了：" + (text[-1] if text else f"ffmpeg 結束（代碼 {code}）"))

    def _on_error(self, error):
        if error == QProcess.FailedToStart:
            self.process = None
            self._set("idle")
            self.failed.emit("開不了 ffmpeg：先到〔轉寫與金鑰〕裝好 ffmpeg 再試。")


def set_quit_on_last_window(on):
    """縮到系統匣時：最後一個視窗藏起來不能讓整個程式結束。"""
    app = QApplication.instance()
    if app is not None:
        app.setQuitOnLastWindowClosed(on)


def quit_app():
    """縮到系統匣過的剪輯器真的關掉時：Qt 不會自己結束（上面關掉了），這裡叫它結束。測試換掉。"""
    app = QApplication.instance()
    if app is not None:
        app.quit()


def boot_supported():
    """開機啟動只有 Windows 有（測試換了假的機碼也算）。"""
    return available() and (autostart.supported() or RUN_KEY is not None)


def run_key():
    return RUN_KEY if RUN_KEY is not None else autostart.WindowsRunKey()


def tray_icon(state):
    """系統匣圖示：一個圓點，錄影中紅、等遊戲時主色、沒在錄灰（工作列多半是深色，用深色主題的色票）。"""
    color = designtokens.token("dark", TRAY_STATES[state][0])
    pix = QPixmap(32, 32)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(color))
    painter.drawEllipse(QRectF(4, 4, 24, 24))
    painter.end()
    return QIcon(pix)


class GameClipTray(QObject):
    """
    E-15b2：系統匣圖示。錄影中或開著自動錄時才出現；右鍵選單：存剛剛 N 秒、開始／停止錄影、遊戲錄影設定、
    打開剪輯器、結束程式。點一下圖示＝打開剪輯器。
    """

    openEditorRequested = Signal()
    quitRequested = Signal()

    def __init__(self, dialog):
        super().__init__(dialog)
        self.dialog = dialog
        self.state = ""
        self.icon = QSystemTrayIcon(self)
        self.menu = QMenu()
        self.save_action = self.menu.addAction("存剛剛 30 秒")
        self.toggle_action = self.menu.addAction("開始錄影")
        self.menu.addSeparator()
        self.settings_action = self.menu.addAction("遊戲錄影設定…")
        self.editor_action = self.menu.addAction("打開剪輯器")
        self.menu.addSeparator()
        self.quit_action = self.menu.addAction("結束程式")
        self.icon.setContextMenu(self.menu)
        self.save_action.triggered.connect(lambda _c=False: dialog.save_now("button"))
        self.toggle_action.triggered.connect(dialog.toggle)
        self.settings_action.triggered.connect(dialog.show_settings)
        self.editor_action.triggered.connect(self.openEditorRequested.emit)
        self.quit_action.triggered.connect(self.quitRequested.emit)
        self.icon.activated.connect(self._on_activated)

    def _on_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.openEditorRequested.emit()

    def refresh(self):
        d = self.dialog
        if d.recorder.recording:
            state = "recording"
        elif d.auto_box.isChecked():
            state = "watching"
        else:
            state = "idle"
        if state != self.state:
            self.state = state
            self.icon.setIcon(tray_icon(state))
        self.icon.setToolTip(TRAY_STATES[state][1])
        self.save_action.setText(f"存剛剛 {d.settings['keep']} 秒")
        self.save_action.setEnabled(d.recorder.recording)
        self.toggle_action.setText("停止錄影" if d.recorder.recording else "開始錄影")
        self.toggle_action.setEnabled(available())
        self.icon.setVisible(available() and state != "idle")

    def visible(self):
        return self.icon.isVisible()

    def notify_hidden(self):
        if QSystemTrayIcon.supportsMessages():
            self.icon.showMessage("遊戲錄影", HIDDEN_NOTE, QSystemTrayIcon.Information, 5000)

    def hide(self):
        self.icon.hide()


class GameClipDialog(QDialog):
    """檔案 →〔遊戲錄影…〕。不擋住剪輯器（非強制回應）；關掉對話框錄影照跑，要停按〔停止錄影〕。"""

    clipSaved = Signal(str, dict)         # 片段路徑、{"session", "game", "triggers"}（E-15d1）
    settingsChanged = Signal(dict)
    sessionRequested = Signal(str)        # 〔看這一場的片段〕：場次標籤
    highlightRequested = Signal(str)      # 〔做成精彩合輯〕（E-15d2）：場次標籤

    def __init__(self, config_data, parent=None, run=_run):
        super().__init__(parent)
        self.setWindowTitle("遊戲錄影")
        self.setModal(False)
        self.config_data = config_data
        self.run = run
        self.settings = gc.normalize_settings(config_data.get(CONFIG_KEY))
        self.recorder = GameClipRecorder(self, run=run)
        self.recorder.stateChanged.connect(self._on_state)
        self.recorder.clipSaved.connect(self._on_saved)
        self.recorder.loudTriggered.connect(self._on_loud)
        self.recorder.eventTriggered.connect(self._on_event)
        self.recorder.laughTriggered.connect(self._on_laugh)
        self.recorder.failed.connect(self._on_failed)
        self._hotkey = None
        self.auto = gw.AutoRecord(self.games())
        self.watch_timer = QTimer(self)
        self.watch_timer.setInterval(int(gw.POLL_SECONDS * 1000))
        self.watch_timer.timeout.connect(self.watch_tick)

        self.source_combo = QComboBox()
        for code, name in gc.SOURCES:
            self.source_combo.addItem(name, code)
        self.exe_edit = QLineEdit()
        self.exe_edit.setPlaceholderText("例如 game.exe")
        self.exe_edit.setToolTip("遊戲的執行檔名：只錄這個程式的視窗（切到別的視窗也只錄它）")
        self.exe_btn = QPushButton("選執行檔…")
        self.game_combo = QComboBox()
        self.game_combo.setToolTip("常見遊戲與錄過的遊戲：選一個就填好執行檔名")
        self.auto_box = QCheckBox("遊戲在前景就自動開始錄（離開超過 1 分鐘自動停）")
        self.auto_box.setToolTip("每 2 秒看一次前景是不是清單上的遊戲；只在這台電腦看，不送任何東西出去")
        self.tray_box = QCheckBox("關掉剪輯器時縮到系統匣繼續（錄影中或開著自動錄的時候）")
        self.boot_box = QCheckBox("開機時自動開好遊戲錄影（縮在系統匣、遊戲在前景就錄）")
        self.boot_box.setToolTip("登入 Windows 時在背景叫起本程式，不開視窗；只寫目前使用者的開機啟動清單")
        self.loud_box = QCheckBox("聲音突然變大就自動存")
        self.loud_box.setToolTip("跟最近兩分鐘的音量比，突然大叫、爆笑就自動存剛剛那段（看麥克風那一軌，在這台電腦算）")
        self.loud_level_combo = QComboBox()
        for code, name, _z in gl.SENSITIVITY:
            self.loud_level_combo.addItem(name, code)
        self.loud_cap_spin = QSpinBox()
        self.loud_cap_spin.setRange(*gl.CAP_RANGE)
        self.loud_cap_spin.setPrefix("每場最多 ")
        self.loud_cap_spin.setSuffix(" 支")
        self.loud_visual_box = QCheckBox("畫面也要很激烈才存（減少誤觸發）")
        self.loud_visual_box.setToolTip("聲音變大的那幾秒，畫面也要動得很大、閃光或切畫面才存（只是有人講話、音樂變大就不存）")
        self.laugh_box = QCheckBox("有人笑就自動存（笑聲辨識）")
        self.laugh_box.setToolTip("每一小段錄完就用這台電腦上的小模型聽有沒有笑聲；第一次用要下載一次模型，聲音不送出去")
        self.downloader = LaughDownloader(self)
        self.events_box = QCheckBox("擊殺、勝利就自動存（CS2／Dota 2）")
        self.events_box.setToolTip("遊戲自己會把狀態推給這台電腦（只收本機、要對得上驗證碼）；要先按〔裝到遊戲…〕")
        self.events_level_combo = QComboBox()
        for code, name in gs.LEVELS:
            self.events_level_combo.addItem(name, code)
        self.install_btn = QPushButton("裝到遊戲…")
        self.install_btn.setToolTip("選 CS2 或 Dota 2 的安裝資料夾，把設定檔放進去（遊戲重開才會讀到）")
        self.monitor_spin = QSpinBox()
        self.monitor_spin.setRange(1, 16)
        self.monitor_spin.setPrefix("第 ")
        self.monitor_spin.setSuffix(" 個螢幕")
        self.fps_combo = QComboBox()
        for fps in gc.FPS_CHOICES:
            self.fps_combo.addItem(f"{fps} 格／秒", fps)
        self.keep_spin = QSpinBox()
        self.keep_spin.setRange(*gc.KEEP_RANGE)
        self.keep_spin.setSuffix(" 秒")
        self.mic_combo = QComboBox()
        self.mic_combo.addItem(NO_MIC, "")
        self.hotkey_edit = QLineEdit()
        self.hotkey_edit.setToolTip("玩遊戲時按這組鍵＝存剛剛那幾秒（例如 Ctrl+Alt+F10）")

        exe_row = QHBoxLayout()
        exe_row.addWidget(self.exe_edit, 1)
        exe_row.addWidget(self.exe_btn)
        form = QFormLayout()
        form.addRow("錄什麼", self.source_combo)
        form.addRow("遊戲", exe_row)
        self._exe_row = exe_row
        form.addRow("清單", self.game_combo)
        form.addRow("螢幕", self.monitor_spin)
        form.addRow("畫面", self.fps_combo)
        form.addRow("存剛剛", self.keep_spin)
        form.addRow("麥克風", self.mic_combo)
        self.system_box = QCheckBox("錄電腦播出的聲音（遊戲、語音聊天；跟麥克風混成一軌）")
        self.system_box.setToolTip(SYSTEM_AUDIO_WARNING)
        form.addRow("", self.system_box)
        form.addRow("熱鍵", self.hotkey_edit)
        form.addRow("", self.auto_box)
        form.addRow("", self.tray_box)
        form.addRow("", self.boot_box)
        loud_row = QHBoxLayout()
        loud_row.addWidget(self.loud_box)
        loud_row.addWidget(self.loud_level_combo)
        loud_row.addWidget(self.loud_cap_spin)
        loud_row.addStretch(1)
        form.addRow("自動存", loud_row)
        form.addRow("", self.loud_visual_box)
        form.addRow("", self.laugh_box)
        events_row = QHBoxLayout()
        events_row.addWidget(self.events_box)
        events_row.addWidget(self.events_level_combo)
        events_row.addWidget(self.install_btn)
        events_row.addStretch(1)
        form.addRow("遊戲事件", events_row)
        self._form = form

        self.start_btn = QPushButton("開始錄影")
        self.session_btn = QPushButton("看這一場的片段")
        self.session_btn.setToolTip("在素材庫（全域）找這一場存下來的片段：每支都標著場次、遊戲、怎麼觸發的")
        self.rank_box = QCheckBox("照興奮程度排")
        self.rank_box.setToolTip("做合輯前先在這台電腦轉寫每支片段的麥克風，有「笑死、OMG、太神了」這類詞的排前面（要裝本機 Whisper；聲音不送出去）")
        self.highlight_btn = QPushButton("做成精彩合輯")
        self.highlight_btn.setToolTip("把這一場存下來的片段照順序接成一支（不重新壓縮），開進剪輯器，時間軸上標出每次觸發的地方")
        self.scorer = HighlightScorer(self)   # E-15i2：照興奮程度排
        self.scorer.progress.connect(self.status_label_set)
        self.scorer.finished.connect(lambda *_a: self._update_buttons())
        self.session_tag = ""        # 最近一場的標籤（停止錄影後也留著，還看得到）
        self.session_count = 0
        self.save_btn = QPushButton()
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.note = QLabel(PRIVACY_NOTE)
        self.note.setWordWrap(True)
        self.note.setProperty("muted", True)
        buttons = QHBoxLayout()
        buttons.addWidget(self.start_btn)
        buttons.addWidget(self.save_btn)
        buttons.addWidget(self.session_btn)
        buttons.addWidget(self.highlight_btn)
        buttons.addWidget(self.rank_box)
        buttons.addStretch(1)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addLayout(buttons)
        lay.addWidget(self.status_label)
        lay.addWidget(self.note)

        self._fill()
        self.source_combo.currentIndexChanged.connect(self._on_source)
        self.exe_btn.clicked.connect(self.choose_exe)
        self.game_combo.activated.connect(self._on_game_picked)
        self.auto_box.toggled.connect(self._on_auto_toggled)
        self.tray_box.toggled.connect(self._on_tray_toggled)
        self.boot_box.toggled.connect(self._on_boot_toggled)
        self.tray = GameClipTray(self)
        self.recorder.stateChanged.connect(lambda _s: self.tray.refresh())
        self.keep_spin.valueChanged.connect(self._update_buttons)
        self.loud_box.toggled.connect(lambda _on: self._update_buttons())
        self.start_btn.clicked.connect(self.toggle)
        self.save_btn.clicked.connect(lambda _c=False: self.save_now("button"))
        self.session_btn.clicked.connect(lambda _c=False: self.show_session())
        self.install_btn.clicked.connect(lambda _c=False: self.install_to_game())
        self.rank_box.toggled.connect(self._on_rank_toggled)
        self.system_box.toggled.connect(self._on_system_toggled)
        self.laugh_box.toggled.connect(self._on_laugh_toggled)
        self.downloader.progress.connect(self.status_label_set)
        self.downloader.finished.connect(self._on_model_downloaded)
        self.highlight_btn.clicked.connect(lambda _c=False: self.make_highlight())
        self._on_source()
        self._update_buttons()
        self.tray.refresh()
        if available() and self.auto_box.isChecked():
            self.watch_timer.start()
        if not available():
            self.status_label.setText(UNAVAILABLE_TEXT)
        else:
            self.status_label.setText("還沒開始錄。按〔開始錄影〕之後玩遊戲，有精彩的就按熱鍵。")

    # ---- 設定 ----
    def _fill(self):
        s = self.settings
        self.source_combo.setCurrentIndex(max(0, self.source_combo.findData(s["source"])))
        self.exe_edit.setText(s["window_exe"])
        self.monitor_spin.setValue(s["monitor"] + 1)
        self.fps_combo.setCurrentIndex(max(0, self.fps_combo.findData(s["fps"])))
        self.keep_spin.setValue(s["keep"])
        self.set_mics([s["mic"]] if s["mic"] else [])
        self.hotkey_edit.setText(s["hotkey"])
        self.auto_box.setChecked(s["auto"])
        self.loud_box.setChecked(s["loud"])
        self.loud_level_combo.setCurrentIndex(max(0, self.loud_level_combo.findData(s["loud_level"])))
        self.loud_cap_spin.setValue(s["loud_cap"])
        self.loud_visual_box.setChecked(s["loud_visual"])
        self.rank_box.setChecked(s["highlight_rank"])
        self.system_box.setChecked(s["system_audio"])
        self.laugh_box.blockSignals(True)
        self.laugh_box.setChecked(s["laugh"])
        self.laugh_box.blockSignals(False)
        self.events_box.setChecked(s["events"])
        self.events_level_combo.setCurrentIndex(max(0, self.events_level_combo.findData(s["events_level"])))
        self.tray_box.setChecked(s["tray"])
        self.boot_box.setChecked(boot_supported() and autostart.is_enabled(run_key()))
        self.fill_games()

    # ---- 遊戲清單（E-15b1）----
    def games(self):
        return gw.all_games(self.config_data.get(gw.CONFIG_KEY) or [])

    def fill_games(self):
        games = self.games()
        self.auto.games = games
        self.game_combo.clear()
        self.game_combo.addItem(PICK_TEXT, "")
        for game in games:
            self.game_combo.addItem(gw.label(game), game["exe"])

    def _on_game_picked(self, index):
        exe = self.game_combo.itemData(index)
        if exe:
            self.exe_edit.setText(exe)
        self.game_combo.setCurrentIndex(0)

    def _remember_game(self):
        if self.settings["source"] != "window":
            return
        user, added = gw.remember(self.config_data.get(gw.CONFIG_KEY) or [], self.settings["window_exe"])
        if added:
            self.config_data[gw.CONFIG_KEY] = user
            self.fill_games()

    def _on_auto_toggled(self, on):
        self.settings["auto"] = bool(on)
        self._store()
        if on and available():
            self.watch_timer.start()
            if not self.recorder.recording:
                self.status_label.setText("等遊戲出現在前景就開始錄。")
        else:
            self.watch_timer.stop()
        self.tray.refresh()

    # ---- 系統匣與開機啟動（E-15b2）----
    def _on_tray_toggled(self, on):
        self.settings["tray"] = bool(on)
        self._store()

    def _on_boot_toggled(self, on):
        """開機啟動：寫入／刪掉目前使用者 Run 機碼裡我們那一個值。開了順便打開自動錄（開機叫起來就是為了它）。"""
        try:
            ok = autostart.set_enabled(run_key(), on, autostart.current_command())
        except autostart.AutostartError as exc:
            ok, why = False, str(exc)
        else:
            why = ""
        if not ok:
            self.boot_box.blockSignals(True)
            self.boot_box.setChecked(not on)
            self.boot_box.blockSignals(False)
            self.status_label.setText(why or "改不了開機啟動的設定。")
            return False
        if on and not self.auto_box.isChecked():
            self.auto_box.setChecked(True)
        self.status_label.setText("開機時會在背景開好遊戲錄影。" if on else "開機時不會自動開遊戲錄影了。")
        return True

    def keep_running(self):
        """關剪輯器時要不要縮到系統匣：設定開著，而且錄影中或開著自動錄。"""
        return available() and self.settings["tray"] and (self.recorder.recording or self.auto_box.isChecked())

    def show_settings(self):
        self.show()
        self.raise_()
        self.activateWindow()

    def start_background(self):
        """開機叫起來（--game-clip）：不開視窗、打開自動錄、系統匣出現。回傳自動錄有沒有開。"""
        if not available():
            return False
        if not self.auto_box.isChecked():
            self.auto_box.setChecked(True)
        self.tray.refresh()
        return self.auto_box.isChecked()

    def watch_tick(self):
        """每 2 秒：前景是清單上的遊戲就開始錄；自動開始的、遊戲離開太久就停。"""
        fg = (FOREGROUND or gw.foreground_exe)()
        action = self.auto.step(fg, CLOCK(), self.recorder.recording)
        if action is None:
            return None
        if action[0] == "start":
            game = action[1]
            self.source_combo.setCurrentIndex(self.source_combo.findData("window"))
            self.exe_edit.setText(game["exe"])
            if not self.start(auto=True):
                self.auto.stopped()
                return None
            self.status_label.setText(f"偵測到 {game['name']}，自動開始錄影。{getattr(self, '_hotkey_text', '')}")
        else:
            self.stop()
            self.status_label.setText(action[1] + "。")
        return action[0]

    def set_mics(self, names):
        """麥克風下拉：第一個是「不錄聲音」，設定裡記的那個就算現在不在清單上也留著（可能只是沒插）。"""
        want = self.settings["mic"]
        names = list(names)
        if want and want not in names:
            names.append(want)
        self.mic_combo.clear()
        self.mic_combo.addItem(NO_MIC, "")
        for name in names:
            self.mic_combo.addItem(name, name)
        self.mic_combo.setCurrentIndex(max(0, self.mic_combo.findData(want)))

    def load_mics(self):
        """Windows 上問 ffmpeg 有哪些錄音裝置（開對話框時一次）。"""
        if sys.platform != "win32":
            return []
        try:
            names = gc.dshow_audio_devices(self.run(gc.mics_command(ffmpeg_path()))[1])
        except (OSError, subprocess.SubprocessError):
            names = []
        self.set_mics(names)
        return names

    def read_settings(self):
        """畫面上的 → 設定（過 normalize_settings）；熱鍵不合法拋 hotkey.HotkeyError。"""
        combo = hk.parse_combo(self.hotkey_edit.text().strip() or gc.DEFAULT_HOTKEY)["text"]
        raw = dict(self.settings)
        raw.update({"source": self.source_combo.currentData(), "window_exe": self.exe_edit.text(),
                    "monitor": self.monitor_spin.value() - 1, "fps": self.fps_combo.currentData(),
                    "keep": self.keep_spin.value(), "mic": self.mic_combo.currentData() or "", "hotkey": combo,
                    "auto": self.auto_box.isChecked(), "loud": self.loud_box.isChecked(),
                    "loud_level": self.loud_level_combo.currentData(), "loud_cap": self.loud_cap_spin.value(),
                    "loud_visual": self.loud_visual_box.isChecked(), "highlight_rank": self.rank_box.isChecked(),
                    "system_audio": self.system_box.isChecked(), "laugh": self.laugh_box.isChecked(),
                    "events": self.events_box.isChecked(), "events_level": self.events_level_combo.currentData()})
        out = gc.normalize_settings(raw)
        if not out["events_token"]:
            out["events_token"] = gs.new_token()  # 第一次用：產生一組，之後一直用同一組（遊戲裡的設定檔寫的就是它）
        return out

    def _store(self):
        self.config_data[CONFIG_KEY] = dict(self.settings)
        self.settingsChanged.emit(dict(self.settings))

    def choose_exe(self):
        path, _ = QFileDialog.getOpenFileName(self, "選遊戲的執行檔", "", "程式 (*.exe);;所有檔案 (*)")
        if path:
            self.exe_edit.setText(os.path.basename(path))

    def _on_source(self):
        """錄視窗時問遊戲執行檔、錄螢幕時問第幾個螢幕（另一列藏起來）。"""
        window = self.source_combo.currentData() == "window"
        for field, show in ((self._exe_row, window), (self.game_combo, window), (self.monitor_spin, not window)):
            label = self._form.labelForField(field)
            if label is not None:
                label.setVisible(show)
        for widget, show in ((self.exe_edit, window), (self.exe_btn, window), (self.game_combo, window),
                             (self.monitor_spin, not window)):
            widget.setVisible(show)

    # ---- 開始／停止／存 ----
    def encoder(self):
        """用哪個編碼器：設定裡記過就用；沒有就偵測一次記下來（試壓一格，大概一兩秒）。"""
        if COMMAND_FOR is not None:
            return "libx264"
        if not self.settings["encoder"]:
            self.settings["encoder"] = gc.detect_encoder(ffmpeg_path(), self.run)
        return self.settings["encoder"]

    def toggle(self):
        if self.recorder.recording:
            self.stop()
        else:
            self.start()

    def start(self, auto=False):
        if not available():
            self.status_label.setText(UNAVAILABLE_TEXT)
            return False
        try:
            self.settings = self.read_settings()
        except hk.HotkeyError as exc:
            self.status_label.setText(f"熱鍵不能用：{exc}")
            return False
        if self.settings["source"] == "window" and not self.settings["window_exe"]:
            self.status_label.setText("還沒選要錄哪個遊戲：在「遊戲」填執行檔名，或改成錄整個螢幕。")
            return False
        encoder = self.encoder()
        self._store()
        if not self.recorder.start(self.settings, encoder):
            return False
        if not auto:
            self.auto.started_by_user()  # 自己按開始的：遊戲切走也不自動停
        self._remember_game()
        self.enable_hotkey()
        for note in (self.recorder.system_error, self.recorder.laugh_error, self.recorder.events_error):
            if note:
                self.status_label.setText(f"{self.status_label.text()}{note}。")
        return True

    def stop(self):
        self.recorder.stop()
        self.auto.stopped()
        self.disable_hotkey()
        self.status_label.setText("停止錄影了。")

    def save_now(self, kind="hotkey"):
        if not self.recorder.save_now(kind):
            self.status_label.setText("還沒開始錄：先按〔開始錄影〕。")
            return False
        return True

    def enable_hotkey(self):
        from gui_qt.hotkey_qt import QtHotkey, make_backend  # noqa: PLC0415
        window = self.parent() or self
        if self._hotkey is None:
            backend = make_backend(window)
            if isinstance(backend, hk.WindowsBackend):
                backend.hotkey_id = HOTKEY_ID
            self._hotkey = QtHotkey(window, backend=backend)
            self._hotkey.triggered.connect(lambda: self.save_now("hotkey"))
        try:
            status = self._hotkey.enable(self.settings["hotkey"])
        except hk.HotkeyError as exc:
            self._hotkey_text = f"熱鍵不能用：{exc}"
            return "unavailable"
        self._hotkey_text = self.hotkey_status_text(status)
        self._on_state(self.recorder.state)
        return status

    def hotkey_status_text(self, status):
        combo = self.settings["hotkey"]
        if status == "global":
            return f"玩遊戲時按 {combo} 存剛剛 {self.settings['keep']} 秒。"
        if status == "window-only":
            return f"{combo} 只在本程式視窗裡有效（遊戲裡按不到）：用〔存剛剛…〕或換一組鍵。"
        return f"{combo} 沒辦法當熱鍵：用〔存剛剛…〕。"

    def disable_hotkey(self):
        if self._hotkey is not None:
            self._hotkey.disable()

    def shutdown(self):
        """關剪輯器：停自動偵測、停錄影（等著存的照存）、取消熱鍵、收掉系統匣圖示。"""
        self.watch_timer.stop()
        self.recorder.stop()
        self.tray.hide()
        self.disable_hotkey()

    # ---- 狀態 ----
    def _update_buttons(self):
        rec = self.recorder.recording
        self.start_btn.setText("停止錄影" if rec else "開始錄影")
        self.start_btn.setEnabled(available())
        self.save_btn.setText(f"存剛剛 {self.keep_spin.value() if not rec else self.settings['keep']} 秒")
        self.save_btn.setEnabled(rec)
        self.session_btn.setEnabled(bool(self.session_tag))
        self.session_btn.setText(f"看這一場的片段（{self.session_count}）" if self.session_tag else "看這一場的片段")
        self.highlight_btn.setEnabled(bool(self.session_tag) and self.recorder.state != "saving" and not self.scorer.busy)
        self.auto_box.setEnabled(available())
        self.tray_box.setEnabled(available())
        self.boot_box.setEnabled(boot_supported())
        self.loud_visual_box.setEnabled(not rec and self.loud_box.isChecked())  # 只在看聲音時有意義
        self.system_box.setEnabled(not rec and system_audio_available())
        if not system_audio_available():
            self.system_box.setToolTip(sa.INSTALL_HINT)
        self.laugh_box.setEnabled(not rec and not self.downloader.busy)
        for widget in (self.loud_box, self.loud_level_combo, self.loud_cap_spin,
                       self.events_box, self.events_level_combo, self.install_btn,
                       self.source_combo, self.exe_edit, self.exe_btn, self.game_combo, self.monitor_spin, self.fps_combo,
                       self.keep_spin, self.mic_combo, self.hotkey_edit):
            widget.setEnabled(not rec)

    def _on_state(self, state):
        self._update_buttons()
        if state == "recording":
            hears = self.settings["mic"] or self.recorder.system is not None
            note = NO_MIC_LOUD if (self.settings["loud"] or self.settings["laugh"]) and not hears else ""
            self.status_label.setText(f"{STATES[state]}。{getattr(self, '_hotkey_text', '')}{note}")
        elif state == "saving":
            self.status_label.setText(STATES[state])

    def _on_loud(self, remaining):
        more = f"這一場還能自動存 {remaining} 支" if remaining else "這一場自動存的已經到上限"
        what = "聲音突然變大、畫面也很激烈" if self.recorder.vote is not None else "聲音突然變大"
        self.status_label.setText(f"{what}，自動存剛剛那段（{more}）。")

    def _confirm_system_audio(self):
        """第一次勾〔錄電腦播出的聲音〕：提醒會錄到別人的聲音（測試換掉）。回傳 True＝要錄。"""
        box = QMessageBox(self)
        box.setWindowTitle("錄電腦播出的聲音")
        box.setText(SYSTEM_AUDIO_WARNING)
        ok = box.addButton("知道了，要錄", QMessageBox.AcceptRole)
        box.addButton("先不要", QMessageBox.RejectRole)
        box.exec()
        return box.clickedButton() is ok

    def _on_system_toggled(self, on):
        if on and not self.settings.get("system_audio_warned"):
            if not self._confirm_system_audio():
                self.system_box.blockSignals(True)
                self.system_box.setChecked(False)
                self.system_box.blockSignals(False)
                return
            self.settings["system_audio_warned"] = True
        self.settings["system_audio"] = bool(on)
        self._store()

    def _uncheck_laugh(self, why):
        self.laugh_box.blockSignals(True)
        self.laugh_box.setChecked(False)
        self.laugh_box.blockSignals(False)
        self.settings["laugh"] = False
        self._store()
        if why:
            self.status_label.setText(why)

    def _confirm_laugh_download(self):
        """第一次勾〔有人笑就存〕：問要不要下載模型、從哪裡下載（測試換掉）。回傳 True＝下載。"""
        box = QMessageBox(self)
        box.setWindowTitle("下載笑聲辨識模型")
        box.setText(f"第一次用要下載一次笑聲辨識的小模型（從 {model_host()}）。"
                    "之後聽笑聲都在這台電腦算，錄到的聲音不會送出去。")
        ok = box.addButton("下載", QMessageBox.AcceptRole)
        box.addButton("先不要", QMessageBox.RejectRole)
        box.exec()
        return box.clickedButton() is ok

    def _on_laugh_toggled(self, on):
        if not on:
            self._uncheck_laugh("")
            return
        problem = laugh_problem()
        if problem:
            self._uncheck_laugh(problem)
            return
        if not glh.model_ready(model_dir(), laugh_model()):
            if not self._confirm_laugh_download():
                self._uncheck_laugh("")
                return
            self.downloader.start()
            self._update_buttons()
            self.status_label.setText("正在下載笑聲辨識模型…")
            return  # 下載好才記成開著
        self.settings["laugh"] = True
        self._store()

    def _on_model_downloaded(self, path, error):
        self._update_buttons()
        if error or not path:
            self._uncheck_laugh(f"笑聲辨識模型沒下載成：{error}" if error else "笑聲辨識模型沒下載成。")
            return
        self.settings["laugh"] = True
        self._store()
        self.status_label.setText("笑聲辨識模型下載好了：下次開始錄影就會聽笑聲。")

    def _on_laugh(self, remaining):
        more = f"這一場還能自動存 {remaining} 支" if remaining else "這一場聽笑聲自動存的已經到上限"
        self.status_label.setText(f"聽到有人在笑，自動存剛剛那段（{more}）。")

    def status_label_set(self, text):
        self.status_label.setText(text)

    def _on_rank_toggled(self, on):
        self.settings["highlight_rank"] = bool(on)
        self._store()

    def _on_event(self, text):
        self.status_label.setText(f"遊戲事件：{text}，自動存剛剛那段。")

    def install_to_game(self, folder=None):
        """〔裝到遊戲…〕：把設定檔寫進 CS2／Dota 2 的資料夾。回傳寫好的路徑，沒裝成回傳 ""。"""
        if folder is None:
            folder = INSTALL_DIR() if INSTALL_DIR is not None else QFileDialog.getExistingDirectory(
                self, "選 CS2 或 Dota 2 的安裝資料夾（裡面有 game 資料夾的那一層）")
        if not folder:
            return ""
        game = gs.guess_game(folder)
        if not game:
            self.status_label.setText("這個資料夾不像 CS2 或 Dota 2 的安裝資料夾：要選裡面有 game 資料夾的那一層"
                                      "（Steam → 遊戲按右鍵 → 管理 → 瀏覽本機檔案）。")
            return ""
        try:
            self.settings = self.read_settings()
        except hk.HotkeyError as exc:
            self.status_label.setText(f"熱鍵不能用：{exc}")
            return ""
        try:
            path = gs.install(folder, game, self.settings["events_port"], self.settings["events_token"])
        except gs.GameStateError as exc:
            self.status_label.setText(str(exc))
            return ""
        self._store()
        more = "；Dota 2 還要在 Steam 的啟動選項加上 -gamestateintegration" if game == "dota2" else ""
        self.status_label.setText(f"裝好了（{gs.GAME_NAMES[game]}）：重開遊戲才會讀到{more}。")
        return path

    def _on_saved(self, path):
        info = dict(self.recorder.last_info)
        if info.get("session") != self.session_tag:
            self.session_tag, self.session_count = info.get("session", ""), 0
        self.session_count += 1
        self.status_label.setText(f"存好了：{os.path.basename(path)}（{self.session_tag} 第 {self.session_count} 支）")
        self._update_buttons()
        self.clipSaved.emit(path, info)

    def show_session(self):
        """〔看這一場的片段〕：請剪輯器在素材庫找這一場。回傳場次標籤（還沒存過片段回傳空字串）。"""
        if not self.session_tag:
            return ""
        self.sessionRequested.emit(self.session_tag)
        return self.session_tag

    def make_highlight(self):
        """〔做成精彩合輯〕：請剪輯器把這一場的片段接成一支。回傳場次標籤（還沒存過片段回傳空字串）。"""
        if not self.session_tag:
            return ""
        self.highlightRequested.emit(self.session_tag)
        return self.session_tag

    def _on_failed(self, message):
        self.status_label.setText(message)
        if not self.recorder.recording:
            self.disable_hotkey()
        self._update_buttons()

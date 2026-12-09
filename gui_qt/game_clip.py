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
- 熱鍵用 `hotkey_qt.QtHotkey`，Windows 上註冊用另一個編號（`HOTKEY_ID`），不跟框選翻譯的熱鍵打架。
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import datetime

from PySide6.QtCore import QObject, QProcess, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox,
    QVBoxLayout,
)

from subtitle import gameclip as gc
from subtitle import gamewatch as gw
from subtitle import hotkey as hk

CONFIG_KEY = "game_clip"
HOTKEY_ID = 2                   # 框選翻譯的熱鍵用 1
FORCE_AVAILABLE = False         # 測試在 Linux 上也讓〔開始錄影〕能按
COMMAND_FOR = None              # 測試換成 (settings, folder) -> 命令；None＝真的錄（gameclip.record_command）
FOREGROUND = None               # 測試換成 () -> 執行檔名；None＝gamewatch.foreground_exe
CLOCK = time.monotonic          # 測試換成假時鐘（自動停要等一分鐘）
PICK_TEXT = "從清單選…"
BUFFER_ROOT = ""                # 測試換成暫存資料夾；空的＝系統暫存資料夾底下
NO_MIC = "不錄聲音"
UNAVAILABLE_TEXT = "遊戲錄影只能在 Windows 上用（要擷取遊戲畫面）。"
PRIVACY_NOTE = "只在這台電腦錄、存，不會上傳。錄影中背景會一直佔一點顯示卡；不用時按〔停止錄影〕。"
STATES = {"idle": "沒在錄", "recording": "錄影中", "saving": "存片段中…"}


def available():
    return FORCE_AVAILABLE or sys.platform == "win32"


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


class GameClipRecorder(QObject):
    """背景錄影＋存片段。stateChanged(狀態)；clipSaved(片段路徑)；failed(給人看的原因)。"""

    stateChanged = Signal(str)
    clipSaved = Signal(str)
    failed = Signal(str)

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
        return gc.record_command(ffmpeg_path(), settings, encoder, self.buffer)

    def start(self, settings, encoder):
        """開始背景錄；回傳 True／False（不行時已經發 failed 講原因）。"""
        if self.recording:
            return True
        self.settings = gc.normalize_settings(settings)
        try:
            cmd = self.command(self.settings, encoder)
            os.makedirs(self.buffer, exist_ok=True)
            gc.clear_buffer(self.buffer)
        except (gc.GameClipError, OSError) as exc:
            self.failed.emit(str(exc))
            return False
        self._stopping = False
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        self.process.finished.connect(self._on_finished)
        self.process.errorOccurred.connect(self._on_error)
        self.process.start(cmd[0], cmd[1:])
        if not self.process.waitForStarted(5000):
            return False  # _on_error 已經講了
        self._set("recording")
        return True

    def stop(self):
        """停止錄影：先請 ffmpeg 自己收尾（送 q），等不到才砍掉。等著存的片段照存。"""
        if self.process is None:
            return
        if self._save_timer.isActive():
            self._save_timer.stop()
            self._do_save()
        proc, self.process = self.process, None
        self._stopping = True
        if proc.state() != QProcess.NotRunning:
            proc.write(b"q")
            if not proc.waitForFinished(3000):
                proc.kill()
                proc.waitForFinished(2000)
        self._set("idle")

    def save_now(self):
        """存剛剛 N 秒（熱鍵）：等目前那一段寫完；等的時候再按＝同一支往後延長。回傳 False＝沒在錄。"""
        if not self.recording:
            return False
        self._triggers.append(time.monotonic())
        self._save_timer.start(int(gc.ready_delay() * 1000))
        self._set("saving")
        return True

    def _do_save(self):
        seconds = self._merged_seconds()
        self._triggers = []
        try:
            path = gc.save_clip(ffmpeg_path(), self.buffer, self.staging, datetime.datetime.now(), self.run,
                                seconds=seconds, game=self.settings.get("window_exe", ""))
        except gc.GameClipError as exc:
            self.failed.emit(str(exc))
        else:
            self.clipSaved.emit(path)
        if self.process is not None:
            self._set("recording")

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
        self._triggers = []
        self._set("idle")
        self.failed.emit("錄影停了：" + (text[-1] if text else f"ffmpeg 結束（代碼 {code}）"))

    def _on_error(self, error):
        if error == QProcess.FailedToStart:
            self.process = None
            self._set("idle")
            self.failed.emit("開不了 ffmpeg：先到〔轉寫與金鑰〕裝好 ffmpeg 再試。")


class GameClipDialog(QDialog):
    """檔案 →〔遊戲錄影…〕。不擋住剪輯器（非強制回應）；關掉對話框錄影照跑，要停按〔停止錄影〕。"""

    clipSaved = Signal(str)
    settingsChanged = Signal(dict)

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
        form.addRow("熱鍵", self.hotkey_edit)
        form.addRow("", self.auto_box)
        self._form = form

        self.start_btn = QPushButton("開始錄影")
        self.save_btn = QPushButton()
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.note = QLabel(PRIVACY_NOTE)
        self.note.setWordWrap(True)
        self.note.setProperty("muted", True)
        buttons = QHBoxLayout()
        buttons.addWidget(self.start_btn)
        buttons.addWidget(self.save_btn)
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
        self.keep_spin.valueChanged.connect(self._update_buttons)
        self.start_btn.clicked.connect(self.toggle)
        self.save_btn.clicked.connect(self.save_now)
        self._on_source()
        self._update_buttons()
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
                    "auto": self.auto_box.isChecked()})
        return gc.normalize_settings(raw)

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
        return True

    def stop(self):
        self.recorder.stop()
        self.auto.stopped()
        self.disable_hotkey()
        self.status_label.setText("停止錄影了。")

    def save_now(self):
        if not self.recorder.save_now():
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
            self._hotkey.triggered.connect(self.save_now)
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
        """關剪輯器：停自動偵測、停錄影（等著存的照存）、取消熱鍵。"""
        self.watch_timer.stop()
        self.recorder.stop()
        self.disable_hotkey()

    # ---- 狀態 ----
    def _update_buttons(self):
        rec = self.recorder.recording
        self.start_btn.setText("停止錄影" if rec else "開始錄影")
        self.start_btn.setEnabled(available())
        self.save_btn.setText(f"存剛剛 {self.keep_spin.value() if not rec else self.settings['keep']} 秒")
        self.save_btn.setEnabled(rec)
        self.auto_box.setEnabled(available())
        for widget in (self.source_combo, self.exe_edit, self.exe_btn, self.game_combo, self.monitor_spin, self.fps_combo,
                       self.keep_spin, self.mic_combo, self.hotkey_edit):
            widget.setEnabled(not rec)

    def _on_state(self, state):
        self._update_buttons()
        if state == "recording":
            self.status_label.setText(f"{STATES[state]}。{getattr(self, '_hotkey_text', '')}")
        elif state == "saving":
            self.status_label.setText(STATES[state])

    def _on_saved(self, path):
        self.status_label.setText(f"存好了：{os.path.basename(path)}")
        self.clipSaved.emit(path)

    def _on_failed(self, message):
        self.status_label.setText(message)
        if not self.recorder.recording:
            self.disable_hotkey()
        self._update_buttons()

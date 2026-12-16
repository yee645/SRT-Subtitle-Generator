# -*- coding: utf-8 -*-
"""
AI 助手設定（剪輯器 E-14a）：檔案 →〔AI 助手設定…〕。不使用／本機開源模型／雲端服務三選一，每個 AI 功能各自可以關。
規則在 `subtitle/aiassist.py`；這裡是對話框：〔偵測本機服務〕〔列出模型〕〔測試連線〕在背景跑（不卡畫面），
測試連線只送一句固定的話。按〔儲存〕才寫回設定（存到 config.json 是關程式時的事）。
"""
import copy
import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QRadioButton, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from subtitle import aiassist, netpolicy

CLIENT_FACTORY = aiassist.make_client  # 測試換成假的
INTRO = ("AI 助手幫你找素材、建議標籤、校對字幕（編輯 →〔AI 校對字幕…〕）、寫發佈資訊（檔案 →〔AI 產生發佈資訊…〕）。用不用、用哪一種由你決定："
         "本機模型資料不離開電腦（要自己先裝好 Ollama 這類服務）；雲端服務用你自己的金鑰。程式不打包、不下載模型。")
LOCAL_HINT = "建議的模型：" + "、".join(aiassist.LOCAL_SUGGESTIONS) + "（用 Ollama 的話：ollama pull qwen2.5）"


class AIJob(QObject):
    """背景跑一件事（列模型、測試連線），結果用訊號送回主執行緒。"""

    done = Signal(str, object, str)  # 哪一件、結果、錯誤（""＝成功）

    def start(self, name, func):
        threading.Thread(target=self._run, args=(name, func), daemon=True).start()

    def _run(self, name, func):
        try:
            result, error = func(), ""
        except aiassist.AIError as exc:
            result, error = None, str(exc)
        except Exception as exc:  # noqa: BLE001 — 背景執行緒的錯不能丟著
            result, error = None, aiassist.explain(exc)
        try:
            self.done.emit(name, result, error)
        except RuntimeError:  # 等回覆的時候視窗已經關了：結果不用了
            pass


class AIDialog(QDialog):
    """AI 助手設定。saved 訊號帶整理好的設定（呼叫的那邊寫進 config）。"""

    saved = Signal(object)

    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AI 助手設定")
        self.setObjectName("aiDialog")
        self.config = config
        self.section = aiassist.settings_of(config)
        self.keys = dict(self.section["api_keys"])  # 每家各自的金鑰（換服務商時不會帶過去）
        self.busy = ""
        self.job = AIJob(self)
        self.job.done.connect(self._on_done)

        intro = QLabel(INTRO)
        intro.setWordWrap(True)
        intro.setProperty("secondary", True)
        self.mode_group = QButtonGroup(self)
        self.mode_buttons = {}
        mode_row = QHBoxLayout()
        for code, name in aiassist.MODES:
            button = QRadioButton(name)
            self.mode_group.addButton(button)
            self.mode_buttons[code] = button
            mode_row.addWidget(button)
        mode_row.addStretch(1)

        # 本機
        self.local_preset = QComboBox()
        for code, name, url in aiassist.LOCAL_PRESETS:
            self.local_preset.addItem(name, code)
        self.local_preset.addItem("其他（自己填網址）", "custom")
        self.local_url = QLineEdit()
        self.local_model = QComboBox()
        self.local_model.setEditable(True)
        self.local_model.lineEdit().setPlaceholderText("按〔偵測本機服務〕或直接打模型名稱")
        self.detect_btn = QPushButton("偵測本機服務")
        self.detect_btn.setToolTip("向這台電腦上的服務查已經裝好的模型（不連外）")
        local_hint = QLabel(LOCAL_HINT)
        local_hint.setWordWrap(True)
        local_hint.setProperty("secondary", True)
        local = QWidget()
        lf = QFormLayout(local)
        lf.setContentsMargins(0, 0, 0, 0)
        lf.addRow("服務", self.local_preset)
        lf.addRow("網址", self.local_url)
        row = QHBoxLayout()
        row.addWidget(self.local_model, 1)
        row.addWidget(self.detect_btn)
        lf.addRow("模型", row)
        lf.addRow("", local_hint)

        # 雲端
        self.provider = QComboBox()
        for code, name, _kind, _url, _models in aiassist.PROVIDERS:
            self.provider.addItem(name, code)
        self.cloud_url = QLineEdit()
        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.Password)
        self.api_key.setPlaceholderText("你自己的金鑰（只存在這台電腦的設定檔）")
        self.cloud_model = QComboBox()
        self.cloud_model.setEditable(True)
        self.cloud_model.lineEdit().setPlaceholderText("按〔列出模型〕向服務商查，或直接打模型名稱")
        self.list_btn = QPushButton("列出模型")
        self.list_btn.setToolTip("用你的金鑰向服務商查可以用的模型（只查清單，不送任何內容）")
        cloud = QWidget()
        cf = QFormLayout(cloud)
        cf.setContentsMargins(0, 0, 0, 0)
        cf.addRow("服務商", self.provider)
        cf.addRow("網址", self.cloud_url)
        cf.addRow("金鑰", self.api_key)
        row = QHBoxLayout()
        row.addWidget(self.cloud_model, 1)
        row.addWidget(self.list_btn)
        cf.addRow("模型", row)

        off = QLabel("所有 AI 功能都藏起來，程式照常能用。")
        off.setProperty("secondary", True)
        off.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.pages = QStackedWidget()
        for page in (off, local, cloud):
            self.pages.addWidget(page)
        self.pages.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)

        self.feature_boxes = {}
        features = QGroupBox("要用哪些 AI 功能")
        fl = QVBoxLayout(features)
        for code, name, sent in aiassist.FEATURES:
            box = QCheckBox(name)
            box.setToolTip(f"會送出：{sent}（不送影音檔本身）")
            self.feature_boxes[code] = box
            fl.addWidget(box)
        self.features_group = features

        self.where = QLabel()  # 送去哪
        self.where.setWordWrap(True)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setObjectName("aiStatus")
        self.test_btn = QPushButton("測試連線")
        self.test_btn.setToolTip(f"送一句固定的話「{aiassist.TEST_PROMPT}」試試看（不送任何你的資料）")
        self.save_btn = QPushButton("儲存")
        self.save_btn.setProperty("role", "primary")
        self.save_btn.setDefault(True)
        self.cancel_btn = QPushButton("取消")
        buttons = QHBoxLayout()
        buttons.addWidget(self.test_btn)
        buttons.addStretch(1)
        buttons.addWidget(self.cancel_btn)
        buttons.addWidget(self.save_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        layout.addWidget(intro)
        layout.addLayout(mode_row)
        layout.addWidget(self.pages)
        layout.addWidget(features)
        layout.addWidget(self.where)
        layout.addWidget(self.status)
        layout.addStretch(1)  # 多的高度放最下面，不要撐開上面那一頁
        layout.addLayout(buttons)
        self.resize(520, 560)

        self._fill(self.section)
        for button in self.mode_buttons.values():
            button.toggled.connect(lambda _on: self._refresh())
        self.local_preset.currentIndexChanged.connect(self._preset_changed)
        self.provider.currentIndexChanged.connect(self._provider_changed)
        for edit in (self.local_url, self.cloud_url, self.api_key):
            edit.textChanged.connect(lambda _t: self._refresh())
        for combo in (self.local_model, self.cloud_model):
            combo.currentTextChanged.connect(lambda _t: self._refresh())
        self.detect_btn.clicked.connect(lambda _c=False: self.detect_local())
        self.list_btn.clicked.connect(lambda _c=False: self.list_cloud_models())
        self.test_btn.clicked.connect(lambda _c=False: self.test())
        self.save_btn.clicked.connect(lambda _c=False: self.save())
        self.cancel_btn.clicked.connect(self.reject)
        self._refresh()

    # ----- 設定 ↔ 畫面 -----
    def _fill(self, section):
        self.mode_buttons[section["mode"]].setChecked(True)
        self.local_preset.blockSignals(True)
        self.local_preset.setCurrentIndex(max(self.local_preset.findData(section["local_preset"]), 0))
        self.local_preset.blockSignals(False)
        self.local_url.setText(section["local_url"])
        self.local_model.setEditText(section["local_model"])
        self.provider.blockSignals(True)
        self.provider.setCurrentIndex(max(self.provider.findData(section["provider"]), 0))
        self.provider.blockSignals(False)
        self._show_provider(section["provider"], section["cloud_url"], section["cloud_model"])
        for code, box in self.feature_boxes.items():
            box.setChecked(section["features"][code])

    def _show_provider(self, code, url="", model=""):
        info = aiassist.PROVIDER[code]
        # 先換金鑰、網址不發訊號：不然中途 _refresh 會把上一家的金鑰記到這一家名下
        self.api_key.blockSignals(True)
        self.api_key.setText(self.keys.get(code, ""))
        self.api_key.blockSignals(False)
        self.cloud_url.blockSignals(True)
        self.cloud_url.setText(url or info["url"])
        self.cloud_url.blockSignals(False)
        self.cloud_url.setReadOnly(code != "custom")  # 官方服務的網址固定（不讓金鑰送到別的主機）
        self.cloud_url.setPlaceholderText("https://…/v1" if code == "custom" else "")
        self.cloud_model.blockSignals(True)
        self.cloud_model.clear()
        self.cloud_model.addItems(list(info["models"]))
        self.cloud_model.setEditText(model)
        self.cloud_model.blockSignals(False)

    def _preset_changed(self):
        code = self.local_preset.currentData()
        for preset, _name, url in aiassist.LOCAL_PRESETS:
            if preset == code:
                self.local_url.setText(url)
        self._refresh()

    def _provider_changed(self):
        self._show_provider(self.provider.currentData())
        self._refresh()

    def values(self):
        """畫面上的設定（整理過）。"""
        mode = next(code for code, button in self.mode_buttons.items() if button.isChecked())
        provider = self.provider.currentData()
        keys = dict(self.keys)
        key = self.api_key.text().strip()
        if key:
            keys[provider] = key
        else:
            keys.pop(provider, None)
        self.keys = keys
        url = self.cloud_url.text().strip()
        return aiassist.normalize({
            "mode": mode, "local_preset": self.local_preset.currentData(), "local_url": self.local_url.text(),
            "local_model": self.local_model.currentText(), "provider": provider,
            "cloud_url": url if provider == "custom" else "", "cloud_model": self.cloud_model.currentText(),
            "api_keys": keys, "features": {code: box.isChecked() for code, box in self.feature_boxes.items()},
        })

    def _local_only(self):
        return netpolicy.local_only(self.config)

    def _refresh(self):
        section = self.values()
        mode = section["mode"]
        current = [code for code, _n in aiassist.MODES].index(mode)
        self.pages.setCurrentIndex(current)
        for index in range(self.pages.count()):  # E-24b：沒選的頁不佔高度（不然選「不使用」時空一大塊）
            policy = QSizePolicy.Preferred if index == current else QSizePolicy.Ignored
            self.pages.widget(index).setSizePolicy(policy, policy)
        self.pages.updateGeometry()
        self.features_group.setEnabled(mode != "off")
        cloud_blocked = self._local_only()
        self.mode_buttons["cloud"].setToolTip("「只限本機」開著：雲端服務不能用（檔案 → 隱私與連線）"
                                              if cloud_blocked else "用你自己的金鑰連 Claude、Gemini、OpenAI 或其他服務")
        problem = aiassist.validate(section)
        if mode == "cloud" and cloud_blocked:
            problem = "「只限本機」開著：雲端服務不能用。關掉「只限本機」，或改用本機模型"
        self.where.setText(f"會送到：{aiassist.destination(section)}" if mode != "off" else "")
        self.where.setVisible(mode != "off")
        if not self.busy:
            self.status.setText(problem)
        idle = not self.busy
        self.test_btn.setEnabled(idle and mode != "off" and not problem)
        lister, _why = aiassist.lister_connection(section)
        self.detect_btn.setEnabled(idle and mode == "local" and lister is not None)
        self.list_btn.setEnabled(idle and mode == "cloud" and lister is not None and not cloud_blocked)
        self.save_btn.setEnabled(idle)
        return problem

    # ----- 背景工作 -----
    def _start(self, name, func, message):
        self.busy = name
        self.status.setText(message)
        self._refresh()
        self.job.start(name, func)

    def detect_local(self):
        """〔偵測本機服務〕：列出本機服務已經裝好的模型。回傳有沒有開始。"""
        conn, why = aiassist.lister_connection(self.values())
        if conn is None or not conn["local"]:
            self.status.setText(why or "本機服務的網址要是這台電腦")
            return False
        self._start("detect", lambda: aiassist.list_models(conn, CLIENT_FACTORY), "正在問本機服務有哪些模型…")
        return True

    def list_cloud_models(self):
        """〔列出模型〕：用金鑰向服務商查模型清單。回傳有沒有開始。"""
        if self._local_only():
            return False
        conn, why = aiassist.lister_connection(self.values())
        if conn is None:
            self.status.setText(why)
            return False
        self._start("list", lambda: aiassist.list_models(conn, CLIENT_FACTORY), "正在向服務商查模型清單…")
        return True

    def test(self):
        """〔測試連線〕：送固定的一句話。回傳有沒有開始。"""
        section = self.values()
        conn = aiassist.connection(section)
        if conn is None or (self._local_only() and not conn["local"]):
            return False
        self._start("test", lambda: aiassist.test_connection(conn, CLIENT_FACTORY),
                    f"正在測試：送「{aiassist.TEST_PROMPT}」到 {aiassist.destination(section)}…")
        return True

    def _on_done(self, name, result, error):
        self.busy = ""
        if error:
            self._refresh()
            self.status.setText(f"沒成功：{error}")
            return
        if name in ("detect", "list"):
            combo = self.local_model if name == "detect" else self.cloud_model
            keep = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(result)
            combo.setEditText(keep if keep else (result[0] if result else ""))
            combo.blockSignals(False)
            self._refresh()
            self.status.setText(f"找到 {len(result)} 個模型。" if result else "服務有回應，但沒有列出模型。")
            return
        self._refresh()
        self.status.setText(f"連線成功，服務回覆：「{result[:40]}」")

    # ----- 儲存 -----
    def save(self):
        """〔儲存〕：照畫面寫回（不合格也存，只是 AI 功能用不了；狀態列會講）。回傳存的設定。"""
        section = self.values()
        self.saved.emit(copy.deepcopy(section))
        self.accept()
        return section

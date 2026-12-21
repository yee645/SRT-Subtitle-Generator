# -*- coding: utf-8 -*-
"""
AI 建議剪點（剪輯器 E-14c4b）：編輯 →〔AI 建議剪點…〕。

AI 讀字幕找離題、重複、口誤重講的段落（規則在 `subtitle/aicuts.py`），一條一條列出來（第幾句、幾秒、種類、原因），
點一條＝播放頭跳過去先聽；勾著的按〔加成剪點〕才變成**手動剪點**（不動原片：可以停用、拖邊，整批一步 Ctrl+Z），
並打開「預覽剪後」。**不直接剪**。送出前寫明送什麼、送去哪；按〔開始〕才送；一批一批在背景送、可以〔停下來〕。
AI 助手沒開、「剪輯建議」關掉、只限本機用雲端、沒開影片或沒有字幕時不能開始，寫原因。
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from gui_qt import ai_empty, ai_setup
from gui_qt import ai_dialog
from gui_qt.ai_dialog import AIJob
from gui_qt.elide_check import ElidedCheckBox
from subtitle import aicuts, aiassist

INTRO = ("AI 找離題、重複、口誤重講、可以剪掉的段落；勾著的按〔加成剪點〕才會變成剪點（不動原片，可以停用、拖邊、"
         "Ctrl+Z 一次全部退回）。AI 也會看錯，先按〔聽聽看〕再決定。")
MAX_TOKENS = 4000
EMPTY_HINT = "按〔開始〕之後，AI 建議剪掉的段落會列在這裡；勾選後按〔加成剪點〕才會加。"


class CutRow(QFrame):
    """一條建議：勾選框（預設勾著，字是第幾句、幾秒、種類、原因）、〔聽聽看〕（播放頭跳過去）。"""

    def __init__(self, fix, parent=None):
        super().__init__(parent)
        self.fix = fix
        self.setObjectName("aiCutRow")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        self.box = ElidedCheckBox(aicuts.describe(fix))  # E-28b：太長時尾端省略，〔聽聽看〕不被推出去
        self.box.setChecked(True)
        self.box.setToolTip(self.box.text())
        lay.addWidget(self.box, 1)
        self.go_btn = QPushButton("聽聽看")
        self.go_btn.setToolTip("播放頭跳到這一段的開頭")
        lay.addWidget(self.go_btn)


class AICutsDialog(QDialog):
    """AI 建議剪點。player＝播放器面板（拿字幕、片長、手動剪點、設定）。"""

    def __init__(self, player, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AI 建議剪點")
        self.setObjectName("aiCutsDialog")
        self.setMinimumSize(560, 440)
        self.player = player
        self.job = AIJob(self)
        self.job.done.connect(self._on_done)
        self.queue = []        # 還沒送的批：[(第一句是第幾句, [文字...])]
        self.sent_cues = []    # 開始時的字幕（比對用）
        self.fixes = []
        self.rows = []
        self.busy = False
        self.ran = False  # E-28a：跑過一次就不再顯示空清單說明
        self.stopped = False
        self.batch_total = 0
        self.errors = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)
        intro = QLabel(INTRO)
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.privacy = QLabel()
        self.privacy.setWordWrap(True)
        self.privacy.setProperty("secondary", True)
        lay.addWidget(self.privacy)
        self.setup_btn = ai_setup.button(self)  # E-24a：AI 沒開時直接打開設定
        lay.addWidget(self.setup_btn, 0, Qt.AlignLeft)
        self.status = QLabel()
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.list_host = QWidget()
        self.list_lay = QVBoxLayout(self.list_host)
        self.list_lay.setContentsMargins(0, 0, 8, 0)
        self.list_lay.setSpacing(4)
        self.list_lay.addStretch(1)
        self.empty_hint = ai_empty.install(self.list_lay, EMPTY_HINT)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(self.list_host)
        lay.addWidget(scroll, 1)
        buttons = QHBoxLayout()
        self.start_btn = QPushButton("開始")
        self.start_btn.setProperty("role", "primary")
        self.stop_btn = QPushButton("停下來")
        self.stop_btn.setEnabled(False)
        self.all_box = QCheckBox("全部勾選")
        self.all_box.setChecked(True)
        self.all_box.setEnabled(False)
        self.apply_btn = QPushButton("加成剪點")
        self.apply_btn.setEnabled(False)
        self.close_btn = QPushButton("關閉")
        buttons.addWidget(self.start_btn)
        buttons.addWidget(self.stop_btn)
        buttons.addWidget(self.all_box)
        buttons.addStretch(1)
        buttons.addWidget(self.apply_btn)
        buttons.addWidget(self.close_btn)
        lay.addLayout(buttons)
        self.start_btn.clicked.connect(self.start)
        self.stop_btn.clicked.connect(self.stop)
        self.all_box.toggled.connect(self._check_all)
        self.apply_btn.clicked.connect(self.apply)
        self.close_btn.clicked.connect(self.reject)
        self.refresh()

    # ---- 狀態 ----
    def blocked_reason(self):
        """現在能不能開始：能回傳 ""。"""
        why = aiassist.blocked_reason(aicuts.FEATURE, self.player._config)
        if why:
            return why
        if not self.player.media_path:
            return "還沒開影片"
        if not self.player.cues:
            return "還沒有字幕：先生成或載入字幕"
        return ""

    def refresh(self):
        """隱私說明、〔開始校對〕能不能按。"""
        ai_setup.sync(self.setup_btn, self, aicuts.FEATURE, self.player._config)
        why = self.blocked_reason()
        section = aiassist.settings_of(self.player._config)
        count = len(self.player.cues)
        if why:
            self.privacy.setText(f"現在不能用：{why}")
        else:
            self.privacy.setText(f"會送出：{aicuts.what_is_sent(count)}\n送到：{aiassist.destination(section)}")
        self.start_btn.setEnabled(not why and not self.busy)
        if not self.busy and not self.fixes and not self.status.text():
            self.status.setText("按〔開始〕送出；第一次送出就是同意上面寫的。")
        self._sync_hint()
        return why

    def _sync_hint(self):
        """結果清單空的時候顯示說明（E-28a）。"""
        ai_empty.sync(self.empty_hint, bool(self.rows), self.busy, self.ran)

    # ---- 送出 ----
    def start(self):
        """〔開始〕：整份字幕切批、一批一批送。回傳有沒有開始。"""
        if self.busy or self.refresh():
            return False
        self._clear_rows()
        self.sent_cues = [dict(c) for c in self.player.cues]
        self.queue = aicuts.batches(self.sent_cues)
        self.batch_total = len(self.queue)
        self.errors, self.stopped = [], False
        self.busy = True
        self.ran = True
        self._sync_hint()
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.apply_btn.setEnabled(False)
        self._next()
        return True

    def _next(self):
        if not self.queue or self.stopped:
            self._finish()
            return
        start, texts = self.queue.pop(0)
        done = self.batch_total - len(self.queue)
        self.status.setText(f"AI 正在看第 {done}／{self.batch_total} 批（第 {start + 1}～{start + len(texts)} 句）…")
        conn = aiassist.connection(aiassist.settings_of(self.player._config))
        system, user = aicuts.build_prompt(texts)
        factory = ai_dialog.CLIENT_FACTORY
        cues = self.sent_cues
        self.job.start("cuts", lambda: aicuts.parse_reply(
            aiassist.ask(conn, system, user, max_tokens=MAX_TOKENS, client_factory=factory), start, cues, len(texts)))

    def _on_done(self, _name, result, error):
        if error or result is None:
            self.errors.append(error or "讀不懂回覆")
        else:
            for fix in result:
                self._add_row(fix)
        self._next()

    def stop(self):
        """〔停下來〕：這一批回來就不再送下一批（已經回來的照樣列）。"""
        self.stopped = True
        self.stop_btn.setEnabled(False)
        self.status.setText("等這一批回來就停…")

    def _finish(self):
        self.busy = False
        self.stop_btn.setEnabled(False)
        parts = []
        if self.fixes:
            parts.append(f"找到 {len(self.fixes)} 段可以剪的，勾著的按〔加成剪點〕才會加。")
        elif not self.errors:
            parts.append("AI 沒找到可以剪的段落。")
        if self.stopped and self.queue:
            parts.append(f"停下來了：還有 {len(self.queue)} 批沒送。")
        if self.errors:
            parts.append(f"有 {len(self.errors)} 批沒成功：{self.errors[0]}")
        self.status.setText("".join(parts))
        self.all_box.setEnabled(bool(self.fixes))
        self.apply_btn.setEnabled(bool(self.fixes))
        self.refresh()

    # ---- 清單 ----
    def _add_row(self, fix):
        row = CutRow(fix, self.list_host)
        row.go_btn.clicked.connect(lambda _c=False, r=row: self.preview(r))
        self.list_lay.insertWidget(self.list_lay.count() - 1, row)
        self.rows.append(row)
        self._sync_hint()
        self.fixes.append(fix)

    def _clear_rows(self):
        for row in self.rows:
            row.setParent(None)
            row.deleteLater()
        self.rows, self.fixes = [], []

    def _check_all(self, on):
        for row in self.rows:
            row.box.setChecked(on)

    def picked(self):
        """勾著的建議。"""
        return [row.fix for row in self.rows if row.box.isChecked()]

    def preview(self, row):
        """〔聽聽看〕：播放頭跳到這一段的開頭（不播放、不改剪點）。回傳跳到的秒數。"""
        ms = int(round(row.fix["start"] * 1000))
        self.player.player.setPosition(ms)
        self.player.timeline.set_position(ms)
        self.player.refresh_overlays(ms)
        return row.fix["start"]

    # ---- 加成剪點 ----
    def apply(self):
        """〔加成剪點〕：勾著的加進手動剪點（一步復原），打開「預覽剪後」。回傳加了幾段。"""
        picked = self.picked()
        if not picked:
            self.status.setText("沒有勾任何一段。")
            return 0
        new = aicuts.with_cuts(self.player.manual_cuts, picked, self.player.media_duration() or None)
        if not self.player._set_manual_cuts(new):
            self.status.setText("這幾段已經都剪掉了。")
            return 0
        self.player.preview_cut_box.setChecked(True)  # 剪了就要聽得到剪完的樣子
        seconds = sum(s["end"] - s["start"] for s in picked)
        note = f"加了 {len(picked)} 段剪點（約 {seconds:.1f} 秒），按 Ctrl+Z 一次全部退回；剪點可以停用、拖邊。"
        self.status.setText(note)
        self.player._status(note, 8000)
        done = {id(f) for f in picked}
        for row in list(self.rows):
            if id(row.fix) in done:
                self.rows.remove(row)
                self.fixes.remove(row.fix)
                row.setParent(None)
                row.deleteLater()
        self.apply_btn.setEnabled(bool(self.rows))
        self.all_box.setEnabled(bool(self.rows))
        return len(picked)

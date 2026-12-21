# -*- coding: utf-8 -*-
"""
AI 校對字幕（剪輯器 E-14c2）：編輯 →〔AI 校對字幕…〕。

字幕文字一批一批送給 AI（規則在 `subtitle/aiproof.py`），建議一條一條列出來：勾著的按〔套用勾選的〕才改，
整批是一步復原（Ctrl+Z 一次全部退回）；只改一處的可以〔存為自動修正〕（之後生成字幕自動改）。
送出前寫明會送什麼、送去哪；第一次按〔開始校對〕就是同意送出。AI 助手沒開、「字幕輔助」關掉、只限本機卻用雲端
時不能按，寫原因。在背景跑（不卡畫面），可以〔停下來〕（已經回來的建議照樣列）。
"""
import html

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from gui_qt import ai_empty, ai_setup
from gui_qt import ai_dialog
from gui_qt.ai_dialog import AIJob
from gui_qt.timeline import palette_theme
from subtitle import aiassist, aiproof, correctionrules, designtokens

INTRO = ("AI 找錯字、同音字、專有名詞寫錯；建議一條一條列出來，勾著的按〔套用勾選的〕才改，可以 Ctrl+Z 一次全部退回。"
         "AI 也會看錯，套用前請看一下。")
MAX_TOKENS = 4000


def diff_html(old, new, theme="light"):
    """一條建議的差別：刪掉的紅色加刪除線、加上的強調色加底線；換行顯示成「 / 」。"""
    tokens = designtokens.TOKENS[theme]
    parts = []
    for kind, text in aiproof.diff(old, new):
        text = html.escape(text).replace("\n", " / ")
        if kind == "del":
            parts.append(f'<span style="color:{tokens["danger"]}; text-decoration:line-through">{text}</span>')
        elif kind == "add":
            parts.append(f'<span style="color:{tokens["accent"]}; text-decoration:underline; font-weight:600">{text}</span>')
        else:
            parts.append(text)
    return "".join(parts)
EMPTY_HINT = "按〔開始校對〕之後，AI 建議改的句子會列在這裡；勾選後按〔套用勾選的〕才會改。"


class FixRow(QFrame):
    """一條建議：勾選框（預設勾著）、第幾句、差別、原因、〔存為自動修正〕（只改一處才能按）。"""

    def __init__(self, fix, theme, parent=None):
        super().__init__(parent)
        self.fix = fix
        self.setObjectName("aiProofRow")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(2)
        top = QHBoxLayout()
        self.box = QCheckBox(f"第 {fix['index'] + 1} 句")
        self.box.setChecked(True)
        top.addWidget(self.box)
        why = QLabel(fix["why"])
        why.setProperty("secondary", True)
        top.addWidget(why)
        top.addStretch(1)
        self.rule = aiproof.rule_of(fix["old"], fix["new"])
        self.rule_btn = QPushButton("存為自動修正")
        self.rule_btn.setEnabled(self.rule is not None)
        self.rule_btn.setToolTip(f"存一條規則「{self.rule[0]} → {self.rule[1]}」：之後每次生成字幕自動改（不會動到現在的字幕）"
                                 if self.rule else "改了好幾處或只是加字，不能存成一條規則")
        top.addWidget(self.rule_btn)
        lay.addLayout(top)
        self.text = QLabel(diff_html(fix["old"], fix["new"], theme))
        self.text.setTextFormat(Qt.RichText)
        self.text.setWordWrap(True)
        lay.addWidget(self.text)


class AIProofDialog(QDialog):
    """AI 校對字幕。player＝播放器面板（拿字幕、套用、設定）。"""

    def __init__(self, player, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AI 校對字幕")
        self.setObjectName("aiProofDialog")
        self.setMinimumSize(520, 460)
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
        self.start_btn = QPushButton("開始校對")
        self.start_btn.setProperty("role", "primary")
        self.stop_btn = QPushButton("停下來")
        self.stop_btn.setEnabled(False)
        self.all_box = QCheckBox("全部勾選")
        self.all_box.setChecked(True)
        self.all_box.setEnabled(False)
        self.apply_btn = QPushButton("套用勾選的")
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
        why = aiassist.blocked_reason(aiproof.FEATURE, self.player._config)
        if why:
            return why
        if not self.player.cues:
            return "還沒有字幕：先生成或載入字幕"
        return ""

    def refresh(self):
        """隱私說明、〔開始校對〕能不能按。"""
        ai_setup.sync(self.setup_btn, self, aiproof.FEATURE, self.player._config)
        why = self.blocked_reason()
        section = aiassist.settings_of(self.player._config)
        count = len(self.player.cues)
        if why:
            self.privacy.setText(f"現在不能用：{why}")
        else:
            self.privacy.setText(f"會送出：{aiproof.what_is_sent(count)}\n送到：{aiassist.destination(section)}")
        self.start_btn.setEnabled(not why and not self.busy)
        if not self.busy and not self.fixes and not self.status.text():
            self.status.setText("按〔開始校對〕送出；第一次送出就是同意上面寫的。")
        self._sync_hint()
        return why

    def _sync_hint(self):
        """結果清單空的時候顯示說明（E-28a）。"""
        ai_empty.sync(self.empty_hint, bool(self.rows), self.busy, self.ran)

    # ---- 送出 ----
    def start(self):
        """〔開始校對〕：整份字幕切批、一批一批送。回傳有沒有開始。"""
        if self.busy or self.refresh():
            return False
        self._clear_rows()
        self.sent_cues = [dict(c) for c in self.player.cues]
        self.queue = aiproof.batches(self.sent_cues)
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
        system, user = aiproof.build_prompt(texts)
        factory = ai_dialog.CLIENT_FACTORY
        cues = self.sent_cues
        self.job.start("proof", lambda: aiproof.parse_reply(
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
            parts.append(f"找到 {len(self.fixes)} 處建議，勾著的按〔套用勾選的〕才改。")
        elif not self.errors:
            parts.append("AI 沒找到要改的地方。")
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
        row = FixRow(fix, palette_theme(self), self.list_host)
        row.rule_btn.clicked.connect(lambda _c=False, r=row: self.save_rule(r))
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

    # ---- 套用 ----
    def apply(self):
        """〔套用勾選的〕：整批一步復原。中間被改過的那句不套（照實講）。回傳改了幾句。"""
        picked = self.picked()
        if not picked:
            self.status.setText("沒有勾任何一條。")
            return 0
        new, changed = aiproof.apply(self.player.cues, picked)
        count = self.player.apply_cues(new) if changed else 0
        skipped = len(picked) - len(changed)
        note = f"改了 {count} 句，按 Ctrl+Z 一次全部退回。" if count else "沒有改到任何一句。"
        if skipped:
            note += f"有 {skipped} 句在建議之後被改過，沒有套。"
        self.status.setText(note)
        self.player._status(note, 8000)
        done = {f["index"] for f in picked}
        for row in list(self.rows):
            if row.fix["index"] in done:
                self.rows.remove(row)
                self.fixes.remove(row.fix)
                row.setParent(None)
                row.deleteLater()
        self.apply_btn.setEnabled(bool(self.rows))
        self.all_box.setEnabled(bool(self.rows))
        return count

    def save_rule(self, row):
        """〔存為自動修正〕：存一條規則（同一個「尋找」再存＝換掉舊的）。回傳有沒有存。"""
        if row.rule is None:
            return False
        cfg = self.player._config
        rules, error = correctionrules.save_rule(cfg.get("corrections"), row.rule[0], row.rule[1], False)
        if error:
            self.status.setText(error)
            return False
        cfg["corrections"] = rules  # 寫進這次開啟的設定；關掉 Qt 版時存回 config.json
        row.rule_btn.setEnabled(False)
        row.rule_btn.setText("已存")
        self.status.setText(f"已存自動修正規則「{row.rule[0]} → {row.rule[1]}」（共 {len(rules)} 條），之後每次生成字幕自動套用。")
        return True

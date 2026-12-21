# -*- coding: utf-8 -*-
"""
AI 指令列（剪輯器 E-14d2）：編輯 →〔AI 指令…〕（Ctrl+K）。

打一句話（「字幕改成黃字黑邊」「每個剪點加溶接」「音樂調小一點」「第 3 到 5 句刪掉」）→ 按〔問 AI〕→ AI 只能從程式現有的
動作裡挑（規則在 `subtitle/aicommand.py`），**先列出要做的步驟**，不收的、做不到的照實寫；按〔照做〕才做。
做完可以〔復原這次〕整批退回（之後又改過別的就不行，改用 Ctrl+Z 一步一步退）。
送出前寫明送什麼、送去哪（只送那句話、動作清單、字幕有幾句）。AI 助手沒開、「剪輯建議」關掉、只限本機用雲端時不能問，寫原因。
"""
import copy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton, QVBoxLayout,
)

from gui_qt import ai_empty, ai_setup
from gui_qt import ai_dialog
from gui_qt.ai_dialog import AIJob
from subtitle import aiassist, aicommand, assemble

INTRO = ("用一句話叫程式做事，例如「字幕改成黃字黑邊」「每個剪點加溶接」「音樂調小一點」「第 3 到 5 句刪掉」。"
         "AI 只會從程式現有的動作裡挑，先列給你看，按〔照做〕才會改。")
EXAMPLES = ("字幕改成黃字黑邊", "每個剪點加溶接", "音樂調小一點", "第 3 到 5 句刪掉")
MAX_TOKENS = 1500


class StepError(Exception):
    """這一步現在做不了（原因給使用者看）。"""
EMPTY_HINT = "輸入一句話按〔問 AI〕之後，AI 打算做的步驟會列在這裡；看過沒問題再按〔照做〕。"


class AICommandDialog(QDialog):
    """AI 指令列。editor＝剪輯器視窗（拿播放器面板、設定、存樣式）。"""

    def __init__(self, editor, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AI 指令")
        self.setObjectName("aiCommandDialog")
        self.setMinimumSize(560, 420)
        self.editor = editor
        self.player = editor.player_panel
        self.job = AIJob(self)
        self.job.done.connect(self._on_done)
        self.busy = False
        self.ran = False  # E-28a：問過一次就不再顯示空清單說明
        self.steps = []
        self.asked_cues = -1    # 問的時候字幕有幾句（刪字幕要對得上）
        self.undo_plan = None   # 〔復原這次〕要做的：{"mark", "count", "restore": [函式...]}

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)
        intro = QLabel(INTRO)
        intro.setWordWrap(True)
        lay.addWidget(intro)
        row = QHBoxLayout()
        self.command_edit = QLineEdit()
        self.command_edit.setPlaceholderText("例如：" + "、".join(EXAMPLES))
        self.command_edit.setMaxLength(aicommand.MAX_COMMAND_CHARS)
        self.command_edit.returnPressed.connect(self.ask)
        self.command_edit.textChanged.connect(lambda _t: self.refresh())
        self.ask_btn = QPushButton("問 AI")
        self.ask_btn.setProperty("role", "primary")
        self.ask_btn.clicked.connect(self.ask)
        row.addWidget(self.command_edit, 1)
        row.addWidget(self.ask_btn)
        lay.addLayout(row)
        self.privacy = QLabel()
        self.privacy.setWordWrap(True)
        self.privacy.setProperty("secondary", True)
        lay.addWidget(self.privacy)
        self.setup_btn = ai_setup.button(self)  # E-24a：AI 沒開時直接打開設定
        lay.addWidget(self.setup_btn, 0, Qt.AlignLeft)
        self.status = QLabel()
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.step_list = QListWidget()
        self.step_list.setObjectName("aiCommandSteps")
        lay.addWidget(self.step_list, 1)
        self.empty_hint = ai_empty.overlay(self.step_list, EMPTY_HINT)
        self.problems = QLabel()
        self.problems.setWordWrap(True)
        self.problems.setProperty("secondary", True)
        self.problems.setVisible(False)
        lay.addWidget(self.problems)
        buttons = QHBoxLayout()
        self.run_btn = QPushButton("照做")
        self.run_btn.setProperty("role", "primary")
        self.run_btn.setEnabled(False)
        self.undo_btn = QPushButton("復原這次")
        self.undo_btn.setEnabled(False)
        self.close_btn = QPushButton("關閉")
        buttons.addStretch(1)
        buttons.addWidget(self.undo_btn)
        buttons.addWidget(self.run_btn)
        buttons.addWidget(self.close_btn)
        lay.addLayout(buttons)
        self.run_btn.clicked.connect(self.run)
        self.undo_btn.clicked.connect(self.undo_last)
        self.close_btn.clicked.connect(self.reject)
        self.refresh()

    # ---- 狀態 ----
    def blocked_reason(self):
        return aiassist.blocked_reason(aicommand.FEATURE, self.player._config)

    def refresh(self):
        """隱私說明、〔問 AI〕能不能按、〔復原這次〕還能不能用。回傳不能問的原因（能問是 ""）。"""
        ai_setup.sync(self.setup_btn, self, aicommand.FEATURE, self.player._config)
        why = self.blocked_reason()
        section = aiassist.settings_of(self.player._config)
        command = self.command_edit.text()
        if why:
            self.privacy.setText(f"現在不能用：{why}")
        else:
            self.privacy.setText(f"會送出：{aicommand.what_is_sent(command)}\n送到：{aiassist.destination(section)}")
        self.ask_btn.setEnabled(not why and not self.busy and bool(aicommand.clean_command(command)))
        self.undo_btn.setEnabled(self._can_undo())
        self._sync_hint()
        return why

    def _sync_hint(self):
        """步驟清單空的時候顯示說明（E-28a）。"""
        ai_empty.sync(self.empty_hint, self.step_list.count() > 0, self.busy, self.ran, ai_empty.COMMAND_BUSY)

    # ---- 問 AI ----
    def ask(self):
        """〔問 AI〕：送那句話，回來的步驟列出來（還不做）。回傳有沒有送。"""
        command = aicommand.clean_command(self.command_edit.text())
        if self.busy or self.refresh() or not command:
            return False
        self.busy = True
        self.ran = True
        self.steps = []
        self.step_list.clear()
        self.problems.setVisible(False)
        self.run_btn.setEnabled(False)
        self.ask_btn.setEnabled(False)
        self.status.setText("AI 正在想要怎麼做…")
        self._sync_hint()
        self.asked_cues = len(self.player.cues)
        conn = aiassist.connection(aiassist.settings_of(self.player._config))
        system, user = aicommand.build_prompt(command, self.asked_cues)
        factory = ai_dialog.CLIENT_FACTORY
        count = self.asked_cues
        self.job.start("command", lambda: aicommand.parse_reply(
            aiassist.ask(conn, system, user, max_tokens=MAX_TOKENS, client_factory=factory), count))
        return True

    def _on_done(self, _name, result, error):
        self.busy = False
        if error or result is None:
            self.status.setText(f"沒成功：{error or '讀不懂回覆'}")
            self.refresh()
            return
        steps, problems, cannot = result
        self.steps = steps
        for n, step in enumerate(steps, 1):
            self.step_list.addItem(f"{n}. {aicommand.describe(step)}")
        notes = [f"沒收：{p}" for p in problems] + ([f"AI 說做不到：{cannot}"] if cannot else [])
        self.problems.setText("\n".join(notes))
        self.problems.setVisible(bool(notes))
        if steps:
            self.status.setText(f"AI 打算做 {len(steps)} 步，看過沒問題按〔照做〕。")
        else:
            self.status.setText("AI 沒有可以做的步驟。")
        self.run_btn.setEnabled(bool(steps))
        self.refresh()

    # ---- 照做 ----
    def run(self):
        """〔照做〕：一步一步做；做不了的那步跳過、照實講。回傳做了幾步。"""
        p = self.player
        if not self.steps:
            return 0
        if p.exporter.busy or p.track_exporter.busy or p.basket_busy():
            self.status.setText("正在輸出，等做完再照做。")
            return 0
        mark_before = p.history.mark()
        restore, done, skipped = [], 0, []
        for step in self.steps:
            try:
                back = self._do(step)
            except StepError as exc:
                skipped.append(f"{aicommand.describe(step)}：{exc}")
                continue
            done += 1
            if back is not None:
                restore.append(back)
        mark_after = p.history.mark()
        self.undo_plan = {"mark": mark_after, "count": mark_after[0] - mark_before[0], "restore": restore}
        self.steps = []
        self.run_btn.setEnabled(False)
        text = f"做了 {done} 步。" if done else "一步都沒做成。"
        if skipped:
            text += "沒做的：" + "；".join(skipped)
        self.status.setText(text)
        self.refresh()
        return done

    def _do(self, step):
        """做一步；回傳〔復原這次〕要怎麼退回（Ctrl+Z 記得到的回傳 None）。做不了拋 StepError。"""
        p, action, args = self.player, step["action"], step["args"]
        if action == "subtitle_style":
            before = dict(p._style)
            self._set_style(aicommand.merged_style(before, args))
            return lambda: self._set_style(before)
        if action == "seams":
            if not p.media_path:
                raise StepError("還沒開影片")
            before = (p.seam_combo.currentData() or "", dict(p.seam_overrides), dict(p.seam_lengths))
            self._set_seams(args["type"], {}, {})
            return lambda: self._set_seams(*before)
        if action == "main_volume":
            if not p.media_path:
                raise StepError("還沒開影片")
            before = p.main_volume
            p.set_main_volume(aicommand.new_volume(before, args, assemble.MAX_MAIN_VOLUME))
            return lambda: p.set_main_volume(before)
        if action == "music_volume":
            if not p.tracks["music"]:
                raise StepError("時間軸上沒有音樂")
            if "music" in p.tracks_locked:
                raise StepError("音樂軌鎖住了")
            music = copy.deepcopy(p.tracks["music"])
            for item in music:
                current = item.get("volume", assemble.DEFAULT_MUSIC_VOLUME)
                item["volume"] = aicommand.new_volume(current, args, assemble.MUSIC_MAX_VOLUME)
                keys = (item.get("keys") or {}).get("volume")
                for key in keys or ():  # 有音量關鍵影格：每個點照同一個比例（設成多少＝每個點都設成那樣）
                    key["v"] = aicommand.new_volume(key["v"], args, assemble.MUSIC_MAX_VOLUME)
            if music == p.tracks["music"]:
                raise StepError("音量本來就是這樣")
            p.history.end_merge()
            p.tracks["music"] = music
            p.refresh_tracks()  # 記一筆 Ctrl+Z
            return None
        # delete_cues
        if len(p.cues) != self.asked_cues:
            raise StepError("問完之後字幕的句數變了，句子編號對不上，請再問一次")
        if not p.delete_cues(args["from"] - 1, args["to"] - 1):
            raise StepError("句子編號超出範圍")
        return None

    def _set_style(self, style):
        self.player._config["subtitle_style"] = dict(style)
        self.player.set_style(style)
        self.player.styleApplied.emit()  # 字幕樣式的小視窗開著就跟著換

    def _set_seams(self, kind, overrides, lengths):
        p = self.player
        p.seam_overrides.clear()
        p.seam_overrides.update(overrides)
        p.seam_lengths.clear()  # E-13c3b2：個別接縫的長度跟著清掉／還原
        p.seam_lengths.update(lengths)
        p.set_seam_type(kind)
        p._on_seam_changed()  # 種類沒變時下拉不會通知

    # ---- 復原這次 ----
    def _can_undo(self):
        plan = self.undo_plan
        if not plan:
            return False
        mark = self.player.history.mark()
        return mark[0] == plan["mark"][0] and mark[1] is plan["mark"][1]

    def undo_last(self):
        """〔復原這次〕：剛剛照做的整批退回。之後又改過別的就不退（講一聲）。回傳有沒有退。"""
        if not self.undo_plan:
            return False
        if not self._can_undo():
            self.status.setText("照做之後又改過別的，不能整批退回了：請用 Ctrl+Z 一步一步退。")
            self.undo_plan = None
            self.refresh()
            return False
        plan, self.undo_plan = self.undo_plan, None
        for _ in range(plan["count"]):
            self.player.undo()
        for back in reversed(plan["restore"]):
            back()
        self.status.setText("剛剛那次已經整批退回。")
        self.refresh()
        return True

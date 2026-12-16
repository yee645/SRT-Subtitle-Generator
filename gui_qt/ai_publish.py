# -*- coding: utf-8 -*-
"""
AI 產生發佈資訊（剪輯器 E-14c3b）：檔案 →〔AI 產生發佈資訊…〕。

照字幕內容建議標題（三個挑一個，也可以自己改）、說明（含章節與 hashtag，可以改）、標籤；規則在 `subtitle/aipublish.py`。
**不會自己上傳或改任何東西**：使用者看過、改好，按〔複製〕貼到 YouTube。改的時候下面即時跑現有的發佈健檢
（標題長度、說明欄位元組、hashtag 上限、標籤預算），不合規則的照實講。章節可以〔存成審片標記〕（時間軸上看得到、
之後可以從標記加進切片籃）。送出前寫明送什麼、送去哪；按〔產生〕才送。
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
    QVBoxLayout,
)

from gui_qt import ai_setup
from gui_qt import ai_dialog
from gui_qt.ai_dialog import AIJob
from subtitle import aiassist, aipublish, playhead

INTRO = ("AI 照字幕內容建議標題、說明、章節與標籤。看過、改好再按〔複製〕貼到 YouTube；程式不會自己上傳。"
         "AI 只看得到字幕，寫錯或誇大的地方請自己改。")
MAX_TOKENS = 3000


class AIPublishDialog(QDialog):
    """AI 產生發佈資訊。player＝播放器面板（拿字幕、片長、加審片標記、設定）。"""

    def __init__(self, player, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AI 產生發佈資訊")
        self.setObjectName("aiPublishDialog")
        self.setMinimumSize(560, 560)
        self.player = player
        self.result = None
        self.busy = False
        self.job = AIJob(self)
        self.job.done.connect(self._on_done)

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
        form = QFormLayout()
        form.setSpacing(8)
        self.title_box = QComboBox()
        self.title_box.setEditable(True)
        self.title_box.setToolTip("AI 建議的三個標題，選一個或直接改")
        self.desc_edit = QPlainTextEdit()
        self.desc_edit.setToolTip("說明欄：說明、章節、hashtag（可以直接改）")
        self.tags_edit = QLineEdit()
        self.tags_edit.setToolTip("標籤（逗號分開）")
        form.addRow("標題", self.title_box)
        form.addRow("說明", self.desc_edit)
        form.addRow("標籤", self.tags_edit)
        lay.addLayout(form, 1)
        self.problems = QLabel()
        self.problems.setWordWrap(True)
        lay.addWidget(self.problems)
        row = QHBoxLayout()
        self.go_btn = QPushButton("產生")
        self.go_btn.setProperty("role", "primary")
        self.copy_title_btn = QPushButton("複製標題")
        self.copy_desc_btn = QPushButton("複製說明")
        self.copy_tags_btn = QPushButton("複製標籤")
        self.markers_btn = QPushButton("章節存成審片標記")
        self.markers_btn.setToolTip("每一章的開頭加一個審片標記，備註是章節標題（已經有標記的地方不重複加）")
        self.close_btn = QPushButton("關閉")
        for w in (self.go_btn, self.copy_title_btn, self.copy_desc_btn, self.copy_tags_btn, self.markers_btn):
            row.addWidget(w)
        row.addStretch(1)
        row.addWidget(self.close_btn)
        lay.addLayout(row)
        self.go_btn.clicked.connect(self.start)
        self.copy_title_btn.clicked.connect(lambda _c=False: self.copy("title"))
        self.copy_desc_btn.clicked.connect(lambda _c=False: self.copy("description"))
        self.copy_tags_btn.clicked.connect(lambda _c=False: self.copy("tags"))
        self.markers_btn.clicked.connect(self.save_markers)
        self.close_btn.clicked.connect(self.reject)
        self.title_box.currentTextChanged.connect(lambda _t: self._check())
        self.desc_edit.textChanged.connect(self._check)
        self.tags_edit.textChanged.connect(lambda _t: self._check())
        self.refresh()

    def blocked_reason(self):
        why = aiassist.blocked_reason(aipublish.FEATURE, self.player._config)
        if why:
            return why
        if not self.player.cues:
            return "還沒有字幕：先生成或載入字幕"
        return ""

    def refresh(self):
        """隱私說明、按鈕能不能按。回傳不能產生的原因（能就是 ""）。"""
        ai_setup.sync(self.setup_btn, self, aipublish.FEATURE, self.player._config)
        why = self.blocked_reason()
        if why:
            self.privacy.setText(f"現在不能用：{why}")
        else:
            section = aiassist.settings_of(self.player._config)
            self.privacy.setText(f"會送出：{aipublish.what_is_sent(len(self.player.cues))}\n"
                                 f"送到：{aiassist.destination(section)}")
        self.go_btn.setEnabled(not why and not self.busy)
        has = self.result is not None
        for w in (self.title_box, self.desc_edit, self.tags_edit, self.copy_title_btn, self.copy_desc_btn,
                  self.copy_tags_btn):
            w.setEnabled(has and not self.busy)
        self.markers_btn.setEnabled(has and bool(self.result["chapters"]) and bool(self.player.media_path)
                                    and not self.busy)
        if not has and not self.busy and not self.status.text():
            self.status.setText("按〔產生〕送出；第一次送出就是同意上面寫的。")
        return why

    def start(self):
        """〔產生〕：回傳有沒有送出。"""
        if self.busy or self.refresh():
            return False
        parts = aipublish.blocks(self.player.cues)
        duration = self.player.media_duration() or (max(float(c.get("end", 0)) for c in self.player.cues) or None)
        conn = aiassist.connection(aiassist.settings_of(self.player._config))
        system, user = aipublish.build_prompt(parts)
        factory = ai_dialog.CLIENT_FACTORY
        self.busy = True
        self.status.setText("AI 正在讀字幕、想標題…")
        self.refresh()
        self.job.start("publish", lambda: aipublish.parse_reply(
            aiassist.ask(conn, system, user, max_tokens=MAX_TOKENS, client_factory=factory), parts, duration))
        return True

    def _on_done(self, _name, result, error):
        self.busy = False
        if error or result is None:
            self.status.setText(f"沒成功：{error or '讀不懂回覆'}")
            self.refresh()
            return
        self.result = result
        self.title_box.blockSignals(True)
        self.title_box.clear()
        self.title_box.addItems(result["titles"])
        self.title_box.blockSignals(False)
        self.desc_edit.setPlainText(aipublish.full_description(result))
        self.tags_edit.setText(", ".join(result["tags"]))
        chapters = len(result["chapters"])
        self.status.setText(f"好了：{len(result['titles'])} 個標題、{chapters} 章、{len(result['tags'])} 個標籤。"
                            + ("" if chapters else "字幕的段落不夠分出 3 章，沒有放章節。") + "看過、改好再複製。")
        self.refresh()
        self._check()

    def tags(self):
        return [t.strip() for t in self.tags_edit.text().replace("，", ",").split(",") if t.strip()]

    def _check(self):
        """改的時候即時跑發佈健檢：不合規則的列出來。"""
        if self.result is None:
            self.problems.setText("")
            return []
        problems = aipublish.check(self.title_box.currentText(), self.desc_edit.toPlainText(), self.tags())
        self.problems.setText("\n".join("✘ " + p for p in problems) if problems else "✔ 標題、說明、標籤都在 YouTube 的上限內")
        return problems

    def copy(self, what):
        """〔複製標題／說明／標籤〕。回傳複製的文字。"""
        text = {"title": self.title_box.currentText(), "description": self.desc_edit.toPlainText(),
                "tags": ", ".join(self.tags())}[what]
        QApplication.clipboard().setText(text)
        self.status.setText({"title": "標題", "description": "說明", "tags": "標籤"}[what] + "複製好了，可以貼到 YouTube。")
        return text

    def save_markers(self):
        """〔章節存成審片標記〕：回傳加了幾個（已經有的不重複）。"""
        if not self.result or not self.result["chapters"] or not self.player.media_path:
            return 0
        before = len(self.player.markers)
        for marker in aipublish.chapter_markers(self.result["chapters"]):
            if playhead.marker_index_near(self.player.markers, marker["t"]) < 0:  # 已經有的不動（備註是使用者寫的）
                self.player.add_marker(marker["t"], marker["note"])
        added = len(self.player.markers) - before
        self.status.setText(f"加了 {added} 個審片標記（時間軸上的小旗子）。" if added else "那些時間已經都有審片標記了。")
        return added

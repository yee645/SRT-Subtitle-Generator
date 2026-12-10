# -*- coding: utf-8 -*-
"""
專案模板（剪輯器 E-13h1；E-13h2a 加片頭片尾文字）：檔案 →〔專案模板…〕。左邊列內建與自己的模板，右邊寫它會設成什麼；
〔套用〕一次換好字幕外觀、底條、字幕動畫、整支轉場、主片的畫面特效，套完照樣能自己微調；
〔還原套用前〕放回按〔套用〕之前的樣子（這幾項跟畫面調整一樣不進 Ctrl+Z）；
〔把目前的樣子存成模板…〕存成自己的（設定檔 `qt_project_templates`，關程式時寫進 config.json）。

規則在 `subtitle/projtemplates.py`；套用的動作在 editor（`apply_project_template`）。
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QInputDialog, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout,
)

from subtitle import projtemplates

INTRO = ("一次套好字幕外觀、底條、字幕動畫、轉場、畫面特效與片頭片尾的文字，套完照樣可以自己微調。"
         "字幕文字、剪點、素材、字型、重點字詞與自己加的文字都不會動。")
NOW_MARK = "　（目前）"
APPLY_TIP = "把這一組套到目前的專案（還沒開影片時只換字幕外觀，不放文字）"
UNDO_TIP = "放回按〔套用〕之前的字幕外觀、轉場、畫面特效與文字（前三項不進 Ctrl+Z）"
SAVE_TIP = "把現在的字幕外觀、轉場與畫面特效存成自己的模板，之後每個專案都能套"
DELETE_TIP = "刪掉這個自己的模板（內建的刪不掉）"


class ProjectTemplatesDialog(QDialog):
    """專案模板。editor 要有 config_data、project_look()、apply_project_template(template)、restore_project_look(look)。"""

    def __init__(self, editor, parent=None):
        super().__init__(parent)
        self.setWindowTitle("專案模板")
        self.setObjectName("projectTemplatesDialog")
        self.editor = editor
        self.before = None  # 上一次〔套用〕之前的樣子（〔還原套用前〕用）

        intro = QLabel(INTRO)
        intro.setWordWrap(True)
        intro.setProperty("secondary", True)
        self.list = QListWidget()
        self.list.setMinimumWidth(180)
        self.list.setSpacing(3)  # 一列一列分開一點，比較好點
        self.list.currentItemChanged.connect(lambda *_a: self._show_detail())
        self.list.itemDoubleClicked.connect(lambda *_a: self.apply_selected())
        self.title = QLabel()
        font = self.title.font()
        font.setBold(True)
        self.title.setFont(font)
        self.tip = QLabel()
        self.tip.setWordWrap(True)
        self.tip.setProperty("secondary", True)
        self.detail = QLabel()
        self.detail.setWordWrap(True)
        self.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setProperty("secondary", True)

        self.apply_btn = QPushButton("套用")
        self.apply_btn.setProperty("role", "primary")
        self.apply_btn.setToolTip(APPLY_TIP)
        self.apply_btn.clicked.connect(self.apply_selected)
        self.undo_btn = QPushButton("還原套用前")
        self.undo_btn.setToolTip(UNDO_TIP)
        self.undo_btn.clicked.connect(self.restore_before)
        self.save_btn = QPushButton("把目前的樣子存成模板…")
        self.save_btn.setToolTip(SAVE_TIP)
        self.save_btn.clicked.connect(self.save_current)
        self.delete_btn = QPushButton("刪除")
        self.delete_btn.setToolTip(DELETE_TIP)
        self.delete_btn.clicked.connect(self.delete_selected)
        close_btn = QPushButton("關閉")
        close_btn.clicked.connect(self.accept)

        right = QVBoxLayout()
        right.addWidget(self.title)
        right.addWidget(self.tip)
        right.addWidget(self.detail)
        right.addStretch(1)
        right.addWidget(self.note)
        row = QHBoxLayout()
        row.addWidget(self.list, 2)
        row.addLayout(right, 3)
        buttons = QHBoxLayout()
        buttons.addWidget(self.save_btn)
        buttons.addWidget(self.delete_btn)
        buttons.addStretch(1)
        buttons.addWidget(self.undo_btn)
        buttons.addWidget(self.apply_btn)
        buttons.addWidget(close_btn)
        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addLayout(row, 1)
        layout.addLayout(buttons)
        self.resize(620, 400)
        self.refresh()

    # ---- 清單 ----
    def user_items(self):
        return projtemplates.normalize_user(self.editor.config_data.get(projtemplates.CONFIG_KEY))

    def templates(self):
        return projtemplates.all_templates(self.editor.config_data.get(projtemplates.CONFIG_KEY))

    def current_code(self):
        return projtemplates.current(self.templates(), **self.editor.project_look())

    def refresh(self, select=None):
        """重列清單；select（代號）沒給就留在原本選的那一個，都沒有選第一個。"""
        keep = select or self.selected_code()
        now = self.current_code()
        self.list.blockSignals(True)
        self.list.clear()
        for t in self.templates():
            mine = t["code"].startswith(projtemplates.USER_PREFIX)
            text = ("★ " if mine else "") + t["name"] + (NOW_MARK if t["code"] == now else "")
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, t["code"])
            item.setToolTip(t["tip"] or "自己存的模板")
            self.list.addItem(item)
        self.list.blockSignals(False)
        codes = [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]
        self.list.setCurrentRow(codes.index(keep) if keep in codes else 0)
        self._show_detail()

    def selected_code(self):
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item is not None else ""

    def selected(self):
        code = self.selected_code()
        return next((t for t in self.templates() if t["code"] == code), None)

    def _show_detail(self):
        t = self.selected()
        mine = bool(t) and t["code"].startswith(projtemplates.USER_PREFIX)
        self.title.setText(t["name"] if t else "")
        self.tip.setText((t["tip"] or "自己存的模板") if t else "")
        self.detail.setText("\n".join(projtemplates.describe(t)) if t else "")
        self.apply_btn.setEnabled(t is not None)
        self.delete_btn.setEnabled(mine)
        self.undo_btn.setEnabled(self.before is not None)

    # ---- 動作 ----
    def apply_selected(self):
        """〔套用〕選的那一個。回傳有沒有套上。"""
        t = self.selected()
        if t is None:
            return False
        before = self.editor.project_look()
        if not self.editor.apply_project_template(t):
            self.note.setText("輸出中，等輸出完再套用。")
            return False
        self.before = before
        self.note.setText(f"已套用「{t['name']}」。不喜歡可以按〔還原套用前〕。")
        self.refresh(select=t["code"])
        return True

    def restore_before(self):
        """〔還原套用前〕。回傳有沒有還原。"""
        if self.before is None:
            return False
        if not self.editor.restore_project_look(self.before):
            self.note.setText("輸出中，等輸出完再還原。")
            return False
        self.before = None
        self.note.setText("已放回套用前的樣子。")
        self.refresh()
        return True

    def _ask_name(self, suggestion):
        """問模板名稱（測試換掉）。回傳名稱；取消回傳 ""。"""
        name, ok = QInputDialog.getText(self, "存成模板", "模板名稱：", text=suggestion)
        return name if ok else ""

    def save_current(self):
        """〔把目前的樣子存成模板…〕。回傳存好的模板；取消或不合理回傳 None。"""
        n = len(self.user_items()) + 1
        name = self._ask_name(f"我的模板 {n}")
        if not name.strip():
            return None
        try:
            result = projtemplates.capture(name, self.editor.config_data.get(projtemplates.CONFIG_KEY),
                                           **self.editor.project_look())
        except projtemplates.TemplateError as exc:
            self.note.setText(f"沒有存：{exc}")
            return None
        self.editor.config_data[projtemplates.CONFIG_KEY] = result["items"]
        self.note.setText(f"已存成「{result['template']['name']}」，關程式時寫進設定檔。")
        self.refresh(select=result["template"]["code"])
        return result["template"]

    def delete_selected(self):
        """〔刪除〕自己的模板。回傳有沒有刪。"""
        t = self.selected()
        if t is None or not t["code"].startswith(projtemplates.USER_PREFIX):
            return False
        self.editor.config_data[projtemplates.CONFIG_KEY] = projtemplates.remove(
            t["code"], self.editor.config_data.get(projtemplates.CONFIG_KEY))
        self.note.setText(f"已刪掉「{t['name']}」。")
        self.refresh(select="")
        return True

# -*- coding: utf-8 -*-
"""
剪輯器 E-16h2：檔案 →〔設定包匯出…〕〔設定包匯入…〕（核心在 `subtitle/settingspack.py`）。

一個小視窗兩種用法：
* 匯出：勾要帶哪幾組（目前有設定的才能勾）→〔存成設定包…〕問存到哪（預設「SRT設定包.srtpack」）。
* 匯入：先選檔，讀得出來才開窗；上面寫設定包裡有什麼（`describe`）、讀檔時略過了什麼，勾要套哪幾組 →〔匯入〕
  改進這次開啟的設定（關掉時存回 config.json），下面寫改了哪些、要注意什麼。不含金鑰（核心擦三次）。
有些面板開著時是照開啟時的設定畫的：匯入後寫明「重開剪輯器後全部看得到」。顏色只用色票名稱（樣式表照主題）。
"""
from __future__ import annotations

import os

from PySide6.QtWidgets import QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from subtitle import settingspack

EXPORT_NOTE = ("勾要帶給同事的設定，存成一個檔（不含任何金鑰；輸出資料夾是這台電腦的路徑，不帶；"
               "翻譯只帶術語表，不帶翻譯服務與網址）。")
IMPORT_DONE = "已匯入：{what}。重開剪輯器後所有面板都會照新的設定；關掉時存回設定檔。"
DEFAULT_NAME = "SRT設定包" + settingspack.EXTENSION
FILTER = f"設定包 (*{settingspack.EXTENSION});;所有檔案 (*)"
KEY_NAMES = {"corrections": "詞庫", "subtitle_style": "字幕樣式", "segmentation": "斷句", "punctstyle": "標點",
             "presets": "樣式預設組", "active_preset": "目前的預設組", "automation": "輸出勾選",
             "qt_output_spec": "輸出規格", "qt_burn_cuts": "剪好的影片燒字幕", "shorts": "直式短片",
             "branding": "品牌套版", "qt_privacy": "隱私設定", "translate": "翻譯術語表"}


class SettingsPackDialog(QDialog):
    """mode 是 "export" 或 "import"（import 要給讀好的 pack 與讀檔時的問題）。"""

    def __init__(self, config, mode, pack=None, problem="", parent=None):
        super().__init__(parent)
        self.config = config
        self.mode = mode
        self.pack = pack
        self.setWindowTitle("設定包匯出" if mode == "export" else "設定包匯入")
        self.setMinimumWidth(420)
        self.setModal(False)
        col = QVBoxLayout(self)
        self.intro_label = QLabel(EXPORT_NOTE if mode == "export" else settingspack.describe(pack))
        self.intro_label.setWordWrap(True)
        col.addWidget(self.intro_label)
        self.problem_label = QLabel(f"讀檔時略過：{problem}" if problem else "")
        self.problem_label.setWordWrap(True)
        self.problem_label.setProperty("secondary", True)
        self.problem_label.setVisible(bool(problem))
        col.addWidget(self.problem_label)
        self.boxes = {}
        available = self._available()
        for code, name, _keys in settingspack.GROUPS:
            box = QCheckBox(name)
            box.setChecked(code in available)
            box.setEnabled(code in available)
            if code not in available:
                box.setToolTip("目前沒有這一組的設定" if mode == "export" else "設定包裡沒有這一組")
            box.toggled.connect(lambda _on: self._sync())
            self.boxes[code] = box
            col.addWidget(box)
        row = QHBoxLayout()
        row.addStretch(1)
        self.action_btn = QPushButton("存成設定包…" if mode == "export" else "匯入")
        self.action_btn.setProperty("role", "primary")
        self.action_btn.clicked.connect(lambda _c=False: self.run())
        row.addWidget(self.action_btn)
        self.close_btn = QPushButton("關閉")
        self.close_btn.clicked.connect(self.close)
        row.addWidget(self.close_btn)
        col.addLayout(row)
        self.result_label = QLabel("")
        self.result_label.setWordWrap(True)
        col.addWidget(self.result_label)
        self._sync()

    def _available(self):
        if self.mode == "import":
            return set((self.pack or {}).get("sections") or {})
        return settingspack.available(self.config)  # E-23d：術語表空白時那一組不能勾

    def groups(self):
        return [code for code, box in self.boxes.items() if box.isChecked() and box.isEnabled()]

    def _sync(self):
        self.action_btn.setEnabled(bool(self.groups()))

    def _ask_save_path(self):
        start = os.path.join(os.path.expanduser("~"), DEFAULT_NAME)
        path, _ = QFileDialog.getSaveFileName(self, "存成設定包", start, FILTER)
        return path

    def run(self, path=None):
        """匯出：寫檔（path 省略時問）；匯入：套進設定。回傳結果那一句（取消回傳 ""）。"""
        groups = self.groups()
        if not groups:
            return ""
        if self.mode == "import":
            changed, notes = settingspack.apply(self.config, self.pack, groups)
            what = "、".join(dict.fromkeys(KEY_NAMES.get(k, k) for k in changed)) or "沒有要改的（跟現在的一樣）"
            text = IMPORT_DONE.format(what=what) + ("".join(f"\n・{n}" for n in notes))
            self.changed = changed
        else:
            path = path or self._ask_save_path()
            if not path:
                return ""
            if not os.path.splitext(path)[1]:
                path += settingspack.EXTENSION
            try:
                text_out = settingspack.dumps(settingspack.build(self.config, groups))
                with open(path, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(text_out + "\n")
            except (OSError, settingspack.PackError) as exc:
                self.result_label.setText(f"沒有存成：{exc}")
                self.adjustSize()
                return self.result_label.text()
            names = "、".join(settingspack.GROUP_NAMES[g] for g in groups)
            text = f"存好了：{path}（{names}；不含任何金鑰）"
            self.saved_path = path
        self.result_label.setText(text)
        self.adjustSize()  # 結果那幾行加上去：視窗跟著長高，上面的說明不被擠掉
        return text


def ask_open_path(parent):
    path, _ = QFileDialog.getOpenFileName(parent, "選設定包", os.path.expanduser("~"), FILTER)
    return path


def read_pack(path):
    """讀設定包：回傳 (設定包, 讀檔時略過的, 錯誤)。讀不了或不是設定包：(None, "", 原因)。"""
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            text = fh.read()
    except OSError as exc:
        return None, "", f"讀不了這個檔：{exc}"
    try:
        pack, problem = settingspack.parse(text)
    except settingspack.PackError as exc:
        return None, "", str(exc)
    return pack, problem, ""

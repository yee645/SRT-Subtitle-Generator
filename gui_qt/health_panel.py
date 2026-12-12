# -*- coding: utf-8 -*-
"""
③健檢中心（3.0 第 11 項第八階段：先搬影片與字幕的檢查；第九、十階段：「修復此項」；第十一階段：
發佈文字與章節；第十二階段：封面圖）。

檢查與報告跟一般版同一份（`subtitle/healthcheck.py`，原 `gui/health_aggregator.py`）：同樣的項目、同樣
的門檻、同樣的「一定要修／建議修／通過」與準備度評級。這一頁檢查的對象就是②字幕頁開著的影片與字幕
（按「開始健檢」時現拿：逐句校對改到一半的會先套用，報告講的是現在的句子）。

系列一致性（多支影片彼此比對，第二十七階段）跟健檢性質不同（健檢看一支合不合格），跟一般版一樣另開一個
視窗（`gui_qt/series_dialog.py`），入口在封面圖下面。

封面圖在「封面圖」那塊加入（可多選，依分數排名，跟一般版同一套檢查；只要 ffmpeg，不必開影片）。加入的
圖只記在畫面上、不存檔，跟一般版一樣。

發佈文字（標題／說明欄／標籤）與章節在「發佈文字與章節」那塊另外貼（選填，填什麼檢什麼；只放在畫面上、
不存檔，跟一般版一樣）。「一鍵修正章節」直接改章節框的文字（在章節框按 Ctrl+Z 就還原），改完自動重新
健檢；健檢之後章節框又改過的話不修。

字幕類的修復（延長過快字幕、修重疊、標點、同步、術語）直接改②的字幕：整批是一步，②字幕頁按「復原」
（Ctrl+Z）就還原；改完自動重新健檢。健檢之後字幕又改過的話不修（結果講的是舊句子），請先重新健檢。

影音類的修復（音訊修復版、修剪頭尾、拉平音量）在背景用 ffmpeg 另外輸出一個新檔（原檔不動，檔名跟一般版
一樣，同名就加編號）。做好後問要不要在②換成修復版：換的話跟②「開影片」一樣（專案有沒存的變更先問；素材軌
與畫面調整會清掉，字幕留著）。修剪版的字幕時間不會跟著往前移，問的時候寫明。輸出到一半不能停（一般版也不
能），關視窗時先問。健檢之後②換過影片的話不修，請先重新健檢。修「整體響度」那筆時一併做響度正規化（預設
沒勾，照預設輸出聲音不會變大），只在那一次、不改記著的設定，畫面上寫明。

勾選哪幾項寫進這次開啟的設定（跟一般版同一個區塊；關掉 Qt 版時只把改過的區塊存回 config.json，見 app.py）。
"""
import os
import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QFileDialog, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QPlainTextEdit, QProgressBar, QPushButton, QSplitter, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from gui_qt.places import here
from subtitle import healthcheck as hc
from subtitle.errors import describe_exception
from subtitle.preflight import LEVEL_BAD, LEVEL_GOOD, LEVEL_WARN

# 一般版健檢中心的項目全部搬過來了（第十二階段補上封面）；系列一致性是另一個工具，不在這份清單裡
STAGE_CHECKS = tuple(hc.CHECK_DEFS)
IMAGE_FILTER = "圖片檔 (*.png *.jpg *.jpeg *.webp *.bmp);;所有檔案 (*)"  # 跟一般版的選檔一樣

LEVEL_LABELS = (("一定要修", LEVEL_BAD), ("建議修", LEVEL_WARN), ("通過", LEVEL_GOOD))
LEVEL_ICONS = {LEVEL_BAD: "✘", LEVEL_WARN: "⚠", LEVEL_GOOD: "✔"}
CHECK_COLUMNS = 3

PAGE_NOTE = ("檢查②字幕頁開著的影片與字幕：音訊、畫質、曝光、音量、節奏、字幕（CPS／行數／重疊）、"
             "廣告友善度、開場、可讀性、標點、語音同步、片尾、工商揭露、術語、檔名，跟一般版同一套門檻；"
             "發佈文字與章節在下面另外貼。可以直接按「修復此項」：字幕類直接改②的字幕，影音類另外輸出一個"
             "修復版，章節直接改章節框。封面圖在下面加入（可多選、依分數排名）。同一系列的多支影片彼此比對"
             "按封面圖下面的「系列一致性比對…」。")
PUBLISH_CLOSED = "▸ 發佈文字與章節（選填，填什麼檢什麼；點一下展開）"
PUBLISH_OPEN = "▾ 發佈文字與章節（選填，填什麼檢什麼；點一下收合）"
PUBLISH_NOTE = ("標籤用逗號分隔，就是 YouTube 後台那一欄的填法。說明欄上限算的是位元組，中文一個字佔 3 個。"
                "這裡貼的只放在畫面上、不存檔。")
THUMB_CLOSED = "▸ 封面圖（可多選，會依分數排名；點一下展開）"
THUMB_OPEN = "▾ 封面圖（可多選，會依分數排名；點一下收合）"
# E-17d：剪輯器裡「要跑哪些檢查」收成一列，〔開始健檢〕與結果一打開就看得到（四頁籤照舊攤開，這一列不顯示）
CHECKS_TITLE = "要跑哪些檢查（自動記憶）"
CHECKS_CLOSED = "▸ 要跑哪些檢查（勾了 {n} 項；點一下展開）"
CHECKS_OPEN = "▾ 要跑哪些檢查（自動記憶；點一下收合）"
CHECKS_OPEN_KEY = "qt_health_checks_open"
SERIES_NOTE = ("系列一致性比的是「多支影片彼此之間」（音量、解析度、亮度、色調有沒有哪一支偏離整批），"
               "跟上面的檢查（單支影片合不合格）性質不同，所以另開一個視窗、不併進下面的報告。")
THUMB_NOTE = "只要 ffmpeg、不必開影片。加入的圖只記在畫面上、不存檔；圖片本身不會被改。"
NOTHING = "先在②字幕頁開影片或載入字幕，或在下面貼發佈文字、章節、加入封面圖，這裡才有東西可以檢查。"
NONE_CHECKED = "請至少勾一項要跑的檢查。"
DETAIL_EMPTY = "（點上面一筆結果看詳情與建議）"
FIX_DEFAULT = "修復此項"
FIX_CUE_NOTE = "直接改②的字幕（整批一步，②字幕頁按「復原」就還原），改完自動重新健檢。"
FIX_MEDIA_NOTE = "另外輸出一個修復版（原檔不動），做好後問要不要在②換成它。輸出到一半不能停。"
FIX_LOUD_NOTE = ("這筆是整體響度：這次會一併做響度正規化，聲音才會真的變大（一般版要另外到進階設定勾，"
                 "預設沒勾）。")
FIX_STALE_MEDIA = "②在健檢之後換過影片了，結果講的是之前那支：請先按「開始健檢」重新檢查，再修復。"
FIX_NO_MEDIA = "②還沒開影片（或檔案找不到了），沒有東西可以修。"
FIX_NO_FFMPEG = "找不到 ffmpeg，輸出修復版需要它：請先按主視窗上方的「自動安裝 ffmpeg」。"
FIX_STALE = "字幕在健檢之後又改過了，結果講的是舊的句子：請先按「開始健檢」重新檢查，再修復。"
FIX_TEXT_NOTE = "直接改上面的章節文字（在章節框按 Ctrl+Z 就還原），改完自動重新健檢。"
FIX_STALE_TEXT = "章節文字在健檢之後又改過了，結果講的是舊的：請先按「開始健檢」重新檢查，再修正。"
FIX_NOTHING = "沒有可修復的內容（可能空檔不足，或已經符合規範）。"


class HealthWorker(QObject):
    """背景執行緒跑 healthcheck.run_health_scan；進度與結果用訊號送回主執行緒。"""

    progress = Signal(float, str)
    finished = Signal(object)  # run_health_scan 的結果
    failed = Signal(object)    # 例外

    def __init__(self, parent=None):
        super().__init__(parent)
        # 由畫面那邊（主執行緒）收到結果時才放下：在背景放下的話，結果還沒畫上去就「不忙」了
        self.busy = False

    def start(self, media_path, cues, config, keys, publish=None, image_paths=None):
        self.busy = True
        threading.Thread(target=self._run, args=(media_path, cues, config, keys, publish, list(image_paths or [])),
                         daemon=True).start()

    def _run(self, media_path, cues, config, keys, publish, image_paths):
        try:
            result = hc.run_health_scan(media_path, cues, config, keys,
                                        progress_cb=lambda r, m: self.progress.emit(float(r), str(m)),
                                        publish=publish, image_paths=image_paths)
        except Exception as exc:  # noqa: BLE001 —— 背景執行緒的例外一律送回畫面上講
            self.failed.emit(exc)
            return
        self.finished.emit(result)


class MediaFixWorker(QObject):
    """背景執行緒跑 healthcheck.apply_media_fix（ffmpeg 輸出修復版）。busy 同樣由畫面那邊放下。"""

    progress = Signal(float, str)
    finished = Signal(str)     # 輸出的檔案
    failed = Signal(object)    # 例外（FixError＝前置條件不足，訊息可以直接給人看）

    def __init__(self, parent=None):
        super().__init__(parent)
        self.busy = False

    def start(self, fix_key, media_path, output_path, config, raw):
        self.busy = True
        threading.Thread(target=self._run, args=(fix_key, media_path, output_path, config, raw),
                         daemon=True).start()

    def _run(self, fix_key, media_path, output_path, config, raw):
        try:
            path = hc.apply_media_fix(fix_key, media_path, output_path, config, raw,
                                      progress_cb=lambda r, m: self.progress.emit(float(r), str(m)))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(exc)
            return
        self.finished.emit(str(path))


class HealthPanel(QWidget):
    """③健檢中心頁：勾選要跑的項目 → 開始健檢 → 結果依「一定要修／建議修／通過」分組。"""

    # 兩個可以收合的區塊上的字（收合時, 展開時）；窄的版面（剪輯器的左側面板）換成短的，說明放提示（E-9d）
    publish_labels = (PUBLISH_CLOSED, PUBLISH_OPEN)
    thumb_labels = (THUMB_CLOSED, THUMB_OPEN)

    def __init__(self, player, before_scan=None, parent=None):
        super().__init__(parent)
        self.player = player
        self.before_scan = before_scan  # 開始前先叫：逐句校對編輯框裡改到一半的先套用
        self.config = player._config    # 跟播放器同一份（這次開啟的設定）
        self.last_result = None
        self._findings = []  # 清單上每一列對應的結果，列上記著編號

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        note = QLabel(here(self, PAGE_NOTE))
        note.setWordWrap(True)
        layout.addWidget(note)
        self.page_note = note  # 剪輯器收進標題旁〔說明〕的提示（E-9n）
        self.target_label = QLabel()
        self.target_label.setWordWrap(True)
        layout.addWidget(self.target_label)

        from PySide6.QtWidgets import QToolButton
        self.checks_toggle = QToolButton()
        self.checks_toggle.setObjectName("healthChecksToggle")
        self.checks_toggle.setAutoRaise(True)
        self.checks_toggle.setVisible(False)  # 剪輯器才露出來（collapsible_checks）
        self.checks_toggle.clicked.connect(lambda _c=False: self.show_checks(not self.checks_box.isVisible(),
                                                                              remember=True))
        layout.addWidget(self.checks_toggle)
        box = QGroupBox(CHECKS_TITLE)
        self.checks_box = box
        grid = QGridLayout(box)
        chosen = hc.default_selected_keys(self.config)
        self.check_boxes = {}
        index = 0
        for check in STAGE_CHECKS:
            if check.always_on:
                continue
            cb = QCheckBox(check.label)
            cb.setChecked(check.key in chosen)
            grid.addWidget(cb, index // CHECK_COLUMNS, index % CHECK_COLUMNS)
            self.check_boxes[check.key] = cb
            cb.toggled.connect(lambda _on: self._sync_checks_toggle())
            index += 1
        # 檔名一律跟著跑（有開影片才有意義）：畫成停用的勾選，讓人知道這項還在
        self.filename_box = QCheckBox("檔名（有開影片就一併檢查）")
        self.filename_box.setChecked(True)
        self.filename_box.setEnabled(False)
        grid.addWidget(self.filename_box, index // CHECK_COLUMNS, index % CHECK_COLUMNS)
        layout.addWidget(box)
        layout.addWidget(self._build_publish())
        layout.addWidget(self._build_thumbs())
        series_row = QHBoxLayout()
        self.series_btn = QPushButton("系列一致性比對…")
        self.series_btn.setToolTip("同一系列的多支影片彼此比對：音量、解析度、亮度、色調")
        self.series_btn.clicked.connect(lambda _c=False: self.open_series())
        series_row.addWidget(self.series_btn)
        series_note = QLabel(SERIES_NOTE)
        series_note.setWordWrap(True)
        series_row.addWidget(series_note, 1)
        self.series_note = series_note  # 剪輯器收進〔系列一致性比對…〕的提示（E-9o）
        self.series_row = series_row
        layout.addLayout(series_row)
        self.series_dialog = None

        row = QHBoxLayout()
        self.run_btn = QPushButton("開始健檢")
        self.run_btn.clicked.connect(self.start_scan)
        self.copy_btn = QPushButton("複製報告")
        self.copy_btn.setEnabled(False)
        self.copy_btn.clicked.connect(self.copy_report)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setVisible(False)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        row.addWidget(self.run_btn)
        row.addWidget(self.copy_btn)
        row.addWidget(self.progress_bar, 1)
        layout.addLayout(row)
        layout.addWidget(self.status_label)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["狀態／項目", "來源"])
        self.tree.setColumnWidth(0, 460)
        self.tree.currentItemChanged.connect(self._on_current)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setPlaceholderText(DETAIL_EMPTY)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(self.detail, 1)
        self.fix_btn = QPushButton(FIX_DEFAULT)
        self.fix_btn.clicked.connect(self.apply_fix)
        self.fix_note = QLabel()
        self.fix_note.setWordWrap(True)
        right_layout.addWidget(self.fix_btn)
        right_layout.addWidget(self.fix_note)
        self._current_row = None  # 右邊正在看的那一筆結果
        self._fix_key, self._fix_output = None, ""  # 正在輸出的影音修復與輸出檔
        self.last_fixed = ""       # 最近一次輸出的修復版
        self._fix_note = ""       # 修完重新健檢時，狀態列前面先講修了什麼
        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.addWidget(self.tree)
        self.splitter.addWidget(right)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        layout.addWidget(self.splitter, 1)

        self.worker = HealthWorker(self)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished.connect(self._on_finished)
        self.worker.failed.connect(self._on_failed)
        self.fixer = MediaFixWorker(self)
        self.fixer.progress.connect(self._on_fix_progress)
        self.fixer.finished.connect(self._on_fix_finished)
        self.fixer.failed.connect(self._on_fix_failed)
        self._pending_media = ""  # 這次健檢的影片
        self._scan_media = ""     # 目前結果是哪支影片的（影音修復前比對）
        self._pending_publish = self._scan_publish = {}  # 同上，發佈文字與章節（修正章節前比對）
        player.cuesChanged.connect(self.refresh_target)
        self.refresh_target()
        self._update_fix()

    # ----- 要跑哪些檢查：剪輯器收成一列（E-17d） -----
    def collapsible_checks(self):
        """剪輯器用——「要跑哪些檢查」改成收合列，照上次記住的開或關（預設收起）。"""
        self.checks_box.setTitle("")
        self.checks_toggle.setVisible(True)
        self.show_checks(bool(self.config.get(CHECKS_OPEN_KEY, False)))

    def show_checks(self, shown=True, remember=False):
        self.checks_box.setVisible(shown)
        self._sync_checks_toggle()
        if remember:
            self.config[CHECKS_OPEN_KEY] = bool(shown)

    def _sync_checks_toggle(self):
        if not self.checks_box.isHidden():
            self.checks_toggle.setText(CHECKS_OPEN)
        else:
            n = sum(cb.isChecked() for cb in self.check_boxes.values())
            self.checks_toggle.setText(CHECKS_CLOSED.format(n=n))

    # ----- 發佈文字與章節 -----
    def _build_publish(self):
        from PySide6.QtWidgets import QFormLayout, QLineEdit, QToolButton
        wrap = QWidget()
        outer = QVBoxLayout(wrap)
        outer.setContentsMargins(0, 0, 0, 0)
        self.publish_toggle = QToolButton()
        self.publish_toggle.setText(self.publish_labels[0])
        self.publish_toggle.setAutoRaise(True)
        self.publish_toggle.clicked.connect(lambda: self.show_publish(not self.publish_body.isVisible()))
        outer.addWidget(self.publish_toggle)
        self.publish_body = QWidget()
        body = QVBoxLayout(self.publish_body)
        body.setContentsMargins(0, 0, 0, 0)
        columns = QHBoxLayout()  # 左：標題、標籤、說明欄；右：章節（並排比疊四列省高度，結果清單才不會太擠）
        form = QFormLayout()
        right = QFormLayout()
        self.publish_title = QLineEdit()
        self.publish_title.setPlaceholderText("影片標題")
        self.publish_desc = QPlainTextEdit()
        self.publish_desc.setPlaceholderText("說明欄（整段貼上）")
        self.publish_tags = QLineEdit()
        self.publish_tags.setPlaceholderText("標籤一, 標籤二, 標籤三")
        self.publish_chapters = QPlainTextEdit()
        self.publish_chapters.setPlaceholderText("0:00 開場\n1:30 第一段")
        self.publish_desc.setFixedHeight(64)
        self.publish_chapters.setFixedHeight(64 + 36)  # 跟左邊「標籤＋說明欄」同高
        form.addRow("標題", self.publish_title)
        form.addRow("標籤", self.publish_tags)
        form.addRow("說明欄", self.publish_desc)
        right.addRow("章節", self.publish_chapters)
        columns.addLayout(form, 3)
        columns.addLayout(right, 2)
        body.addLayout(columns)
        note = QLabel(PUBLISH_NOTE)
        note.setWordWrap(True)
        body.addWidget(note)
        self.publish_note = note  # 剪輯器收進收合列的提示（E-9o）
        self.publish_body.setVisible(False)
        outer.addWidget(self.publish_body)
        return wrap

    def show_publish(self, shown=True):
        self.publish_body.setVisible(shown)
        self.publish_toggle.setText(self.publish_labels[1 if shown else 0])

    def adopt_publish(self, **fields):
        """
        ①審片助手產的章節／發佈包帶進這一塊：可以給 title／description／tags／chapters，只換有給值的那幾格
        （用「選取全部再打字」換，所以在那一格按 Ctrl+Z 還原得回來）；順手展開這一塊——填進去了卻收著，
        跟沒填一樣。不自動健檢。回傳換了哪幾格。
        """
        changed = []
        for key, edit in (("title", self.publish_title), ("tags", self.publish_tags)):
            if fields.get(key):
                edit.selectAll()
                edit.insert(str(fields[key]))
                changed.append(key)
        for key, edit in (("description", self.publish_desc), ("chapters", self.publish_chapters)):
            if fields.get(key):
                cursor = edit.textCursor()
                cursor.select(cursor.SelectionType.Document)
                cursor.insertText(str(fields[key]))
                changed.append(key)
        if changed:
            self.show_publish(True)
        return changed

    def publish_text(self):
        """{"title","description","tags","chapters_text"}：跟一般版對象區同一個格式。"""
        return {"title": self.publish_title.text(), "description": self.publish_desc.toPlainText(),
                "tags": self.publish_tags.text(), "chapters_text": self.publish_chapters.toPlainText()}

    # ----- 封面圖 -----
    def _build_thumbs(self):
        from PySide6.QtWidgets import QToolButton
        wrap = QWidget()
        outer = QVBoxLayout(wrap)
        outer.setContentsMargins(0, 0, 0, 0)
        self.thumb_toggle = QToolButton()
        self.thumb_toggle.setText(self.thumb_labels[0])
        self.thumb_toggle.setAutoRaise(True)
        self.thumb_toggle.clicked.connect(lambda: self.show_thumbs(not self.thumb_body.isVisible()))
        outer.addWidget(self.thumb_toggle)
        self.thumb_body = QWidget()
        body = QHBoxLayout(self.thumb_body)  # 左：清單；右：三顆鈕與說明（並排省高度）
        body.setContentsMargins(0, 0, 0, 0)
        self.thumb_list = QListWidget()
        self.thumb_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.thumb_list.setFixedHeight(76)
        body.addWidget(self.thumb_list, 3)
        side = QVBoxLayout()
        buttons = QHBoxLayout()
        self.thumb_add_btn = QPushButton("加入圖片…")
        self.thumb_add_btn.clicked.connect(lambda: self.add_thumbs())
        self.thumb_remove_btn = QPushButton("移除選取")
        self.thumb_remove_btn.clicked.connect(self.remove_selected_thumbs)
        self.thumb_clear_btn = QPushButton("全部清除")
        self.thumb_clear_btn.clicked.connect(self.clear_thumbs)
        for btn in (self.thumb_add_btn, self.thumb_remove_btn, self.thumb_clear_btn):
            buttons.addWidget(btn)
        buttons.addStretch(1)
        side.addLayout(buttons)
        note = QLabel(THUMB_NOTE)
        note.setWordWrap(True)
        side.addWidget(note)
        self.thumb_note = note  # 剪輯器收進收合列的提示（E-9o）
        side.addStretch(1)
        body.addLayout(side, 2)
        self.thumb_body.setVisible(False)
        outer.addWidget(self.thumb_body)
        self._update_thumb_buttons()
        return wrap

    def show_thumbs(self, shown=True):
        self.thumb_body.setVisible(shown)
        self.thumb_toggle.setText(self.thumb_labels[1 if shown else 0])

    def thumb_paths(self):
        """加入的封面圖（完整路徑，照加入的順序）。"""
        return [self.thumb_list.item(i).data(Qt.UserRole) for i in range(self.thumb_list.count())]

    def add_thumbs(self, paths=None):
        """加入圖片（沒給路徑就開選檔視窗，可多選）；同一張不重複加。回傳這次真的加進去的張數。"""
        self.show_thumbs(True)
        if paths is None:
            paths, _ = QFileDialog.getOpenFileNames(self, "選擇封面圖片", "", IMAGE_FILTER)
        have = set(self.thumb_paths())
        added = 0
        for path in paths or []:
            if path and path not in have:
                item = QListWidgetItem(os.path.basename(path))
                item.setData(Qt.UserRole, path)
                item.setToolTip(path)
                self.thumb_list.addItem(item)
                have.add(path)
                added += 1
        self._thumbs_changed()
        return added

    def remove_selected_thumbs(self):
        for item in self.thumb_list.selectedItems():
            self.thumb_list.takeItem(self.thumb_list.row(item))
        self._thumbs_changed()

    def clear_thumbs(self):
        self.thumb_list.clear()
        self._thumbs_changed()

    def _thumbs_changed(self):
        self._update_thumb_buttons()
        self.refresh_target()

    def _update_thumb_buttons(self):
        has = self.thumb_list.count() > 0
        self.thumb_remove_btn.setEnabled(has)
        self.thumb_clear_btn.setEnabled(has)

    @staticmethod
    def _has_text(publish):
        return hc.has_publish_text(publish) or bool((publish.get("chapters_text") or "").strip())

    # ----- 對象 -----
    def refresh_target(self):
        """上方那行：要檢查的是哪支影片、幾句字幕（切到這頁、字幕改了都會更新）。"""
        media = self.player.media_path
        parts = [f"影片：{os.path.basename(media)}" if media else "影片：還沒開（需要影片的項目會略過）"]
        count = len(self.player.cues)
        parts.append(f"字幕：{count} 句" if count else "字幕：沒有（字幕類的項目會略過）")
        if hasattr(self, "publish_title") and self._has_text(self.publish_text()):
            parts.append("另外貼了發佈文字或章節")
        thumbs = len(self.thumb_paths()) if hasattr(self, "thumb_list") else 0
        if thumbs:
            parts.append(f"封面圖 {thumbs} 張")
        self.target_label.setText(here(self, "檢查對象（②字幕頁開著的）：") + "　".join(parts))

    def showEvent(self, event):  # noqa: N802 —— 切到這一頁時更新對象（換影片沒有訊號）
        super().showEvent(event)
        self.refresh_target()

    # ----- 勾選 -----
    def selected_keys(self):
        return {key for key, cb in self.check_boxes.items() if cb.isChecked()}

    def remember_selection(self):
        """記在這次開啟的設定裡（所有項目都在這頁，照勾選記）。"""
        hc.save_selected_keys(self.config, self.selected_keys())

    # ----- 健檢 -----
    def busy(self):
        return self.worker.busy or self.fixer.busy

    def fixing(self):
        return self.fixer.busy

    def start_scan(self):
        if self.busy():
            return False
        if callable(self.before_scan):
            self.before_scan()
        self.refresh_target()
        media, cues = self.player.media_path, [dict(c) for c in self.player.cues]
        publish = self.publish_text()
        images = self.thumb_paths()
        if not media and not cues and not self._has_text(publish) and not images:
            self.status_label.setText(here(self, NOTHING))
            return False
        keys = self.selected_keys()
        if not keys:
            self.status_label.setText(NONE_CHECKED)
            return False
        self.remember_selection()
        # 先讓背景開始（算「忙」），再灰掉按鈕：修復鈕看的是「忙不忙」。進度與結果是排隊送回來的，
        # 一定在這幾行之後才處理。
        self.worker.start(media, cues, dict(self.config), keys, publish, images)
        self._pending_media, self._pending_publish = media, publish
        self.progress_bar.setValue(0)
        self._set_busy(True)
        self.status_label.setText(f"{self._fix_note}健檢進行中…")
        return True

    def _set_busy(self, busy, label="健檢中…"):
        self.run_btn.setEnabled(not busy)
        self.run_btn.setText(label if busy else "開始健檢")
        self.progress_bar.setVisible(busy)
        for cb in self.check_boxes.values():
            cb.setEnabled(not busy)
        if busy:
            self.copy_btn.setEnabled(False)
        self._update_fix()

    def _on_progress(self, ratio, message):
        self.progress_bar.setValue(int(max(0.0, min(ratio, 1.0)) * 1000))
        if message:
            self.status_label.setText(f"{self._fix_note}健檢進行中：{message}")

    def _on_failed(self, exc):
        self.worker.busy = False
        self._set_busy(False)
        self.copy_btn.setEnabled(self.last_result is not None)
        self.status_label.setText(f"{self._take_fix_note()}健檢失敗：{describe_exception(exc)}")

    def _on_finished(self, result):
        self._scan_media, self._scan_publish = self._pending_media, self._pending_publish
        self.show_result(result)
        self.worker.busy = False
        self._set_busy(False)

    # ----- 結果 -----
    def show_result(self, result):
        self.last_result = result
        self.tree.clear()
        self._show_row(None)
        self._findings = []
        findings = result.get("findings") or []
        for label, level in LEVEL_LABELS:
            rows = [f for f in findings if f.get("level") == level]
            group = QTreeWidgetItem(self.tree, [f"{label}（{len(rows)}）", ""])
            for row in rows:
                item = QTreeWidgetItem(group, [f"{LEVEL_ICONS.get(level, '・')} {row.get('title', '')}",
                                               row.get("source", "")])
                item.setData(0, Qt.UserRole, len(self._findings))
                self._findings.append((item, row))
            group.setExpanded(level != LEVEL_GOOD)
        skipped = result.get("skipped") or []
        if skipped:
            group = QTreeWidgetItem(self.tree, [f"略過的項目（{len(skipped)}）", ""])
            for text in skipped:
                QTreeWidgetItem(group, [f"・{text}", ""]).setToolTip(0, text)
            group.setExpanded(True)
        self.copy_btn.setEnabled(True)
        counts = result.get("counts") or {}
        grade = result.get("grade", "?")
        if not findings:
            text = "健檢完成：沒有可檢查的項目（看「略過的項目」）。"
        elif result.get("ok"):
            text = f"健檢完成，準備度 {grade}：沒有「一定要修」的項目（建議修 {counts.get(LEVEL_WARN, 0)} 項）。"
        else:
            text = (f"健檢完成，準備度 {grade}：{counts.get(LEVEL_BAD, 0)} 項一定要修、"
                    f"{counts.get(LEVEL_WARN, 0)} 項建議修，詳見下方清單。")
        self.status_label.setText(self._take_fix_note() + text)

    def _take_fix_note(self):
        note, self._fix_note = self._fix_note, ""
        return note

    def finding_items(self):
        """[(清單上的那一列, 那一筆結果)]，照畫面由上而下（測試與之後的修復用）。"""
        return list(self._findings)

    def _on_current(self, item, _previous=None):
        index = item.data(0, Qt.UserRole) if item is not None else None
        # 分組標題、略過的項目沒有編號
        self._show_row(None if index is None else self._findings[index][1])

    def _show_row(self, row):
        self._current_row = row
        self._update_fix()
        if row is None:
            self.detail.clear()
            return
        lines = [f"{LEVEL_ICONS.get(row.get('level'), '・')} [{row.get('source', '')}] {row.get('title', '')}"]
        if row.get("detail"):
            lines += ["", row["detail"]]
        if row.get("advice") and row.get("level") != LEVEL_GOOD:
            lines += ["", f"建議：{row['advice']}"]
        self.detail.setPlainText("\n".join(lines))

    # ----- 修復此項 -----
    def _update_fix(self):
        """右下的修復鈕：字幕類直接改字幕、影音類另外輸出修復版、章節類改章節文字；沒有修復的灰掉。"""
        key = (self._current_row or {}).get("fix_key")
        self.fix_btn.setText(hc.FIX_LABELS.get(key, FIX_DEFAULT) if key else FIX_DEFAULT)
        self.fix_btn.setEnabled((key in hc.CUE_FIX_KEYS or key in hc.MEDIA_FIX_KEYS or key in hc.TEXT_FIX_KEYS)
                                and not self.busy())
        note = (here(self, FIX_CUE_NOTE) if key in hc.CUE_FIX_KEYS else here(self, FIX_MEDIA_NOTE) if key in hc.MEDIA_FIX_KEYS
                else FIX_TEXT_NOTE if key in hc.TEXT_FIX_KEYS else "")
        if self._loudness_row():
            note += FIX_LOUD_NOTE
        self.fix_note.setText(note)

    def _loudness_row(self):
        """
        正在看的是「整體響度」那筆嗎。這筆的修復是音訊修復版，但響度正規化預設沒勾，照預設輸出聲音不會變大
        （一般版的建議寫著要另外勾）。這裡修這筆時就一併做——只在這一次，不改記著的設定。
        """
        row = self._current_row or {}
        return row.get("fix_key") == "audiofix" and row.get("source") == "音訊健檢" and row.get("title") == "整體響度"

    def apply_fix(self):
        """
        修右邊正在看的那一筆。字幕類：套用到②的字幕（一步復原）、重新健檢，回傳有沒有改。
        影音類：開始在背景輸出修復版，回傳有沒有開始。
        """
        key = (self._current_row or {}).get("fix_key")
        if self.busy() or self.last_result is None:
            return False
        if key in hc.MEDIA_FIX_KEYS:
            return self._start_media_fix(key)
        if key in hc.TEXT_FIX_KEYS:
            return self._apply_text_fix(key)
        if key not in hc.CUE_FIX_KEYS:
            return False
        if callable(self.before_scan):
            self.before_scan()
        cues = [dict(c) for c in self.player.cues]
        if cues != list(self.last_result.get("cues") or []):
            self.status_label.setText(FIX_STALE)
            return False
        try:
            new_cues, changed, message = hc.apply_cue_fix(key, cues, dict(self.config),
                                                          self.last_result.get("raw") or {})
        except hc.FixError as exc:
            self.status_label.setText(str(exc))
            return False
        if not changed:
            self.status_label.setText(FIX_NOTHING)
            return False
        try:
            self.player.apply_cues(new_cues)
        except ValueError:
            self.status_label.setText("修復後的句數對不上，沒有套用。")
            return False
        self._fix_note = here(self, f"{message}（②字幕頁按「復原」就還原）")
        if not self.start_scan():  # 例如勾選全取消了：修好的照樣留著，講清楚沒重新檢查
            self.status_label.setText(f"{self._take_fix_note()}沒有重新健檢：{self.status_label.text()}")
        return True

    def _apply_text_fix(self, key):
        """一鍵修正章節：新文字寫進章節框（Ctrl+Z 可以還原）、重新健檢。"""
        if self.publish_chapters.toPlainText() != (self._scan_publish or {}).get("chapters_text", ""):
            self.status_label.setText(FIX_STALE_TEXT)
            return False
        try:
            text, changes, message = hc.apply_text_fix(key, dict(self.config), self.last_result.get("raw") or {})
        except hc.FixError as exc:
            self.status_label.setText(str(exc))
            return False
        if not changes:
            self.status_label.setText(message)
            return False
        self.show_publish(True)  # 看得到被改了什麼
        cursor = self.publish_chapters.textCursor()
        cursor.select(cursor.SelectionType.Document)
        cursor.insertText(text)  # 用游標換、不用 setPlainText：這樣章節框的 Ctrl+Z 還原得回來
        self._fix_note = f"{message}（在章節框按 Ctrl+Z 就還原）"
        if not self.start_scan():
            self.status_label.setText(f"{self._take_fix_note()}沒有重新健檢：{self.status_label.text()}")
        return True

    def _start_media_fix(self, key):
        media = self.player.media_path
        if not media or not os.path.exists(media):
            self.status_label.setText(here(self, FIX_NO_MEDIA))
            return False
        if media != self._scan_media:
            self.status_label.setText(here(self, FIX_STALE_MEDIA))
            return False
        from subtitle.burner import ffmpeg_available
        if not ffmpeg_available():
            self.status_label.setText(FIX_NO_FFMPEG)
            return False
        try:
            output = hc.suggest_fix_output_path(key, media)
        except hc.FixError as exc:
            self.status_label.setText(str(exc))
            return False
        self._fix_key, self._fix_output = key, output
        config = dict(self.config)
        if self._loudness_row():
            config["audiofix"] = dict(config.get("audiofix") or {}, loudnorm=True)
        self.fixer.start(key, media, output, config, self.last_result.get("raw") or {})
        self.progress_bar.setValue(0)
        self._set_busy(True, "輸出修復版中…")
        self.status_label.setText(f"正在輸出修復版：{os.path.basename(output)}（原檔不動）")
        return True

    def _on_fix_progress(self, ratio, message):
        self.progress_bar.setValue(int(max(0.0, min(ratio, 1.0)) * 1000))
        if message:
            self.status_label.setText(f"輸出修復版：{message}")

    def _on_fix_failed(self, exc):
        self.fixer.busy = False
        self._set_busy(False)
        self.copy_btn.setEnabled(self.last_result is not None)
        if isinstance(exc, hc.FixError):  # 前置條件不足（例如沒有偵測到頭尾廢秒）：一般版同一句
            self.status_label.setText(str(exc))
        else:
            self.status_label.setText(f"修復失敗：{describe_exception(exc)}")

    def _on_fix_finished(self, path):
        self.fixer.busy = False
        self._set_busy(False)
        self.copy_btn.setEnabled(self.last_result is not None)
        done = f"修復版已輸出：{os.path.basename(path)}（在 {os.path.dirname(path)}）。"
        self.last_fixed = path
        self.status_label.setText(done)
        if not self._ask_adopt(path, self._fix_key):
            return
        if not self.player._maybe_drop_project():  # 跟②「開影片」一樣：專案有沒存的變更先問
            self.status_label.setText(done + here(self, "②沒有換（專案的變更還沒處理）。"))
            return
        self.player.open_video(path)
        self.refresh_target()
        self.status_label.setText(done + here(self, "②已換成修復版，按「開始健檢」就是修好之後的結果。"))

    def adopt_question(self, path, key):
        """問要不要在②換成修復版的那段話（修剪版另外寫明字幕時間不會跟著移）。"""
        text = (here(self, f"已輸出：{os.path.basename(path)}\n\n要在②換成這個修復版嗎？建議先播放或試聽確認結果。\n"
                "換的話跟②「開影片」一樣：素材軌與畫面調整會清掉，字幕留著；選「否」只是輸出檔案。"))
        if key == "trim" and self.player.cues:
            text += here(self, "\n\n注意：修剪版剪掉了開頭，②的字幕時間不會跟著往前移，換了之後要自己對時間。")
        return text

    def _ask_adopt(self, path, key):
        from PySide6.QtWidgets import QMessageBox
        answer = QMessageBox.question(self, "修復完成", self.adopt_question(path, key))
        return answer == QMessageBox.Yes

    def close_question(self):
        return (f"修復版（{os.path.basename(self._fix_output)}）還在輸出。\n\n現在關掉的話這個檔可能不完整，"
                "請不要拿它來用（要的話重開之後再修復一次）。還是要關嗎？")

    def ask_close_while_fixing(self):
        """關視窗時修復版還在輸出：問要不要關。回傳 True＝可以關。"""
        from PySide6.QtWidgets import QMessageBox
        answer = QMessageBox.question(self, "修復版還在輸出", self.close_question())
        return answer == QMessageBox.Yes

    # ----- 系列一致性（另開視窗；只開一個，清單與報告關掉再開還在） -----
    def open_series(self):
        from gui_qt.series_dialog import SeriesDialog
        if self.series_dialog is None:
            self.series_dialog = SeriesDialog(self.player, self)
        self.series_dialog.show()
        self.series_dialog.raise_()
        self.series_dialog.activateWindow()
        return self.series_dialog

    def report_text(self):
        return hc.format_health_report(self.last_result) if self.last_result else ""

    def copy_report(self):
        text = self.report_text()
        if text:
            QGuiApplication.clipboard().setText(text)
            self.status_label.setText("報告已複製，可以貼到記事本或傳給別人。")

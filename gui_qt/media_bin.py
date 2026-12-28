# -*- coding: utf-8 -*-
"""
素材庫（剪輯器版面 E-4）：一次匯入一批影片、圖片、聲音，看縮圖與長度，再拖到時間軸（或按〔加到播放頭〕）。

規則（收哪些檔、去重、拖到哪一列放哪一軌）在 `subtitle/mediabin.py`；縮圖與長度在背景抽（ffmpeg／ffprobe，
晚到的結果照路徑對回去，素材已經拿掉的丟掉）。放上時間軸照舊走 `PlayerPanel.add_track`（讀不出來就講、不放）。
清單跟著專案存（E-8a）：增減時寫進 `PlayerPanel.bin_paths`，存專案時一起記；開專案時照專案的清單重排
（`PlayerPanel.binRestored`），找不到的檔案不放進來（開專案的訊息會列出來）。

E-13a2：〔內建〕分頁是程式自己產生的素材（純色底、漸層底、3-2-1 倒數、常用圖形；`subtitle/builtinassets.py`、
`gui_qt/builtin_assets.py`），第一次打開時在全域素材庫資料夾裡的「內建」子資料夾現場產生，有自己的索引；
用法跟全域素材一樣（拖、加到播放頭、用了記進專案），只是不能匯入、刪除。

E-13a1b：全域素材可以〔標籤…〕增刪標籤、改分類（含自己加的）；右鍵加星號（排最前面）；格子上面列常用標籤，
點一下就篩；專案素材右鍵〔加到全域〕。

E-13a1a：上面多〔專案〕〔全域〕切換、搜尋框與分類下拉。〔專案〕是上面說的這份；〔全域〕是每個專案都看得到的
全域素材庫（`subtitle/assetlib.py`，資料夾在設定檔旁邊的「素材庫」，測試換 `LIBRARY_ROOT`）：〔匯入素材…〕複製
一份進素材庫、〔移除〕刪掉那份複本（先問）。全域素材一樣能拖到時間軸、加到播放頭、看素材、開成主片；
放上時間軸或接到主片的，自動記進這個專案的素材庫並更新「最後使用」。

E-13a3a：〔找免費素材…〕開 `gui_qt/free_assets.py`（Openverse 的官方 API）；「只限本機」開著時按鈕停用、
提示寫原因。下載到全域的經 `import_online`（作者、授權、出處填好）。設定照 `_config()`（播放器那份）。
"""
import datetime
import html
import os
import subprocess
import tempfile
import threading

from PySide6.QtCore import QEvent, QMimeData, QObject, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from subtitle import assemble as assemble_mod
from gui_qt import ai_dialog
from gui_qt.ai_dialog import AIJob
from subtitle import aiassist, aifind, aitags, assetlib
from subtitle import builtinassets
from subtitle import freeassets
from subtitle import mediabin
from subtitle import netpolicy

THUMB_SIZE = QSize(112, 63)  # 16:9
NAME_LINES = 2   # E-29b：格子上的名字最多幾行（下面再一行長度）
TILE_PAD = 10   # 選取框與上下間距（E-18g 的 4＋6）
TILE_TEXT_MARGIN = 16  # 名字左右留白：清單畫字的寬度跟縮圖一樣（格子寬減 16）
EMPTY_TEXT = "匯入影片、圖片、聲音之後排在這裡：拖到下面的時間軸上，或選好按〔加到播放頭〕。"
KIND_ICONS = {"video": "film", "image": "image", "audio": "music"}
GLOBAL_EMPTY_TEXT = ("全域素材庫是空的：按〔匯入素材…〕把常用的音樂、音效、圖片、片頭複製一份進來，"
                     "之後每個專案都能用。")
NO_MATCH_TEXT = "沒有符合的素材：換個字或分類試試。"
ALL_CATEGORIES = "全部分類"
# 專案素材只有路徑：分類下拉照種類篩（音樂與音效都是聲音、圖片與圖形都是圖片）
CATEGORY_KINDS = {"music": "audio", "sfx": "audio", "video": "video", "image": "image", "graphic": "image"}
TAG_LINKS = 8  # 格子上面列幾個常用標籤
STAR = "★ "
WORD_JOINER = "\u2060"
KEEP_CATEGORY = "（分類不改）"
LIBRARY_ROOT = ""  # 測試換成暫存資料夾；空的＝設定檔旁邊的「素材庫」
LIBRARY_FOLDER = "素材庫"
REMOVE_TIP = "從素材庫拿掉（不刪檔案，已經放上時間軸的不受影響）"
GLOBAL_REMOVE_TIP = "從全域素材庫刪掉複製進來的那一份（會先問；原本的檔案、已經放上時間軸的不受影響）"
BUILTIN_EMPTY_TEXT = "內建素材還沒產生出來：關掉再打開〔內建〕分頁試一次。"
BUILTIN_TIP = "程式自己產生的素材（純色底、漸層底、3-2-1 倒數、箭頭與框等圖形）：全部自製、可以自由使用"
IMPORT_TIP = "一次選多個影片、圖片、聲音放進素材庫（不會改動原始檔案）"
GLOBAL_IMPORT_TIP = "一次選多個影片、圖片、聲音，複製一份進全域素材庫：每個專案都能用（原始檔案不動）"


def library_root():
    """全域素材庫的資料夾：LIBRARY_ROOT，沒設就是設定檔旁邊的「素材庫」（呼叫當下才算）。"""
    if LIBRARY_ROOT:
        return LIBRARY_ROOT
    import config  # noqa: PLC0415 — 測試會換掉 CONFIG_PATH，呼叫當下才讀
    return os.path.join(os.path.dirname(os.path.abspath(config.CONFIG_PATH)) or ".", LIBRARY_FOLDER)


def probe_info(path):
    """匯入全域素材庫時量長度、畫面尺寸、有沒有聲音（給 assetlib 猜分類、加標籤）；量不到的欄位不放。"""
    info = {}
    try:
        media = assemble_mod.probe_media(path) or {}
        for key in ("width", "height"):
            if media.get(key):
                info[key] = media[key]
        if media.get("video"):
            info["audio"] = bool(media.get("audio"))
    except Exception:  # noqa: BLE001 — 量不到就少幾個標籤
        pass
    if mediabin.kind_of(path) in ("video", "audio"):
        try:
            seconds = assemble_mod.probe_seconds(path)
            if seconds:
                info["seconds"] = seconds
        except Exception:  # noqa: BLE001
            pass
    return info


FREE_TIP = ("從 Openverse 找可以合法使用的音樂、音效、圖片（只走官方 API；預設只列 CC0、公眾領域、CC BY），"
            "下載到全域素材庫或這個專案。搜尋時只送出關鍵字")
APPEND_TIP = ("選取的影片照素材庫的順序整支接在主片後面（多支手機片接成一支）：在主片旁邊輸出一支新的主片"
              "「片名_接片1.mp4」（原本的不動），要一點時間——同一台機器、同一個設定拍的直接接、不重新壓縮，幾秒就好；"
              "接上來的每一支是畫面軌上獨立的一段，"
              "可以選、刪、拖去排序。字幕、剪點、標記都留著")


class _Probe(QObject):
    """背景抽縮圖與量長度；結果用訊號送回主執行緒。"""

    done = Signal(str, str, object)  # 路徑、縮圖檔（空字串＝沒有）、長度（秒；None＝量不到或圖片）

    def __init__(self, parent=None):
        super().__init__(parent)
        self.folder = tempfile.mkdtemp(prefix="srt-bin-")

    def start(self, entry):
        threading.Thread(target=self._run, args=(dict(entry),), daemon=True).start()

    def _run(self, entry):
        path, kind = entry["path"], entry["kind"]
        thumb, seconds = "", None
        try:
            if kind == "image":
                thumb = path
            else:
                seconds = assemble_mod.probe_seconds(path)
                if kind == "video":
                    thumb = self._frame(path, seconds)
        except Exception:  # noqa: BLE001 — 抽不到就用圖示，不影響素材本身
            pass
        try:
            self.done.emit(path, thumb, seconds)
        except RuntimeError:  # 量好之前視窗已經關了（素材庫跟著刪掉）：結果不用了
            pass

    def _frame(self, path, seconds):
        out = os.path.join(self.folder, f"{abs(hash(path))}.png")
        at = min(1.0, (seconds or 0) / 2)
        result = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at:.3f}", "-i", path, "-frames:v", "1",
                                 "-vf", f"scale={THUMB_SIZE.width() * 2}:-2", out],
                                capture_output=True, timeout=60)
        return out if result.returncode == 0 and os.path.isfile(out) else ""


class _BinList(QListWidget):
    """拖出去的是檔案路徑（file:// 網址）：時間軸、別的程式都認得。字級換了發 fontChanged（E-29b）。"""

    fontChanged = Signal()

    def changeEvent(self, event):  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.FontChange:
            self.fontChanged.emit()

    def mimeData(self, items):  # noqa: N802
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(item.data(Qt.UserRole)) for item in items])
        return data

    def mimeTypes(self):  # noqa: N802
        return ["text/uri-list"]


class TagDialog(QDialog):
    """
    〔標籤…〕（E-13a1b）：選的素材都有的標籤打勾、部分有的半勾；勾掉＝拿掉、勾上＝加上、半勾＝不動。
    下面打新標籤（逗號隔開）、選或打分類（打新的名字＝自己加的分類）。
    """

    def __init__(self, count, every, some, known, categories, parent=None):
        super().__init__(parent)
        self.setWindowTitle("標籤與分類")
        self.every, self.some = list(every), list(some)
        intro = QLabel(f"選了 {count} 個素材。勾＝都加上、不勾＝都拿掉"
                       + ("、半勾＝不動（只有部分素材有）" if count > 1 else "") + "。")
        intro.setWordWrap(True)
        self.tag_list = QListWidget()
        self.tag_list.setObjectName("tagList")
        for tag in known:
            item = QListWidgetItem(tag)
            flags = item.flags() | Qt.ItemIsUserCheckable
            if tag in self.some:
                flags |= Qt.ItemIsUserTristate
            item.setFlags(flags)
            item.setCheckState(Qt.Checked if tag in self.every else
                               (Qt.PartiallyChecked if tag in self.some else Qt.Unchecked))
            self.tag_list.addItem(item)
        self.new_box = QLineEdit()
        self.new_box.setPlaceholderText("新標籤（逗號或空白隔開）")
        self.category_box = QComboBox()
        self.category_box.setEditable(True)
        self.category_box.addItem(KEEP_CATEGORY, None)
        for code, name in categories:
            self.category_box.addItem(name, code)
        self.category_box.setToolTip("選一個分類，或打新的名字自己加一個分類")
        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        box.button(QDialogButtonBox.Ok).setText("套用")
        box.button(QDialogButtonBox.Ok).setProperty("role", "primary")
        box.button(QDialogButtonBox.Cancel).setText("取消")
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        layout.addWidget(intro)
        layout.addWidget(self.tag_list, 1)
        layout.addWidget(self.new_box)
        row = QHBoxLayout()
        row.addWidget(QLabel("分類"))
        row.addWidget(self.category_box, 1)
        layout.addLayout(row)
        layout.addWidget(box)
        self.resize(340, 420)

    def values(self):
        """(要加的標籤, 要拿掉的標籤, 分類〔None＝不改〕)。"""
        add, remove = [], []
        for i in range(self.tag_list.count()):
            item = self.tag_list.item(i)
            tag, state = item.text(), item.checkState()
            if state == Qt.Checked and tag not in self.every:
                add.append(tag)
            elif state == Qt.Unchecked and (tag in self.every or tag in self.some):
                remove.append(tag)
        add += assetlib.split_tags(self.new_box.text())
        text = self.category_box.currentText().strip()
        category = None if not text or text == KEEP_CATEGORY else text
        return add, remove, category


AI_TIP = ("AI 找素材：把搜尋框那句話（例如「輕快的鋼琴、適合片頭」）送給 AI 轉成搜尋詞，再在這台電腦上比對標籤、名稱排序。"
          "只送那句話：標籤、檔名、路徑、影音檔都不送")
AI_CONFIRM = ("要用 AI 找素材嗎？\n\n會送出：{what}\n送到：{where}\n\n"
              "素材的標籤、檔名、路徑與影音檔本身都不送，比對在這台電腦上做。這次開程式只問一次。")


AI_TAGS_CONFIRM = ("要請 AI 建議標籤嗎？\n\n會送出：{what}\n送到：{where}\n\n"
                   "路徑、資料夾、作者、現有標籤與影音檔本身都不送。建議會先列出來，你勾了才加。這次開程式只問一次。")


class TagPickDialog(QDialog):
    """AI 建議的標籤（E-14b2）：每個素材一列，建議的標籤各一個勾選框（預設勾著）；按〔加上勾選的標籤〕才加。"""

    def __init__(self, rows, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AI 建議的標籤")
        self.setMinimumWidth(420)
        self.boxes = {}  # 素材 id → [(標籤, 勾選框)]
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        intro = QLabel("勾著的會加上去，不要的取消勾選。現有的標籤不會被拿掉。")
        intro.setWordWrap(True)
        intro.setProperty("secondary", True)
        layout.addWidget(intro)
        for item_id, name, tags in rows:
            label = QLabel(name)
            label.setWordWrap(True)
            layout.addWidget(label)
            line = QHBoxLayout()
            line.setSpacing(8)
            self.boxes[item_id] = []
            for tag in tags:
                box = QCheckBox(tag)
                box.setChecked(True)
                line.addWidget(box)
                self.boxes[item_id].append((tag, box))
            if not tags:
                none = QLabel("（沒有新的建議）")
                none.setProperty("secondary", True)
                line.addWidget(none)
            line.addStretch(1)
            layout.addLayout(line)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.cancel_btn = QPushButton("取消")
        self.ok_btn = QPushButton("加上勾選的標籤")
        self.ok_btn.setProperty("role", "primary")
        self.ok_btn.setDefault(True)
        buttons.addWidget(self.cancel_btn)
        buttons.addWidget(self.ok_btn)
        layout.addLayout(buttons)
        self.cancel_btn.clicked.connect(self.reject)
        self.ok_btn.clicked.connect(self.accept)

    def picked(self):
        """{素材 id: [勾著的標籤]}。"""
        return {item_id: [tag for tag, box in pairs if box.isChecked()] for item_id, pairs in self.boxes.items()}


class MediaBin(QWidget):
    """素材庫：〔專案〕〔全域〕切換＋搜尋與分類＋〔匯入素材…〕＋縮圖格＋〔加到播放頭〕〔開成主片〕〔移除〕。"""

    changed = Signal()
    previewRequested = Signal(str)  # E-10f：〔看素材〕在來源監看開這個檔

    def __init__(self, player, icon_for=None, parent=None):
        super().__init__(parent)
        self.player = player
        self.entries = []
        self.info = {}  # 路徑 → {"thumb", "seconds"}
        self._icon_for = icon_for or (lambda name: QIcon())
        self.scope = "project"
        self.library = []       # 全域素材庫的索引（第一次切到〔全域〕才讀）
        self.library_root = ""
        self._library_loaded = False
        self.builtin = []       # E-13a2：內建素材的索引（第一次切到〔內建〕才產生、讀）
        self.builtin_root = ""
        self._builtin_loaded = False
        self.note = ""          # 最近一次匯入／讀索引要講的話（下面那一行）
        self.free_dialog = None  # E-13a3a
        self.ai_plan = None     # E-14b1：AI 把搜尋框那句話轉成的搜尋詞（搜尋框一改就不算了）
        self.ai_query = ""
        self.ai_note = ""       # AI 找的結果那一行（或沒成功的原因）
        self.ai_busy = False
        self._ai_agreed = False  # 這次開程式已經答應過送出
        self._ai_tags_agreed = False  # E-14b2：建議標籤另外問一次（送的東西不一樣）
        self._ai_tag_items = []
        self.project_btn = QPushButton("專案")
        self.project_btn.setToolTip("只在這個專案用的素材（跟著專案存）")
        self.global_btn = QPushButton("全域")
        self.global_btn.setToolTip("全域素材庫：每個專案都看得到（複製一份放在設定檔旁邊的「素材庫」資料夾）")
        self.builtin_btn = QPushButton("內建")
        self.builtin_btn.setToolTip(BUILTIN_TIP)
        self.scope_group = QButtonGroup(self)
        self.scope_group.setExclusive(True)
        for btn in (self.project_btn, self.global_btn, self.builtin_btn):
            btn.setCheckable(True)
            self.scope_group.addButton(btn)
        self.project_btn.setChecked(True)
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("搜尋名稱、標籤")
        self.search_box.setClearButtonEnabled(True)
        self.search_box.setToolTip("打幾個字找素材：專案找檔名；全域找名稱、標籤、作者（空白隔開＝每個詞都要有）")
        self.ai_btn = QPushButton("AI 找")
        self.ai_btn.setToolTip(AI_TIP)
        self.ai_job = AIJob(self)
        self.ai_job.done.connect(self._on_ai_done)
        self.category_box = QComboBox()
        self.category_box.setToolTip("只看某個分類（專案素材照種類：音樂、音效都是聲音）")
        self.import_btn = QPushButton("匯入素材…")
        self.import_btn.setToolTip(IMPORT_TIP)
        self.list = _BinList()
        self.list.setObjectName("mediaBinList")  # E-18g：選取時整格（縮圖＋名字）框起來，樣式在 theme.py
        self.list.setViewMode(QListWidget.IconMode)
        self.list.setIconSize(THUMB_SIZE)
        self._fit_grid()  # E-29b：格子高度照字級算，名字兩行＋長度一行放得下
        self.list.setResizeMode(QListWidget.Adjust)
        self.list.setMovement(QListWidget.Static)
        self.list.setWordWrap(True)
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setDragEnabled(True)
        self.list.setDragDropMode(QAbstractItemView.DragOnly)
        self.empty_label = QLabel(EMPTY_TEXT)
        self.empty_label.setWordWrap(True)
        self.empty_label.setProperty("secondary", True)
        self.tags_label = QLabel()  # E-13a1b：常用標籤，點一下就篩
        self.tags_label.setObjectName("tagLinks")
        self.tags_label.setWordWrap(True)
        self.tags_label.setTextFormat(Qt.RichText)
        self.tags_label.setToolTip("點一個標籤就只看有這個標籤的素材（加進搜尋框）")
        self.tag_btn = QPushButton("標籤…")
        self.tag_btn.setToolTip("選取的全域素材增刪標籤、改分類（可以自己加分類）；右鍵還能加星號")
        self.add_btn = QPushButton("加到播放頭")
        self.add_btn.setToolTip("選取的素材放到播放頭的位置：影片與圖片疊在畫面上、聲音放音樂軌（一個接一個）")
        self.main_btn = QPushButton("開成主片")
        self.main_btn.setToolTip("把選取的影片當主片開啟（換主片會清掉素材軌與畫面調整，沒存的會先問）")
        self.append_btn = QPushButton("接到主片後面")  # E-11d1
        self.append_btn.setToolTip(APPEND_TIP)
        self.preview_btn = QPushButton("看素材")
        self.preview_btn.setToolTip("在來源監看播這個影片或聲音（不動主片）：標入出點，只把那一段放到時間軸的播放頭")
        self.remove_btn = QPushButton("移除")
        self.remove_btn.setToolTip(REMOVE_TIP)
        self.free_btn = QPushButton("找免費素材…")  # E-13a3a

        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        for btn in (self.add_btn, self.preview_btn, self.main_btn, self.remove_btn):
            buttons.addWidget(btn)
        buttons.addStretch(1)
        main_row = QHBoxLayout()  # 接片一行自己放：跟上面四顆擠一行，窄的左側面板放不下
        main_row.addWidget(self.append_btn)
        main_row.addWidget(self.tag_btn)
        main_row.addWidget(self.free_btn)
        main_row.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        scope_row = QHBoxLayout()
        scope_row.setSpacing(4)
        scope_row.addWidget(self.project_btn)
        scope_row.addWidget(self.global_btn)
        scope_row.addWidget(self.builtin_btn)
        scope_row.addStretch(1)
        scope_row.addWidget(self.import_btn)
        find_row = QHBoxLayout()
        find_row.setSpacing(6)
        find_row.addWidget(self.search_box, 1)
        find_row.addWidget(self.ai_btn)
        find_row.addWidget(self.category_box)
        layout.addLayout(scope_row)
        layout.addLayout(find_row)
        # E-33e：動作按鈕放在清單上面（工具列的位置）：清單至少兩排高，放在下面時 1440×900 的視窗
        # 要捲到底才看得到〔放到時間軸〕〔接到主片後面〕這幾顆（第 5 次群體試用）
        layout.addLayout(buttons)
        layout.addLayout(main_row)
        layout.addWidget(self.empty_label)
        layout.addWidget(self.tags_label)
        layout.addWidget(self.list, 1)

        self._probe = _Probe(self)
        self._probe.done.connect(self._on_probed)
        self.import_btn.clicked.connect(lambda _c=False: self.choose_files())
        self.add_btn.clicked.connect(lambda _c=False: self.add_selected())
        self.main_btn.clicked.connect(lambda _c=False: self.open_selected_as_main())
        self.append_btn.clicked.connect(lambda _c=False: self.append_selected())
        self.remove_btn.clicked.connect(lambda _c=False: self.remove_selected())
        self.preview_btn.clicked.connect(lambda _c=False: self.preview_selected())
        self.free_btn.clicked.connect(lambda _c=False: self.open_free_assets())
        self.list.itemSelectionChanged.connect(self._update_buttons)
        self.list.itemDoubleClicked.connect(lambda _item: self.add_selected())
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._show_item_menu)
        self.tag_btn.clicked.connect(lambda _c=False: self.edit_selected_tags())
        self.tags_label.linkActivated.connect(self.filter_tag)
        self.project_btn.clicked.connect(lambda _c=False: self.set_scope("project"))
        self.global_btn.clicked.connect(lambda _c=False: self.set_scope("global"))
        self.builtin_btn.clicked.connect(lambda _c=False: self.set_scope("builtin"))
        self.search_box.textChanged.connect(lambda _t: self._on_search_text())
        self.search_box.returnPressed.connect(self._search_return)
        self.ai_btn.clicked.connect(lambda _c=False: self.ai_search())
        self.category_box.currentIndexChanged.connect(lambda _i: self._refresh())
        player.binRestored.connect(self.restore)
        timeline = getattr(player, "timeline", None)
        if timeline is not None and hasattr(timeline, "filesDropped"):
            # 放在 PlayerPanel.drop_files 之後收到：拖到時間軸的全域素材記進專案
            timeline.filesDropped.connect(self._on_timeline_drop)
        self._fill_categories()
        self._refresh()
        self.list.fontChanged.connect(self._on_font_changed)  # E-29b：換字級重算格子

    # ----- 專案／全域 -----
    def set_scope(self, scope):
        """切換〔專案〕〔全域〕：搜尋字與分類留著（換個地方找同樣的東西）。"""
        if scope not in ("project", "global", "builtin"):
            return False
        if scope == "builtin" or self.scope == "builtin":
            self.note = ""  # 全域那邊講的話不帶到內建，反過來也是
        if scope == "global":
            self._load_library()
        elif scope == "builtin":
            self._load_builtin()
        self.scope = scope
        {"global": self.global_btn, "builtin": self.builtin_btn}.get(scope, self.project_btn).setChecked(True)
        self.import_btn.setToolTip(GLOBAL_IMPORT_TIP if scope == "global" else IMPORT_TIP)
        self.remove_btn.setToolTip(GLOBAL_REMOVE_TIP if scope == "global" else REMOVE_TIP)
        if scope == "project":  # 全域那邊講的話（匯入略過、索引壞掉）不帶過來
            self.note = ""
            self.empty_label.setText(EMPTY_TEXT)
        self.list.clearSelection()
        self._fill_categories()
        self._refresh()
        return True

    def _load_library(self, force=False):
        """讀全域素材庫的索引（壞掉的照 assetlib 的規則改名留著，下面那一行講）。"""
        if self._library_loaded and not force:
            return
        self.library_root = os.path.abspath(library_root())
        self.library, note = assetlib.load_index(self.library_root)
        self._library_loaded = True
        self.note = note
        for item in self.library:
            path = assetlib.path_of(self.library_root, item)
            if path not in self.info:
                self.info[path] = {"thumb": "", "seconds": item.get("seconds")}
                self._probe.start({"path": path, "kind": item["kind"]})

    def _load_builtin(self):
        """
        E-13a2：讀內建素材的索引；這一版還沒產生過就現場產生（要等幾秒）。產生不完整的（例如 ffmpeg 出錯）
        不記「產生過」，下次打開再補。
        """
        if self._builtin_loaded:
            return
        self._load_library()  # 內建資料夾在全域素材庫資料夾裡
        self.builtin_root = os.path.join(self.library_root, builtinassets.FOLDER)
        self.builtin, note = assetlib.load_index(self.builtin_root)
        failed = []
        if builtinassets.needs_build(self.builtin_root):
            from gui_qt import builtin_assets  # noqa: PLC0415 — 只有第一次要畫，用到才載入
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                done, failed = builtin_assets.build(self.builtin_root)
            finally:
                QApplication.restoreOverrideCursor()
            today = datetime.date.today().isoformat()
            self.builtin, added = builtinassets.register(
                self.builtin, done, today,
                seconds_of=lambda spec: assemble_mod.probe_seconds(os.path.join(self.builtin_root, spec["file"])))
            try:
                assetlib.save_index(self.builtin_root, self.builtin)
                if not failed:
                    builtinassets.mark_built(self.builtin_root, [spec["key"] for spec in done])
            except OSError as exc:
                failed.append(("索引", str(exc)))
            note = f"產生了 {len(added)} 個內建素材。" if added else note
            if failed:
                note = f"內建素材有 {len(failed)} 個沒產生出來（{failed[0][0]}：{failed[0][1]}），下次打開再試。"
        self._builtin_loaded = True
        self.note = note
        for item in self.builtin:
            path = assetlib.path_of(self.builtin_root, item)
            if path not in self.info:
                self.info[path] = {"thumb": "", "seconds": item.get("seconds")}
                self._probe.start({"path": path, "kind": item["kind"]})

    def sound_items(self):
        """E-14b3：全域素材庫裡的聲音（每一項多帶 "path"），給 AI 推薦配樂與音效在本機對。"""
        self._load_library()
        return [dict(item, path=assetlib.path_of(self.library_root, item))
                for item in self.library if item.get("kind") == "audio"]

    def _store(self):
        """現在這一頁的 (資料夾, 索引)：全域或內建；專案分頁回傳 ("", [])。"""
        if self.scope == "global":
            return self.library_root, self.library
        if self.scope == "builtin":
            return self.builtin_root, self.builtin
        return "", []

    def _save_library(self):
        try:
            assetlib.save_index(self.library_root, self.library)
        except OSError as exc:
            self.note = f"全域素材庫的索引寫不進去：{exc}"
            return False
        return True

    def library_paths(self):
        """全域素材的 完整路徑 → id。"""
        return {assetlib.path_of(self.library_root, item): item["id"] for item in self.library}

    def import_to_library(self, paths):
        """複製進全域素材庫；回傳 (加了哪些, 略過哪些)。略過的在下面那一行講。"""
        self._load_library()
        today = datetime.date.today().isoformat()
        self.library, added, skipped = assetlib.import_files(self.library_root, self.library, paths, today,
                                                             info_of=probe_info)
        if added:
            self._save_library()
        for item in added:
            path = assetlib.path_of(self.library_root, item)
            self.info[path] = {"thumb": "", "seconds": item.get("seconds")}
            self._probe.start({"path": path, "kind": item["kind"]})
        if skipped:
            names = "、".join(f"{os.path.basename(p)}（{why}）" for p, why in skipped[:3])
            more = f"等 {len(skipped)} 個" if len(skipped) > 3 else ""
            self.note = f"加了 {len(added)} 個；略過 {names}{more}。"
        elif added:
            self.note = f"複製了 {len(added)} 個到全域素材庫。"
        self._fill_categories()
        self._refresh()
        if added or skipped:
            self.changed.emit()
        return added, skipped

    def add_game_clip(self, path, tags=()):
        """E-15a2：遊戲片段複製進全域素材庫、分類「遊戲精彩」。回傳 (那一筆或 None, 沒放進去的原因)。"""
        from subtitle import gameclip  # noqa: PLC0415
        self._load_library()
        today = datetime.date.today().isoformat()
        self.library, item, why = gameclip.add_to_library(self.library_root, self.library, path, today,
                                                         info_of=probe_info, tags=tags)
        if item is None:
            return None, why
        self._save_library()
        full = assetlib.path_of(self.library_root, item)
        self.info[full] = {"thumb": "", "seconds": item.get("seconds")}
        self._probe.start({"path": full, "kind": item["kind"]})
        self._fill_categories()
        self._refresh()
        self.changed.emit()
        return item, ""

    def note_used(self, paths):
        """
        全域素材用上了（放上時間軸、接到主片）：記進這個專案的素材庫（存專案時一起記）並更新「最後使用」。
        回傳記了幾個全域素材；不是全域素材的不管。
        """
        by_path = self.library_paths()
        builtin_ids = {assetlib.path_of(self.builtin_root, i): i["id"] for i in self.builtin}
        used = [os.path.normpath(os.path.abspath(p)) for p in paths]
        used = [p for p in used if p in by_path or p in builtin_ids]
        if not used:
            return 0
        self.entries, added, _skipped = mediabin.add_paths(self.entries, used)
        for entry in added:
            self.info.setdefault(entry["path"], {"thumb": "", "seconds": None})
            if not self.info[entry["path"]].get("thumb"):
                self._probe.start(entry)
        if added:
            self._sync_player()
        when = datetime.datetime.now().isoformat(timespec="seconds")
        if any(p in by_path for p in used):
            self.library = assetlib.mark_used(self.library, [by_path[p] for p in used if p in by_path], when)
            self._save_library()
        if any(p in builtin_ids for p in used):
            self.builtin = assetlib.mark_used(self.builtin, [builtin_ids[p] for p in used if p in builtin_ids], when)
            try:
                assetlib.save_index(self.builtin_root, self.builtin)
            except OSError:
                pass
        self._refresh()
        self.changed.emit()
        return len(used)

    # ----- 線上免費素材（E-13a3a） -----
    def free_blocked(self):
        """〔找免費素材…〕現在能不能用：「只限本機」開著就回傳原因。"""
        return netpolicy.blocked_reason("freeassets", self._config())

    def open_free_assets(self):
        """開〔找免費素材〕視窗（同一個視窗重複用）；只限本機開著就不開、在下面那一行講。"""
        reason = self.free_blocked()
        if reason:
            self.empty_label.setText(reason)
            self.empty_label.show()
            self._update_buttons()
            return None
        if self.free_dialog is None:
            from gui_qt.free_assets import FreeAssetsDialog  # noqa: PLC0415 — 用到才載
            self.free_dialog = FreeAssetsDialog(self, self.window())
        self.free_dialog.show()
        self.free_dialog.raise_()
        return self.free_dialog

    def import_online(self, path, item):
        """下載好的線上素材收進全域素材庫（作者、授權、出處填好）。回傳 (有沒有收, 沒收的原因)。"""
        self._load_library()
        today = datetime.date.today().isoformat()
        self.library, new, why = freeassets.add_to_library(self.library_root, self.library, path, item, today,
                                                           info_of=probe_info)
        if new is None:
            self.note = f"沒有存進全域素材庫：{why}"
            self._refresh()
            return False, why
        self._save_library()
        full = assetlib.path_of(self.library_root, new)
        self.info[full] = {"thumb": "", "seconds": new.get("seconds")}
        self._probe.start({"path": full, "kind": new["kind"]})
        self.note = f"從 {new['source']} 下載了「{new['name']}」（{new['license']}）。"
        self._fill_categories()
        self._refresh()
        self.changed.emit()
        return True, ""

    def _on_timeline_drop(self, paths, _row, _seconds):
        """拖到時間軸（PlayerPanel.drop_files 已經放好）：沒開主片時放不上去，不記。"""
        if self.player.media_path and not self.player.track_exporter.busy:
            self.note_used(paths)

    def _fill_categories(self):
        """分類下拉：全部＋內建分類（全域再加上用到的自訂分類）；原本選的還在就留著。"""
        keep = self.category_box.currentData()
        if self.scope == "builtin":  # 內建只列有的分類（底圖、倒數、圖形）
            pairs = []
            for item in self.builtin:
                if (item["category"], item["category"]) not in pairs:
                    pairs.append((item["category"], item["category"]))
        else:
            pairs = assetlib.categories_in(self.library) if self.scope == "global" else list(assetlib.CATEGORIES)
        self.category_box.blockSignals(True)
        try:
            self.category_box.clear()
            self.category_box.addItem(ALL_CATEGORIES, "")
            for code, name in pairs:
                self.category_box.addItem(name, code)
            at = self.category_box.findData(keep) if keep else 0
            self.category_box.setCurrentIndex(max(at, 0))
        finally:
            self.category_box.blockSignals(False)

    def category(self):
        return self.category_box.currentData() or ""

    def visible(self):
        """
        現在格子裡排的素材：[(路徑, 種類, 名稱, 長度, 提示)]。專案照素材庫的順序、搜尋檔名、分類照種類；
        全域照 assetlib.search（星號、最近用過、新加的在前）。
        """
        text, category = self.search_box.text(), self.category()
        out = []
        plan = self.ai_plan if self.ai_plan is not None and text == self.ai_query else None
        if self.scope in ("global", "builtin"):
            root, items = self._store()
            if plan is not None:  # E-14b1：照 AI 的搜尋詞排序（分數高的在前）
                found = [item for _score, item in aifind.rank(items, plan)
                         if not category or item.get("category") == category]
            else:
                found = assetlib.search(items, text, category=category)
            for item in found:
                path = assetlib.path_of(root, item)
                seconds = self.info.get(path, {}).get("seconds") or item.get("seconds")
                tags = "、".join(item["tags"]) or "（沒有）"
                license_ = f"\n授權：{item['license']}" if item["license"] else ""
                tip = (f"{assetlib.category_name(item['category'])}：{item['name']}\n標籤：{tags}{license_}"
                       f"\n加入：{item['added'] or '—'}　最後使用：{item['used'][:10] or '還沒用過'}\n{path}")
                out.append((path, item["kind"], (STAR if item["star"] else "") + item["name"], seconds, tip))
            return out
        kinds = {e["path"]: e["kind"] for e in self.entries}
        if plan is not None:
            want = CATEGORY_KINDS.get(category, "")
            paths = [p for _score, p in aifind.rank_paths([e["path"] for e in self.entries], plan, kind_of=kinds.get)
                     if not want or kinds[p] == want]
        else:
            paths = assetlib.search_paths([e["path"] for e in self.entries], text, kind=CATEGORY_KINDS.get(category, ""))
        for path in paths:
            kind = kinds[path]
            out.append((path, kind, os.path.basename(path), self.info.get(path, {}).get("seconds"),
                        f"{mediabin.KIND_NAMES[kind]}：{path}"))
        return out

    # ----- 匯入 -----
    def choose_files(self):
        start = os.path.dirname(self.player.media_path or "")
        title = "匯入到全域素材庫" if self.scope == "global" else "匯入素材"
        paths, _ = QFileDialog.getOpenFileNames(self, title, start, mediabin.file_filter())
        if not paths:
            return [], []
        return self.import_to_library(paths) if self.scope == "global" else self.add_files(paths)

    def add_files(self, paths):
        """加一批檔案；回傳 (加了哪些, 略過哪些)。略過的在下面那一行講。"""
        self.entries, added, skipped = mediabin.add_paths(self.entries, paths)
        for entry in added:
            self.info[entry["path"]] = {"thumb": "", "seconds": None}
            self._probe.start(entry)
        self._refresh()
        if skipped:
            names = "、".join(f"{os.path.basename(p)}（{why}）" for p, why in skipped[:3])
            more = f"等 {len(skipped)} 個" if len(skipped) > 3 else ""
            self.empty_label.setText(f"加了 {len(added)} 個；略過 {names}{more}。")
            self.empty_label.show()
        if added:
            self._sync_player()
        if added or skipped:
            self.changed.emit()
        return added, skipped

    def restore(self, paths):
        """開專案：素材庫換成專案記的清單（找不到的略過，不講——開專案的訊息已經列了）。回傳放進來的。"""
        self.entries, added, _skipped = mediabin.add_paths([], paths)
        self.info = {}
        for entry in added:
            self.info[entry["path"]] = {"thumb": "", "seconds": None}
            self._probe.start(entry)
        self.empty_label.setText(EMPTY_TEXT)
        self._refresh()
        self.changed.emit()
        return added

    def _sync_player(self):
        """清單寫回播放器，存專案時一起記。"""
        self.player.bin_paths = [entry["path"] for entry in self.entries]

    def _on_probed(self, path, thumb, seconds):
        if path not in self.info:
            return  # 已經從素材庫拿掉
        self.info[path] = {"thumb": thumb, "seconds": seconds}
        self._refresh()

    # ----- 動作 -----
    def selected_paths(self):
        return [item.data(Qt.UserRole) for item in self.list.selectedItems()]

    def preview_selected(self):
        """〔看素材〕（E-10f）：選了一個影片或聲音就送去來源監看。回傳送了沒有。"""
        paths = self.selected_paths()
        if len(paths) != 1 or mediabin.kind_of(paths[0]) not in ("video", "audio"):
            return False
        self.previewRequested.emit(paths[0])
        return True

    def add_selected(self):
        """選取的素材放到播放頭（一個接一個）；回傳放了幾個。"""
        paths = self.selected_paths()
        if not paths:
            return 0
        placed = self.player.drop_files(paths, "", self.player.player.position() / 1000.0)
        if placed:
            self.note_used(paths)
        return placed

    def open_selected_as_main(self):
        paths = self.selected_paths()
        if len(paths) != 1 or mediabin.kind_of(paths[0]) != "video":
            return False
        if not self.player._maybe_drop_project():  # 換影片會清掉素材軌與畫面調整：同〔開啟影片〕
            return False
        self.player.open_video(paths[0])
        self.player.offer_media_autosave()  # E-11b：上次沒存專案就關掉的那一份
        return True

    def append_selected(self):
        """〔接到主片後面〕（E-11d1）：選取的影片照素材庫的順序接在主片後面。回傳是否開始。"""
        chosen = set(self.selected_paths())
        paths = [e["path"] for e in self.entries if e["path"] in chosen]  # 照素材庫排的順序，不是點選的順序
        if self.scope in ("global", "builtin"):
            root, items = self._store()
            order = [assetlib.path_of(root, i) for i in assetlib.search(items)]
            paths = [p for p in order if p in chosen]  # 照格子排的順序
        if not paths or any(mediabin.kind_of(p) != "video" for p in paths):
            return False
        started = self.player.append_clips(paths)
        if started:
            self.note_used(paths)
        return started

    # ----- 標籤、分類、星號（E-13a1b）-----
    def selected_ids(self):
        """全域分頁選的素材 id（照格子的順序）。"""
        if self.scope != "global":
            return []
        by_path = self.library_paths()
        return [by_path[p] for p in self.selected_paths() if p in by_path]

    def _change_library(self, items, note):
        self.library = items
        self._save_library()
        self.note = note
        self._fill_categories()
        self._refresh()
        self.changed.emit()

    def set_selected_star(self, on=None):
        """選的全域素材加星號（on=None：全部都有星號就拿掉，不然都加上）。回傳改了幾個。"""
        ids = self.selected_ids()
        if not ids:
            return 0
        if on is None:
            on = not all(item["star"] for item in self.library if item["id"] in ids)
        items = assetlib.set_star(self.library, ids, on)
        self._change_library(items, f"{'加上' if on else '拿掉'} {len(ids)} 個素材的星號。")
        return len(ids)

    def apply_tags(self, ids, add=(), remove=(), category=None):
        """增刪標籤、改分類並存進索引。回傳改到幾筆（標籤或分類有變的算一筆）。"""
        items, _n = assetlib.edit_tags(self.library, ids, add, remove)
        if category:
            items, _n = assetlib.set_category(items, ids, category)
        changed = {i["id"] for i, old in zip(items, self.library)
                   if i["tags"] != old["tags"] or i["category"] != old["category"]}
        if changed:
            self._change_library(items, f"改了 {len(changed)} 個素材的標籤或分類。")
        return len(changed)

    def _ask_tags(self, count, every, some):
        """開〔標籤…〕對話框（測試換掉）；回傳 (加, 拿掉, 分類) 或 None（取消）。"""
        known = [tag for tag, _n in assetlib.tag_counts(self.library)]
        dialog = TagDialog(count, every, some, known, assetlib.categories_in(self.library), self)
        return dialog.values() if dialog.exec() == QDialog.Accepted else None

    def edit_selected_tags(self):
        """〔標籤…〕：選的全域素材增刪標籤、改分類。回傳改到幾筆；取消或沒選回傳 0。"""
        ids = self.selected_ids()
        if not ids:
            return 0
        every, some = assetlib.shared_tags(self.library, ids)
        answer = self._ask_tags(len(ids), every, some)
        if not answer:
            return 0
        add, remove, category = answer
        return self.apply_tags(ids, add, remove, category)

    def filter_tag(self, tag):
        """點常用標籤：加進搜尋框（已經有就不重複）。"""
        words = assetlib.query_words(self.search_box.text())
        if tag.lower() not in words:
            text = self.search_box.text().strip()
            self.search_box.setText(f"{text} {tag}".strip())
        return self.search_box.text()

    def add_selected_to_global(self):
        """專案素材〔加到全域〕：複製一份進全域素材庫（專案這邊不動）。回傳 (加了哪些, 略過哪些)。"""
        paths = self.selected_paths() if self.scope == "project" else []
        if not paths:
            return [], []
        added, skipped = self.import_to_library(paths)
        if self.scope == "project":
            self.empty_label.setText(self.note)
            self.empty_label.setVisible(True)
        return added, skipped

    def item_menu(self):
        """格子的右鍵選單（選取的素材）；沒選回傳 None。"""
        paths = self.selected_paths()
        if not paths:
            return None
        menu = QMenu(self)
        menu.setObjectName("binMenu")
        if self.scope == "builtin":
            return None  # 內建素材沒有要改的（星號、標籤、刪除都不開放）
        if self.scope == "global":
            ids = self.selected_ids()
            starred = all(item["star"] for item in self.library if item["id"] in ids)
            menu.addAction("拿掉星號" if starred else "加星號", lambda: self.set_selected_star(not starred))
            menu.addAction("標籤與分類…", self.edit_selected_tags)
            if aiassist.settings_of(self._config())["mode"] != "off":  # E-14b2：開了 AI 助手才有
                why = aiassist.blocked_reason(aitags.FEATURE, self._config())
                action = menu.addAction("AI 建議標籤…", self.ai_suggest_tags)
                action.setEnabled(not why and not self.ai_busy)
                action.setToolTip(why or f"把{aitags.what_is_sent(min(len(ids), aitags.MAX_BATCH))}送給 AI，建議列出來勾選才加")
                menu.setToolTipsVisible(True)
            menu.addSeparator()
            menu.addAction("從全域素材庫刪掉…", self.remove_selected)
        else:
            menu.addAction("加到全域素材庫", self.add_selected_to_global)
            menu.addSeparator()
            menu.addAction("從素材庫拿掉", self.remove_selected)
        return menu

    def _show_item_menu(self, pos):
        item = self.list.itemAt(pos)
        if item is not None and not item.isSelected():
            self.list.clearSelection()
            item.setSelected(True)
        menu = self.item_menu()
        if menu is not None:
            self._exec_menu(menu, self.list.viewport().mapToGlobal(pos))

    def _exec_menu(self, menu, global_pos):  # 測試換掉
        menu.exec(global_pos)

    def _confirm(self, text):
        """問一聲（測試換掉）。"""
        box = QMessageBox(QMessageBox.Question, "從全域素材庫刪掉", text, parent=self)
        delete = box.addButton("刪掉", QMessageBox.DestructiveRole)
        keep = box.addButton("取消", QMessageBox.RejectRole)
        box.setDefaultButton(keep)  # 刪檔：預設不要
        box.exec()
        return box.clickedButton() is delete

    def remove_selected(self):
        paths = self.selected_paths()
        if self.scope == "builtin":
            return 0  # 內建素材不能刪（按鈕也停用）
        if self.scope == "global":
            return self._remove_from_library(paths)
        self.entries = mediabin.remove_paths(self.entries, paths)
        for path in paths:
            self.info.pop(path, None)
        self._refresh()
        if paths:
            self._sync_player()
            self.changed.emit()
        return len(paths)

    def _remove_from_library(self, paths):
        """〔移除〕在全域分頁：先問，再刪掉素材庫裡的那份複本。回傳刪了幾個。"""
        by_path = self.library_paths()
        ids = [by_path[p] for p in paths if p in by_path]
        if not ids:
            return 0
        names = "、".join(os.path.basename(p) for p in paths[:3]) + (f" 等 {len(paths)} 個" if len(paths) > 3 else "")
        if not self._confirm(f"從全域素材庫刪掉 {names}？\n刪的是素材庫裡複製的那一份；原本的檔案、"
                             "已經放上時間軸或記進專案的不受影響。"):
            return 0
        self.library, gone = assetlib.remove_items(self.library_root, self.library, ids)
        self._save_library()
        for item in gone:
            path = assetlib.path_of(self.library_root, item)
            if path not in {e["path"] for e in self.entries}:
                self.info.pop(path, None)
        self.note = f"從全域素材庫刪掉 {len(gone)} 個。"
        self._fill_categories()
        self._refresh()
        self.changed.emit()
        return len(gone)

    # ----- 畫面 -----
    def _fit_grid(self):
        """E-29b：格子高度＝縮圖＋（名字 NAME_LINES 行＋長度一行）照現在的字算；清單至少放得下兩排。"""
        lines = NAME_LINES + 1
        grid = QSize(THUMB_SIZE.width() + 16, THUMB_SIZE.height() + lines * self.list.fontMetrics().lineSpacing() + TILE_PAD)
        self.list.setGridSize(grid)
        self.list.setMinimumHeight(2 * grid.height() + 8)  # 兩排放得下
        return grid

    def _on_font_changed(self):
        self._fit_grid()
        self._refresh()

    def tile_text(self, label, length):
        """格子上的字：名字照格子寬度斷成最多 NAME_LINES 行（放不下中間省略），下面一行是長度。"""
        width = self.list.gridSize().width() - TILE_TEXT_MARGIN
        lines = mediabin.wrap_name(label, self.list.fontMetrics().horizontalAdvance, width, NAME_LINES)
        return "\n".join(lines + ([length] if length else []))

    def _refresh(self):
        keep = set(self.selected_paths())
        self.list.blockSignals(True)
        try:
            self.list.clear()
            shown = self.visible()
            for path, kind, label, seconds, tip in shown:
                info = self.info.get(path, {})
                length = mediabin.duration_label(seconds)
                item = QListWidgetItem(self.tile_text(label, length))
                item.setData(Qt.UserRole, path)
                item.setToolTip(tip)
                thumb = info.get("thumb")
                pix = QPixmap(thumb) if thumb else QPixmap()
                if not pix.isNull():
                    item.setIcon(QIcon(pix.scaled(THUMB_SIZE * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
                else:
                    item.setIcon(self._icon_for(KIND_ICONS[kind]))
                item.setSizeHint(self.list.gridSize())
                self.list.addItem(item)
                item.setSelected(path in keep)
        finally:
            self.list.blockSignals(False)
        if self.scope == "builtin":
            self.empty_label.setText(self.note or (BUILTIN_EMPTY_TEXT if not self.builtin
                                                   else (NO_MATCH_TEXT if not shown else "")))
            self.empty_label.setVisible(bool(self.empty_label.text()))
        elif self.scope == "global":
            self.empty_label.setText(self.note or (GLOBAL_EMPTY_TEXT if not self.library
                                                   else (NO_MATCH_TEXT if not shown else "")))
            self.empty_label.setVisible(bool(self.empty_label.text()))
        else:
            if not self.entries:
                self.empty_label.setText(EMPTY_TEXT)
            elif not shown and self.empty_label.text() in (EMPTY_TEXT, NO_MATCH_TEXT):
                self.empty_label.setText(NO_MATCH_TEXT)
            elif shown and self.empty_label.text() == NO_MATCH_TEXT:
                self.empty_label.setText(EMPTY_TEXT)
            self.empty_label.setVisible(not self.entries or self.empty_label.text() != EMPTY_TEXT)
        if self.ai_note and self.search_box.text() == self.ai_query:
            # E-14b1：AI 把那句話轉成什麼、找到幾個（或沒成功的原因）
            self.empty_label.setText(self.ai_note if not self.ai_plan else aifind.describe(self.ai_plan, len(shown)))
            self.empty_label.setVisible(True)
        self.list.setVisible(bool(shown))
        self._fill_tag_links(shown)
        self._update_buttons()

    # ----- AI 找素材（E-14b1）-----
    def _config(self):
        return getattr(self.player, "_config", None) or {}

    def _update_ai_button(self):
        """有開 AI 助手（設定合格）才出現；功能關掉、只限本機擋住、沒打字、正在找時不能按，提示寫原因。"""
        config = self._config()
        section = aiassist.settings_of(config)
        self.ai_btn.setVisible(section["mode"] != "off")
        why = aiassist.blocked_reason(aifind.FEATURE, config)
        if not why and not self.search_box.text().strip():
            why = "先在搜尋框打一句話，例如「輕快的鋼琴、適合片頭」"
        self.ai_btn.setEnabled(not why and not self.ai_busy)
        self.ai_btn.setToolTip(AI_TIP + (f"\n\n現在不能用：{why}" if why else ""))
        return why

    def refresh_ai(self):
        """AI 助手設定或「只限本機」改了：按鈕跟著變。"""
        return self._update_ai_button()

    def _on_search_text(self):
        if self.ai_plan is not None or self.ai_note:
            if self.search_box.text() != self.ai_query:  # 改了字：回到一般搜尋
                self.ai_plan, self.ai_note = None, ""
        self._refresh()

    def _search_return(self):
        """在搜尋框按 Enter：有開 AI 找就用 AI 找（一般搜尋本來就是邊打邊找）。"""
        if self.ai_btn.isVisible() and self.ai_btn.isEnabled():
            self.ai_search()

    def _confirm_ai(self, text):
        """第一次送出前問一聲（測試換掉）。"""
        box = QMessageBox(QMessageBox.Question, "AI 找素材", text, parent=self)
        go = box.addButton("送出", QMessageBox.AcceptRole)
        box.addButton("取消", QMessageBox.RejectRole)
        box.setDefaultButton(go)
        box.exec()
        return box.clickedButton() is go

    def ai_search(self):
        """〔AI 找〕：那句話（＋現有標籤）送給 AI 轉成搜尋詞，結果在這台電腦上排序。回傳有沒有送出。"""
        if self._update_ai_button():
            return False
        config = self._config()
        text = self.search_box.text().strip()
        section = aiassist.settings_of(config)
        if not self._ai_agreed:
            message = AI_CONFIRM.format(what=aifind.what_is_sent(text), where=aiassist.destination(section))
            if not self._confirm_ai(message):
                return False
            self._ai_agreed = True
        conn = aiassist.connection(section)
        system, user = aifind.build_prompt(text)
        factory = ai_dialog.CLIENT_FACTORY
        self.ai_busy = True
        self.ai_query = self.search_box.text()
        self.ai_plan, self.ai_note = None, f"AI 正在找「{text}」…"
        self._refresh()
        self.ai_job.start("find", lambda: aifind.parse_plan(aiassist.ask(conn, system, user, max_tokens=300,
                                                                          client_factory=factory)))
        return True

    # ----- AI 建議標籤（E-14b2）-----
    def ai_suggest_tags(self):
        """
        全域素材右鍵〔AI 建議標籤…〕：選的素材（最多 MAX_BATCH 個）只送名稱、種類、長度給 AI，
        建議列出來勾了才加。回傳有沒有送出。
        """
        config = self._config()
        why = aiassist.blocked_reason(aitags.FEATURE, config)
        ids = set(self.selected_ids())
        if why or not ids or self.ai_busy:
            if why:
                self.note = f"AI 建議標籤不能用：{why}"
                self._refresh()
            return False
        chosen = [item for item in self.library if item["id"] in ids][:aitags.MAX_BATCH]
        section = aiassist.settings_of(config)
        if not self._ai_tags_agreed:
            message = AI_TAGS_CONFIRM.format(what=aitags.what_is_sent(len(chosen)), where=aiassist.destination(section))
            if not self._confirm_ai(message):
                return False
            self._ai_tags_agreed = True
        conn = aiassist.connection(section)
        system, user = aitags.build_prompt([aitags.entry_of(item) for item in chosen])
        factory = ai_dialog.CLIENT_FACTORY
        self.ai_busy = True
        self._ai_tag_items = chosen
        self.note = f"AI 正在想 {len(chosen)} 個素材的標籤…"
        self._refresh()
        self.ai_job.start("tags", lambda: aitags.parse_reply(
            aiassist.ask(conn, system, user, max_tokens=1500, client_factory=factory), len(chosen)))
        return True

    def _exec_tag_picks(self, dialog):
        """開勾選視窗（測試換掉）。回傳按了〔加上〕沒有。"""
        return dialog.exec() == QDialog.Accepted

    def _on_tags_done(self, replies, error):
        self.ai_busy = False
        if error or replies is None:
            self.note = f"AI 建議標籤沒成功：{error or '讀不懂回覆'}"
            self._refresh()
            return 0
        suggested = aitags.suggestions(self._ai_tag_items, replies)
        if not any(tags for _id, tags in suggested):
            self.note = "AI 沒有新的標籤可以建議（建議的都已經有了）。"
            self._refresh()
            return 0
        names = {item["id"]: item["name"] for item in self._ai_tag_items}
        dialog = TagPickDialog([(item_id, names[item_id], tags) for item_id, tags in suggested], self)
        if not self._exec_tag_picks(dialog):
            self.note = ""
            self._refresh()
            return 0
        picked = dialog.picked()
        items, changed = aitags.apply(self.library, picked)
        count = sum(len(tags) for tags in picked.values())
        if changed:
            self._change_library(items, f"加了 {count} 個 AI 建議的標籤。")
        else:
            self.note = ""
            self._refresh()
        return count if changed else 0

    def _on_ai_done(self, name, plan, error):
        if name == "tags":
            self._on_tags_done(plan, error)
            return
        self.ai_busy = False
        if self.search_box.text() != self.ai_query:  # 等的時候改了字：結果不用了
            self.ai_plan, self.ai_note = None, ""
        elif error or plan is None:
            # 沒成功：格子照一般搜尋（同一句話），照實講
            self.ai_plan = None
            self.ai_note = f"AI 沒成功（{error or '讀不懂回覆'}），先照一般搜尋列出來"
        else:
            self.ai_plan, self.ai_note = plan, "AI"
        self._refresh()

    def _fill_tag_links(self, shown):
        """全域分頁：格子裡素材最常用的幾個標籤（搜尋框已經有的不列），點一下就篩。"""
        if self.scope == "project" or not shown:
            self.tags_label.clear()
            self.tags_label.hide()
            return
        visible = {path for path, *_rest in shown}
        root, store = self._store()
        items = [i for i in store if assetlib.path_of(root, i) in visible]
        have = assetlib.query_words(self.search_box.text())
        tags = [t for t, _n in assetlib.tag_counts(items) if t.lower() not in have][:TAG_LINKS]
        # 一個標籤不折行（中文字之間本來可以斷）：字跟字中間放「不斷行」的連接字元，只影響顯示
        links = " ".join(f'<a href="{html.escape(t, quote=True)}">{html.escape(WORD_JOINER.join("#" + t))}</a>'
                         for t in tags)
        self.tags_label.setText(links)
        self.tags_label.setVisible(bool(tags))

    def _update_buttons(self):
        paths = self.selected_paths()
        ready = bool(self.player.media_path)
        self.add_btn.setEnabled(bool(paths) and ready)
        self.main_btn.setEnabled(len(paths) == 1 and mediabin.kind_of(paths[0]) == "video")
        self.remove_btn.setEnabled(bool(paths) and self.scope != "builtin")
        self.import_btn.setEnabled(self.scope != "builtin")
        self.append_btn.setEnabled(bool(paths) and ready and all(mediabin.kind_of(p) == "video" for p in paths)
                                   and not self.player.main_rebuilding())
        self.preview_btn.setEnabled(len(paths) == 1 and mediabin.kind_of(paths[0]) in ("video", "audio"))
        self._update_ai_button()
        self.tag_btn.setVisible(self.scope == "global")
        self.tag_btn.setEnabled(self.scope == "global" and bool(paths))
        reason = self.free_blocked()
        self.free_btn.setEnabled(not reason)
        self.free_btn.setToolTip(reason or FREE_TIP)

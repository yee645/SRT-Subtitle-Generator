# -*- coding: utf-8 -*-
"""
〔找免費素材…〕（剪輯器 E-13a3a）：在媒體頁素材庫打開，從 Openverse 找可以合法使用的音樂、音效、圖片。

規則（授權篩選、送什麼、下載、出處）在 `subtitle/freeassets.py`；這裡是視窗：

- 上面：來源、種類、關鍵字、〔搜尋〕；授權勾選（預設只列 CC0、公眾領域、CC BY；SA／NC／ND 要勾、寫明限制）。
- 第一次用某個來源先講會送什麼給誰（不同意就不送）；「只限本機」開著時整個停用（每次連線前都再看一次）。
- 結果：縮圖（圖片）或圖示＋長度（聲音）；選一個，下面寫名稱、作者、授權與限制、出處。
- 〔試聽〕：聲音先下載到暫存資料夾再播（照系統代理，不讓播放器自己連網）；〔看出處網頁〕用瀏覽器開。
- 〔下載到全域〕：存進全域素材庫（`freeassets.add_to_library`，作者、授權、出處填好）；〔下載到這個專案〕：
  存到專案檔旁邊的「素材」資料夾（還沒存的專案放設定檔旁邊的「線上素材」），授權記在那裡的 credits.json，
  再加進這個專案的素材庫。

E-13a3b：來源多了 Freesound（音效、音樂）與 Pixabay（圖片、影片），要使用者自己的免費金鑰：選到這兩個時多一排
「金鑰」（遮起來顯示）＋〔存金鑰〕＋申請網頁的連結；沒填就不送。金鑰存在設定檔（qt_freeassets.keys），
只送給那一家（Freesound 放標頭、Pixabay 放查詢網址，隱私說明照實寫）。

連線都在背景執行緒，經過模組的 `FETCH`（測試換成假的，不打真網路）。
"""
import os
import shutil
import tempfile
import threading

from PySide6.QtCore import QObject, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QPushButton, QVBoxLayout,
)

from subtitle import freeassets, netpolicy

FETCH = freeassets.default_fetch
THUMB = QSize(120, 80)
TITLE = "找免費素材"
INTRO = ("只列可以合法使用的素材：預設只有 CC0、公眾領域與 CC BY（可以商用、可以剪；CC BY 要附出處，"
         "下載時作者、授權、出處會一起存）。")
EMPTY = "打關鍵字（英文找得比較多，例如 piano、glass break、sunset）再按〔搜尋〕。"
NONE_FOUND = "沒有找到符合授權的素材：換個關鍵字，或勾下面的選項多列一些授權。"
PROJECT_FOLDER = "素材"            # 專案檔旁邊（跟 E-13a1c 收素材同一個資料夾）
UNSAVED_FOLDER = "線上素材"        # 還沒存的專案：設定檔旁邊


class _Net(QObject):
    """背景連線：搜尋、縮圖、試聽、下載。結果照序號對回去（晚到的舊結果丟掉）。"""

    searched = Signal(int, object, object)      # 序號, (結果, 總數, 頁數) 或 None, 錯誤
    thumbed = Signal(str, object)               # 結果 id, bytes
    fetched = Signal(str, object, object, str)  # 目的, 結果, 存好的路徑或 None, 錯誤

    def search(self, seq, args):
        threading.Thread(target=self._search, args=(seq, args), daemon=True).start()

    def _search(self, seq, args):
        provider, query, kind, page, options, key = args
        try:
            self.searched.emit(seq, freeassets.search(provider, query, kind, FETCH, page, options, key), "")
        except Exception as exc:  # noqa: BLE001 — 背景執行緒：什麼錯都要回報，按鈕才會回復
            self.searched.emit(seq, None, _why(exc))

    def thumb(self, item):
        threading.Thread(target=self._thumb, args=(dict(item),), daemon=True).start()

    def _thumb(self, item):
        try:
            self.thumbed.emit(item["id"], FETCH(item["thumb"], {}))
        except (OSError, ValueError):
            pass

    def fetch(self, purpose, item, folder):
        threading.Thread(target=self._fetch, args=(purpose, dict(item), folder), daemon=True).start()

    def _fetch(self, purpose, item, folder):
        try:
            self.fetched.emit(purpose, item, freeassets.download(item, folder, FETCH), "")
        except Exception as exc:  # noqa: BLE001 — 背景執行緒：什麼錯都要回報
            self.fetched.emit(purpose, item, None, _why(exc))


def _why(exc):
    code = getattr(exc, "code", None)
    if code == 429:
        return "網站說查太多次了，等一下再試。"
    if code in (400, 401, 403):
        return f"網站拒絕了這次查詢（{code}）：要金鑰的網站請檢查金鑰對不對、有沒有過期。"
    if code:
        return f"網站回應錯誤（{code}），等一下再試。"
    return str(getattr(exc, "reason", "") or exc) or "連不上"


class FreeAssetsDialog(QDialog):
    """找免費素材的視窗（非強制回應）。media_bin 提供：_config()（設定）、全域與專案的收進方法。"""

    def __init__(self, media_bin, parent=None):
        super().__init__(parent)
        self.setWindowTitle(TITLE)
        self.setModal(False)
        self.media_bin = media_bin
        self.results = []
        self.thumbs = {}
        self._seq = 0
        self.busy = set()           # 正在下載的 (目的, id)
        self.preview_path = ""
        self._preview_dir = tempfile.mkdtemp(prefix="srt_free_")
        self._player = None
        self.page = 1
        self.pages = 0

        self.provider_box = QComboBox()
        for code, name, _k, _h, _t in freeassets.PROVIDERS:
            self.provider_box.addItem(name, code)
        self.provider_box.setToolTip("Openverse 彙整 Freesound、Jamendo、Wikimedia、ccMixter、Flickr 等開放授權的素材，不用金鑰；"
                                     "Freesound、Pixabay 要填你自己的免費金鑰")
        # E-13a3b：金鑰（只有要金鑰的來源才顯示）
        self.key_label = QLabel("金鑰")
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.Password)
        self.key_edit.setPlaceholderText("貼上你自己申請的免費金鑰")
        self.key_save_btn = QPushButton("存金鑰")
        self.key_save_btn.setToolTip("存進設定檔；搜尋時只送給這一家")
        self.key_link = QLabel()
        self.key_link.setOpenExternalLinks(True)
        self.key_link.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.kind_box = QComboBox()
        self.query_box = QLineEdit()
        self.query_box.setPlaceholderText("關鍵字，例如 piano、glass break")
        self.query_box.setClearButtonEnabled(True)
        self.search_btn = QPushButton("搜尋")
        self.search_btn.setDefault(True)
        self.option_checks = {}
        settings = freeassets.settings_of(self.config())
        for code, name, desc in freeassets.OPTIONS:
            box = QCheckBox(name)
            box.setToolTip(f"限制：{desc}。勾了之後結果會寫明是哪種授權")
            box.setChecked(code in settings["options"])
            self.option_checks[code] = box
        self.intro = QLabel(INTRO)
        self.intro.setWordWrap(True)
        self.privacy_label = QLabel()
        self.privacy_label.setWordWrap(True)
        self.privacy_label.setProperty("secondary", True)
        self.status_label = QLabel(EMPTY)
        self.status_label.setWordWrap(True)
        self.status_label.setProperty("secondary", True)
        self.list = QListWidget()
        self.list.setViewMode(QListWidget.IconMode)
        self.list.setIconSize(THUMB)
        self.list.setGridSize(QSize(THUMB.width() + 24, THUMB.height() + 44))
        self.list.setResizeMode(QListWidget.Adjust)
        self.list.setMovement(QListWidget.Static)
        self.list.setWordWrap(True)
        self.list.setMinimumSize(560, 260)
        self.detail = QLabel()
        self.detail.setWordWrap(True)
        self.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.detail.setMinimumHeight(96)
        self.detail.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.more_btn = QPushButton("下一頁")
        self.preview_btn = QPushButton("試聽")
        self.preview_btn.setToolTip("先把這個聲音下載到暫存資料夾再播（再按一次停）")
        self.page_btn = QPushButton("看出處網頁")
        self.page_btn.setToolTip("用瀏覽器開素材的原始網頁（看完整授權、作者）")
        self.global_btn = QPushButton("下載到全域")
        self.global_btn.setToolTip("存進全域素材庫：每個專案都能用；作者、授權、出處一起存")
        self.project_btn = QPushButton("下載到這個專案")
        self.project_btn.setToolTip("存到專案檔旁邊的「素材」資料夾（授權記在 credits.json），加進這個專案的素材庫")
        self.close_btn = QPushButton("關閉")

        top = QHBoxLayout()
        top.addWidget(self.provider_box)
        top.addWidget(self.kind_box)
        top.addWidget(self.query_box, 1)
        top.addWidget(self.search_btn)
        key_row = QHBoxLayout()
        key_row.addWidget(self.key_label)
        key_row.addWidget(self.key_edit, 1)
        key_row.addWidget(self.key_save_btn)
        key_row.addWidget(self.key_link)
        opts = QHBoxLayout()
        for box in self.option_checks.values():
            opts.addWidget(box)
        opts.addStretch(1)
        acts = QHBoxLayout()
        for btn in (self.preview_btn, self.page_btn):
            acts.addWidget(btn)
        acts.addStretch(1)
        for btn in (self.global_btn, self.project_btn):
            acts.addWidget(btn)
        bottom = QHBoxLayout()
        bottom.addWidget(self.more_btn)
        bottom.addStretch(1)
        bottom.addWidget(self.close_btn)
        layout = QVBoxLayout(self)
        layout.addWidget(self.intro)
        layout.addLayout(top)
        layout.addLayout(key_row)
        layout.addLayout(opts)
        layout.addWidget(self.privacy_label)
        layout.addWidget(self.status_label)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.detail)
        layout.addLayout(acts)
        layout.addLayout(bottom)

        self.net = _Net(self)
        self.net.searched.connect(self._on_searched)
        self.net.thumbed.connect(self._on_thumb)
        self.net.fetched.connect(self._on_fetched)
        self.provider_box.currentIndexChanged.connect(lambda _i: self._provider_changed())
        self.key_save_btn.clicked.connect(lambda _c=False: self.save_key())
        self.key_edit.returnPressed.connect(self.save_key)
        self.search_btn.clicked.connect(lambda _c=False: self.start_search())
        self.query_box.returnPressed.connect(self.start_search)
        self.more_btn.clicked.connect(lambda _c=False: self.start_search(self.page + 1))
        for box in self.option_checks.values():
            box.toggled.connect(lambda _on: self._options_changed())
        self.list.itemSelectionChanged.connect(self._update)
        self.preview_btn.clicked.connect(lambda _c=False: self.toggle_preview())
        self.page_btn.clicked.connect(lambda _c=False: self.open_page())
        self.global_btn.clicked.connect(lambda _c=False: self.download_selected("global"))
        self.project_btn.clicked.connect(lambda _c=False: self.download_selected("project"))
        self.close_btn.clicked.connect(self.close)
        self._provider_changed()
        self.resize(720, 640)

    # ----- 設定與隱私 -----
    def config(self):
        return self.media_bin._config()

    def provider(self):
        return self.provider_box.currentData()

    def kind(self):
        return self.kind_box.currentData()

    def options(self):
        return [code for code, box in self.option_checks.items() if box.isChecked()]

    def blocked(self):
        """現在能不能連外（只限本機開著就不行）：回傳原因或空字串。"""
        return netpolicy.blocked_reason("freeassets", self.config())

    def _save_settings(self, **changes):
        config = self.config()
        data = freeassets.settings_of(config)
        data.update(changes)
        config[freeassets.CONFIG_KEY] = data
        return data

    def _ask_notice(self, provider):
        """第一次用這個來源：講會送什麼給誰（測試換掉）。"""
        answer = QMessageBox.question(self, f"第一次用 {freeassets.PROVIDER_NAMES[provider]}",
                                      freeassets.notice(provider) + "\n\n要繼續搜尋嗎？",
                                      QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return answer == QMessageBox.Yes

    def _agreed(self, provider):
        seen = freeassets.settings_of(self.config())["seen"]
        if provider in seen:
            return True
        if not self._ask_notice(provider):
            return False
        self._save_settings(seen=sorted(set(seen) | {provider}))
        return True

    def _provider_changed(self):
        provider = self.provider()
        keep = self.kind()
        self.kind_box.blockSignals(True)
        self.kind_box.clear()
        for code in freeassets.PROVIDER_KINDS[provider]:
            self.kind_box.addItem(freeassets.KIND_NAMES[code], code)
        index = self.kind_box.findData(keep)
        self.kind_box.setCurrentIndex(max(0, index))
        self.kind_box.blockSignals(False)
        self.privacy_label.setText("隱私：" + freeassets.notice(provider))
        need = freeassets.NEEDS_KEY[provider]
        for box in self.option_checks.values():  # Pixabay 只有自己的一種授權：CC 的勾選對它沒作用
            box.setEnabled(provider != "pixabay")
        for widget in (self.key_label, self.key_edit, self.key_save_btn, self.key_link):
            widget.setVisible(need)
        if need:
            self.key_edit.setText(freeassets.settings_of(self.config())["keys"].get(provider, ""))
            page = freeassets.KEY_PAGES[provider]
            self.key_link.setText(f'<a href="{page}">申請免費金鑰</a>')
            self.key_link.setToolTip(page)
        self.results = []
        self.list.clear()
        self._update()

    def save_key(self):
        """〔存金鑰〕：存進設定（空的＝拿掉）。回傳存了什麼。"""
        provider = self.provider()
        if not freeassets.NEEDS_KEY.get(provider):
            return ""
        keys = dict(freeassets.settings_of(self.config())["keys"])
        key = self.key_edit.text().strip()
        if key:
            keys[provider] = key
        else:
            keys.pop(provider, None)
        self._save_settings(keys=keys)
        name = freeassets.PROVIDER_NAMES[provider]
        self.status_label.setText(f"{name} 的金鑰存好了。" if key else f"拿掉了 {name} 的金鑰。")
        return key

    def _options_changed(self):
        self._save_settings(options=self.options())
        if self.results:  # 授權範圍變了：從第 1 頁重找
            self.start_search(1)

    # ----- 搜尋 -----
    def start_search(self, page=1):
        """送出搜尋（背景）；不能送就把原因寫在狀態那一行。回傳有沒有送出。"""
        reason = self.blocked()
        if reason:
            self.status_label.setText(reason)
            self._update()
            return False
        provider = self.provider()
        query = freeassets.clean_query(self.query_box.text())
        if not query:
            self.status_label.setText(EMPTY)
            return False
        key = freeassets.settings_of(self.config())["keys"].get(provider, "")
        if freeassets.NEEDS_KEY[provider] and not key:
            name = freeassets.PROVIDER_NAMES[provider]
            self.status_label.setText(f"{name} 要你自己的免費金鑰：按〔申請免費金鑰〕申請，貼上後按〔存金鑰〕。")
            return False
        if not self._agreed(provider):
            self.status_label.setText("沒有搜尋：什麼都沒送出去。")
            return False
        self._seq += 1
        self.page = max(1, int(page))
        self.status_label.setText(f"正在向 {freeassets.PROVIDER_NAMES[provider]} 搜尋「{query}」…")
        self.search_btn.setEnabled(False)
        self.net.search(self._seq, (provider, query, self.kind(), self.page, self.options(), key))
        return True

    def _on_searched(self, seq, found, error):
        if seq != self._seq:
            return  # 舊的搜尋晚到
        self.search_btn.setEnabled(True)
        if found is None:
            self.status_label.setText(f"搜尋失敗：{error}")
            self._update()
            return
        results, total, pages = found
        self.pages = pages
        self.results = results
        self.list.clear()
        for item in results:
            row = QListWidgetItem(self._icon(item), self._caption(item))
            row.setData(Qt.UserRole, item["id"])
            row.setToolTip(freeassets.describe(item))
            self.list.addItem(row)
            if item["thumb"] and item["id"] not in self.thumbs:
                self.net.thumb(item)
        if results:
            self.status_label.setText(f"第 {self.page} 頁，共約 {total} 筆（只列符合授權的）。選一個看授權，再下載。")
        else:
            self.status_label.setText(NONE_FOUND)
        self._update()

    def _caption(self, item):
        label = freeassets.license_label(item["license"])
        if item.get("seconds"):
            s = int(round(item["seconds"]))
            return f"{item['title'][:28]}\n{s // 60}:{s % 60:02d}｜{label}"
        return f"{item['title'][:28]}\n{label}"

    def _icon(self, item):
        if item["id"] in self.thumbs:
            return QIcon(self.thumbs[item["id"]])
        return self.media_bin._icon_for({"audio": "music", "image": "image", "video": "film"}.get(item["media"], "image"))

    def _on_thumb(self, item_id, body):
        pix = QPixmap()
        if not pix.loadFromData(body):
            return
        self.thumbs[item_id] = pix.scaled(THUMB, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        for i in range(self.list.count()):
            row = self.list.item(i)
            if row.data(Qt.UserRole) == item_id:
                row.setIcon(QIcon(self.thumbs[item_id]))

    # ----- 選取 -----
    def selected(self):
        rows = self.list.selectedItems()
        if not rows:
            return None
        want = rows[0].data(Qt.UserRole)
        return next((item for item in self.results if item["id"] == want), None)

    def _update(self):
        item = self.selected()
        reason = self.blocked()
        online = not reason
        self.search_btn.setEnabled(online)
        self.detail.setText(freeassets.describe(item) if item else "")
        self.preview_btn.setEnabled(online and bool(item and item["preview"]) or bool(self._playing()))
        self.page_btn.setEnabled(bool(item and item["page"]))
        for purpose, btn in (("global", self.global_btn), ("project", self.project_btn)):
            btn.setEnabled(online and item is not None and (purpose, item["id"]) not in self.busy)
        self.more_btn.setEnabled(online and bool(self.results) and self.page < self.pages)
        if reason:
            self.status_label.setText(reason)

    # ----- 試聽與出處 -----
    def _playing(self):
        return self._player is not None and self._player.isPlaying()

    def toggle_preview(self):
        if self._playing():
            self._player.stop()
            self.preview_btn.setText("試聽")
            return False
        item = self.selected()
        if not item or not item["preview"] or self.blocked():
            return False
        self.status_label.setText(f"下載試聽檔「{item['title']}」…")
        self.net.fetch("preview", item, self._preview_dir)
        return True

    def _play(self, path):
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer  # noqa: PLC0415 — 用到才載
        if self._player is None:
            self._player = QMediaPlayer(self)
            self._audio = QAudioOutput(self)
            self._player.setAudioOutput(self._audio)
            self._player.playingChanged.connect(lambda on: self.preview_btn.setText("停止" if on else "試聽"))
        self.preview_path = path
        self._player.setSource(QUrl.fromLocalFile(path))
        self._player.play()

    def open_page(self):
        item = self.selected()
        if item and item["page"]:
            QDesktopServices.openUrl(QUrl(item["page"]))

    # ----- 下載 -----
    def project_folder(self):
        """〔下載到這個專案〕存哪裡：專案檔旁邊的「素材」；還沒存的專案放設定檔旁邊的「線上素材」。"""
        project = getattr(self.media_bin.player, "project_path", "")
        if project:
            return os.path.join(os.path.dirname(os.path.abspath(project)), PROJECT_FOLDER)
        from gui_qt import media_bin as media_bin_mod  # noqa: PLC0415 — 測試會換 LIBRARY_ROOT
        return os.path.join(os.path.dirname(os.path.abspath(media_bin_mod.library_root())), UNSAVED_FOLDER)

    def download_selected(self, purpose):
        """〔下載到全域〕／〔下載到這個專案〕（背景）。回傳有沒有開始。"""
        item = self.selected()
        reason = self.blocked()
        if reason:
            self.status_label.setText(reason)
            return False
        if item is None or (purpose, item["id"]) in self.busy:
            return False
        folder = tempfile.mkdtemp(prefix="dl_", dir=self._preview_dir) if purpose == "global" \
            else self.project_folder()
        self.busy.add((purpose, item["id"]))
        self.status_label.setText(f"下載「{item['title']}」…")
        self.net.fetch(purpose, item, folder)
        self._update()
        return True

    def _on_fetched(self, purpose, item, path, error):
        self.busy.discard((purpose, item["id"]))
        if path is None:
            self.status_label.setText(f"下載失敗：{error}")
            self._update()
            return
        if purpose == "preview":
            self.status_label.setText(f"試聽：{item['title']}")
            self._play(path)
        elif purpose == "global":
            ok, why = self.media_bin.import_online(path, item)
            shutil.rmtree(os.path.dirname(path), ignore_errors=True)
            self.status_label.setText(f"已存進全域素材庫：{item['title']}" if ok else f"沒有存進全域素材庫：{why}")
        else:
            try:
                freeassets.save_record(os.path.dirname(path), path, item)
            except OSError as exc:
                self.status_label.setText(f"授權紀錄寫不進去：{exc}")
            self.media_bin.add_files([path])
            self.status_label.setText(f"已下載到 {os.path.dirname(path)}，加進這個專案的素材庫：{item['title']}")
        self._update()

    def closeEvent(self, event):  # noqa: N802
        if self._player is not None:
            self._player.stop()
        super().closeEvent(event)

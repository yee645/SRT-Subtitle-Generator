# -*- coding: utf-8 -*-
"""
3.0 第 2 項：播放器面板，字幕疊在真的影片畫面上。

Tk 版的「預覽」是 Canvas 畫的假畫面（`gui/preview_panel.py`），從來沒看過
字幕疊在真的影片上。這裡用 `QGraphicsView`＋`QGraphicsVideoItem`：影片是場
景裡的一個項目，字幕是疊在它上面的另一個文字項目，所以字幕跟著影片縮放、
不會被原生影片視窗蓋掉（`QVideoWidget` 在部分平台是原生子視窗，疊不上東
西）。

「這一刻顯示哪一句」交給 `subtitle/cuetime.py`（核心層、零 GUI 依賴），時
間軸之後也用同一個。

字幕的字型、字級、顏色、邊框、上下位置與重點字照 config 的字幕樣式，位置與
大小由 `subtitle/exporter.py` 的 `burn_layout` 算——與燒錄用同一套規則，預
覽長得跟燒出來的一樣（水平一律置中，因為燒錄就是這樣）。

畫面下方是時間軸（`gui_qt/timeline.py`，第 4 項）：縮圖、波形、字幕塊、播
放頭，跟播放器雙向同步——播放時播放頭跟著走，點時間軸就跳過去。點字幕塊跳
到那句開頭；拖字幕塊的左右邊改時間，放開後回寫到 `self.cues`，畫面上的字幕立
刻照新時間顯示。改時間可以復原／重做（Ctrl+Z／Ctrl+Y），存回載入的 .srt／.vtt
（Ctrl+S，第一次覆蓋前留一份 `.bak`）；有沒存的修改時，換字幕或關視窗會先問。

時間軸上方的「剪點」選單（第 5 項）：選停頓跳剪／重複片段／審片建議，就把那種
自動剪輯會剪掉的段落畫在時間軸上（`subtitle/cutmarks.py`，照一般版剪片用的同一
份程式算、同一份 config 參數），旁邊一行寫幾處、剪掉幾秒。字幕的時間一改，剪點
跟著重算。只是看，不會剪片也不改字幕。

剪點可以微調（第 5 項第二階段）：時間軸最下面的剪點列點一下停用／啟用、拖左右邊調
整範圍。微調記在 `self.cut_overrides`（依剪點的 key），字幕改了、剪點重算時，停頓
本身沒變的剪點會保留微調；「還原剪點」清掉目前這種來源的微調。剪點的微調不進字幕的
復原／重做（兩件事分開：Ctrl+Z 只退字幕的時間）。

「照剪點輸出…」（第 5 項第三階段）：照啟用中的剪點（含停用與拖過的範圍）剪出一支新
影片，旁邊放一份對齊到剪後時間軸的字幕（同檔名 .srt）。剪片在背景執行緒跑
（`cutmarks.render`，跟一般版的跳剪同一個裁切引擎），進度寫在剪點那一行；原始影片
與目前的字幕都不動。

代理檔（第 6 項）：短邊 1080 以上的影片，編輯時換成短邊 540、關鍵影格密的代理檔播
（`subtitle/proxy.py`），跳轉快很多；快取裡沒有就先用原檔、背景做一份，做好了在同一
個位置無縫換過去。縮圖、波形、剪點與「照剪點輸出」一律用原檔，時間以原檔的片長為準。
「編輯用代理檔」可以關掉（讀 config 的 `qt_proxy`，預設開；關掉 Qt 版時存回 config.json，
下次開啟照舊）。

素材軌（第 7 項第二階段）：「加入畫面…」「加入音樂…」在播放頭的位置放一段疊加的影片
／圖片或背景音樂，畫在時間軸的兩條素材軌上，可以拖位置、選取後按 Delete 刪；「輸出多
軌…」照這份時間軸（`subtitle/assemble.py`）把原檔連同素材合成一支新影片，字幕原封不
動放一份同檔名 .srt。換一支影片素材軌就清掉。

修頭尾與素材屬性（第 7 項第三階段）：時間軸上拖素材的左右邊修頭尾；選取一段素材後，
「素材屬性」那一行可以改音樂的音量／循環到片尾／講話時壓低，與畫面的位置（蓋滿或四
個角落的小畫面）／帶聲音。改了先用 `assemble.normalize` 檢查，不合理就不收。

疊加預覽（第 7 項第四階段）：播放時照輸出的位置把畫面素材疊在影片上、字幕底下
（`gui_qt/overlay_preview.py`）；圖片照實畫，影片素材每秒換一格（不是連續播放）。
「預覽畫面素材」可以關掉。音樂還不會跟著播、素材的修改拖不進復原。

預覽剪後（第 8 項第三階段）：剪點那一行勾「預覽剪後」，播放中走到啟用中的剪點就跳到下一
段（`cutmarks.preview_jump`），最後一段播完就停；停著時照樣可以點進剪點裡看。轉場要輸出才
看得到，時間軸的剪點列用琥珀色斜線標出接縫轉場重疊的那幾秒（`assemble.seam_overlaps`）。

跟剪點一起輸出（第 7 項第五階段）：時間軸上顯示著剪點、而且有啟用的剪點時，「輸出多
軌…」照剪點一起剪（`assemble.apply_cuts`）：主軌只留沒剪掉的部分，畫面素材蓋到剪掉的
地方那一截跟著裁掉、其餘平移，音樂平移後一路播（不跟著一跳一跳）；字幕對齊到剪後的時
間軸。不要剪就把剪點選單切到「不顯示」。

接縫轉場（第 8 項第二階段）：剪點那一行可以選「接縫硬切／溶接／黑場」與長度。選了轉場，
「照剪點輸出…」改用多軌的輸出（`assemble.apply_cuts` 帶轉場，ffmpeg `xfade`），「輸出多軌…」
也一樣；兩段重疊那幾秒讓片子再短一點，字幕與素材照 `assemble.cut_time` 一起對齊。

還沒做：與字幕清單雙向同步。見 `docs/ROADMAP_3.0.md`。
"""
import copy
import logging
import os
import shutil
import tempfile
import threading
import time

from PySide6.QtCore import QObject, QPointF, QRectF, QSizeF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QFontMetricsF, QIcon, QKeySequence, QPainter, QPainterPath, QPen, QPixmap,
    QShortcut, QTransform,
)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QGraphicsVideoItem
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFileDialog, QGraphicsItem, QGraphicsRectItem,
    QGraphicsScene, QGraphicsView, QPlainTextEdit,
    QHBoxLayout, QLabel, QMenu, QMessageBox, QPushButton, QSizePolicy, QSlider, QSpinBox, QToolButton, QVBoxLayout,
    QWidget,
)

from gui_qt import timeline as timeline_mod
from gui_qt import picture_preview
from gui_qt import theme as theme_mod
from gui_qt.music_preview import MusicPreview
from gui_qt.brand_preview import BrandMark
from gui_qt.overlay_preview import OverlayPreview
from gui_qt.picture_panel import PictureDialog
from gui_qt.vertical_frame import VerticalFrameItem
from gui_qt.overlay_handles import OverlayHandlesItem
from gui_qt.music_dialog import MusicDialog
from gui_qt.timeline import FFMPEG_MISSING, THUMB_WAITING, WAVE_LOADING, TimelineLoader, TimelineView
from subtitle import assemble as assemble_mod
from subtitle import insertclip, mediabin, overlaydrag, overlaylayers, trackpaste, verticalframe
from subtitle import canvasaspect, colornames, effectdrop, reveal, subbox, texttrack, vfx
from subtitle import keyframes as keyframes_mod
from subtitle import silencecut
from subtitle import waveform as waveform_mod
from gui_qt import silence_worker
from subtitle import clipbasket, concatcopy, cueanim, cueedit, cutmarks, jumpcut, markexport, outputspec, picture, playhead, shorts
from subtitle.audio import DEFAULT_TARGET_LUFS
from subtitle import project as project_mod
from subtitle import proxy as proxy_mod
from subtitle.cuetime import CueIndex
from subtitle.exporter import BURN_PLAY_RES, burn_layout, clean_style, dynamic_frame, split_emphasis_segments
from subtitle.importer import load_subtitle_file


def format_clock(ms):
    """毫秒 → 「分:秒.十分之一秒」，播放器時間顯示用；十分之一秒無條件捨去；一小時以上加上小時（E-25b）。"""
    return playhead.clock_text(max(0, int(ms)) // 100 / 10, 1, pad=True)


class OutlinedText(QGraphicsItem):
    """
    有邊框的字幕文字，多行各自置中，可指定文字色、邊框色與寬度、重點字上色。

    不用 `QGraphicsSimpleTextItem.setPen`：那個描邊是畫在字的**上面**，邊框
    把字吃掉一半，截圖上幾乎讀不出來（實際踩到）。這裡先用粗筆描外框、再
    把字填在上面——跟燒錄（libass）同一種畫法：ASS 的 Outline 是字形外擴
    的寬度，所以筆寬是它的兩倍（一半被字蓋住）。
    """

    def __init__(self):
        super().__init__()
        self._text = ""
        self._font = QFont()
        self._outline = 3.0
        self._text_color = QColor(255, 255, 255)
        self._stroke_color = QColor(0, 0, 0)
        self._emphasis_words = []
        self._emphasis_color = QColor(255, 215, 0)
        self._segments = None    # 逐字動態字幕：[(片段, 是否亮起)]；None＝一般整句
        self.pop_scale = 1.0     # word 模式剛出現的字的縮放（place_subtitle 依對齊點套用）
        self._runs = []          # [(QPainterPath, QColor)]
        self._box = None         # E-13b2：底條 (QColor 含透明度, 留邊像素)；None＝沒有底條
        self.line_align = 1      # E-13f1b：多行怎麼對齊（0 靠左、1 置中、2 靠右；文字軌跟 ASS 的對齊一樣）
        self._line_rects = []    # 每一行字的範圍（底條一行一塊，跟 libass 一樣）
        self._path = QPainterPath()
        self._rect = QRectF()

    def text(self):
        return self._text

    def font(self):
        return QFont(self._font)

    def setText(self, text):  # noqa: N802 —— 與 Qt 項目同名，呼叫端不用改
        self._text = text or ""
        self._rebuild()

    def set_segments(self, segments, scale=1.0):
        """逐字動態字幕：整句分成片段、亮起的片段用重點色（與燒錄的 highlight 同色）。"""
        self._segments = list(segments)
        self._text = "".join(piece for piece, _lit in self._segments)
        self.pop_scale = float(scale)
        self._rebuild()

    def clear_segments(self):
        self._segments = None
        self.pop_scale = 1.0

    def segments(self):
        return list(self._segments) if self._segments is not None else None

    def setFont(self, font):  # noqa: N802
        self._font = QFont(font)
        self._rebuild()

    def set_look(self, text_color, stroke_color, outline_px,
                 emphasis_words=(), emphasis_color="#FFD700"):
        """文字色、邊框色、邊框寬（像素，0＝無邊框）、重點字與其顏色。"""
        self._text_color = QColor(text_color)
        self._stroke_color = QColor(stroke_color)
        self._outline = max(0.0, float(outline_px))
        self._emphasis_words = list(emphasis_words)
        self._emphasis_color = QColor(emphasis_color)
        self._rebuild()

    def set_box(self, color=None, padding_px=0.0):
        """E-13b2：底條（color 是含透明度的 QColor；None＝不畫）。開了底條就不畫字的邊框（跟燒錄一樣）。"""
        self._box = (QColor(color), max(0.0, float(padding_px))) if color is not None else None
        self._rebuild()

    def box(self):
        """現在的底條 (QColor, 留邊像素) 或 None（給測試用）。"""
        return self._box

    def line_boxes(self):
        """每一行底條在項目座標裡的矩形（沒有底條是空的；給測試用）。"""
        if self._box is None:
            return []
        pad = self._box[1]
        return [r.adjusted(-pad, -pad, pad, pad) for r in self._line_rects]

    def _rebuild(self):
        self.prepareGeometryChange()
        metrics = QFontMetricsF(self._font)
        lines = self._text.split("\n") if self._text else []
        widest = max((metrics.horizontalAdvance(ln) for ln in lines), default=0.0)
        runs, whole, line_rects = [], QPainterPath(), []
        for i, line in enumerate(lines):
            x = (widest - metrics.horizontalAdvance(line)) * self.line_align / 2
            baseline = metrics.ascent() + i * metrics.lineSpacing()
            line_rects.append(QRectF(x, i * metrics.lineSpacing(), metrics.horizontalAdvance(line),
                                     metrics.lineSpacing()))
            if self._segments is not None:
                # 燒錄時逐字動態字幕不套重點字，只有「目前的字」換色
                pieces = self._segments
            elif self._emphasis_words:
                pieces = split_emphasis_segments(line, self._emphasis_words)
            else:
                pieces = [(line, False)]
            for piece, emphasized in pieces:
                path = QPainterPath()
                path.addText(QPointF(x, baseline), self._font, piece)
                runs.append((path, self._emphasis_color if emphasized else self._text_color))
                whole.addPath(path)
                x += metrics.horizontalAdvance(piece)
        self._runs, self._path, self._line_rects = runs, whole, line_rects
        height = metrics.lineSpacing() * len(lines) if lines else 0.0
        pad = self._box[1] if self._box is not None else self._outline
        self._rect = QRectF(-pad, -pad, widest + 2 * pad, height + 2 * pad)
        self.update()

    def text_rect(self):
        """字本身（不含邊框留白）在項目座標裡的範圍：對齊用。"""
        pad = self._box[1] if self._box is not None else self._outline
        return self._rect.adjusted(pad, pad, -pad, -pad)

    def boundingRect(self):  # noqa: N802
        return self._rect

    def paint(self, painter, _option, _widget=None):
        if not self._text:
            return
        painter.setRenderHint(QPainter.Antialiasing)
        if self._box is not None:
            for rect in self.line_boxes():
                painter.fillRect(rect, self._box[0])
        elif self._outline > 0:
            pen = QPen(self._stroke_color, self._outline * 2)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.strokePath(self._path, pen)
        for path, color in self._runs:
            painter.fillPath(path, QBrush(color))


class _VideoView(QGraphicsView):
    """影片＋字幕疊加層；視窗大小改變時讓影片塞滿、字幕重新定位。"""

    resized = Signal()

    def resizeEvent(self, event):  # noqa: N802 —— Qt 的命名
        super().resizeEvent(event)
        self.resized.emit()


class PlayerPanel(QWidget):
    """播放器面板：開影片、載字幕、播放／暫停、拖曳跳轉，字幕疊在畫面上。"""

    # 字幕清單換了或改過（載入、拖時間、改文字、復原）：逐句校對的清單照這個重畫
    cuesChanged = Signal()
    inOutChanged = Signal()  # 入點或出點變了（E-10a；剪輯器的狀態跟著更新）
    cutsChanged = Signal()  # 啟用中的剪點（保留片段）可能變了（E-10d；剪後條跟著重畫）
    markersChanged = Signal()  # 審片標記變了（E-10c；剪輯器的標記清單跟著重排）
    basketChanged = Signal()  # 切片籃變了、或輸出進度／結果那一行變了（E-11e1）
    styleApplied = Signal()  # 開專案換了字幕樣式（樣式的小視窗開著就跟著換）
    styleChanged = Signal()  # 字幕樣式換了（E-13d2：屬性面板「跟著整份（…）」跟著改）
    cuesGenerated = Signal(str)  # 「生成字幕」套用完：一句話說生成了什麼（逐句校對寫在下面）
    # 資訊列裡「專案」「影片」「字幕」之間的分隔：四頁籤放在底下一整行，用全形空白；剪輯器放在窄的屬性面板，
    # 換成換行，一項一行，不會在「字幕：demo.srt，」後面折斷（E-9i）
    info_sep = "　"
    pictureChanged = Signal()  # 主片或疊加素材的畫面調整可能變了（剪輯器的屬性面板照著重填；E-8d）
    binRestored = Signal(list)  # 開專案還原了素材庫的清單（剪輯器版面的素材庫照著重排；E-8a）
    # E-11j1：預覽上的直式框放開了（新的焦點）；智慧剪輯「直式短片」的焦點跟著改
    verticalFocusChanged = Signal(float)

    def __init__(self, parent=None, style=None, config=None):
        super().__init__(parent)
        self._style = dict(style or {})
        self._config = config if config is not None else {}  # 剪點參數（jumpcut／retakes／review）
        self.cut_plan = None    # 目前畫在時間軸上的剪點（cutmarks.plan 的結果）；None＝不顯示
        self.cut_overrides = {}  # 使用者對剪點的微調：{key: {"enabled", "start", "end"}}
        # E-10a：剪輯師自己剪掉的範圍 [(開始, 結束)]（cutmarks.normalize_manual），一直生效
        self.manual_cuts = []
        self.mark_in = self.mark_out = None  # 入點、出點（秒；None＝沒標）
        self.main_splits = []  # E-10b：主片在畫面軌上的切點（秒），片段＝手動剪點以外再照切點切開
        self.segment_order = []  # E-10e：片段重排的順序（每段的開頭秒數；照時間排＝空的）
        self._preview_index = -1  # E-10e：重排過時，預覽剪後正在播第幾段
        self._preview_reordered_before = False
        self._main_select = None  # 下次重算片段時要選哪一段（None＝照舊）
        self.markers = []  # E-10c：審片標記 [{"t": 秒, "note": 備註}]（playhead.normalize_markers）
        self.media_fps = playhead.DEFAULT_FPS  # 剪輯器量到的影格率（EDL 時間碼用；E-11e3）
        self.basket = []  # E-11e1：切片籃 [{"start", "end", "name"}]（subtitle/clipbasket.py）
        self.basket_note = ""  # 切片籃下面那一行（加不進去的原因、輸出進度與結果）
        self.basket_selected = -1  # 切片籃選的那一段（E-11j2：選直式的段落，直式框改那一段的焦點）
        self.last_basket_export = None
        self._index = CueIndex([])
        self._subtitle_path = ""
        self._shown = ("", None, 1.0, (1.0, 0.0, 0.0))  # 畫著什麼：(文字, 片段, 縮放, (透明度, 位移))
        self.cues = []          # 目前的字幕（複本）；時間軸上拖曳改的時間回寫到這裡
        self.history = cueedit.EditHistory()
        self._saved_cues = []   # 上次存檔（或載入）時的樣子：拿來算「改過幾處」
        self._save_note = ""    # 剛存完檔的說明（存到哪、備份在哪），下一次修改就拿掉
        self.media_path = ""    # 開的影片（原檔）；剪片、縮圖、波形都用它
        self.proxy_path = ""    # 目前播的代理檔；空字串＝播原檔
        self.proxy_note = ""    # 代理檔的狀況（寫在影片名稱後面）
        self._orig_duration = 0.0  # 原檔片長（秒）；播代理檔時剪點與輸出照這個算
        self._pending_seek = None  # 換片源（原檔⇄代理檔）後要回到的 (位置 ms, 是否在播)
        # 專案檔（3.0 第 10 項第二階段）：開過或存過的專案，以及那時的樣子（拿來算有沒有變更）
        self.project_path = ""
        self._saved_project = None
        # 自動存檔（E-11b）：每 AUTOSAVE_MS 有變更才存一份到旁邊（不蓋原檔）；輸出前也存
        self.last_autosave = ""  # 上一次自動存到哪（給測試與狀態用）
        self._autosave_time = ""  # 上一次自動存的時間（HH:MM，寫在專案狀態後面）
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setInterval(AUTOSAVE_MS)
        self.autosave_timer.timeout.connect(self.autosave_now)
        self.autosave_timer.start()
        # 素材庫的清單（剪輯器版面的素材庫寫進來，存專案時一起記；E-8a）。四頁籤沒有素材庫，開專案讀到的
        # 照樣留著，再存一次不會把它弄丟。
        self.bin_paths = []
        self._merge_key = None  # 數字框連續調整素材屬性時，這一筆復原併進上一筆的鍵（E-8b）
        self._project_note = ""
        self.last_project_missing = []  # 上一次開專案時找不到的檔案 [(哪一個, 路徑)]

        self.scene = QGraphicsScene(self)
        self.view = _VideoView(self.scene)
        self.view.setRenderHint(QPainter.Antialiasing)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setBackgroundBrush(QBrush(QColor(0, 0, 0)))
        self.view.setFrameShape(QGraphicsView.NoFrame)

        self.video_item = QGraphicsVideoItem()
        # 裁切（第 9 項第四階段）：影片放在一個框裡，只露出裁切後的那一塊（沒裁時框就是整個畫面）
        self.video_clip = QGraphicsRectItem()
        self.video_clip.setPen(QPen(Qt.NoPen))
        self.video_clip.setFlag(QGraphicsItem.ItemClipsChildrenToShape, True)
        self.video_item.setParentItem(self.video_clip)
        self.scene.addItem(self.video_clip)
        self.subtitle_item = OutlinedText()
        self.subtitle_item.setZValue(1)
        self.subtitle_item.setVisible(False)
        self.scene.addItem(self.subtitle_item)
        # 疊加軌的預覽（第 7 項第四階段）：疊在影片上、字幕底下
        self.overlay_preview = OverlayPreview(self.scene, self)
        self.text_items = []   # E-13f1b：文字軌的預覽（一段一個 OutlinedText，用過的留著重用）
        self.texts_shown = []  # 此刻畫著哪幾段（給測試用）
        # E-11j1：9:16 直式框（檢視選單打開）：框外調暗、左右拖改直式短片的焦點
        self.vertical_frame = VerticalFrameItem()
        self.vertical_frame_on = False
        self.vertical_frame.focusCommitted.connect(self._on_vertical_focus)
        self.scene.addItem(self.vertical_frame)
        _shorts = shorts.resolve_shorts_settings(self._config)
        self._shared_focus = (_shorts["focus_x"], _shorts["mode"])  # 智慧剪輯的焦點與版式（大家共用）
        self.vertical_frame.set_focus(*self._shared_focus)
        # E-11k2：選了疊加畫面時，預覽上畫它的框與四個角的把手：拖位置、拉角改大小
        self.overlay_handles = OverlayHandlesItem()
        self.overlay_handles.rectDragged.connect(self._on_overlay_dragging)
        self.overlay_handles.rectCommitted.connect(self._on_overlay_rect)
        self._overlay_drag = None  # 拖到一半：(第幾段, rect)，預覽先照它畫（放開才寫回）
        self.scene.addItem(self.overlay_handles)
        self.brand_mark = BrandMark()  # E-23g：品牌套版的浮水印（品牌套版那一塊勾了才畫）
        self.scene.addItem(self.brand_mark)

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video_item)
        self.music_preview = MusicPreview(self)  # E-33h2：預覽時跟著放音樂軌

        self.open_btn = QPushButton("開啟影片")
        self.subs_btn = QPushButton("載入字幕")
        self.generate_btn = QPushButton("生成字幕…")
        self.generate_btn.setToolTip("從這支影片的聲音生成字幕（Whisper 語音轉寫，或照貼上的文字稿對齊時間——講稿、歌詞都可以）")
        self.generate_btn.setEnabled(False)
        self.generate_dialog = None
        self.open_project_btn = QPushButton("開專案…")
        self.open_project_btn.setToolTip("打開存過的專案：影片、字幕、畫面調整、素材軌、剪點的微調與接縫轉場"
                                         "都回到存的時候的樣子")
        self.save_project_btn = QPushButton("存專案")
        self.save_project_btn.setToolTip("把整條時間軸存成專案檔（.srtproj）：第一次存會問要存到哪，之後存回"
                                         "同一個檔。影片與素材只記位置，字幕內容整份存在專案裡")
        self.save_project_btn.setEnabled(False)
        self.play_btn = QPushButton("播放")
        self.play_btn.setEnabled(False)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setEnabled(False)
        self.time_label = QLabel(format_clock(0) + " / " + format_clock(0))
        self.info_label = QLabel("還沒開啟影片。")

        self.timeline = TimelineView()
        self.loader = TimelineLoader(self)
        self._fitted = False
        self.undo_btn = QPushButton("復原")
        self.redo_btn = QPushButton("重做")
        self.save_btn = QPushButton("存字幕")
        self.undo_btn.setToolTip("復原上一次改的時間（Ctrl+Z）")
        self.redo_btn.setToolTip("重做（Ctrl+Y 或 Ctrl+Shift+Z）")
        self.save_btn.setToolTip("存回載入的字幕檔（Ctrl+S）；第一次覆蓋前會把原檔留一份 .bak")
        self.zoom_out_btn = QPushButton("拉遠")
        self.zoom_in_btn = QPushButton("拉近")
        self.fit_btn = QPushButton("整支")
        self.proxy_box = QCheckBox("編輯用代理檔")
        self.proxy_box.setToolTip("1080p 以上的影片編輯時改播小一號、好跳轉的版本（第一次開要先做一份，"
                                  "放在 proxy_cache）；輸出一律用原檔")
        self.proxy_box.setChecked(bool(self._config.get("qt_proxy", True)))
        self.proxy_maker = ProxyMaker(self)
        # 畫面調整（3.0 第 9 項第二階段）：主片的亮度、對比、飽和度、旋轉、翻轉，播放器即時預覽
        self.main_adjust = {}
        self.main_effects = []  # E-13e1：主片的畫面特效（subtitle/vfx.py 的清單）
        self.main_keys = {}  # E-13g4b2：主片的關鍵影格（縮放；時間是原檔的第幾秒）
        self.main_zoom_anchor = "center"  # E-13g7：主片往哪裡放大（assemble.ZOOM_ANCHORS）
        self.aspect = canvasaspect.DEFAULT  # E-13h2b2：專案畫面比例（照原片／16:9／9:16／1:1／4:5）
        self._canvas_edge = theme_mod.tokens("dark")["border"]
        self._swatch_edge = theme_mod.tokens("dark")["text.secondary"]  # E-20b：色塊外框  # 畫布的虛線邊（黑邊外面也是黑的，要看得出畫布多大）
        self._video_base = None  # 影片那一項沒縮放時的變換（_layout 算好，縮放照它疊上去）
        self.picture_effect = None
        self.picture_dialog = None
        self.picture_btn = QPushButton("畫面調整…")
        self.picture_btn.setToolTip("調主片的亮度、對比、飽和度，或把直拍的影片轉正；播放器上即時預覽，"
                                    "「照剪點輸出…」「輸出多軌…」都照這個調整輸出")
        self.picture_btn.setEnabled(False)
        # E-12g：主片音量（0～200%；跟畫面調整一樣是這一支的，輸出都照它）
        self.main_volume = 1.0
        self.main_volume_spin = QSpinBox()
        self.main_volume_spin.setRange(0, int(round(assemble_mod.MAX_MAIN_VOLUME * 100)))
        self.main_volume_spin.setSingleStep(5)
        self.main_volume_spin.setValue(100)
        self.main_volume_spin.setPrefix("主片音量 ")
        self.main_volume_spin.setSuffix("%")
        self.main_volume_spin.setToolTip(MAIN_VOLUME_TIP)
        self.main_volume_spin.setEnabled(False)
        # E-12l：主片靜音（剪映的「關閉原聲」）：輸出不帶主片原聲、預覽也靜音，音量另外記著
        self.main_muted = False
        self.main_mute_btn = QToolButton()
        self.main_mute_btn.setText("靜音")
        self.main_mute_btn.setCheckable(True)
        self.main_mute_btn.setToolTip(MAIN_MUTE_TIPS[False])
        self.main_mute_btn.setEnabled(False)
        # E-13g4b2：主片縮放（整支主片慢慢推近、拉遠）：框改的是播放頭這一刻的倍數（沒有就打一個）
        self.main_zoom_spin = QSpinBox()
        self.main_zoom_spin.setRange(100, int(keyframes_mod.PROPS["zoom"][2] * 100))
        self.main_zoom_spin.setSingleStep(5)
        self.main_zoom_spin.setValue(100)
        self.main_zoom_spin.setPrefix("縮放 ")
        self.main_zoom_spin.setSuffix("%")
        self.main_zoom_spin.setToolTip(MAIN_ZOOM_TIP)
        self.main_zoom_spin.setEnabled(False)
        self.main_keys_box = KeyBar((
            ("zoom", "◆ 縮放", "在播放頭這一刻打（或拿掉）主片縮放的關鍵影格：打兩個以上，畫面就會在中間慢慢推近或拉遠"
                               "（以畫面中心放大）；打了之後改上面的縮放＝改這一刻的"),),
            "拿掉主片所有的縮放關鍵影格（回到原本的大小）")
        self.main_keys_box.setObjectName("mainKeys")
        # E-13g7：縮放中心（往哪裡放大；那一點放大前後不動）
        self.zoom_anchor_combo = QComboBox()
        self.zoom_anchor_combo.setObjectName("zoomAnchorCombo")
        for key, name, _point in assemble_mod.ZOOM_ANCHORS:
            self.zoom_anchor_combo.addItem(f"往{name}放大", key)
        self.zoom_anchor_combo.setToolTip("主片縮放往哪裡放大：選的那一點放大前後不動（例如講者在左邊就選「往左邊放大」）")
        self.zoom_anchor_combo.setEnabled(False)
        self.zoom_anchor_combo.currentIndexChanged.connect(
            lambda _i: self.set_zoom_anchor(self.zoom_anchor_combo.currentData()))
        # E-13h2b2：專案畫面比例（剪映、Premiere 開專案先選的那個）：主片縮進畫布、補黑邊，預覽與輸出一樣
        self.aspect_combo = QComboBox()
        self.aspect_combo.setObjectName("aspectCombo")
        for key, name, _ratio in canvasaspect.ASPECTS:
            self.aspect_combo.addItem(name, key)
        self.aspect_combo.setToolTip(ASPECT_TIP)
        self.aspect_combo.setEnabled(False)
        self.aspect_combo.currentIndexChanged.connect(
            lambda _i: self.set_aspect(self.aspect_combo.currentData()))
        self.main_keys_box.setEnabled(False)
        for w in (self.zoom_out_btn, self.zoom_in_btn, self.fit_btn):
            w.setToolTip("時間軸縮放（也可以按住 Ctrl 轉滾輪）")

        self.cut_combo = QComboBox()
        self.cut_combo.addItem("不顯示", "")
        for source in cutmarks.MENU_SOURCES:  # E-19b2：最後多一種「靜音（聽聲音）」
            self.cut_combo.addItem(cutmarks.SOURCE_LABELS[source], source)
            if source in cutmarks.SOURCE_HINTS:  # E-11c：名稱放短（窄面板放得下），細節放提示
                self.cut_combo.setItemData(self.cut_combo.count() - 1, cutmarks.SOURCE_HINTS[source], Qt.ToolTipRole)
        self.cut_combo.setToolTip("把自動剪輯會剪掉的段落畫在時間軸上（只是看，不會剪片）；"
                                  "參數跟一般版的設定同一份")
        self.cut_label = QLabel("")
        # E-19b2：聽聲音找靜音在背景跑，聽完再重算剪點（同一支片、同一個門檻只聽一次）
        self.silence_worker = silence_worker.SilenceWorker(self)
        self.silence_worker.done.connect(self._on_silence_done)
        # 預覽剪後（第 8 項第三階段）：播放時跳過啟用中的剪點
        self.preview_cut_box = QCheckBox("預覽剪後")
        self.preview_cut_box.setToolTip("播放時跳過剪掉的段落，聽看剪完接起來順不順（停下來時照樣可以點進剪點裡看）；"
                                        "轉場要輸出才看得到，時間軸上用斜線標出接縫重疊的地方")
        self.preview_cut_box.setEnabled(False)
        self._preview_keep = []  # 預覽剪後要播的保留片段（cutmarks.kept_segments）
        self.seam_overrides = {}  # E-13c2：個別改過的接縫 {下一段在原片從哪一秒開始: 轉場或 ""＝硬切}
        self.seam_lengths = {}  # E-13c3b2：個別接縫自己的長度 {同上: 秒}（只給 seam_overrides 裡有的接縫）
        # 接縫轉場（第 8 項第二階段）：剪點剪掉之後，前後兩段怎麼接
        self.seam_combo = QComboBox()
        self.seam_combo.addItem("接縫硬切", "")
        for key in SEAM_QUICK:  # 常用的放下拉；其他的在〔更多轉場〕（選了就加在下拉最後一項）
            self.seam_combo.addItem(f"接縫{assemble_mod.TRANSITIONS[key][0]}", key)
        self.seam_combo.setToolTip("剪掉一段之後前後怎麼接：硬切（直接接上）、溶接（兩段畫面交疊淡換）、"
                                   "黑場（淡到黑再淡出）；白場、擦除、推入、圓形展開等在旁邊的〔更多轉場〕。"
                                   "照剪點輸出、輸出多軌都照這個；有轉場時片子會再短一點（兩段重疊那幾秒）")
        # E-13c1：全部轉場的選單（每一種寫它長什麼樣）
        self.seam_more_btn = QToolButton()
        self.seam_more_btn.setText("")  # 舊版面跟剪點擠同一列（四頁籤視窗寬度不能變）：只留下拉箭頭，說明在提示裡；剪輯器裡自成一列，改寫全名
        self.seam_more_btn.setToolTip("更多轉場：溶接、黑場、白場、擦除、左推、右推、圓形展開、柔和擦除")
        self.seam_more_btn.setPopupMode(QToolButton.InstantPopup)
        self.seam_menu = QMenu(self.seam_more_btn)
        self.seam_menu.setToolTipsVisible(True)
        self.seam_actions = {}
        for key, (label, _ffmpeg) in assemble_mod.TRANSITIONS.items():
            action = self.seam_menu.addAction(label)
            action.setToolTip(assemble_mod.TRANSITION_TIPS[key])
            action.setCheckable(True)
            action.triggered.connect(lambda _c=False, k=key: self.set_seam_type(k))
            self.seam_actions[key] = action
        self.seam_more_btn.setMenu(self.seam_menu)
        self.seam_spin = QDoubleSpinBox()
        self.seam_spin.setRange(assemble_mod.MIN_TRANSITION, 2.0)
        self.seam_spin.setSingleStep(0.1)
        self.seam_spin.setDecimals(1)
        self.seam_spin.setValue(SEAM_SECONDS)
        self.seam_spin.setSuffix(" 秒")
        self.seam_spin.setToolTip("轉場多長；前後兩段太短時自動縮短，短到放不下就改硬切")
        self.seam_spin.setEnabled(False)
        # E-11c：剪口播一條龍——一按就顯示停頓＋重講＋口頭禪的剪點、勾預覽剪後；停頓門檻就在旁邊調
        self.talk_btn = QPushButton("一鍵剪口播")
        self.talk_btn.setToolTip(TALK_TIP)
        self.gap_spin = QDoubleSpinBox()
        self.gap_spin.setRange(*jumpcut.MIN_GAP_RANGE)
        self.gap_spin.setSingleStep(0.1)
        self.gap_spin.setDecimals(1)
        self.gap_spin.setSuffix(" 秒")
        self.gap_spin.setValue(jumpcut.resolve_jumpcut_settings(self._config)["min_gap"])
        self.gap_spin.setToolTip(GAP_TIP)
        self.cut_reset_btn = QPushButton("還原剪點")
        self.cut_reset_btn.setToolTip("清掉這種剪點的停用與範圍調整，回到自動算出來的樣子")
        self.cut_reset_btn.setEnabled(False)
        self.export_btn = QPushButton("照剪點輸出…")
        self.export_btn.setToolTip("照時間軸上啟用中的剪點剪出一支新影片，旁邊放一份對齊好的字幕；"
                                   "原始影片不動")
        self.export_btn.setEnabled(False)
        # E-16e：剪好的主軌匯出 EDL（Premiere／Resolve 接手精修）
        self.timeline_edl_btn = QPushButton("時間軸匯出 EDL…")
        self.timeline_edl_btn.setToolTip(TIMELINE_EDL_TIP)
        self.timeline_edl_btn.setEnabled(False)
        # E-11a：剪好的影片順便把字幕燒進畫面（照剪後時間、照字幕樣式；〔照剪點輸出〕〔輸出多軌〕都看它）
        self.burn_box = QCheckBox("字幕燒進畫面")
        self.burn_box.setToolTip(BURN_TIP)
        self.burn_box.setChecked(bool(self._config.get("qt_burn_cuts", False)))
        self.burn_box.toggled.connect(self._on_burn_toggled)
        # E-11f：輸出規格（解析度、幀率、品質、聲音）：〔照剪點輸出〕〔輸出多軌〕切片籃橫式都看它；存設定 qt_output_spec
        spec = outputspec.normalize(self._config.get("qt_output_spec"))
        # E-22a：進階欄位（檔案類型、編碼器、位元率、採樣率…）不在四個選單上，記在這裡；只放跟預設不同的
        self._advanced_spec = {k: v for k, v in spec.items() if k not in outputspec.FIELDS}
        self.spec_boxes = {}
        for field, choices in outputspec.FIELDS.items():
            box = QComboBox()
            for key, label, _value in choices:
                box.addItem(label, key)
            box.setCurrentIndex(box.findData(spec[field]))
            box.setToolTip(SPEC_TIPS[field])
            box.currentIndexChanged.connect(lambda _i: self._on_spec_changed())
            self.spec_boxes[field] = box
        self.spec_label = QLabel(outputspec.summary(spec))
        self.spec_label.setProperty("secondary", True)
        self.spec_label.setWordWrap(True)  # 進階設定寫得比較長，字級特大時不撐寬視窗
        self.spec_more_btn = QPushButton("進階設定…")  # E-22a：參考 Premiere 的匯出設定
        self.spec_more_btn.setToolTip(SPEC_MORE_TIP)
        self.spec_more_btn.clicked.connect(lambda _c=False: self.open_export_settings())
        self._update_spec_boxes(spec)
        self.exporter = CutExporter(self)
        self.basket_exporter = BasketExporter(self)  # E-11e1
        self.basket_exporter.progress.connect(self._on_basket_progress)
        self.basket_exporter.finished.connect(self._on_basket_done)
        self.basket_exporter.failed.connect(self._on_basket_failed)
        # E-11d1：接片（素材庫〔接到主片後面〕）在背景輸出新主片；來源監看的插入也登記在 main_rebuilders，同時只做一件
        self.appender = MainRenderWorker(self)
        self.appender.progress.connect(lambda r: self.track_label.setText(f"正在接片…{int(r * 100)}%"))
        self.appender.finished.connect(self._on_appended)
        self.appender.failed.connect(self._on_append_failed)
        self.main_rebuilders = [self.appender]
        self._pending_append = None
        self.last_append = None
        self.last_append_note = ""
        self.last_export = None  # 上一次輸出成功的結果（給測試與提示用）
        # E-16b：輸出完找得到檔——照剪點輸出、輸出多軌、切片籃做完，寫完整路徑＋〔打開資料夾〕
        self.last_output = ""
        self.output_note = QLabel("")
        self.output_note.setWordWrap(True)
        self.output_note.setTextInteractionFlags(Qt.TextSelectableByMouse)  # 路徑可以選起來複製
        self.reveal_btn = QPushButton("打開資料夾")
        self.reveal_btn.setToolTip(REVEAL_TIP)
        self.reveal_btn.setEnabled(False)
        self.reveal_btn.setVisible(False)  # E-17c：輸出過才出現在結果那一行旁邊
        self.reveal_btn.clicked.connect(lambda _c=False: self.reveal_last_output())

        # 素材軌（3.0 第 7 項第二階段）：疊加的畫面與背景音樂，照 assemble 的時間軸格式
        self.tracks = {"overlays": [], "music": [], "texts": []}  # E-13f1b：文字軌也放這裡（同一套復原）
        self.tracks_off = set()  # E-12h：軌道標頭關掉的軌（預覽與輸出都不算）
        self.tracks_locked = set()  # E-12j：軌道標頭鎖住的軌（不能改）
        self.track_clipboard = None  # E-12p：複製的素材 (哪一軌, dict)；只存在程式裡，不碰系統剪貼簿
        # 上一次畫到時間軸上的素材軌：refresh_tracks 拿它比，有變就記一筆復原（每個改素材的地方都會呼叫 refresh_tracks）
        self._tracks_shadow = copy.deepcopy(self.tracks)
        self.add_overlay_btn = QPushButton("加入畫面…")
        self.add_overlay_btn.setToolTip("在播放頭的位置疊一段影片或圖片（預設蓋滿整個畫面、不帶聲音）")
        self.add_music_btn = QPushButton("加入音樂…")
        self.add_music_btn.setToolTip("在播放頭的位置放一段背景音樂（預設音量 35%、有人講話時自動壓低）")
        self.remove_track_btn = QPushButton("刪除選取")
        self.remove_track_btn.setToolTip("刪掉時間軸上選取的那段素材（也可以按 Delete）")
        self.track_label = QLabel("")
        self.assemble_btn = QPushButton("輸出多軌…")
        self.assemble_btn.setToolTip("把影片連同素材軌合成一支新影片，旁邊放一份字幕；原始影片不動")
        self.track_exporter = TrackExporter(self)
        self.preview_box = QCheckBox("預覽畫面素材")
        self.preview_box.setToolTip("播放器上照輸出的位置疊出畫面素材：圖片照實畫，影片每秒換一格"
                                    "（不是連續播放）；音樂要輸出才聽得到")
        self.preview_box.setChecked(True)
        # 素材屬性（第三階段）：選取時間軸上的一段素材後才有東西可改
        self.prop_label = QLabel(PROP_HINT)
        # E-21c：選了疊加畫面、跟別段同時出現時寫上下層（後加的在上面）。剪輯器放進屬性面板；四頁籤那一列很擠、
        # 換行會把影片擠小，不放進版面（沒有父元件就不顯示），改寫在檔名的提示裡
        self.layer_label = QLabel()
        self.layer_label.setWordWrap(True)
        self.layer_label.setProperty("secondary", True)
        self.volume_spin = QSpinBox()
        self.volume_spin.setRange(0, 200)
        self.volume_spin.setSingleStep(5)
        self.volume_spin.setSuffix("%")
        self.volume_spin.setPrefix("音量 ")
        self.volume_spin.setToolTip("配樂的音量（100%＝原本的大小）")
        self.loop_box = QCheckBox("循環到片尾")
        self.loop_box.setToolTip("音樂放完從頭再放，一路到片尾（勾了之後只能修頭）")
        self.duck_box = QCheckBox("講話時壓低")
        self.duck_box.setToolTip("有人講話時自動把音樂壓低（壓多低、多靈敏在「配樂設定…」裡調）")
        self.music_settings_btn = QPushButton("配樂設定…")
        self.music_settings_btn.setToolTip("講話時壓低的強度與靈敏度（整支影片共用），以及分析這段音樂的節拍、"
                                           "看影片的剪接點離拍子多遠")
        self.music_dialog = None
        self.position_combo = QComboBox()
        for key, label, _rect in assemble_mod.OVERLAY_POSITIONS:
            self.position_combo.addItem(label, key)
        self.position_combo.addItem(CUSTOM_POSITION_LABEL, "custom")  # E-11k2：在預覽上拖好的位置
        self.position_combo.setToolTip(POSITION_TIP)
        self.overlay_audio_box = QCheckBox("帶聲音")
        self.overlay_audio_box.setToolTip("疊加的影片自己的聲音也混進去（預設不帶，只用畫面）")
        # E-12b：疊加畫面的不透明度（浮水印、半透明子母畫面）
        self.opacity_spin = QSpinBox()
        self.opacity_spin.setRange(int(round(assemble_mod.OPACITY_MIN * 100)), 100)
        self.opacity_spin.setSingleStep(5)
        self.opacity_spin.setSuffix("%")
        self.opacity_spin.setPrefix("不透明度 ")
        self.opacity_spin.setToolTip(OPACITY_TIP)
        # E-12c：這段自己的淡入淡出（秒）
        self.fade_spins = {}
        for key, label in (("fade_in", "淡入 "), ("fade_out", "淡出 ")):
            spin = QDoubleSpinBox()
            spin.setRange(0.0, assemble_mod.MAX_FADE)
            spin.setDecimals(1)
            spin.setSingleStep(0.1)
            spin.setPrefix(label)
            spin.setSuffix(" 秒")
            spin.setToolTip(FADE_TIPS[key])
            self.fade_spins[key] = spin
        self.fade_in_spin, self.fade_out_spin = self.fade_spins["fade_in"], self.fade_spins["fade_out"]
        # E-12f：音樂段的淡入淡出（音量從無聲變大、變小到無聲），選音樂時才顯示
        self.music_fade_spins = {}
        for key, label in (("fade_in", "淡入 "), ("fade_out", "淡出 ")):
            spin = QDoubleSpinBox()
            spin.setRange(0.0, assemble_mod.MAX_FADE)
            spin.setDecimals(1)
            spin.setSingleStep(0.1)
            spin.setPrefix(label)
            spin.setSuffix(" 秒")
            spin.setToolTip(MUSIC_FADE_TIPS[key])
            self.music_fade_spins[key] = spin
        self.music_fade_in_spin = self.music_fade_spins["fade_in"]
        self.music_fade_out_spin = self.music_fade_spins["fade_out"]
        # E-13f1b：文字軌——〔加文字〕與選了文字時的屬性
        self.add_text_btn = QPushButton("加文字")
        self.add_text_btn.setToolTip("在播放頭的位置放一段文字（標題、字條、重點標註）：預設 3 秒、畫面正中間，"
                                     "選了之後在屬性改字、位置、大小、顏色")
        self.text_edit = QPlainTextEdit()
        self.text_edit.setPlaceholderText("打字（可以換行；整段刪掉請按 Delete）")
        self.text_edit.setToolTip("這段文字的內容：打完就改（Ctrl+Z 一次復原整串打字）")
        self.text_edit.setFixedHeight(64)
        self.text_place_combo = QComboBox()
        for code, name, *_rest in texttrack.PLACES:
            self.text_place_combo.addItem(name, code)
        self.text_place_combo.addItem(CUSTOM_POSITION_LABEL, "custom")
        self.text_place_combo.setToolTip(TEXT_PLACE_TIP)
        self.text_size_spin = QSpinBox()
        self.text_size_spin.setRange(int(texttrack.SIZE_RANGE[0]), int(texttrack.SIZE_RANGE[1]))
        self.text_size_spin.setPrefix("字級 ")
        self.text_size_spin.setSuffix("%")
        self.text_size_spin.setToolTip("字多大：畫面高的幾 %（8% 是標題、5% 左右是字條）")
        self.text_color_btn = QPushButton("文字顏色…")
        self.text_bold_box = QCheckBox("粗體")
        # E-19f：文字卡的字型、描邊粗細與描邊顏色（資料格式本來就有，屬性面板之前沒開放）
        from gui_qt.style_panel import FONT_CHOICES  # 延後匯入：style_panel 經 style_templates 匯入 player
        self.text_font_box = QComboBox()
        self.text_font_box.setEditable(True)
        self.text_font_box.addItems(list(FONT_CHOICES))
        self.text_font_box.setToolTip(TEXT_FONT_TIP)
        self.text_stroke_spin = QSpinBox()
        self.text_stroke_spin.setRange(*texttrack.STROKE_RANGE)
        self.text_stroke_spin.setPrefix("描邊 ")
        self.text_stroke_spin.setSuffix(" px")
        self.text_stroke_spin.setToolTip(TEXT_STROKE_TIP)
        self.text_stroke_color_btn = QPushButton("描邊顏色…")
        self.text_box_box = QCheckBox("底板")
        self.text_box_box.setToolTip("字後面墊一塊半透明的黑底（跟字幕底條同一種畫法；開了底板不畫邊框）")
        self.text_anim_combos = {}
        for key, kinds, tips, label in (("anim_in", cueanim.IN_KINDS, cueanim.IN_TIPS, "入場"),
                                        ("anim_out", cueanim.OUT_KINDS, cueanim.OUT_TIPS, "出場")):
            combo = QComboBox()
            for code, name in kinds.items():
                combo.addItem(f"{label}：{name}", code)
                combo.setItemData(combo.count() - 1, tips[code], Qt.ToolTipRole)
            combo.setToolTip(f"這段文字的{label}動畫（跟字幕動畫同一套）")
            self.text_anim_combos[key] = combo
        # E-13g2／g3：關鍵影格（剪輯器版面的屬性面板才放；四頁籤沒有）——疊加一塊、音樂一塊
        self.overlay_keys_box = KeyBar((
            ("position", "◆ 位置", "在播放頭這一刻打（或拿掉）位置的關鍵影格：打兩個以上，素材就會從一個位置移到另一個；"
                                   "打了之後在預覽上拖框＝改這一刻的位置"),
            ("opacity", "◆ 不透明度", "在播放頭這一刻打（或拿掉）不透明度的關鍵影格；打了之後改上面的不透明度＝改這一刻的"),
            ("size", "◆ 大小", "在播放頭這一刻打（或拿掉）大小的關鍵影格（以框的中心放大縮小）：打了之後在預覽上拉框的角"
                              "＝改這一刻的大小（E-13g4a）")),
            "拿掉這段素材所有的關鍵影格（位置、不透明度、大小回到固定的）")
        self.overlay_keys_box.setObjectName("overlayKeys")
        self.music_keys_box = KeyBar((
            ("volume", "◆ 音量", "在播放頭這一刻打（或拿掉）音量的關鍵影格：打兩個以上，音樂就會在中間慢慢變大變小"
                                 "（例如講話前壓低、片尾拉高）；打了之後改上面的音量＝改這一刻的"),),
            "拿掉這段音樂所有的關鍵影格（音量回到固定的）")
        self.music_keys_box.setObjectName("musicKeys")
        bar = self.overlay_keys_box  # 舊的名字（E-13g2 的測試與截圖用）
        self.key_pos_btn, self.key_opacity_btn = bar.buttons["position"], bar.buttons["opacity"]
        self.key_prev_btn, self.key_next_btn, self.key_ease_box = bar.prev_btn, bar.next_btn, bar.ease_box
        self.key_clear_btn, self.key_label = bar.clear_btn, bar.label
        self.overlay_picture_btn = QPushButton("調畫面…")
        self.overlay_picture_btn.setToolTip("調這段素材的亮度、對比、飽和度，或轉正、翻轉（跟主片的「畫面調整…」"
                                            "同一個小視窗）")
        self._prop_widgets = {"music": (self.volume_spin, self.music_fade_spins["fade_in"],
                                        self.music_fade_spins["fade_out"], self.loop_box, self.duck_box, self.music_settings_btn),
                              "overlays": (self.position_combo, self.opacity_spin, self.fade_spins["fade_in"],
                                           self.fade_spins["fade_out"], self.overlay_audio_box,
                                           self.overlay_picture_btn),
                              "texts": (self.text_edit, self.text_place_combo, self.text_size_spin,
                                        self.text_color_btn, self.text_font_box, self.text_stroke_spin,
                                        self.text_stroke_color_btn, self.text_bold_box, self.text_box_box,
                                        self.text_anim_combos["anim_in"], self.text_anim_combos["anim_out"])}
        self.last_assemble = None  # 上一次多軌輸出成功的結果

        controls = QHBoxLayout()
        for w in (self.open_btn, self.subs_btn, self.generate_btn, self.open_project_btn, self.save_project_btn,
                  self.play_btn):
            controls.addWidget(w)
        controls.addWidget(self.slider, 1)
        controls.addWidget(self.time_label)
        controls.addWidget(self.main_volume_spin)  # E-12g：四頁籤放播放控制這一列（進度條讓得出位置，底下那列滿了）
        controls.addWidget(self.main_mute_btn)  # E-12l

        footer = QHBoxLayout()
        self._footer = footer
        footer.addWidget(self.info_label, 1)
        footer.addWidget(self.proxy_box)
        footer.addWidget(self.picture_btn)
        footer.addSpacing(12)
        for w in (self.undo_btn, self.redo_btn, self.save_btn):
            footer.addWidget(w)
        footer.addSpacing(12)
        for w in (self.zoom_out_btn, self.zoom_in_btn, self.fit_btn):
            footer.addWidget(w)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(self.view, 1)
        layout.addLayout(controls)
        cut_row = QHBoxLayout()
        cut_row.addWidget(QLabel("剪點："))
        cut_row.addWidget(self.cut_combo)
        cut_row.addWidget(self.cut_label, 1)
        cut_row.addWidget(self.talk_btn)
        cut_row.addWidget(self.gap_spin)
        cut_row.addWidget(self.preview_cut_box)
        seam_pair = QHBoxLayout()  # 下拉跟〔更多〕貼在一起：看得出是同一件事，也省一格間距（四頁籤視窗寬度不能變）
        seam_pair.setSpacing(0)
        seam_pair.addWidget(self.seam_combo)
        seam_pair.addWidget(self.seam_more_btn)
        cut_row.addLayout(seam_pair)
        cut_row.addWidget(self.seam_spin)
        cut_row.addWidget(self.cut_reset_btn)
        cut_row.addWidget(self.export_btn)
        cut_row.addWidget(self.burn_box)
        layout.addLayout(cut_row)
        # 素材軌與選取那段的屬性擠在同一行：每多一行，1280x800 的影片畫面就矮一截
        # （test_qt_cutedit 守著影片至少 300px 高）。摘要放不下就截掉，滑鼠停著看全文。
        track_row = QHBoxLayout()
        track_row.addWidget(QLabel("素材軌："))
        for w in (self.add_overlay_btn, self.add_music_btn, self.remove_track_btn):
            track_row.addWidget(w)
        track_row.addSpacing(8)
        track_row.addWidget(self.prop_label)
        for widgets in self._prop_widgets.values():
            for w in widgets:
                track_row.addWidget(w)
        track_row.addSpacing(8)
        self.track_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        track_row.addWidget(self.track_label, 1)
        track_row.addWidget(self.preview_box)
        track_row.addWidget(self.assemble_btn)
        layout.addLayout(track_row)
        layout.addWidget(self.timeline)
        layout.addLayout(footer)

        self.open_btn.clicked.connect(self._choose_video)
        self.subs_btn.clicked.connect(self._choose_subtitles)
        self.generate_btn.clicked.connect(lambda: self.open_generate())
        self.open_project_btn.clicked.connect(lambda: self.open_project())
        self.save_project_btn.clicked.connect(lambda: self.save_project())
        self.play_btn.clicked.connect(self.toggle_play)
        self.slider.sliderMoved.connect(self.player.setPosition)
        self.player.positionChanged.connect(self._on_position)
        self.player.durationChanged.connect(self._on_duration)
        self.player.playbackStateChanged.connect(self._on_state)
        self.player.errorOccurred.connect(self._on_error)
        self.player.mediaStatusChanged.connect(self._on_media_status)
        self.video_item.nativeSizeChanged.connect(lambda _size: self._layout())
        self.view.resized.connect(self._layout)
        self.timeline.seekRequested.connect(self.player.setPosition)
        self.timeline.cueTimesChanged.connect(self._on_cue_times)
        self.undo_btn.clicked.connect(self.undo)
        self.redo_btn.clicked.connect(self.redo)
        self.save_btn.clicked.connect(self.save)
        # 快捷鍵只在這一頁（焦點在播放器面板裡）有效，其他頁以後有自己的復原。
        for seq, slot in edit_shortcuts(self.undo, self.redo, self.save):
            shortcut = QShortcut(seq, self)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(slot)
        self._update_edit_buttons()
        self.zoom_out_btn.clicked.connect(self.timeline.zoom_out)
        self.zoom_in_btn.clicked.connect(self.timeline.zoom_in)
        self.fit_btn.clicked.connect(self.timeline.zoom_to_fit)
        self.cut_combo.currentIndexChanged.connect(lambda _i: self.refresh_cut_marks())
        self.talk_btn.clicked.connect(self.one_click_talk)
        self.gap_spin.valueChanged.connect(self._on_gap_changed)
        self.cut_reset_btn.clicked.connect(self.reset_cut_marks)
        self.seam_combo.currentIndexChanged.connect(lambda _i: self._on_seam_changed())
        self.seam_spin.valueChanged.connect(self._on_seam_length)
        self.export_btn.clicked.connect(lambda: self.export_cuts())
        self.exporter.progress.connect(self._on_export_progress)
        self.exporter.finished.connect(self._on_export_done)
        self.exporter.failed.connect(self._on_export_failed)
        self.add_overlay_btn.clicked.connect(lambda: self.add_track("overlays"))
        self.add_music_btn.clicked.connect(lambda: self.add_track("music"))
        self.add_text_btn.clicked.connect(lambda: self.add_text())
        self.text_edit.textChanged.connect(self._on_text_typed)
        self.text_place_combo.currentIndexChanged.connect(lambda _i: self._on_text_place())
        self.text_size_spin.valueChanged.connect(lambda v: self._set_track_props_merged("size", size=float(v)))
        self.text_color_btn.clicked.connect(lambda: self.choose_text_color())
        self.text_bold_box.toggled.connect(lambda on: self.set_track_props(bold=bool(on)))
        self.text_font_box.activated.connect(lambda _i: self._on_text_font())
        self.text_font_box.lineEdit().editingFinished.connect(self._on_text_font)
        self.text_stroke_spin.valueChanged.connect(lambda v: self._set_track_props_merged("stroke", stroke=int(v)))
        self.text_stroke_color_btn.clicked.connect(lambda: self.choose_text_stroke_color())
        self.text_box_box.toggled.connect(lambda on: self.set_track_props(box=bool(on)))
        for key, combo in self.text_anim_combos.items():
            combo.currentIndexChanged.connect(lambda _i, k=key, c=combo: self.set_track_props(**{k: c.currentData()}))
        self.remove_track_btn.clicked.connect(self.remove_selected_track)
        self.assemble_btn.clicked.connect(lambda: self.export_tracks())
        self.picture_btn.clicked.connect(lambda: self.show_picture_dialog())
        self.main_volume_spin.valueChanged.connect(lambda v: self.set_main_volume(v / 100.0))
        self.main_mute_btn.toggled.connect(self.set_main_muted)
        self.overlay_picture_btn.clicked.connect(lambda: self.show_picture_dialog("overlay"))
        self.music_settings_btn.clicked.connect(lambda: self.show_music_dialog())
        self.track_exporter.progress.connect(self._on_assemble_progress)
        self.track_exporter.finished.connect(self._on_assemble_done)
        self.track_exporter.failed.connect(self._on_assemble_failed)
        self.timeline.trackItemSelected.connect(lambda _k, _i: self._update_track_buttons())
        self.timeline.trackItemChanged.connect(self._on_track_changed)
        self.preview_box.toggled.connect(lambda _on: self.refresh_tracks())
        self.overlay_preview.updated.connect(self.refresh_overlays)
        self.volume_spin.valueChanged.connect(self._on_volume_spin)
        # 按住上下鍵、滾輪、一個字一個字打：一連串只記一筆復原，按 Enter 或離開才算一筆結束（E-8b）
        self.volume_spin.editingFinished.connect(self.history.end_merge)
        self.loop_box.toggled.connect(lambda on: self.set_track_props(loop=bool(on)))
        self.duck_box.toggled.connect(lambda on: self.set_track_props(duck=bool(on)))
        self.position_combo.currentIndexChanged.connect(lambda _i: self._on_position_choice())
        self.overlay_audio_box.toggled.connect(lambda on: self.set_track_props(audio=bool(on)))
        # 不透明度同音量：按住上下鍵、滾輪的一連串只記一筆復原；100% 不記（跟沒調過的一樣）
        self.opacity_spin.valueChanged.connect(self._on_opacity_spin)
        self.main_zoom_spin.valueChanged.connect(self._on_main_zoom_spin)
        bar = self.main_keys_box  # E-13g4b2：主片縮放
        bar.buttons["zoom"].clicked.connect(lambda _c=False: self.toggle_main_key())
        bar.prev_btn.clicked.connect(lambda _c=False: self.jump_main_key(-1))
        bar.next_btn.clicked.connect(lambda _c=False: self.jump_main_key(1))
        bar.ease_box.toggled.connect(self.set_main_key_ease)
        bar.clear_btn.clicked.connect(lambda _c=False: self.set_main_keys({}))
        for bar in (self.overlay_keys_box, self.music_keys_box):
            for group, btn in bar.buttons.items():
                btn.clicked.connect(lambda _c=False, g=group: self.toggle_key(g))
            bar.prev_btn.clicked.connect(lambda _c=False: self.jump_key(-1))
            bar.next_btn.clicked.connect(lambda _c=False: self.jump_key(1))
            bar.ease_box.toggled.connect(self.set_key_ease)
            bar.clear_btn.clicked.connect(lambda _c=False: self.clear_keys())
        self.opacity_spin.editingFinished.connect(self.history.end_merge)
        for key, spin in list(self.fade_spins.items()) + list(self.music_fade_spins.items()):
            # 淡入淡出同上：一連串一筆復原；0 秒拿掉這個鍵（疊加、音樂各一組框，E-12f）
            spin.valueChanged.connect(lambda v, k=key: self._set_track_props_merged(k, **_fade_change(k, v)))
            spin.editingFinished.connect(self.history.end_merge)
        self.timeline.trackItemMoved.connect(self._on_track_moved)
        self.timeline.trackToggleRequested.connect(self.toggle_track)
        self.timeline.trackLockRequested.connect(self.toggle_lock)
        self.timeline.trackItemDeleteRequested.connect(self.remove_track)
        self.timeline.filesDropped.connect(self.drop_files)
        self.timeline.seam_finder = self.seam_near  # E-13c3a：效果區拖轉場時找接縫
        self.timeline.cutMarkToggled.connect(self._on_cut_toggled)
        self.timeline.cutMarkChanged.connect(self._on_cut_changed)
        self.timeline.mainSegmentTrimmed.connect(self._on_main_trimmed)
        self.timeline.mainKeyMoved.connect(self.move_main_key)  # E-13g6：拖主片縮放的小菱形
        self.proxy_box.toggled.connect(self._on_proxy_toggled)
        self.proxy_maker.progress.connect(self._on_proxy_progress)
        self.proxy_maker.ready.connect(self._on_proxy_ready)
        self.proxy_maker.failed.connect(self._on_proxy_failed)
        self.loader.peaksReady.connect(self._on_peaks)
        self.loader.filmstripReady.connect(self._on_filmstrip)
        self.loader.failed.connect(self._on_timeline_failed)
        self.loader.progress.connect(self._on_timeline_progress)
        self._update_track_buttons()

    # ---- 對外 ----------------------------------------------------------

    def open_video(self, path):
        path = os.path.abspath(path)
        self.media_path = path
        # 換了影片就不是原本那個專案了（開專案時由 open_project 在這之後再記上）
        self.project_path, self._saved_project, self._project_note = "", None, ""
        self.proxy_maker.cancel()
        self.proxy_path, self.proxy_note = "", ""
        self._orig_duration = 0.0
        self._pending_seek = None
        source = self._find_proxy() if self.proxy_box.isChecked() else ""
        self.player.setSource(QUrl.fromLocalFile(source or path))
        self.play_btn.setEnabled(True)
        self.slider.setEnabled(True)
        self._refresh_info()
        # 時間軸：清掉上一支的資料，背景重新抽（舊的工作取消、晚到的結果丟掉）
        self._fitted = False
        self.timeline.reset(WAVE_LOADING, THUMB_WAITING)
        self.loader.load(os.path.abspath(path))
        # 素材軌的位置是照上一支的片長放的，換片子就清掉
        self.tracks = {"overlays": [], "music": [], "texts": []}
        self.tracks_off = set()
        self.timeline.set_tracks_off(self.tracks_off)
        self.tracks_locked = set()
        self.timeline.set_tracks_locked(self.tracks_locked)
        # 畫面調整是這一支的，換片子就還原
        self.main_adjust = {}
        self.main_effects = []  # 畫面特效也是（E-13e1）
        self.set_main_keys({}, force=True)  # 縮放的關鍵影格也是（E-13g4b2）
        self.set_aspect(canvasaspect.DEFAULT, force=True)  # 畫面比例是專案的（E-13h2b2）
        self.set_zoom_anchor("center", force=True)  # 縮放中心也是（E-13g7）
        self.set_main_volume(1.0, force=True)  # 音量也是（E-12g）
        self.set_main_muted(False, force=True)  # 靜音也是（E-12l）
        if self.picture_dialog is not None:  # 疊加素材都清掉了：小視窗回到調主片
            self._set_picture_target("main")
        self._apply_picture_preview()
        self.refresh_tracks()
        self.history.forget("tracks")  # 素材軌照上一支的片長放的：舊的紀錄不能再套回來
        # 手動剪點與入出點是上一支的時間：換片子就清掉，紀錄也不能再套回來
        self.manual_cuts = []
        self.main_splits = []
        self.segment_order = []
        self.seam_overrides = {}  # E-13c2：個別接縫也是上一支的秒數
        self.seam_lengths = {}
        self.history.forget("cuts")
        self.clear_in_out()
        self._set_markers([])  # 標記是上一支的時間
        self._set_basket([])  # 切片籃也是（E-11e1）

    def set_cues(self, cues, source=""):
        """換一份字幕；畫面上的那句與時間軸上的字幕塊立刻跟著更新。"""
        self.cues = [dict(c) for c in (cues or [])]
        self.history.clear()
        self._saved_cues = [dict(c) for c in self.cues]
        self._save_note = ""
        self._index = CueIndex(self.cues)
        self._subtitle_path = source
        self.timeline.set_cues(self.cues)
        self._show_at(self.player.position())
        self._refresh_info()
        self.refresh_cut_marks()
        self.cuesChanged.emit()

    def set_generated_cues(self, cues):
        """
        換成剛生成的字幕：還沒有字幕檔（存字幕時問要存到哪，建議跟影片同名），整份都算「新增、還沒存」。
        """
        self.set_cues(cues, "")
        self._saved_cues = []
        self._refresh_info()

    def open_generate(self):
        """「生成字幕…」：開生成字幕的小視窗（擋住這個視窗，生成時字幕不能改）。"""
        if not self.media_path:
            return None
        if self.generate_dialog is None:
            from gui_qt.generate_dialog import GenerateDialog
            self.generate_dialog = GenerateDialog(self, self.window())
        self.generate_dialog.prepare()
        self.generate_dialog.open()
        return self.generate_dialog

    def load_subtitles(self, path):
        data = load_subtitle_file(path)
        self.set_cues(data["cues"], path)
        return data

    def set_style(self, style):
        """換字幕樣式（config 的 subtitle_style）；畫面上那句立刻重畫。樣式存在專案裡：狀態列跟著更新。"""
        self._style = dict(style or {})
        self._show_at(self.player.position())  # 動態模式可能換了：照新模式重算這一刻
        self._place_subtitle()
        self._refresh_info()
        self.styleChanged.emit()

    def show_cut_marks(self, source):
        """選要畫哪一種剪點（cutmarks.SOURCES 之一；空字串＝不顯示）。"""
        at = self.cut_combo.findData(source or "")
        if at < 0:
            raise ValueError(f"不認得的剪點來源：{source!r}")
        if at == self.cut_combo.currentIndex():
            self.refresh_cut_marks()
        else:
            self.cut_combo.setCurrentIndex(at)  # 會觸發 refresh_cut_marks

    def one_click_talk(self):
        """剪口播（E-11c）：剪點換成「停頓＋重講＋口頭禪」，有剪點就勾「預覽剪後」，按播放就聽得到剪完的樣子。"""
        self.show_cut_marks(cutmarks.TALK)
        if self.preview_cut_box.isEnabled():
            self.preview_cut_box.setChecked(True)

    def _on_gap_changed(self, value):
        """停頓門檻改了：寫回設定（跟一般版的「最短停頓秒數」同一份），正在看的剪點有用到停頓就重算。"""
        settings = self._config.setdefault("jumpcut", {})
        if settings.get("min_gap") == value:
            return
        settings["min_gap"] = float(value)
        if self.cut_combo.currentData() in (cutmarks.TALK, cutmarks.JUMPCUT, cutmarks.SILENCE):
            self.refresh_cut_marks()

    def refresh_cut_marks(self):
        """照目前的字幕、片長與選單重算剪點（再加上手動剪點，E-10a），畫到時間軸上。"""
        source = self.cut_combo.currentData()
        # 手動剪點的停用記在 cut_overrides（照 key）：那段已經不在（復原、併段、拖過）的就拿掉
        manual_keys = {m["key"] for m in cutmarks.manual_marks(self.manual_cuts)}
        self.cut_overrides = {k: v for k, v in self.cut_overrides.items()
                              if not k.startswith(f"{cutmarks.MANUAL}:") or k in manual_keys}
        self._refresh_main_segments()
        if not source and not self.manual_cuts:
            self.cut_plan = None
            self.timeline.set_cut_marks([])
            self.cut_label.setText("")
            self.cut_reset_btn.setEnabled(False)
            self._update_export_button()
            self._refresh_info()
            return
        duration = self.media_duration()
        silences = self._silences() if source in (cutmarks.SILENCE, cutmarks.TALK) else None
        plan = cutmarks.plan(source, self.cues, duration, self._config, silences=silences) if source else None
        plan = cutmarks.with_manual(plan, self.manual_cuts)  # 手動剪點一直生效（不用選來源）
        plan["marks"] = cutmarks.apply_overrides(plan["marks"], self.cut_overrides)
        self.cut_plan = cutmarks.recount(plan)
        self.timeline.set_cut_marks(self.cut_plan["marks"])
        self.cut_reset_btn.setEnabled(any(  # 「還原剪點」只管自動算的那一種
            m.get("edited") or not m.get("enabled", True) for m in self.cut_plan["marks"]
            if m.get("source") == source))
        text = cutmarks.combined_summary(self.cut_plan)
        if source == cutmarks.SILENCE and getattr(self, "_silence_state", "") == silence_worker.FAILED:
            text = text.replace(cutmarks.SILENCE_PENDING, SILENCE_FAILED)
        if source == cutmarks.TALK and self.cues:  # E-23a：聲音還沒聽完／聽不到時，說明只用了字幕
            state = getattr(self, "_silence_state", "")
            extra = {"pending": cutmarks.TALK_LISTENING, silence_worker.FAILED: cutmarks.TALK_NO_AUDIO}.get(state)
            if extra:
                text = f"{text}　{extra}" if text else extra
        if self.cut_plan["marks"] and not duration:
            text += "　還沒開影片：片尾的空白先不算"
        if not self.exporter.busy:  # 輸出中這一行寫進度，別蓋掉
            self.cut_label.setText(text)
        self._update_export_button()
        self._refresh_info()  # 剪點微調算專案的變更

    def _silences(self):
        """E-19b2：這支片的靜音（聽過就用快取）；還沒聽完回傳 None，聽不到也是 None（剪點說明分開寫）。"""
        settings = silencecut.resolve_settings(self._config)
        state, found = self.silence_worker.lookup(self.media_path, settings, self.media_duration() or None)
        self._silence_state = state
        return found

    def _on_silence_done(self, _key):
        """聽完一支：正在看「靜音」剪點就重算（換片、換門檻後晚到的，重算時會對不上快取的鍵而再聽一次新的）。"""
        if self.cut_combo.currentData() in (cutmarks.SILENCE, cutmarks.TALK):  # E-23a：剪口播也用
            self.refresh_cut_marks()

    def _refresh_seams(self):
        """時間軸剪點列上標出接縫轉場吃掉的地方（硬切或沒有剪點就不標：沒有保留片段就沒有接縫）。"""
        transition = self.seam_transition()
        spans, label = [], ""
        if transition:
            keep = assemble_mod.usable_keep(self._preview_keep)
            main = {"main": [{"path": self.media_path or "x", "in": 0.0, "out": self.media_duration()}]}
            try:
                seams = assemble_mod.seam_durations(main, keep, transition)
                spans = assemble_mod.seam_overlaps(keep, seams)
                label = seam_label(assemble_mod.seam_plan(keep, transition), seams)
            except ValueError:
                spans = []
        self.timeline.set_seam_overlaps(spans, label)

    def _preview_cuts(self, ms):
        """預覽剪後：播放中走到剪掉的地方就跳到下一段，最後一段播完就停。"""
        if not (self.preview_cut_box.isChecked() and self.preview_cut_box.isEnabled() and self._preview_keep):
            return False
        if self.player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
            return False  # 停著時照樣可以點進剪點裡看
        if getattr(self, "_preview_reordered", False):  # E-10e：照重排的順序一段接一段
            action, seconds, self._preview_index = cutmarks.ordered_jump(ms / 1000.0, self._preview_keep,
                                                                         self._preview_index)
        else:
            action, seconds = cutmarks.preview_jump(ms / 1000.0, self._preview_keep)
        if action == "play":
            return False
        if action == "stop":
            self.player.pause()
        self.player.setPosition(int(round(seconds * 1000)))
        return True

    def set_seam_type(self, kind):
        """
        E-13c1：接縫用哪一種轉場（"" 是硬切）。不在下拉裡的（〔更多轉場〕選的）加在下拉最後一項，
        換別的進階轉場就換掉那一項。回傳有沒有認得。
        """
        kind = kind or ""
        if kind and kind not in assemble_mod.TRANSITIONS:
            return False
        if self.seam_combo.findData(kind) < 0:
            while self.seam_combo.count() > 1 + len(SEAM_QUICK):
                self.seam_combo.removeItem(self.seam_combo.count() - 1)
            self.seam_combo.addItem(f"接縫{assemble_mod.TRANSITIONS[kind][0]}", kind)
        self.seam_combo.setCurrentIndex(self.seam_combo.findData(kind))
        return True

    def seam_transition(self):
        """
        剪點接縫的轉場 {"type", "duration"}（E-13c2：個別改過的接縫在 "seams"，見 assemble.seam_plan）；
        全部都是硬切回傳 None。
        """
        kind = self.seam_combo.currentData() or ""
        if not kind and not any(self.seam_overrides.values()):
            return None
        out = {"type": kind, "duration": round(self.seam_spin.value(), 3)}
        if self.seam_overrides:
            out["seams"] = self.seam_items()
        return out

    def seam_items(self):
        """個別改過的接縫 [{"at", "type"(, "duration")}]（E-13c3b2：有自己的長度才帶 duration）。"""
        return [dict({"at": at, "type": self.seam_overrides[at]},
                     **({"duration": self.seam_lengths[at]} if at in self.seam_lengths else {}))
                for at in sorted(self.seam_overrides)]

    def _planned_seam_label(self):
        """E-13c2：照現在的剪點，接縫用了什麼（seam_label；個別改成硬切的不算）。算不出來回傳空的。"""
        keep = assemble_mod.usable_keep(self._preview_keep) if self._preview_keep else []
        try:
            plan = assemble_mod.seam_plan(keep, self.seam_transition())
        except ValueError:
            return ""
        return seam_label(plan, [1 if step else 0 for step in plan])

    def seam_at(self, seconds):
        """
        E-13c2：seconds（原片秒數）落在第幾段保留片段，回傳那一段進場的接縫 (k, at)；
        第一段、剪掉的地方、還沒有剪點都回傳 None。
        """
        keep = assemble_mod.usable_keep(self._preview_keep) if self._preview_keep else []
        for k, (start, end) in enumerate(keep):
            if k and start - 1e-6 <= seconds <= end + 1e-6:
                return k, assemble_mod.seam_key(start)
        return None

    def seam_near(self, seconds, tolerance=0.0):
        """E-13c3a：seconds（原片秒數）對到哪一個接縫（effectdrop.seam_hit；放在剪掉的那一塊或旁邊都算）。"""
        keep = assemble_mod.usable_keep(self._preview_keep) if self._preview_keep else []
        return effectdrop.seam_hit(keep, seconds, tolerance)

    def seam_kind_at(self, at):
        """這個接縫現在用哪一種（"" 是硬切）、是不是個別改過的。"""
        at = assemble_mod.seam_key(at)
        if at in self.seam_overrides:
            return self.seam_overrides[at], True
        return self.seam_combo.currentData() or "", False

    def set_seam_override(self, at, kind):
        """E-13c2：這個接縫改用 kind（"" 是硬切；None＝跟著整支的設定）。回傳有沒有認得。"""
        if kind not in (None, "") and kind not in assemble_mod.TRANSITIONS:
            return False
        at = assemble_mod.seam_key(at)
        if kind is None:
            self.seam_overrides.pop(at, None)
            self.seam_lengths.pop(at, None)  # 跟著整支＝長度也跟著整支
        else:
            self.seam_overrides[at] = kind
        self._on_seam_changed()
        return True

    def seam_length_at(self, at):
        """E-13c3b2：這個接縫的長度（秒）、是不是它自己的。"""
        at = assemble_mod.seam_key(at)
        if at in self.seam_lengths:
            return self.seam_lengths[at], True
        return round(self.seam_spin.value(), 3), False

    def set_seam_length(self, at, seconds):
        """
        E-13c3b2：這個接縫用自己的長度（None＝跟著整支那一格）。這個接縫要有轉場（硬切沒有長度）；
        還沒個別改過的，種類固定成現在用的那一種。回傳有沒有改。
        """
        at = assemble_mod.seam_key(at)
        if seconds is None:
            if self.seam_lengths.pop(at, None) is None:
                return False
            self._on_seam_changed()
            return True
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) \
                or not assemble_mod.MIN_TRANSITION <= seconds <= assemble_mod.MAX_TRANSITION:
            return False
        kind, _own = self.seam_kind_at(at)
        if not kind:
            return False
        self.seam_overrides[at] = kind
        self.seam_lengths[at] = round(float(seconds), 3)
        self._on_seam_changed()
        return True

    def _on_seam_changed(self):
        self.seam_spin.setEnabled(bool(self.seam_combo.currentData()) or any(self.seam_overrides.values()))
        for key, action in self.seam_actions.items():
            action.setChecked(key == self.seam_combo.currentData())
        self._update_export_button()
        self._refresh_info()

    def _on_seam_length(self, _value):
        self._update_export_button()
        self._refresh_info()

    def split_seams(self):
        """
        E-33j2：主片切點（接片的交界、Ctrl+B 切的地方）這次當接縫：有切點、接縫有轉場、沒重排（重排本來就照切點切開）。
        全部硬切時不切開（輸出跟以前一樣，只照剪點）。
        """
        return bool(self.main_splits) and self.seam_transition() is not None and not self.is_reordered()

    def _seam_keep(self):
        """接縫照哪些片段算：保留片段再照主片切點切開（E-33j2；切點也是接縫，右鍵、屬性面板改得到它的轉場）。"""
        marks = self.cut_plan["marks"] if self.cut_plan else []
        return cutmarks.split_keep(cutmarks.kept_segments(marks, self.media_duration()), self.main_splits)

    def _update_export_button(self):
        reordered = self.is_reordered()
        ready = self.media_duration() > 0 and (reordered or self.split_seams() or (self.cut_plan is not None and any(
            m.get("enabled", True) for m in self.cut_plan["marks"])))
        self.export_btn.setEnabled(ready and not self.exporter.busy)
        self.timeline_edl_btn.setEnabled(ready)
        self.preview_cut_box.setEnabled(ready)
        if reordered:  # E-10e：重排過就照新順序播
            self._preview_keep = cutmarks.ordered_keep(self.order_pieces(), self.segment_order)
        elif self.main_splits and self.media_duration() > 0:  # E-33j2：切點也是接縫（硬切時切開也一樣播）
            self._preview_keep = self._seam_keep()
        else:
            self._preview_keep = cutmarks.kept_segments(self.cut_plan["marks"], self.media_duration()) if ready else []
        if reordered and not self._preview_reordered_before:
            self.preview_cut_box.setChecked(True)  # 剛重排：播放照新順序（跟剪了自動勾「預覽剪後」一樣）
        self._preview_reordered_before = reordered
        self._preview_reordered = bool(ready and reordered)
        self._refresh_seams()
        self.cutsChanged.emit()
        if hasattr(self, "preview_box") and not self.track_exporter.busy:  # 建構到一半時素材軌還沒建好
            # 剪點變了，多軌輸出會剪掉幾處跟著變
            self.track_label.setText(self._track_summary())
            self.track_label.setToolTip(self.track_label.text())

    def export_cuts(self, output_path=None, burn=None):
        """
        照啟用中的剪點輸出。output_path 省略時先問要存到哪。回傳是否開始輸出
        （結果由 _on_export_done／_on_export_failed 處理）。
        burn：None＝照〔字幕燒進畫面〕；True／False＝這次強制燒或不燒（E-16a2 一鍵完成輸出照④的勾選）。
        """
        if self.exporter.busy or (self.cut_plan is None and not self.is_reordered() and not self.split_seams()):
            return False
        media = self.media_path  # 播的可能是代理檔，剪一律用原檔
        try:
            plan = cutmarks.export_plan(self.cut_plan["marks"] if self.cut_plan else [], self.media_duration(), self.cues,
                                        self.segment_order, self.main_splits, seam_splits=self.split_seams())
            transition = self.seam_transition()
            if transition or self.main_changed() or not outputspec.is_default(self.output_spec()):
                # 接縫有轉場、調過畫面、或輸出規格不是照原片（E-11f）：改用多軌的輸出（xfade、畫面濾鏡、縮放），
                # 字幕照同一套時間對齊
                keep = assemble_mod.usable_keep(plan["keep"])
                main = {"main": [self._main_clip()]}
                seams = assemble_mod.seam_durations(main, keep, transition)
                timeline = assemble_mod.apply_cuts(main, keep, transition)
                assemble_mod.normalize(timeline)
                cues, dropped = assemble_mod.cut_cues(self.cues, keep, seams)
                plan = dict(plan, timeline=timeline, cues=cues, dropped=dropped,
                            seam=dict(transition, count=sum(1 for d in seams if d),
                                      label=seam_label(assemble_mod.seam_plan(keep, transition), seams))
                            if transition else None)
        except ValueError as exc:  # AssembleError 也是 ValueError
            self._show_export_error(str(exc))
            return False
        if output_path is None:
            suggested = cutmarks.suggest_output_path(media)
            if "timeline" in plan:  # E-22a：走多軌輸出時照匯出設定的檔案類型
                suggested = outputspec.with_extension(suggested, self.output_spec())
            output_path = self._ask_export_path(suggested)
            if not output_path:
                return False
        self.autosave_now()  # 輸出要跑一陣子：先存一份，中途當掉也不會丟
        self.cut_label.setText(f"正在輸出 {os.path.basename(output_path)}…")
        self.exporter.start(media, plan, output_path, self._burn_for(burn), self.output_spec())
        self._update_export_button()
        return True

    def _burn_for(self, burn):
        """burn 是 None 照〔字幕燒進畫面〕；不然這次照 burn 燒或不燒（樣式一樣用字幕樣式面板那一份）。"""
        if burn is None:
            return self.burn_style()
        return dict(self._config.get("subtitle_style") or {}) if burn else None

    def _live_track_count(self):
        """素材軌上會輸出的段數（隱藏／靜音中的軌不算）。"""
        return sum(len(items) for kind, items in self.tracks.items() if kind not in self.tracks_off)

    def timeline_edit_state(self):
        """
        E-16a2：時間軸上有哪些剪輯（給 subtitle/finishplan.edit_reasons）。接縫轉場只有真的有接縫
        （剪點或重排）才算；素材軌只算會輸出的。
        """
        if not self.media_path:
            return {}
        cuts, reordered = self._track_cut_count(), self.is_reordered()
        return {"cut_count": cuts, "reordered": reordered, "tracks": self._live_track_count(),
                "transitions": bool((cuts or reordered) and self.seam_transition()),
                "picture": self.main_changed(), "spec": not outputspec.is_default(self.output_spec())}

    def export_timeline(self, output_path, burn):
        """
        E-16a2：照時間軸輸出到 output_path（④〔完成輸出〕用，不問存到哪）。有剪點或重排、沒有素材軌走
        〔照剪點輸出〕（轉場、畫面調整、輸出規格它都照）；其他（有素材軌、只調過畫面、只改輸出規格）走
        〔輸出多軌〕。回傳 "tracks"／"cuts"；沒開始回傳 ""。
        """
        if not self.media_path or self.exporter.busy or self.track_exporter.busy:
            return ""
        cut = bool(self._track_cut_count() or self.is_reordered())
        if cut and not self._live_track_count():
            return "cuts" if self.export_cuts(output_path, burn=burn) else ""
        return "tracks" if self.export_tracks(output_path, burn=burn, whole=True) else ""

    def _set_last_output(self, path, what):
        """E-16b：記下剛輸出的檔（完整路徑寫在匯出視窗那一行、狀態列），〔打開資料夾〕可以按。"""
        self.last_output = path or ""
        self.output_note.setText(f"{what}：{path}" if path else "")
        self.output_note.setToolTip(path or "")
        self.reveal_btn.setEnabled(bool(path))
        if self.reveal_btn.parentWidget() is not None:  # 四頁籤沒放這顆：不能讓它自己變成一個視窗
            self.reveal_btn.setVisible(bool(path))

    def reveal_last_output(self):
        """〔打開資料夾〕：在檔案總管裡打開剛輸出的檔（選中它）。開不了在那一行講原因，回傳有沒有開。"""
        if reveal.reveal(self.last_output):
            return True
        self.output_note.setText(f"打不開資料夾（檔案可能被搬走了）：{self.last_output}")
        return False

    def _ask_export_path(self, suggested):
        spec = self.output_spec()
        if outputspec.is_default(spec):
            path, _ = QFileDialog.getSaveFileName(self, "照剪點輸出", suggested, "MP4 影片 (*.mp4);;所有檔案 (*)")
            return path
        path, _ = QFileDialog.getSaveFileName(self, "照剪點輸出", suggested, outputspec.file_filter(spec))
        return outputspec.with_extension(path, spec) if path else path  # E-22a：副檔名跟檔案類型一致

    def _show_export_error(self, message):
        QMessageBox.warning(self, "照剪點輸出", message)

    def _on_export_progress(self, ratio, _message):
        self.cut_label.setText(f"正在輸出…{int(round(ratio * 100))}%")

    def _on_export_done(self, result):
        self.last_export = result
        note = f"已輸出 {os.path.basename(result['output'])}（剪掉 {result['cut_count']} 處、" \
               f"{result['removed_seconds']:.1f} 秒"
        if result.get("reordered"):
            note += "，照重排的片段順序"
        if result.get("seam") and result["seam"]["count"]:
            note += f"，{result['seam']['count']} 個接縫用{result['seam']['label']}"
        if result.get("timeline") and result["timeline"]["main"][0].get("adjust"):
            note += "，畫面照調整輸出"
        note += "）"
        if result["subtitles"]:
            note += ("，字幕燒進畫面＋" if result.get("burned") else "＋") + os.path.basename(result['subtitles'])
            if result["dropped"]:
                note += f"（{result['dropped']} 句整句被剪掉）"
        self.cut_label.setText(note)
        self.cut_label.setToolTip(result["output"])  # E-16b：這一行窄，完整路徑放提示
        self._set_last_output(result["output"], "剛輸出")
        self._update_export_button()

    def _on_export_failed(self, message):
        self._update_export_button()
        self.refresh_cut_marks()
        self._show_export_error(f"沒有輸出成功：{message}")

    # ---- 素材軌（3.0 第 7 項第二階段） ------------------------------------

    def refresh_tracks(self, note=None):
        """把素材軌畫到時間軸上，順便更新那一行的說明與按鈕；素材軌跟上次不一樣就記一筆復原（E-3b）。"""
        if self.tracks != self._tracks_shadow:
            self.history.record_tracks(self._tracks_shadow, self.tracks, merge=self._merge_key)
            self._tracks_shadow = copy.deepcopy(self.tracks)
        self.timeline.set_tracks(self.tracks["overlays"], self.tracks["music"], self.tracks["texts"])
        self.music_preview.sync()  # E-33h2：改了音樂段（移動、修剪、音量）預覽馬上跟著
        self.timeline.set_main_effects_note(vfx.describe(self.main_effects) if self.media_path else "")  # E-13e2b
        self.refresh_overlays()
        if not self.track_exporter.busy:  # 輸出中這一行寫進度，別蓋掉
            self.track_label.setText(note if note is not None else self._track_summary())
            self.track_label.setToolTip(self.track_label.text())
        self._update_track_buttons()
        self._refresh_info()  # 專案有沒有變更
        self.pictureChanged.emit()  # 主片或疊加的調整可能變了（set_main_adjust 也走這裡；復原、分割、刪除…）

    def _track_summary(self):
        overlays, music = len(self.tracks["overlays"]), len(self.tracks["music"])
        texts = len(self.tracks["texts"])
        adjusted = self.picture_summary()
        if not overlays and not music and not texts and not adjusted:
            return ""
        # 前面只寫「主片調過畫面」：這一行太長時尾巴會被截掉，要剪的事要排在前面；細節放最後
        parts = ["主片調過畫面"] if adjusted else []
        if overlays:
            parts.append(f"畫面 {overlays} 段" + ("（隱藏中，不輸出）" if "overlays" in self.tracks_off else "")
                         + ("（鎖住）" if "overlays" in self.tracks_locked else ""))
        if music:
            parts.append(f"音樂 {music} 段" + ("（靜音中，不輸出）" if "music" in self.tracks_off else "")
                         + ("（鎖住）" if "music" in self.tracks_locked else ""))
        if texts:  # E-13f1b
            parts.append(f"文字 {texts} 段")
        note = "　畫面在播放器上預覽（影片每秒換一格）" if overlays and self.preview_box.isChecked() else ""
        if music:
            note += "　音樂還不會跟著播"
        cuts = self._track_cut_count()
        # 寫在段數後面：這一行太長時尾巴會被截掉，要剪的事不能被截掉
        transition = self.seam_transition() if cuts else None
        label = self._planned_seam_label() if transition else ""
        seam = f"、接縫用{label}" if label else ""
        cut_note = f"（會照剪點一起剪掉 {cuts} 處{seam}）" if cuts else ""
        if self.is_reordered():  # E-10e2：多軌也照重排的順序接
            cut_note = (cut_note[:-1] + "、照重排的順序）") if cut_note else "（照重排的片段順序）"
        detail = f"　主片：{adjusted}" if adjusted else ""
        return "、".join(parts) + cut_note + note + "，按「輸出多軌…」合成" + detail

    def _track_cut_count(self):
        """多軌輸出會一起剪掉幾處：時間軸上顯示著剪點時，啟用中的那幾段；沒顯示就是 0。"""
        if self.cut_plan is None:
            return 0
        return sum(1 for m in self.cut_plan["marks"] if m.get("enabled", True))

    def refresh_overlays(self, ms=None):
        """照目前的位置把該出現的畫面素材疊到播放器上（關掉「預覽畫面素材」就全拿掉）。"""
        if not hasattr(self, "preview_box"):  # 建構到一半（版面先排）：素材軌還沒建好
            return
        seconds = (self.player.position() if ms is None else ms) / 1000.0
        native = self.video_item.nativeSize()
        # 輸出的畫布是主片調整完的大小（裁過、轉過）：疊加素材的框照它算
        canvas = None if native.isEmpty() else picture.output_size(
            self.main_adjust, int(round(native.width())), int(round(native.height())))
        overlays = [] if "overlays" in self.tracks_off else self.tracks["overlays"]  # E-12h：隱藏中不疊
        drag = getattr(self, "_overlay_drag", None)
        if drag is not None and 0 <= drag[0] < len(overlays):  # 拖到一半（E-11k2）：先照拖到的位置畫
            overlays = [dict(o, rect=drag[1]) if i == drag[0] else o for i, o in enumerate(overlays)]
        canvas = self.canvas_size() or canvas  # E-13h2b2：換了畫面比例，疊加素材照新畫布算
        self.overlay_preview.show(overlays, seconds, self.media_duration(), self._frame_rect(),
                                  canvas,
                                  enabled=self.preview_box.isChecked())
        self.refresh_texts(seconds)
        if hasattr(self, "overlay_handles"):
            self._sync_overlay_handles(seconds)
        self._sync_key_values()
        self._apply_main_zoom(seconds)
        self._sync_main_zoom(seconds)

    def _sync_key_values(self):
        """
        E-13g2／g3：播放頭移動時，選的素材有關鍵影格的話，數字框（不透明度、音量）跟著顯示這一刻的值，◆ 跟著亮暗。
        """
        kind, index = self._keyed_selection()
        if index < 0 or not hasattr(self, "music_keys_box"):
            return
        keys = assemble_mod.track_keys_safe(kind, self.tracks[kind][index])
        for prop, spin, now in (("opacity", self.opacity_spin, self._overlay_opacity_now),
                                ("volume", self.volume_spin, self._music_volume_now)):
            if keys.get(prop):
                value = int(round(now(index) * 100))
                if spin.value() != value:
                    spin.blockSignals(True)
                    spin.setValue(value)
                    spin.blockSignals(False)
        self._refresh_key_bar()

    def _update_track_buttons(self):
        ready = bool(self.media_path) and self.media_duration() > 0
        idle = not self.track_exporter.busy
        self.add_overlay_btn.setEnabled(ready and idle)
        self.add_music_btn.setEnabled(ready and idle)
        self.add_text_btn.setEnabled(ready and idle)
        self.remove_track_btn.setEnabled(idle and self.timeline.track_selected is not None)
        self.assemble_btn.setEnabled(ready and idle and (any(self.tracks.values()) or self.main_changed()))
        self.picture_btn.setEnabled(ready and idle and not self.exporter.busy)
        self.main_volume_spin.setEnabled(ready and idle and not self.exporter.busy)
        self.main_mute_btn.setEnabled(ready and idle and not self.exporter.busy)
        self._show_track_props()

    def _show_track_props(self):
        """照選取的那段素材填屬性那一行（填的時候不送出修改）；沒選取時只寫怎麼用。"""
        selected = self.timeline.track_selected
        kind = selected[0] if selected and selected[1] < len(self.tracks.get(selected[0], ())) else None
        item = self.tracks[kind][selected[1]] if kind else None
        idle = not self.track_exporter.busy and kind not in self.tracks_locked  # E-12j：鎖住的軌只看不改
        for name, widgets in self._prop_widgets.items():
            for w in widgets:
                w.setVisible(name == kind)
                w.setEnabled(idle)
        if kind == "texts":
            self.prop_label.setText("文字：" + texttrack.describe(item))
        else:
            self.prop_label.setText(os.path.basename(item["path"]) if item else PROP_HINT)
        layers = ""
        if kind == "overlays":
            spans = [assemble_mod.item_span("overlays", it, self.media_duration()) for it in self.tracks["overlays"]]
            layers = overlaylayers.describe(spans, selected[1])
        self.layer_label.setText(layers)
        self.layer_label.setToolTip(layers)
        self.layer_label.setVisible(bool(layers) and self.layer_label.parentWidget() is not None)
        self.prop_label.setToolTip(layers)
        if hasattr(self, "overlay_handles"):
            self._sync_overlay_handles()
        if (kind == "overlays" and self._picture_dialog_open() and self.picture_dialog.target != "main"
                and self.picture_dialog.target[1] != selected[1]):
            self._set_picture_target(("overlays", selected[1]))  # 小視窗開著時改選別段：跟著改調那一段
        if self.music_dialog is not None:  # 配樂設定開過：對象跟著選取走（沒選音樂就是 None）
            self.music_dialog.set_target(selected[1] if kind == "music" else None)
        if not item:
            return
        for widgets in self._prop_widgets.values():
            for w in widgets:
                w.blockSignals(True)
        try:
            if kind == "texts":
                self._fill_text_props(item)
            elif kind == "music":
                self.volume_spin.setValue(int(round(self._music_volume_now(selected[1]) * 100)))
                self.loop_box.setChecked(bool(item.get("loop")))
                self.duck_box.setChecked(bool(item.get("duck")))
                fades = assemble_mod.overlay_fades(item, float("inf"))  # 顯示存的值（不照長度縮）
                for key, spin in self.music_fade_spins.items():
                    spin.setValue(fades.get(key, 0.0))
            else:
                where = assemble_mod.overlay_position(item)
                self.position_combo.setCurrentIndex(max(self.position_combo.findData(where), 0))
                self.position_combo.setToolTip(overlaydrag.describe(item.get("rect")) if where == "custom"
                                               else POSITION_TIP)
                self.opacity_spin.setValue(int(round(self._overlay_opacity_now(selected[1]) * 100)))
                fades = assemble_mod.overlay_fades(item, float("inf"))  # 顯示存的值（不照長度縮）
                for key, spin in self.fade_spins.items():
                    spin.setValue(fades.get(key, 0.0))
                image = assemble_mod.is_image(item["path"])
                self.overlay_audio_box.setChecked(bool(item.get("audio")) and not image)
                # 圖片沒有聲音可帶
                self.overlay_audio_box.setEnabled(idle and not image)
        finally:
            for widgets in self._prop_widgets.values():
                for w in widgets:
                    w.blockSignals(False)
        self._refresh_key_bar()

    def _fill_text_props(self, item):
        """E-13f1b：選了文字，屬性照它填（呼叫端已經擋住訊號）。文字框只在字不一樣時重填（打字中游標不跳）。"""
        style = texttrack.style_of(item)
        if texttrack.clean_text(self.text_edit.toPlainText()) != item.get("text", ""):
            self.text_edit.setPlainText(item.get("text", ""))
        where = "custom" if item.get("pos") is not None else style["place"]
        self.text_place_combo.setCurrentIndex(max(self.text_place_combo.findData(where), 0))
        self.text_size_spin.setValue(int(round(style["size"])))
        self.text_color_btn.setToolTip(f"文字的顏色（現在 {colornames.label(style['color'])}）")
        self.text_color_btn.setIcon(self._swatch(style["color"]))
        self.text_font_box.setEditText(style["font"])
        self.text_stroke_spin.setValue(int(style["stroke"]))
        self.text_stroke_color_btn.setToolTip(f"字的外框顏色（現在 {colornames.label(style['stroke_color'])}）"
                                              + ("；開了底板不畫描邊" if style["box"] else ""))
        self.text_stroke_color_btn.setIcon(self._swatch(style["stroke_color"]))
        self.text_bold_box.setChecked(style["bold"])
        self.text_box_box.setChecked(style["box"])
        for key, combo in self.text_anim_combos.items():
            combo.setCurrentIndex(max(combo.findData(style[key]), 0))

    def selected_text(self):
        """選了第幾段文字（沒選、選的不是文字回傳 -1）。"""
        selected = self.timeline.track_selected
        if selected and selected[0] == "texts" and 0 <= selected[1] < len(self.tracks["texts"]):
            return selected[1]
        return -1

    def _on_text_typed(self):
        """文字框打字：一串打字併成一筆復原；打成空的不收（整段刪掉要按 Delete）。"""
        if self.selected_text() < 0:
            return
        text = texttrack.clean_text(self.text_edit.toPlainText())
        if not text:
            self._status("文字不能是空的：整段不要了請按 Delete", 4000)
            return
        self._set_track_props_merged("text", text=text)

    def _on_text_place(self):
        """位置選了預設：照它擺（拖過的位置拿掉）。「自訂位置」只是顯示，選它不改。"""
        code = self.text_place_combo.currentData()
        if code != "custom":
            self.set_track_props(place=code, pos=None)

    def _ask_color(self, current):
        """問一個顏色（測試換掉這個）；取消回傳 None。"""
        color = QColorDialog.getColor(QColor(current), self, "文字顏色")
        return color.name().upper() if color.isValid() else None

    def choose_text_color(self):
        """〔文字顏色…〕：選了文字才問；選好就改（一筆復原）。"""
        index = self.selected_text()
        if index < 0:
            return False
        color = self._ask_color(texttrack.style_of(self.tracks["texts"][index])["color"])
        return bool(color) and self.set_track_props(color=color)

    def _on_text_font(self):
        """E-19f：字型選好或打完（按 Enter、離開）就改；空的不改（回到現在的字型）。"""
        index = self.selected_text()
        if index < 0:
            return False
        family = self.text_font_box.currentText().strip()
        if not family:
            self.text_font_box.setEditText(texttrack.style_of(self.tracks["texts"][index])["font"])
            return False
        return self.set_track_props(font=family)

    def choose_text_stroke_color(self):
        """E-19f〔描邊顏色…〕：選了文字才問；選好就改（一筆復原）。"""
        index = self.selected_text()
        if index < 0:
            return False
        color = self._ask_color(texttrack.style_of(self.tracks["texts"][index])["stroke_color"])
        return bool(color) and self.set_track_props(stroke_color=color)

    def add_text(self, at=None, text="文字", style=None):
        """
        E-13f1b：在播放頭的位置（或 at 秒）加一段文字，選起來（屬性面板馬上可以改字）。style：預先帶的樣式欄位
        （E-13f2 的文字模板用）。回傳是否加成功；還沒開影片、輸出中不加。
        """
        total = self.media_duration()
        if not self.media_path or total <= 0 or self.track_exporter.busy:
            return False
        at = self.player.position() / 1000.0 if at is None else float(at)
        item = dict(texttrack.new_text(at, total, text), **dict(style or {}))
        try:
            item = texttrack.normalize_item(item, total)
        except texttrack.TextError as exc:
            self._show_track_error(str(exc))
            return False
        self.tracks["texts"].append(item)
        self.refresh_tracks()
        self.timeline.select_track_item("texts", len(self.tracks["texts"]) - 1, seek=False)
        return True

    def refresh_texts(self, seconds=None):
        """E-13f1b：播放器上畫此刻該出現的文字（擺法、大小、動畫跟燒錄同一套）；關掉「預覽畫面素材」也照畫。"""
        if not hasattr(self, "text_items"):
            return
        if seconds is None:
            seconds = self.player.position() / 1000.0
        total = self.media_duration()
        rect = self._frame_rect()  # E-13h2b2：文字照輸出的畫面擺
        shown = []
        for index, item in enumerate(self.tracks["texts"]):
            start, end = texttrack.span(item, total)
            if total > 0 and start <= seconds < end:
                shown.append(index)
        while len(self.text_items) < len(shown):
            extra = OutlinedText()
            extra.setZValue(TEXT_Z)
            self.scene.addItem(extra)
            self.text_items.append(extra)
        for n, widget in enumerate(self.text_items):
            if n >= len(shown):
                widget.setVisible(False)
                continue
            data = self.tracks["texts"][shown[n]]
            place_text(widget, rect, data, seconds)
            widget.setZValue(TEXT_Z + shown[n] * 0.001)  # 後加的疊在上面（跟燒錄的 Layer 一樣）
        self.texts_shown = shown

    def _on_position_choice(self):
        """
        位置選單選了預設位置：照它擺。「自訂位置」只是顯示（在預覽上拖出來的），選它不改。
        E-13g2：位置有關鍵影格時，選預設位置＝不要會動的位置了，一起拿掉位置的關鍵影格。
        """
        key = self.position_combo.currentData()
        if key != "custom":
            index = self.selected_overlay()
            keys = dict(self.tracks["overlays"][index].get("keys") or {}) if index >= 0 else {}
            if keys.pop("x", None) is not None or keys.pop("y", None) is not None:
                keys.pop("y", None)
                self.set_track_props(rect=assemble_mod.position_rect(key), keys=keys or None)
            else:
                self.set_track_props(rect=assemble_mod.position_rect(key))

    # ---- 關鍵影格（E-13g2 疊加、E-13g3 音樂）----
    KEY_GROUPS = {"position": ("x", "y"), "opacity": ("opacity",), "size": ("scale",), "volume": ("volume",)}
    KEY_NAMES = {"position": "位置", "opacity": "不透明度", "size": "大小", "volume": "音量"}

    def _keyed_selection(self):
        """選的是能打關鍵影格的素材（疊加、音樂）：(軌, 第幾段)；不是回傳 (None, -1)。"""
        selected = self.timeline.track_selected
        if selected and selected[0] in ("overlays", "music") and 0 <= selected[1] < len(self.tracks[selected[0]]):
            return selected[0], selected[1]
        return None, -1

    def _local_time(self, kind, index):
        """播放頭在這段素材裡的第幾秒（夾在 0～這段的長度）。"""
        item = self.tracks[kind][index]
        start, end = assemble_mod.item_span(kind, item, self.media_duration())
        local = self.player.position() / 1000.0 - start
        return round(min(max(local, 0.0), max(end - start, 0.0)), 3)

    def _overlay_local_time(self, index):
        return self._local_time("overlays", index)

    def _overlay_opacity_now(self, index):
        return assemble_mod.overlay_opacity_at(self.tracks["overlays"][index], self._overlay_local_time(index))

    def _music_volume_now(self, index):
        return assemble_mod.music_volume_at(self.tracks["music"][index], self._local_time("music", index))

    def _set_keys(self, keys, merge=None):
        """寫回選取那段的 keys（空的拿掉這個欄位）。merge：同一串調整併成一筆復原的鍵。"""
        keys = {k: v for k, v in keys.items() if v}
        if merge:
            return self._set_track_props_merged(merge, keys=keys or None)
        return self.set_track_props(keys=keys or None)

    def toggle_key(self, group):
        """
        〔◆ 位置〕〔◆ 不透明度〕〔◆ 音量〕：播放頭這一刻已經有那一組的關鍵影格＝拿掉；沒有＝用這一刻的值打一個。
        播放頭不在這段素材裡不打（狀態列講）。回傳有沒有改。
        """
        kind, index = self._keyed_selection()
        if index < 0:
            return False
        item = self.tracks[kind][index]
        start, end = assemble_mod.item_span(kind, item, self.media_duration())
        now = self.player.position() / 1000.0
        if not start - 1e-3 <= now <= end + 1e-3:
            self._status("播放頭要在這段素材裡面才能打關鍵影格", 5000)
            self._refresh_key_bar()
            return False
        local = self._local_time(kind, index)
        keys = {k: [dict(i) for i in v] for k, v in assemble_mod.track_keys_safe(kind, item).items()}
        props = self.KEY_GROUPS[group]
        here = all(any(abs(k["t"] - local) < keyframes_mod.NEAR for k in keys.get(p, [])) for p in props)
        name = self.KEY_NAMES[group]
        if here:
            for prop in props:
                keys[prop] = keyframes_mod.remove_key(keys.get(prop, []), local)
            note = f"拿掉了 {now:.2f} 秒的{name}關鍵影格"
        else:
            if kind == "overlays":
                base = dict(item, keys={k: v for k, v in (item.get("keys") or {}).items() if k != "scale"})
                rect = assemble_mod.overlay_rect_at(base, now, self.media_duration())  # 沒放大縮小的框（位置）
                scale = assemble_mod.overlay_keys_safe(item).get("scale")
                values = {"x": rect[0], "y": rect[1], "opacity": self._overlay_opacity_now(index),
                          "scale": keyframes_mod.value_at(scale, local) if scale else 1.0}
            else:
                values = {"volume": self._music_volume_now(index)}
            for prop in props:
                keys[prop] = keyframes_mod.set_key(keys.get(prop, []), local, values[prop], prop)
            note = f"在 {now:.2f} 秒打了{name}的關鍵影格"
        if not self._set_keys(keys):
            self._refresh_key_bar()
            return False
        self._status(note + "（Ctrl+Z 復原）", 5000)
        return True

    def jump_key(self, direction):
        """◀ ▶：播放頭跳到上一個／下一個關鍵影格。回傳跳到的秒數（沒有就 None）。"""
        kind, index = self._keyed_selection()
        if index < 0:
            return None
        item = self.tracks[kind][index]
        start = assemble_mod.item_span(kind, item, self.media_duration())[0]
        local = self.player.position() / 1000.0 - start
        times = sorted({k["t"] for v in assemble_mod.track_keys_safe(kind, item).values() for k in v})
        if direction > 0:
            target = next((t for t in times if t > local + 0.005), None)
        else:
            target = next((t for t in reversed(times) if t < local - 0.005), None)
        if target is None:
            return None
        ms = int(round((start + target) * 1000))
        self.player.setPosition(ms)
        self.timeline.set_position(ms)
        self.refresh_overlays(ms)
        return start + target

    def set_key_ease(self, on):
        """〔緩入緩出〕：播放頭這一刻的關鍵影格（每一組都改）到下一個用緩入緩出。回傳有沒有改。"""
        kind, index = self._keyed_selection()
        if index < 0:
            return False
        local = self._local_time(kind, index)
        keys = assemble_mod.track_keys_safe(kind, self.tracks[kind][index])
        new, hit = {}, False
        for prop, items in keys.items():
            new[prop] = []
            for k in items:
                if abs(k["t"] - local) < keyframes_mod.NEAR:
                    k = dict(k, ease="ease" if on else "linear")
                    hit = True
                new[prop].append(dict(k))
        if not hit:
            self._refresh_key_bar()
            return False
        return self._set_keys(new)

    def clear_keys(self):
        """〔全部拿掉〕。回傳有沒有改。"""
        if self._keyed_selection()[1] < 0:
            return False
        return self.set_track_props(keys=None)

    # E-13g2 的名字（疊加用；跟上面同一套）
    toggle_overlay_key = toggle_key
    jump_overlay_key = jump_key
    set_overlay_key_ease = set_key_ease
    clear_overlay_keys = clear_keys

    def _key_spin(self, prop, value, fallback):
        """數字框改值：那個值有關鍵影格時改的是播放頭這一刻的（打或改那一個）；不然照 fallback 改固定的。"""
        kind, index = self._keyed_selection()
        keys = assemble_mod.track_keys_safe(kind, self.tracks[kind][index]) if index >= 0 else {}
        if keys.get(prop):
            new = {k: [dict(i) for i in v] for k, v in keys.items()}
            new[prop] = keyframes_mod.set_key(keys[prop], self._local_time(kind, index), value, prop)
            self._set_keys(new, merge=prop + "_key")
            return
        fallback()

    def _on_opacity_spin(self, percent):
        """不透明度框：有不透明度關鍵影格時改的是播放頭這一刻的，不然改固定的。"""
        self._key_spin("opacity", percent / 100.0,
                       lambda: self._set_track_props_merged("opacity", **_opacity_change(percent)))

    def _on_volume_spin(self, percent):
        """音量框（音樂）：有音量關鍵影格時改的是播放頭這一刻的（E-13g3），不然改固定的。"""
        self._key_spin("volume", percent / 100.0,
                       lambda: self._set_track_props_merged("volume", volume=round(percent / 100.0, 2)))

    def _refresh_key_bar(self):
        """關鍵影格那一塊（疊加或音樂，看選了哪一種）：這一刻有沒有（◆ 按下去的樣子）、能不能跳、說明。"""
        if not hasattr(self, "music_keys_box"):
            return
        kind, index = self._keyed_selection()
        if index < 0:
            return
        bar = self.overlay_keys_box if kind == "overlays" else self.music_keys_box
        keys = assemble_mod.track_keys_safe(kind, self.tracks[kind][index])
        local = self._local_time(kind, index)
        times = sorted({k["t"] for v in keys.values() for k in v})
        at_here = [k for v in keys.values() for k in v if abs(k["t"] - local) < keyframes_mod.NEAR]
        for group, btn in bar.buttons.items():
            btn.blockSignals(True)
            btn.setChecked(all(any(abs(k["t"] - local) < keyframes_mod.NEAR for k in keys.get(p, []))
                               for p in self.KEY_GROUPS[group]))
            btn.blockSignals(False)
        bar.prev_btn.setEnabled(any(t < local - 0.005 for t in times))
        bar.next_btn.setEnabled(any(t > local + 0.005 for t in times))
        bar.ease_box.blockSignals(True)
        bar.ease_box.setChecked(bool(at_here) and all(k["ease"] == "ease" for k in at_here))
        bar.ease_box.blockSignals(False)
        bar.ease_box.setEnabled(bool(at_here) and bar.isEnabled())
        bar.clear_btn.setEnabled(bool(keys))
        parts = [keyframes_mod.describe(keys[p], p) for p in ("x", "opacity", "scale", "volume") if keys.get(p)]
        bar.label.setText("、".join(parts).replace("左右位置", "位置") if parts
                          else "還沒有關鍵影格：移到想要的時間按〔◆〕打一個")

    # ---- 主片縮放（E-13g4b2）----
    def set_main_keys(self, keys, force=False):
        """
        換主片的關鍵影格（{"zoom": [...]}，時間是原檔的第幾秒）：預覽、框、時間軸小菱形跟著變。沒開影片、輸出中、
        不合理就不改（force：換片子、開專案時）。跟畫面特效一樣不進復原。回傳之後的關鍵影格。
        """
        if not force and (not self.media_path or self.exporter.busy or self.track_exporter.busy):
            return copy.deepcopy(self.main_keys)
        try:
            wanted = assemble_mod.main_keys({"keys": keys})
        except (keyframes_mod.KeyframeError, TypeError, ValueError) as exc:
            self._show_track_error(f"主片的關鍵影格不對：{exc}")
            return copy.deepcopy(self.main_keys)
        if wanted != self.main_keys:
            self.main_keys = wanted
            self._apply_main_zoom()
            self.timeline.set_main_key_times(sorted({k["t"] for v in wanted.values() for k in v}))
            self._update_export_button()
            if hasattr(self, "track_label"):
                self.refresh_tracks()
        self._sync_main_zoom()
        return copy.deepcopy(self.main_keys)

    def move_main_key(self, t, new_t):
        """
        E-13g6：時間軸上把 t 秒（原檔）的縮放關鍵影格拖到 new_t（夾在片長裡、撞到別的蓋掉那一個）。跟其他主片縮放的修改
        一樣不進復原。沒開影片、輸出中不改（時間軸放開時已經把小菱形放回原處）。回傳之後的關鍵影格。
        """
        zoom = self.main_keys.get("zoom") or []
        moved = keyframes_mod.move_key(zoom, t, new_t, "zoom", self.media_duration() or None)
        return self.set_main_keys(dict(self.main_keys, zoom=moved) if moved else
                                  {k: v for k, v in self.main_keys.items() if k != "zoom"})

    def _main_seconds(self, seconds=None):
        seconds = self.player.position() / 1000.0 if seconds is None else seconds
        return round(min(max(seconds, 0.0), self.media_duration()), 3)

    def main_zoom_now(self, seconds=None):
        """主片此刻的縮放倍數（沒有關鍵影格＝1）。"""
        return assemble_mod.main_zoom_at({"keys": self.main_keys}, self._main_seconds(seconds))

    def _apply_main_zoom(self, seconds=None):
        """預覽：影片那一項在原本的變換上，再以畫面中心放大（外面那一層框照樣只露出畫面，同輸出的裁回畫布）。"""
        if self._video_base is None:
            return
        transform, frame = self._video_base
        ax, ay = assemble_mod.ZOOM_ANCHOR_POINTS[self.main_zoom_anchor]  # E-13g7：往哪裡放大（那一點不動）
        center = QPointF(frame.x() + ax * frame.width(), frame.y() + ay * frame.height())
        z = self.main_zoom_now(seconds) if self.main_keys else 1.0
        if z != 1.0:
            transform = transform * QTransform().translate(center.x(), center.y()).scale(z, z).translate(
                -center.x(), -center.y())
        self.video_item.setTransform(transform)
        self.preview_zoom = z  # 測試用

    def _sync_main_zoom(self, seconds=None):
        """縮放框照此刻的倍數、〔◆ 縮放〕那一塊照此刻有沒有關鍵影格（能不能改跟畫面調整一樣）。"""
        if not hasattr(self, "main_keys_box"):
            return
        ready = bool(self.media_path) and not self.exporter.busy and not self.track_exporter.busy
        self.main_zoom_spin.setEnabled(ready)
        self.aspect_combo.setEnabled(ready)
        self.zoom_anchor_combo.setEnabled(ready)
        self.main_keys_box.setEnabled(ready)
        value = int(round(self.main_zoom_now(seconds) * 100))
        if self.main_zoom_spin.value() != value:
            self.main_zoom_spin.blockSignals(True)
            self.main_zoom_spin.setValue(value)
            self.main_zoom_spin.blockSignals(False)
        bar, keys = self.main_keys_box, self.main_keys.get("zoom", [])
        now = self._main_seconds(seconds)
        here = [k for k in keys if abs(k["t"] - now) < keyframes_mod.NEAR]
        btn = bar.buttons["zoom"]
        btn.blockSignals(True)
        btn.setChecked(bool(here))
        btn.blockSignals(False)
        bar.prev_btn.setEnabled(ready and any(k["t"] < now - 0.005 for k in keys))
        bar.next_btn.setEnabled(ready and any(k["t"] > now + 0.005 for k in keys))
        bar.ease_box.blockSignals(True)
        bar.ease_box.setChecked(bool(here) and all(k["ease"] == "ease" for k in here))
        bar.ease_box.blockSignals(False)
        bar.ease_box.setEnabled(ready and bool(here))
        bar.clear_btn.setEnabled(ready and bool(keys))
        bar.label.setText(keyframes_mod.describe(keys, "zoom") if keys
                          else "還沒有關鍵影格：移到想要的時間按〔◆ 縮放〕打一個，或直接改縮放")

    def toggle_main_key(self):
        """〔◆ 縮放〕：這一刻有就拿掉，沒有就用這一刻的倍數打一個。回傳有沒有改。"""
        if not self.media_path:
            return False
        now = self._main_seconds()
        keys = self.main_keys.get("zoom", [])
        if any(abs(k["t"] - now) < keyframes_mod.NEAR for k in keys):
            new, note = keyframes_mod.remove_key(keys, now), f"拿掉了 {now:.2f} 秒的縮放關鍵影格"
        else:
            new = keyframes_mod.set_key(keys, now, self.main_zoom_now(), "zoom")
            note = f"在 {now:.2f} 秒打了縮放的關鍵影格"
        before = self.main_keys
        if self.set_main_keys({"zoom": new} if new else {}) == before:
            return False
        self._status(note, 5000)
        return True

    def _on_main_zoom_spin(self, percent):
        """縮放框：改的是播放頭這一刻的倍數（這一刻沒有關鍵影格就打一個）。"""
        keys = self.main_keys.get("zoom", [])
        self.set_main_keys({"zoom": keyframes_mod.set_key(keys, self._main_seconds(), percent / 100.0, "zoom")})

    def jump_main_key(self, direction):
        """◀ ▶：跳到上一個／下一個縮放關鍵影格。回傳跳到的秒數（沒有就 None）。"""
        now = self.player.position() / 1000.0
        times = sorted(k["t"] for k in self.main_keys.get("zoom", []))
        if direction > 0:
            target = next((t for t in times if t > now + 0.005), None)
        else:
            target = next((t for t in reversed(times) if t < now - 0.005), None)
        if target is None:
            return None
        ms = int(round(target * 1000))
        self.player.setPosition(ms)
        self.timeline.set_position(ms)
        self.refresh_overlays(ms)
        return target

    def set_main_key_ease(self, on):
        """〔緩入緩出〕：這一刻的縮放關鍵影格到下一個用緩入緩出。回傳有沒有改。"""
        now = self._main_seconds()
        keys = [dict(k, ease="ease" if on else "linear") if abs(k["t"] - now) < keyframes_mod.NEAR else dict(k)
                for k in self.main_keys.get("zoom", [])]
        if keys == self.main_keys.get("zoom", []):
            self._sync_main_zoom()
            return False
        self.set_main_keys({"zoom": keys})
        return True

    def selected_overlay(self):
        """選了第幾段疊加畫面（沒選、選的是音樂回傳 -1）。"""
        selected = self.timeline.track_selected
        if selected and selected[0] == "overlays" and 0 <= selected[1] < len(self.tracks["overlays"]):
            return selected[1]
        return -1

    def _sync_overlay_handles(self, seconds=None):
        """選了的疊加畫面此刻在預覽上看得到才畫框與把手（E-11k2）；輸出中、關掉預覽畫面素材時不畫。"""
        index = self.selected_overlay()
        if seconds is None:
            seconds = self.player.position() / 1000.0
        show = (index >= 0 and self.preview_box.isChecked() and not self.track_exporter.busy
                and "overlays" not in self.tracks_off and "overlays" not in self.tracks_locked
                and any(i == index for i, _src in assemble_mod.overlays_at(self.tracks["overlays"], seconds,
                                                                             self.media_duration())))
        self.overlay_handles.set_geometry(self._frame_rect())
        self.overlay_handles.set_rect(assemble_mod.overlay_rect_at(self.tracks["overlays"][index], seconds,
                                                                   self.media_duration()) if show else None)

    def _on_overlay_dragging(self, rect):
        """拖到一半：預覽的疊加畫面先照新的位置畫（還沒寫回，復原也還沒記）。"""
        index = self.selected_overlay()
        self._overlay_drag = (index, list(rect)) if index >= 0 else None
        self.refresh_overlays()

    def _on_overlay_rect(self, rect):
        """
        放開：寫回那段素材的 rect（同一疊復原、輸出照新的位置）。E-13g2：位置有關鍵影格時，拖的是播放頭
        這一刻的位置——在這一刻打（或改）x／y 的關鍵影格。E-13g4a：大小有關鍵影格時，拉角＝在這一刻打大小的
        關鍵影格（框本來的大小不變，以中心放大縮小）。
        """
        self._overlay_drag = None
        raw = [float(v) for v in rect]  # 放大的框可以超出畫面：算大小與中心用沒夾過的
        rect = overlaydrag.clean(rect)
        index = self.selected_overlay()
        item = self.tracks["overlays"][index] if index >= 0 else {}
        keys = assemble_mod.overlay_keys_safe(item)
        if not any(keys.get(p) for p in ("x", "y", "scale")):
            if self.set_track_props(rect=rect):
                self._status(overlaydrag.describe(rect) + "（Ctrl+Z 復原）", 5000)
            else:
                self.refresh_overlays()
            return
        local = self._overlay_local_time(index)
        base = list(item.get("rect") or [0.0, 0.0, 1.0, 1.0])
        new = {k: [dict(i) for i in v] for k, v in keys.items()}
        what = []
        if keys.get("scale"):
            scale = raw[2] / base[2] if base[2] > 0 else 1.0
            new["scale"] = keyframes_mod.set_key(keys["scale"], local, scale, "scale")
            w, h = base[2], base[3]
            x, y = raw[0] + raw[2] / 2 - w / 2, raw[1] + raw[3] / 2 - h / 2  # 中心不變
            what.append("大小")
        else:
            w, h = rect[2], rect[3]
            x, y = rect[0], rect[1]
        x = round(min(max(x, 0.0), 1.0 - w), 4)
        y = round(min(max(y, 0.0), 1.0 - h), 4)
        if keys.get("x") or keys.get("y"):
            for prop, value in (("x", x), ("y", y)):
                new[prop] = keyframes_mod.set_key(keys.get(prop, []), local, value, prop)
            rect = [min(base[0], round(1.0 - w, 4)), min(base[1], round(1.0 - h, 4)), w, h]
            what.insert(0, "位置")
        else:
            rect = [x, y, w, h]
        if self.set_track_props(rect=rect, keys=new):
            self._status(f"在 {self.player.position() / 1000.0:.2f} 秒打了{'、'.join(what)}的關鍵影格（Ctrl+Z 復原）", 5000)
        else:
            self.refresh_overlays()

    def set_track_props(self, **changes):
        """
        改選取的那段素材的屬性（volume／loop／duck／rect／audio／opacity／fade_in／fade_out；給 None＝拿掉）。回傳是否改了；沒選取、
        輸出中、或改了會不合理（normalize 不收）就不改。
        """
        selected = self.timeline.track_selected
        if not selected or self.track_exporter.busy or self._locked(selected[0]):
            return False
        kind, index = selected
        if not 0 <= index < len(self.tracks.get(kind, ())):
            return False
        item = dict(self.tracks[kind][index], **changes)
        for key in [k for k, v in changes.items() if v is None]:
            item.pop(key)  # None＝拿掉這個屬性（回到預設，例如不透明度 100%）
        try:
            assemble_mod.normalize({"main": [{"path": self.media_path or "x", "out": self.media_duration()}],
                                    kind: [item]})
        except assemble_mod.AssembleError as exc:
            self._show_track_error(str(exc))
            self._show_track_props()
            return False
        if item == self.tracks[kind][index]:
            return False
        self.tracks[kind][index] = item
        self.refresh_tracks()
        return True

    def _set_track_props_merged(self, field, **changes):
        """數字框改素材屬性：同一段素材、同一個欄位的連續調整併成一筆復原（E-8b）。"""
        selected = self.timeline.track_selected
        self._merge_key = (field,) + tuple(selected) if selected else None
        try:
            return self.set_track_props(**changes)
        finally:
            self._merge_key = None

    def _on_track_changed(self, kind, index, item):
        """時間軸上修了頭尾：照新的 dict 改（輸出中、鎖住的軌不改，放回原樣）。"""
        if 0 <= index < len(self.tracks.get(kind, ())) and not self.track_exporter.busy and not self._locked(kind):
            self.tracks[kind][index] = dict(item)
        self.refresh_tracks()

    def add_track(self, kind, path=None, at=None, span=None):
        """
        在播放頭的位置（或 at 秒）加一段素材（kind："overlays"／"music"）。path 省略時先問要哪個檔。
        span＝(開始, 結束)：只用素材的這一段（來源監看標的入出點，E-10f）；省略＝整段。
        回傳是否加成功；讀不出來（沒有畫面的檔放畫面軌、沒有聲音的檔放音樂軌、量不到
        長度）就說清楚、不加。
        """
        if kind not in assemble_mod.TRACK_KINDS:
            raise ValueError(f"不認得的軌：{kind!r}")
        if kind in self.tracks_locked:  # E-12j：鎖住的軌不加新的
            name = timeline_mod.TRACK_NAMES[kind]
            self._show_track_error(f"{name}軌鎖住了，沒有加進去。先在時間軸左邊按{name}那一列的鎖頭打開。")
            return False
        total = self.media_duration()
        if not self.media_path or total <= 0 or self.track_exporter.busy:
            return False
        if path is None:
            path = self._ask_track_file(kind)
            if not path:
                return False
        path = os.path.abspath(path)
        at = self.player.position() / 1000.0 if at is None else float(at)
        if not os.path.isfile(path):
            self._show_track_error(f"找不到 {os.path.basename(path)}")
            return False
        try:
            info = assemble_mod.probe_media(path)
            if kind == "overlays" and not info["video"]:
                raise assemble_mod.AssembleError(f"{os.path.basename(path)} 沒有畫面，不能放畫面軌")
            if kind == "music" and not info["audio"]:
                raise assemble_mod.AssembleError(f"{os.path.basename(path)} 沒有聲音，不能放音樂軌")
            seconds = assemble_mod.probe_seconds(path)
            make = assemble_mod.new_overlay if kind == "overlays" else assemble_mod.new_music
            item = mediabin.trim_item(make(path, at, total, seconds), span)
        except (assemble_mod.AssembleError, OSError) as exc:
            self._show_track_error(str(exc))
            return False
        self.tracks[kind].append(item)
        self.refresh_tracks()
        self.timeline.select_track_item(kind, len(self.tracks[kind]) - 1, seek=False)
        return True

    def main_rebuilding(self):
        """主片正在重新輸出（接片、來源監看的插入）：同時只能做一件。"""
        return any(w.busy for w in self.main_rebuilders)

    def append_clips(self, paths):
        """
        〔接到主片後面〕（E-11d1）：影片整支依序接在主片後面，在背景輸出一支新的主片（原本的不動，放旁邊叫
        「片名_接片1.mp4」）；好了以後主片換成新檔，每一支是畫面軌上獨立的一段。回傳是否開始。
        """
        if not self.media_path or self.media_duration() <= 0:
            self._show_track_error("先開啟影片（主片），再把影片接在後面")
            return False
        if self.main_rebuilding() or self.exporter.busy or self.track_exporter.busy:
            self._show_track_error("正在輸出，等這一件做完再接")
            return False
        clips, skipped = [], []
        for path in paths:
            if mediabin.kind_of(path) != "video":
                skipped.append(os.path.basename(path))
                continue
            try:
                if not assemble_mod.probe_media(path)["video"]:
                    raise assemble_mod.AssembleError(f"{os.path.basename(path)} 沒有畫面，不能接在主片後面")
                clips.append((os.path.abspath(path), float(assemble_mod.probe_seconds(path) or 0.0)))
            except (assemble_mod.AssembleError, OSError) as exc:
                self._show_track_error(str(exc))
                return False
        if not clips:
            self._show_track_error("主片後面只能接影片" + (f"（{'、'.join(skipped)} 不是影片）" if skipped else ""))
            return False
        try:
            timeline, steps = insertclip.append_timeline(self.media_path, self.media_duration(), clips)
        except ValueError as exc:
            self._show_track_error(str(exc))
            return False
        output = insertclip.insert_output_path(self.media_path, tag=insertclip.APPEND_TAG)
        self._pending_append = (steps, output, skipped)
        # E-11d3：主片跟每一支的串流規格都一樣（同一台機器、同一個設定拍的）就直接接，不重新壓縮
        sources = [self.media_path] + [path for path, _seconds in clips]
        same, _why = concatcopy.compatible(concatcopy.signature(path) for path in sources)
        total = self.media_duration() + sum(seconds for _path, seconds in clips)
        self.appender.start(timeline, output, copy_paths=sources if same else None, expected=total)
        self.track_label.setText("正在接片…0%")
        return True

    def _on_appended(self, output):
        steps, _out, skipped = self._pending_append
        self._pending_append = None
        state = insertclip.append_state(self.project_state(), steps, output)
        try:
            state = project_mod.normalize_state(state)
        except project_mod.ProjectError as exc:
            self._show_track_error(f"接片後的專案整理不起來：{exc}")
            return
        saved, path = self._saved_project, self.project_path
        self.apply_project(state)
        self._saved_project, self.project_path = saved, path  # 還是同一個專案：跟上次存的比，算有變更
        self._refresh_info()
        self.last_append = output
        how = "，直接接、沒有重新壓縮" if self.appender.last_mode == "copy" else ""
        note = (f"接了 {len(steps)} 支（{sum(length for _at, length in steps):.1f} 秒{how}）到主片後面；"
                f"新主片是 {os.path.basename(output)}（原本的主片沒動）")
        if skipped:
            note += f"。{'、'.join(skipped)} 不是影片，沒接"
        self.last_append_note = note
        self.track_label.setText("")  # 「正在接片…」收掉；結果寫在狀態列（換主片後素材軌那一行會重寫）
        bar = self.window().statusBar() if hasattr(self.window(), "statusBar") else None
        if bar is not None:
            bar.showMessage(note, 10000)

    def _on_append_failed(self, message):
        self._pending_append = None
        self.track_label.setText("")
        self._show_track_error(f"接片失敗：{message}")

    def apply_insert(self, new_media, at, length):
        """
        來源監看〔插入〕輸出好新主片之後（E-10f2）：整條專案狀態在 at 之後往後推 length 秒、主片換成新檔
        （`subtitle/insertclip.shift_state`），照專案還原。專案檔路徑照舊（存的時候存成新的樣子）。
        回傳清掉幾筆自動剪點的微調（推不動的）；還原失敗回傳 None。
        """
        state, dropped = insertclip.shift_state(self.project_state(), at, length, new_media)
        try:
            state = project_mod.normalize_state(state)
        except project_mod.ProjectError as exc:
            self._show_track_error(f"插入後的專案整理不起來：{exc}")
            return None
        saved, path = self._saved_project, self.project_path
        self.apply_project(state)
        self._saved_project, self.project_path = saved, path  # 還是同一個專案：跟上次存的比，算有變更
        self._refresh_info()
        return dropped

    def drop_files(self, paths, row, seconds):
        """
        把檔案放上素材軌（素材庫拖到時間軸、〔加到播放頭〕；剪輯器版面 E-4）：照落在哪一列與種類決定放哪一軌
        （`subtitle.mediabin.track_for`），每一軌各自從 seconds 開始、一個接一個。不收的種類略過，讀不出來的照 add_track 講。
        回傳放了幾個；沒開影片、輸出中放不了，講一聲。
        """
        if not self.media_path or self.media_duration() <= 0:
            self._show_track_error("先開啟影片（主片），再把素材放上時間軸")
            return 0
        if self.track_exporter.busy:
            self._show_track_error("正在輸出多軌，素材先不放")
            return 0
        cursor, placed, refused, to_main = {}, 0, [], []  # 每一軌各自從 seconds 開始、一個接一個
        for path in paths:
            track = mediabin.track_for(row, mediabin.kind_of(path))
            if track is None:
                refused.append(path)
                continue
            if track == "main":  # E-11d2：影片拖到畫面列＝接在主片後面（全部收好一次接）
                to_main.append(path)
                continue
            if self.add_track(track, path, at=cursor.get(track, float(seconds))):
                placed += 1
                cursor[track] = self.timeline.track_span(track, len(self.tracks[track]) - 1)[1]
        if refused:
            self.refresh_tracks(mediabin.refused_note(row, refused))
        if to_main and self.append_clips(to_main):
            placed += len(to_main)
        return placed

    def remove_track(self, kind, index):
        if self.track_exporter.busy or not 0 <= index < len(self.tracks.get(kind, ())) or self._locked(kind):
            return False
        del self.tracks[kind][index]
        target = self.picture_dialog.target if self.picture_dialog is not None else "main"
        if kind == "overlays" and target != "main":
            # 小視窗正在調的那段被刪了：回到調主片；刪的是它前面的：跟著往前一格
            if target[1] == index:
                self._set_picture_target("main")
            elif target[1] > index:
                self._set_picture_target(("overlays", target[1] - 1))
        self.timeline.select_track_item(kind, -1, seek=False)
        self.refresh_tracks()
        return True

    # ---- 素材複製貼上（E-12p，剪映、Premiere 的 Ctrl+C／Ctrl+V）-----------------------------------------
    def copy_selected_track(self):
        """
        複製選取的那段疊加或音樂（只存在程式裡、不碰系統剪貼簿；鎖住的軌也能複製，只是讀）。
        回傳哪一軌；沒選素材拋 ValueError。
        """
        selected = self.timeline.track_selected
        if not selected or not 0 <= selected[1] < len(self.tracks.get(selected[0], ())):
            raise ValueError("沒有選取素材：先點一下疊加或音樂那一列的方塊")
        kind, index = selected
        self.track_clipboard = (kind, copy.deepcopy(self.tracks[kind][index]))
        return kind

    def paste_error(self):
        """現在按貼上會怎樣：貼得上是 ""，貼不上是原因（右鍵選單與狀態列用）。"""
        if self.track_clipboard is None:
            return "還沒有複製素材：選一段疊加或音樂按 Ctrl+C"
        kind, item = self.track_clipboard
        if not self.media_path or self.media_duration() <= 0:
            return "還沒開影片"
        if self.track_exporter.busy:
            return "正在輸出多軌"
        if kind in self.tracks_locked:
            name = timeline_mod.TRACK_NAMES[kind]
            return f"{name}軌鎖住了：先在時間軸左邊按{name}那一列的鎖頭打開"
        if kind != "texts" and not os.path.isfile(item.get("path", "")):
            return f"找不到 {os.path.basename(item.get('path', ''))}"
        if not trackpaste.can_paste(self.player.position() / 1000.0, self.media_duration()):
            return "播放頭太靠近片尾，貼不下"
        return ""

    def paste_track(self):
        """
        把複製的素材貼在播放頭（同一列、同樣設定，超出片尾的截掉；可以復原）。貼完選新的那段。
        回傳 (哪一軌, 第幾段)；貼不了拋 ValueError（講原因）。
        """
        error = self.paste_error()
        if error:
            raise ValueError(error)
        kind, item = self.track_clipboard
        new = trackpaste.paste_item(kind, item, self.player.position() / 1000.0, self.media_duration())
        self.tracks[kind].append(new)
        self.refresh_tracks()
        self.timeline.select_track_item(kind, len(self.tracks[kind]) - 1, seek=False)
        return kind, len(self.tracks[kind]) - 1

    def remove_selected_track(self):
        selected = self.timeline.track_selected
        return self.remove_track(*selected) if selected else False

    def _on_track_moved(self, kind, index, at):
        if 0 <= index < len(self.tracks.get(kind, ())) and not self.track_exporter.busy and not self._locked(kind):
            self.tracks[kind][index]["at"] = assemble_mod.clamp_at(at, self.media_duration())
            self.refresh_tracks()
        else:
            self.refresh_tracks()  # 輸出中不改：拖過去的放回原位

    def _main_clip(self):
        """主軌那一段：整支原檔（播的可能是代理檔），帶上畫面調整。"""
        clip = {"path": self.media_path, "in": 0.0, "out": self.media_duration()}
        if self.main_adjust:
            clip["adjust"] = dict(self.main_adjust)
        if self.main_effects:
            clip["effects"] = [dict(i) for i in self.main_effects]  # E-13e1
        if self.effective_main_volume() != 1.0:
            clip["volume"] = self.effective_main_volume()  # E-12g；靜音時是 0（E-12l）
        if self.main_keys:
            clip["keys"] = copy.deepcopy(self.main_keys)  # E-13g4b2：整支原檔，時間就是原檔的秒數
        if self.main_zoom_anchor != "center":
            clip["zoom_anchor"] = self.main_zoom_anchor  # E-13g7
        return clip

    def _with_main_volume(self, timeline):
        """切片籃一段的時間軸帶上主片音量（E-12g；跟畫面調整一樣套）與畫面特效（E-13e1）。"""
        if self.main_effects:
            for clip in timeline["main"]:
                clip["effects"] = [dict(i) for i in self.main_effects]
        if self.effective_main_volume() != 1.0:
            for clip in timeline["main"]:
                clip["volume"] = self.effective_main_volume()  # 靜音時是 0（E-12l）
        if self.main_keys:  # E-13g4b2：只取這一段那一截的縮放（時間改成從這一段的開頭算）
            for clip in timeline["main"]:
                start = float(clip.get("in", 0.0))
                keys = assemble_mod.clip_keys({"keys": self.main_keys}, start, float(clip.get("out", start)) - start)
                if keys:
                    clip["keys"] = keys
                if self.main_zoom_anchor != "center":
                    clip["zoom_anchor"] = self.main_zoom_anchor  # E-13g7
        return timeline

    def main_changed(self):
        """主片調過畫面或音量（E-12g）：這樣輸出要走多軌（濾鏡、volume），不能直接複製。"""
        return (bool(self.main_adjust or self.main_effects or self.main_keys) or self.effective_main_volume() != 1.0
                or self.aspect != canvasaspect.DEFAULT)  # E-13h2b2：換了畫面比例也要重新合成

    def effective_main_volume(self):
        """輸出與預覽實際用的主片音量（E-12l）：靜音時是 0，不然是主片音量。"""
        return 0.0 if self.main_muted else self.main_volume

    def set_main_muted(self, muted, force=False):
        """
        主片靜音（E-12l；剪映的「關閉原聲」）：輸出不帶主片原聲（畫面照舊）、預覽也靜音；
        主片音量另外記著，打開時回到原本的大小。不記復原（跟軌道的隱藏／靜音一樣），專案標成有變更。
        沒開影片、輸出中就不改（force：換片子、開專案時重設）。回傳之後的狀態。
        """
        muted = bool(muted)
        if not force and (not self.media_path or self.exporter.busy or self.track_exporter.busy):
            muted = self.main_muted
        changed = muted != self.main_muted
        self.main_muted = muted
        self.audio.setVolume(min(self.effective_main_volume(), 1.0))
        btn = self.main_mute_btn
        if btn.isChecked() != muted:
            btn.blockSignals(True)
            btn.setChecked(muted)
            btn.blockSignals(False)
        btn.setToolTip(MAIN_MUTE_TIPS[muted])
        self.timeline.set_main_muted(muted)
        if changed:
            self._update_track_buttons()
            self._update_export_button()
            self._refresh_info()
            if not force:
                self._status("主片靜音：輸出不帶原聲（畫面照舊）" if muted else "主片原聲打開了", 4000)
        return self.main_muted

    def set_main_volume(self, volume, force=False):
        """
        改主片音量（0～MAX_MAIN_VOLUME；E-12g）：預覽立刻照著放（播放器最大 100%，放大只在輸出），框跟著變。
        沒開影片、輸出中就不改（force：換片子、開專案時重設）。回傳之後的音量。
        """
        if not force and (not self.media_path or self.exporter.busy or self.track_exporter.busy):
            self._sync_main_volume()
            return self.main_volume
        volume = round(min(max(float(volume), 0.0), assemble_mod.MAX_MAIN_VOLUME), 2)
        changed = volume != self.main_volume
        self.main_volume = volume
        self.audio.setVolume(min(self.effective_main_volume(), 1.0))  # 靜音中照舊不出聲（E-12l）
        self._sync_main_volume()
        if changed:
            self._update_track_buttons()
            self._update_export_button()
            self._refresh_info()
        return self.main_volume

    def _sync_main_volume(self):
        spin = self.main_volume_spin
        if spin.value() != int(round(self.main_volume * 100)):
            spin.blockSignals(True)
            spin.setValue(int(round(self.main_volume * 100)))
            spin.blockSignals(False)

    def timeline_for_export(self):
        """目前的多軌時間軸（assemble 的格式）：主軌是整支原檔（播的可能是代理檔）。"""
        return assemble_mod.without_tracks({"main": [self._main_clip()],
                                            "overlays": [dict(x) for x in self.tracks["overlays"]],
                                            "music": [dict(x) for x in self.tracks["music"]],
                                            "texts": [dict(x) for x in self.tracks["texts"]],
                                            **({"aspect": self.aspect} if self.aspect != canvasaspect.DEFAULT else {})},
                                           self.tracks_off)  # E-12h：關掉的軌不輸出

    def toggle_track(self, kind):
        """軌道標頭按了眼睛／喇叭（E-12h）：那一軌關掉或打開。"""
        self.set_tracks_off(self.tracks_off ^ {kind})

    def toggle_lock(self, kind):
        """軌道標頭按了鎖頭（E-12j）：那一軌鎖住或打開。"""
        self.set_tracks_locked(self.tracks_locked ^ {kind})

    def set_tracks_locked(self, locked):
        """哪幾軌鎖住（E-12j）：不能拖、修、刪、分割、改屬性、加新的；還是點得到、看得到屬性。"""
        locked = set(locked or ()) & set(assemble_mod.TRACK_KINDS)
        if locked == self.tracks_locked:
            return
        self.tracks_locked = locked
        self.timeline.set_tracks_locked(locked)
        self._show_track_props()  # 屬性面板的框跟著停用／啟用
        self.refresh_overlays()   # 預覽上的拖曳框
        self.track_label.setText(self._track_summary())
        self.track_label.setToolTip(self.track_label.text())
        self._refresh_info()  # 專案有沒有變更

    def _locked(self, kind):
        """這一軌鎖住了（E-12j）：狀態列講怎麼打開，回傳 True。"""
        if kind in self.tracks_locked:
            name = timeline_mod.TRACK_NAMES.get(kind, kind)
            self._status(f"{name}軌鎖住了：先在時間軸左邊按{name}那一列的鎖頭打開", 5000)
            return True
        return False

    def set_tracks_off(self, off):
        """哪幾軌關掉（E-12h）：預覽不疊、輸出不算，素材留著。輸出中不改。"""
        off = set(off or ()) & set(assemble_mod.TRACK_KINDS)
        if off == self.tracks_off or self.track_exporter.busy:
            return
        self.tracks_off = off
        self.timeline.set_tracks_off(off)
        self.music_preview.sync()  # E-33h2：音樂軌靜音時預覽也不放
        # 不走 refresh_tracks：素材本身沒變，不記復原（開專案時也會走這裡）
        self.refresh_overlays()
        self.track_label.setText(self._track_summary())
        self.track_label.setToolTip(self.track_label.text())
        self._refresh_info()  # 專案有沒有變更

    def export_tracks(self, output_path=None, burn=None, whole=False):
        """
        照素材軌合成輸出。output_path 省略時先問要存到哪。回傳是否開始輸出。burn 同 export_cuts；
        whole：沒有素材也沒調畫面也照整支合成（只改了輸出規格時，E-16a2）。
        """
        if self.track_exporter.busy or not self.media_path or not (any(self.tracks.values()) or self.main_changed()
                                                                     or whole):
            return False
        timeline, cues, info = self.timeline_for_export(), self.cues, {"cut_count": 0, "dropped": 0}
        try:
            if self._track_cut_count() or self.is_reordered() or self.split_seams():  # 重排過（E-10e2）：多軌也照新順序
                plan = cutmarks.export_plan(self.cut_plan["marks"] if self.cut_plan else [], self.media_duration(),
                                            self.cues, self.segment_order, self.main_splits,
                                            seam_splits=self.split_seams())
                keep = assemble_mod.usable_keep(plan["keep"])
                transition = self.seam_transition()
                seams = assemble_mod.seam_durations(timeline, keep, transition)
                timeline = assemble_mod.apply_cuts(timeline, keep, transition)
                cues, dropped = assemble_mod.cut_cues(self.cues, keep, seams)
                info = {"cut_count": plan["cut_count"], "dropped": dropped}
            assemble_mod.normalize(timeline)
        except ValueError as exc:  # AssembleError 也是 ValueError
            self._show_track_error(str(exc))
            return False
        if output_path is None:
            root, _ext = os.path.splitext(self.media_path)
            output_path = self._ask_assemble_path(root + "_多軌" + outputspec.extension(self.output_spec()))
            if not output_path:
                return False
        self.autosave_now()  # 同照剪點輸出
        self.track_label.setText(f"正在輸出 {os.path.basename(output_path)}…")
        self.track_exporter.start(timeline, output_path, cues, dict(self._config), info, self._burn_for(burn),
                                  self.output_spec())
        self._update_track_buttons()
        return True

    def _ask_track_file(self, kind):
        if kind == "overlays":
            title, filters = "加入畫面", "影片或圖片 (*.mp4 *.mov *.mkv *.avi *.webm *.m4v " \
                + " ".join("*" + e for e in assemble_mod.IMAGE_EXTS) + ");;所有檔案 (*)"
        else:
            title, filters = "加入音樂", "聲音或影片 (*.mp3 *.wav *.m4a *.aac *.flac *.ogg *.opus " \
                "*.mp4 *.mov *.mkv);;所有檔案 (*)"
        path, _ = QFileDialog.getOpenFileName(self, title, os.path.dirname(self.media_path or ""), filters)
        return path

    def _ask_assemble_path(self, suggested):
        spec = self.output_spec()
        path, _ = QFileDialog.getSaveFileName(self, "輸出多軌", suggested, outputspec.file_filter(spec))
        return outputspec.with_extension(path, spec) if path else path  # E-22a：副檔名跟檔案類型一致

    def _show_track_error(self, message):
        QMessageBox.warning(self, "素材軌", message)

    def _on_assemble_progress(self, ratio, _message):
        self.track_label.setText(f"正在輸出多軌…{int(round(ratio * 100))}%")

    def _on_assemble_done(self, result):
        self.last_assemble = result
        note = f"已輸出 {os.path.basename(result['output'])}"
        if result.get("cut_count"):
            note += f"（剪掉 {result['cut_count']} 處）"
        if result["subtitles"]:
            note += ("，字幕燒進畫面＋" if result.get("burned") else "＋") + os.path.basename(result['subtitles'])
            if result.get("dropped"):
                note += f"（{result['dropped']} 句整句被剪掉）"
        self.refresh_tracks(note)
        self.track_label.setToolTip(result["output"])  # E-16b
        self._set_last_output(result["output"], "剛輸出")

    def _on_assemble_failed(self, message):
        self.refresh_tracks()
        self._show_track_error(f"沒有輸出成功：{message}")

    def reset_cut_marks(self):
        """清掉目前這種來源的剪點微調（停用、調過的範圍），回到自動算出來的樣子。"""
        source = self.cut_combo.currentData()
        if source:
            prefix = f"{source}:"
            self.cut_overrides = {k: v for k, v in self.cut_overrides.items()
                                  if not k.startswith(prefix)}
        self.refresh_cut_marks()

    def _cut_override(self, index):
        if self.cut_plan is None or not 0 <= index < len(self.cut_plan["marks"]):
            return None
        return self.cut_overrides.setdefault(self.cut_plan["marks"][index]["key"], {})

    def _on_cut_toggled(self, index, enabled):
        change = self._cut_override(index)
        if change is not None:
            change["enabled"] = bool(enabled)
            self.refresh_cut_marks()

    # ---- 人工剪掉一段（E-10a）：I／O 標入出點、X 剪掉、Shift+X 恢復 -------------

    def set_mark_in(self, seconds=None):
        """I：在播放頭（或 seconds）標入點；出點在它前面就拿掉（範圍要從入點往後）。"""
        if not self.media_path:
            return
        self.mark_in = self._mark_time(seconds)
        if self.mark_out is not None and self.mark_out <= self.mark_in:
            self.mark_out = None
        self._refresh_in_out()

    def set_mark_out(self, seconds=None):
        """O：在播放頭（或 seconds）標出點；入點在它後面就拿掉。"""
        if not self.media_path:
            return
        self.mark_out = self._mark_time(seconds)
        if self.mark_in is not None and self.mark_in >= self.mark_out:
            self.mark_in = None
        self._refresh_in_out()

    def clear_in_out(self):
        """清掉入點與出點。"""
        self.mark_in = self.mark_out = None
        self._refresh_in_out()

    def _mark_time(self, seconds):
        t = self.player.position() / 1000.0 if seconds is None else float(seconds)
        duration = self.media_duration()
        return round(min(max(t, 0.0), duration) if duration else max(t, 0.0), 3)

    def _refresh_in_out(self):
        self.timeline.set_in_out(self.mark_in, self.mark_out)
        self.inOutChanged.emit()

    def marked_range(self):
        """
        X 要剪的範圍 (開始, 結束)：入出點都標了就是那一段；只標入點＝入點到播放頭；
        只標出點＝播放頭到出點；都沒標回傳 None。
        """
        if self.mark_in is None and self.mark_out is None:
            return None
        now = self._mark_time(None)
        start = now if self.mark_in is None else self.mark_in
        end = now if self.mark_out is None else self.mark_out
        return tuple(sorted((start, end)))

    def cut_marked_range(self):
        """X：把入出點之間剪掉（加一段手動剪點，可以復原），自動打開「預覽剪後」。回傳有沒有剪。"""
        if not self.media_path:
            return False
        span = self.marked_range()
        if span is None:
            self.cut_label.setText("先用 I、O 在播放頭標入點與出點，再按 X 剪掉那一段")
            return False
        try:
            new = cutmarks.add_manual_cut(self.manual_cuts, span[0], span[1], self.media_duration() or None)
        except ValueError as exc:
            self.cut_label.setText(str(exc))
            return False
        self.clear_in_out()
        self._set_manual_cuts(new)
        self.preview_cut_box.setChecked(True)  # 剪了就要聽得到剪完的樣子：播放跳過剪掉的地方
        return True

    def restore_marked_range(self):
        """Shift+X：入出點之間如果有手動剪點，那一段恢復保留（可以復原）。回傳有沒有改。"""
        span = self.marked_range()
        if span is None:
            self.cut_label.setText("先用 I、O 標出要恢復的範圍，再按 Shift+X")
            return False
        new = cutmarks.restore_manual_range(self.manual_cuts, *span)
        if new == list(self.manual_cuts):
            self.cut_label.setText("入出點之間沒有手動剪掉的地方")
            return False
        self.clear_in_out()
        self._set_manual_cuts(new)
        return True

    def clear_manual_cuts(self):
        """清掉全部手動剪點（可以復原）。"""
        self._set_manual_cuts([])

    def _set_manual_cuts(self, cuts):
        """換一份手動剪點：記進復原紀錄（跟字幕、素材軌同一條 Ctrl+Z），重算剪點。回傳有沒有變。"""
        return self._set_edit(manual=cuts)

    def _set_edit(self, manual=None, splits=None, select=None, order=None):
        """
        換手動剪點、主片切點及／或片段排序（省略＝不變），一起記成一筆復原紀錄，重算剪點與畫面軌的片段。
        select：重算後選主片的第幾段（-1＝取消；None＝照舊）。回傳有沒有變。
        """
        duration = self.media_duration() or None
        manual = cutmarks.normalize_manual(self.manual_cuts if manual is None else manual, duration)
        splits = cutmarks.normalize_splits(self.main_splits if splits is None else splits, duration)
        order = cutmarks.normalize_order(self.segment_order if order is None else order)
        if (manual == list(self.manual_cuts) and splits == list(self.main_splits)
                and order == list(self.segment_order)):
            return False
        self.history.record_cuts({"manual": self.manual_cuts, "splits": self.main_splits, "order": self.segment_order},
                                 {"manual": manual, "splits": splits, "order": order})
        self.manual_cuts, self.main_splits, self.segment_order = manual, splits, order
        self._main_select = select
        self.refresh_cut_marks()
        return True

    def _step_cuts(self, redo):
        """復原／重做一筆手動剪點（與主片切點）的修改。"""
        value = self.history.step_cuts(redo=redo)
        if isinstance(value, dict):
            self.manual_cuts = cutmarks.normalize_manual(value["manual"])
            self.main_splits = cutmarks.normalize_splits(value["splits"])
            self.segment_order = cutmarks.normalize_order(value.get("order") or ())
        else:
            self.manual_cuts = cutmarks.normalize_manual(value)
        self._main_select = -1
        self.refresh_cut_marks()

    # ---- 審片標記（E-10c）：M 加標記、上一個／下一個、備註 -------------------

    def kept_view(self):
        """
        剪後條要的：(保留片段, 片長, 要不要顯示)。保留片段照切點切開、照排序排（E-10e）；有啟用中的剪點、
        或切開成兩段以上（可以拖曳重排）才顯示。沒有東西時保留片段是空的。
        """
        duration = self.media_duration()
        pieces = self.order_pieces()
        if not pieces:
            return [], duration, False
        marks = self.cut_plan["marks"] if self.cut_plan else []
        on = any(m.get("enabled", True) for m in marks)
        return cutmarks.ordered_keep(pieces, self.segment_order), duration, bool(on or len(pieces) > 1)

    # ---- 片段排序（E-10e）：在剪後條拖曳片段換順序 ------------------------------

    def order_pieces(self):
        """排序的單位：保留片段（啟用中的剪點以外）再照主片切點切開，依時間排。還不知道片長：空的。"""
        duration = self.media_duration()
        if duration <= 0:
            return []
        marks = self.cut_plan["marks"] if self.cut_plan else []
        return cutmarks.split_keep(cutmarks.kept_segments(marks, duration), self.main_splits)

    def is_reordered(self):
        return bool(self.segment_order) and cutmarks.is_reordered(self.order_pieces(), self.segment_order)

    def move_segment(self, index, target):
        """把剪後第 index 段搬到第 target 個（記進復原）。回傳有沒有變。"""
        order = cutmarks.move_segment(self.order_pieces(), self.segment_order, index, target)
        return self._set_edit(order=order)

    def reset_order(self):
        """片段照時間排回（記進復原）。回傳有沒有變。"""
        return self._set_edit(order=[])

    def _set_markers(self, markers):
        self.markers = playhead.normalize_markers(markers, self.media_duration() or None)
        self.timeline.set_markers(self.markers)
        self.markersChanged.emit()
        self._refresh_info()  # 標記算專案的變更

    def add_marker(self, seconds=None, note=""):
        """在播放頭（或 seconds）加一個審片標記，回傳它是第幾個；沒開影片回傳 -1。那裡已經有就不重複加。"""
        if not self.media_path:
            return -1
        t = self.player.position() / 1000.0 if seconds is None else float(seconds)
        markers, index = playhead.add_marker(self.markers, t, note, self.media_duration() or None)
        self._set_markers(markers)
        return index

    def remove_marker(self, index):
        """拿掉第 index 個標記，回傳有沒有拿掉。"""
        if not 0 <= index < len(self.markers):
            return False
        self._set_markers(playhead.remove_marker(self.markers, index))
        return True

    def set_marker_note(self, index, note):
        """改第 index 個標記的備註。"""
        if 0 <= index < len(self.markers) and playhead.clean_note(note) != self.markers[index]["note"]:
            self._set_markers(playhead.set_marker_note(self.markers, index, note))

    # ---- 切片籃（E-11e1） ----------------------------------------------------

    def _set_basket(self, items, note=None):
        self.basket = clipbasket.normalize(items)
        if self.basket_selected >= len(self.basket):
            self.basket_selected = -1
        if note is not None:
            self.basket_note = note
        self.basketChanged.emit()
        self._refresh_info()  # 切片籃算專案的變更

    def add_to_basket(self, name=""):
        """〔加進切片籃〕（B）：入點到出點那一段加在最後，入出點清掉好標下一段。回傳第幾個（加不進去 -1，原因寫在 basket_note）。"""
        if not self.media_path:
            self._set_basket(self.basket, "先開啟影片")
            return -1
        span = self.marked_range()
        if span is None:
            self._set_basket(self.basket, "先用 I、O 標好一段，再按〔加進切片籃〕（B）")
            return -1
        try:
            items, index = clipbasket.add(self.basket, span[0], span[1], name, self.media_duration() or None)
        except clipbasket.BasketError as exc:
            self._set_basket(self.basket, str(exc))
            return -1
        self.clear_in_out()
        self._set_basket(items, f"加了{clipbasket.display_name(items, index)}：切片籃共 {len(items)} 段、"
                                f"{clipbasket.total_seconds(items):.1f} 秒")
        return index

    def remove_from_basket(self, index):
        if not 0 <= index < len(self.basket) or self.basket_busy():  # 輸出中不刪（清單上的序號會對不上進度）
            return False
        self._set_basket(clipbasket.remove(self.basket, index), "")
        return True

    def rename_basket(self, index, name):
        if not 0 <= index < len(self.basket):
            return False
        self._set_basket(clipbasket.rename(self.basket, index, name))
        return True

    def move_basket(self, index, target):
        if not 0 <= index < len(self.basket):
            return False
        self._set_basket(clipbasket.move(self.basket, index, target))
        return True

    def set_basket_vertical(self, index, on):
        """E-11e2：這一段輸出成直式（9:16）或橫式。"""
        if not 0 <= index < len(self.basket):
            return False
        self._set_basket(clipbasket.set_vertical(self.basket, index, on))
        return True

    def add_music_items(self, entries):
        """
        E-14b3：一次放好幾段聲音到音樂軌 [(路徑, 開始秒數)]（AI 推薦的配樂與音效），一步就能復原。
        音樂軌鎖住、沒開影片、輸出中都不加。讀不出來的跳過。回傳 (加了幾段, [跳過的原因])。
        """
        if "music" in self.tracks_locked:
            return 0, ["音樂軌鎖住了：先在時間軸左邊按音樂那一列的鎖頭打開"]
        total = self.media_duration()
        if not self.media_path or total <= 0 or self.track_exporter.busy:
            return 0, ["還沒開影片或正在輸出"]
        items, skipped = [], []
        for path, at in entries:
            name = os.path.basename(path)
            try:
                if not os.path.isfile(path):
                    raise OSError(f"找不到 {name}")
                if not assemble_mod.probe_media(path)["audio"]:
                    raise assemble_mod.AssembleError(f"{name} 沒有聲音")
                items.append(assemble_mod.new_music(os.path.abspath(path), float(at), total,
                                                    assemble_mod.probe_seconds(path)))
            except (assemble_mod.AssembleError, OSError) as exc:
                skipped.append(str(exc))
        if items:
            self.history.end_merge()
            self.tracks["music"] = self.tracks["music"] + items
            self.refresh_tracks()  # 記一筆 Ctrl+Z（整批一起）
        return len(items), skipped

    def add_ranges_to_basket(self, ranges, where):
        """
        一次加好幾段（E-11e2）：ranges＝[(開始, 結束, 名字), …]，where 是「從標記」這種講法。太短的、已經有的跳過。
        回傳加了幾段（結果寫在 basket_note）。
        """
        if not self.media_path:
            self._set_basket(self.basket, "先開啟影片")
            return 0
        items, added, skipped = clipbasket.add_many(self.basket, ranges, self.media_duration() or None)
        skip = f"（跳過 {skipped} 段：太短或已經在切片籃裡）" if skipped else ""
        if not added:
            self._set_basket(self.basket, f"{where}沒有可以加的段落{skip}")
            return 0
        self._set_basket(items, f"{where}加了 {added} 段{skip}：切片籃共 {len(items)} 段、"
                                f"{clipbasket.total_seconds(items):.1f} 秒")
        return added

    def add_markers_to_basket(self):
        """〔從標記加〕：每個審片標記到下一個（最後一個到片尾），名字用標記的備註。回傳加了幾段。"""
        if self.media_path and not self.markers:
            self._set_basket(self.basket, "還沒有審片標記：播放時在要切的地方按 M")
            return 0
        return self.add_ranges_to_basket(clipbasket.marker_ranges(self.markers, self.media_duration()), "從標記")

    def go_to_basket(self, index):
        """點一段：播放頭跳到開頭，入出點標回那一段（要改範圍就重標、刪掉舊的再加）。回傳有沒有跳。"""
        if not 0 <= index < len(self.basket):
            return False
        item = self.basket[index]
        self.mark_in, self.mark_out = item["start"], item["end"]
        self._refresh_in_out()
        ms = int(round(item["start"] * 1000))
        self.player.setPosition(ms)
        self.timeline.set_position(ms)
        return True

    def basket_busy(self):
        return self.basket_exporter.busy

    def export_basket(self, folder=None):
        """〔全部輸出…〕：切片籃每一段輸出成一支影片（旁邊附對齊好的 .srt）。folder 省略時先問。回傳有沒有開始。"""
        if not self.basket or not self.media_path:
            return False
        if self.basket_busy() or self.exporter.busy or self.track_exporter.busy or self.main_rebuilding():
            self._set_basket(self.basket, "正在輸出，等這一件做完")
            return False
        if folder is None:
            folder = self._ask_basket_folder(os.path.dirname(self.media_path))
            if not folder:
                return False
        base = os.path.splitext(os.path.basename(self.media_path))[0]
        paths = clipbasket.output_paths(self.basket, folder, base, ext=outputspec.extension(self.output_spec()))
        cues = [dict(c) for c in self.cues if str(c.get("text", "")).strip()]
        vertical = shorts.resolve_shorts_settings(self._config)  # 直式照智慧剪輯「直式短片」的設定（E-11e2）
        try:
            jobs, cut_count = [], 0
            for item, path in zip(self.basket, paths):
                job = {"output": path, "cues": clipbasket.clip_cues(cues, item)}
                if item.get("vertical"):  # 直式走 shorts
                    job["vertical"] = dict(vertical, media=self.media_path, start=item["start"], end=item["end"],
                                           focus_x=clipbasket.focus_of(item, vertical["focus_x"]),  # E-11j2
                                           source_cues=cues)
                    job["timeline"] = None
                    pre = self._vertical_pre_cut(item, cues)  # E-19h：段內有剪點，先照剪點剪成橫的再轉直式
                    if pre:
                        job["vertical"]["pre"] = pre
                        job["cues"] = pre["cues"]
                        cut_count += pre["cut_count"]
                else:
                    cut = self._basket_cut(item, cues)
                    if cut:
                        job.update(timeline=cut["timeline"], cues=cut["cues"])
                        cut_count += cut["cut_count"]
                    else:
                        job["timeline"] = self._with_main_volume(
                            clipbasket.clip_timeline(self.media_path, item, self.main_adjust))
                jobs.append(job)
        except ValueError as exc:  # BasketError、AssembleError 都是 ValueError
            self._set_basket(self.basket, f"切片籃沒有開始輸出：{exc}")
            return False
        self._basket_cut_count = cut_count
        self.basket_exporter.start(jobs, self.burn_style(), self.output_spec())
        self._set_basket(self.basket, f"正在輸出切片籃…0%（共 {len(jobs)} 支）")
        return True

    def _vertical_pre_cut(self, item, cues):
        """
        E-19h：直式的段落段內有啟用中的剪點（或頭尾落在剪掉的地方）時，先只照剪點把主片那一段剪好（素材軌與
        畫面調整照舊不帶，跟沒有剪點的直式一樣），回傳 {"timeline", "cues"（從 0 起、對齊剪後）, "length", "cut_count"}；沒有剪點回傳 None。
        """
        keep_all = (cutmarks.kept_segments(self.cut_plan["marks"], self.media_duration())
                    if self._track_cut_count() else None)
        if clipbasket.clip_keep(item, keep_all) == clipbasket.clip_keep(item, None):
            return None
        main = {"path": self.media_path, "in": 0.0, "out": self.media_duration()}  # 直式照舊不帶畫面調整
        cut = clipbasket.cut_clip({"main": [main]}, cues, item, keep_all)
        keep = assemble_mod.usable_keep(clipbasket.clip_keep(item, keep_all))
        return {"timeline": cut["timeline"], "cues": cut["cues"], "cut_count": cut["cut_count"],
                "length": round(sum(b - a for a, b in keep), 3)}

    def basket_with_tracks(self):
        """E-16d2：切片籃輸出要不要帶上素材軌（疊加、文字、音樂）與畫面比例；記在設定 qt_basket_tracks，預設要。"""
        return bool(self._config.get("qt_basket_tracks", True))

    def set_basket_with_tracks(self, on):
        self._config["qt_basket_tracks"] = bool(on)

    def _basket_cut(self, item, cues):
        """
        E-16d2：橫式的一段照時間軸輸出（段內啟用中的剪點剪掉；勾著〔帶上素材軌〕時疊加、文字、音樂、畫面比例
        跟著帶）。段內沒剪點、也沒有要帶的素材時回傳 None（照舊只輸出主片那一段）。
        """
        keep_all = (cutmarks.kept_segments(self.cut_plan["marks"], self.media_duration())
                    if self._track_cut_count() else None)
        trimmed = clipbasket.clip_keep(item, keep_all) != clipbasket.clip_keep(item, None)
        with_tracks = self.basket_with_tracks() and (self._live_track_count() or self.aspect != canvasaspect.DEFAULT)
        if not trimmed and not with_tracks:
            return None
        timeline = self.timeline_for_export() if with_tracks else {"main": [self._main_clip()]}
        return clipbasket.cut_clip(timeline, cues, item, keep_all)

    # ---- E-11e3：切片籃匯出 EDL、審片標記匯出 EDL 標記與 YouTube 章節 ----

    def _media_base(self):
        return os.path.splitext(os.path.basename(self.media_path))[0] if self.media_path else ""

    def _write_text(self, path, text):
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text + "\n")

    def _status(self, message, ms=8000):
        bar = self.window().statusBar() if hasattr(self.window(), "statusBar") else None
        if bar is not None:
            bar.showMessage(message, ms)

    def export_basket_edl(self, path=None):
        """〔匯出 EDL…〕：切片籃 → CMX3600 EDL（Premiere／Resolve 讀）。path 省略時先問。回傳寫好的檔（沒寫是 ""）。"""
        if not self.media_path or not self.basket:
            self._set_basket(self.basket, "切片籃是空的：先加幾段再匯出 EDL")
            return ""
        if path is None:
            path = self._ask_edl_path("切片籃匯出 EDL", os.path.join(
                os.path.dirname(self.media_path), f"{self._media_base()}_切片籃.edl"))
            if not path:
                return ""
        text = markexport.basket_edl(self.basket, self.media_path, self.media_fps, self._media_base())
        try:
            self._write_text(path, text)
        except OSError as exc:
            self._set_basket(self.basket, f"EDL 沒有寫成：{exc}")
            return ""
        note = (f"匯出了 EDL（{len(self.basket)} 段、{markexport.edl_fps(self.media_fps)} 格／秒）到 {path}；"
                "在 Premiere／Resolve 匯入，來源指到主片")
        self._set_basket(self.basket, note)
        self._status(note)
        return path

    def export_timeline_edl(self, path=None):
        """
        E-16e：照剪點剪好（重排過照新順序）的主軌 → CMX3600 EDL；29.97／59.94 用丟格時間碼。path 省略時先問。
        回傳寫好的檔（沒寫是 ""）。素材軌、轉場、畫面調整不在 EDL 裡（EDL 只記剪接），結果那一行寫明。
        """
        if not self.media_path:
            return ""
        try:
            plan = cutmarks.export_plan(self.cut_plan["marks"] if self.cut_plan else [], self.media_duration(),
                                        self.cues, self.segment_order, self.main_splits)
            text = markexport.timeline_edl(plan["keep"], self.media_path, self.media_fps, self._media_base())
        except ValueError as exc:
            self._show_export_error(str(exc))
            return ""
        if path is None:
            path = self._ask_edl_path("時間軸匯出 EDL", os.path.join(
                os.path.dirname(self.media_path), f"{self._media_base()}_時間軸.edl"))
            if not path:
                return ""
        try:
            self._write_text(path, text)
        except OSError as exc:
            self._show_export_error(f"EDL 沒有寫成：{exc}")
            return ""
        df = markexport.drop_frame(self.media_fps)
        rate = "29.97／59.94 丟格" if df else f"{markexport.edl_fps(self.media_fps)} 格／秒"
        self._set_last_output(path, f"匯出了時間軸 EDL（{len(plan['keep'])} 段、{rate}；素材軌、轉場、畫面調整不在 EDL 裡）")
        self._status(f"匯出了時間軸 EDL：{path}")
        return path

    def export_markers_edl(self, path=None):
        """審片標記 → Resolve 的標記 EDL。path 省略時先問。回傳 (寫好的檔或 "", 結果那一句)。"""
        if not self.media_path or not self.markers:
            return "", "還沒有審片標記：播放時在要記的地方按 M"
        if path is None:
            path = self._ask_edl_path("審片標記匯出 EDL", os.path.join(
                os.path.dirname(self.media_path), f"{self._media_base()}_標記.edl"))
            if not path:
                return "", ""
        text = markexport.marker_edl(self.markers, self.media_fps, self._media_base())
        try:
            self._write_text(path, text)
        except OSError as exc:
            return "", f"EDL 沒有寫成：{exc}"
        note = (f"匯出了 {len(self.markers)} 個標記到 {path}；在 DaVinci Resolve 的時間軸按右鍵"
                "「匯入 → 時間軸標記（從 EDL）」（時間軸從 01:00:00:00 開始）")
        self._status(note)
        return path, note

    def copy_marker_chapters(self):
        """審片標記 → YouTube 章節文字，放進剪貼簿。回傳 (文字, 結果那一句)；沒有標記文字是 ""。"""
        if not self.markers:
            return "", "還沒有審片標記：播放時在要記的地方按 M"
        text, chapters, result = markexport.marker_chapters(self.markers, self.media_duration() or None)
        QApplication.clipboard().setText(text)
        problems = markexport.chapter_problems(result)
        note = f"複製了 {len(chapters)} 章到剪貼簿，貼到影片說明欄"
        if problems:
            note += "；但 YouTube 不會顯示：" + "；".join(problems)
        self._status(note)
        return text, note

    def _ask_edl_path(self, title, suggested):
        path, _ = QFileDialog.getSaveFileName(self, title, suggested, "EDL (*.edl);;所有檔案 (*)")
        return path

    def _ask_basket_folder(self, start):
        return QFileDialog.getExistingDirectory(self, "切片籃要輸出到哪個資料夾", start)

    def _on_basket_progress(self, ratio, message):
        self._set_basket(self.basket, f"正在輸出切片籃…{int(round(ratio * 100))}%　{message}")

    def _on_basket_done(self, outputs):
        self.last_basket_export = outputs
        folder = os.path.dirname(outputs[0]) if outputs else ""
        cuts = getattr(self, "_basket_cut_count", 0)
        note = f"輸出了 {len(outputs)} 支到 {folder}（每支旁邊附 .srt" + (f"；段內剪掉 {cuts} 處" if cuts else "") + "）"
        self._set_basket(self.basket, note)
        self._set_last_output(outputs[0] if outputs else "", f"切片籃輸出了 {len(outputs)} 支，第一支")
        bar = self.window().statusBar() if hasattr(self.window(), "statusBar") else None
        if bar is not None:
            bar.showMessage(note, 10000)

    def _on_basket_failed(self, message, outputs):
        done = f"（前 {len(outputs)} 支已經輸出）" if outputs else ""
        self._set_basket(self.basket, f"切片籃輸出失敗{done}：{message}")
        self._show_track_error(f"切片籃輸出失敗{done}：{message}")

    def go_to_marker(self, index):
        """播放頭跳到第 index 個標記，回傳有沒有跳。"""
        if not 0 <= index < len(self.markers):
            return False
        ms = int(round(self.markers[index]["t"] * 1000))
        self.player.setPosition(ms)
        self.timeline.set_position(ms)
        return True

    def step_marker(self, direction):
        """跳到下一個（direction > 0）或上一個標記，回傳跳到第幾個；沒有了回傳 -1。"""
        t = self.player.position() / 1000.0
        index = (playhead.next_marker if direction > 0 else playhead.prev_marker)(self.markers, t)
        if index >= 0:
            self.go_to_marker(index)
        return index

    # ---- 主片在畫面軌切成片段（E-10b）：Ctrl+B 切、點選、Delete 刪整段、拖邊修剪 -------------

    def main_segments(self):
        """主片目前的片段 [(開始, 結束)]（手動剪點以外，再照切點切開）。"""
        return cutmarks.main_segments(self.media_duration(), self.manual_cuts, self.main_splits)

    def _refresh_main_segments(self):
        select, self._main_select = self._main_select, None
        self.timeline.set_main_segments(self.main_segments(), selected=select)

    def split_main_at_playhead(self):
        """在播放頭把主片切成兩段（可以復原），選後半段。回傳後半段是第幾段；切不了拋 ValueError（講原因）。"""
        if not self.media_path or self.media_duration() <= 0:
            raise ValueError("先開影片")
        t = self.player.position() / 1000.0
        splits = cutmarks.add_split(self.main_splits, t, self.media_duration(), self.manual_cuts)
        after = cutmarks.segment_index_at(
            cutmarks.main_segments(self.media_duration(), self.manual_cuts, splits), t)
        self._set_edit(splits=splits, select=after)
        return after

    def delete_main_segment(self, index=None):
        """刪掉主片的第 index 段（省略＝選取中的那段；可以復原），自動打開預覽剪後。回傳刪掉的 (開始, 結束)；沒有就 None。"""
        index = self.timeline.main_selected if index is None else index
        segments = self.main_segments()
        if not 0 <= index < len(segments):
            return None
        segment = segments[index]
        try:
            manual = cutmarks.delete_segment(self.manual_cuts, segment, self.media_duration() or None)
        except ValueError:
            return None
        self._set_edit(manual=manual, select=-1)
        self.preview_cut_box.setChecked(True)
        return segment

    def _on_main_trimmed(self, index, edge, seconds):
        """畫面軌上拖主片片段的邊：往裡縮＝多剪一截，往外拉＝把剪掉的恢復（不能蓋過相鄰的片段）。"""
        segments = self.main_segments()
        if not 0 <= index < len(segments):
            self._refresh_main_segments()
            return
        start, end = segments[index]
        prev_end = segments[index - 1][1] if index > 0 else None
        next_start = segments[index + 1][0] if index + 1 < len(segments) else None
        manual = cutmarks.trim_segment(self.manual_cuts, (start, end), edge, seconds, self.media_duration() or None,
                                       (prev_end, next_start))
        # 修完照樣選著這段：沒動的那一邊裡面一點點，一定還在這段裡
        keep_at = end - 0.001 if edge == "start" else start + 0.001
        new_segments = cutmarks.main_segments(self.media_duration(), manual, self.main_splits)
        if not self._set_edit(manual=manual, select=cutmarks.segment_index_at(new_segments, keep_at)):
            self._refresh_main_segments()  # 沒變（拖回原處或碰到界線）：把拖曳中的樣子放回去

    def _on_cut_changed(self, index, start, end):
        mark = self.cut_plan["marks"][index] if self.cut_plan and 0 <= index < len(self.cut_plan["marks"]) else None
        if mark is not None and mark.get("source") == cutmarks.MANUAL:
            # 手動剪點拖邊：直接改那一段的範圍（可以復原）；停用的狀態跟著新的 key 走
            old = (mark["start"], mark["end"])
            disabled = self.cut_overrides.pop(mark["key"], None)
            new = [c for c in self.manual_cuts if tuple(c) != old] + [(float(start), float(end))]
            new = cutmarks.normalize_manual(new, self.media_duration() or None)
            if disabled:
                at = cutmarks.manual_at(new, (float(start) + float(end)) / 2)
                if at:
                    self.cut_overrides[f"{cutmarks.MANUAL}:{at[0]:.3f}-{at[1]:.3f}"] = disabled
            self._set_manual_cuts(new)
            self.refresh_cut_marks()
            return
        change = self._cut_override(index)
        if change is not None:
            change["start"], change["end"] = float(start), float(end)
            self.refresh_cut_marks()

    # ---- 專案檔（3.0 第 10 項第二階段）------------------------------------

    def take_info_label(self):
        """
        把狀態那一行（影片、字幕、改過幾處）交給別的面板放（②字幕頁放在逐句校對上面，可以折行）。
        留在這一列時，字越長播放器最窄的寬度就越寬：載入字幕後並排的清單會被擠窄。這一列改放一段
        空白撐著，按鈕照樣靠右。
        """
        self._footer.removeWidget(self.info_label)
        self._footer.insertStretch(0, 1)
        self.info_label.setWordWrap(True)
        return self.info_label

    def project_state(self):
        """目前的整條時間軸，照 subtitle/project.py 的格式（影片一律記原檔，不是代理檔）。"""
        return {
            "media": self.media_path,
            "adjust": dict(self.main_adjust),
            **({"effects": [dict(i) for i in self.main_effects]} if self.main_effects else {}),
            **({"keys": copy.deepcopy(self.main_keys)} if self.main_keys else {}),  # E-13g4b2
            **({"volume": self.main_volume} if self.main_volume != 1.0 else {}),
            **({"muted": True} if self.main_muted else {}),
            "subtitles": self._subtitle_path,
            "cues": [dict(c) for c in self.cues],
            "tracks": {kind: copy.deepcopy(self.tracks[kind]) for kind in assemble_mod.TRACK_KINDS},
            **({"texts": copy.deepcopy(self.tracks["texts"])} if self.tracks["texts"] else {}),  # E-13f1b
            **({"aspect": self.aspect} if self.aspect != canvasaspect.DEFAULT else {}),  # E-13h2b2
            **({"zoom_anchor": self.main_zoom_anchor} if self.main_zoom_anchor != "center" else {}),  # E-13g7
            **({"tracks_off": sorted(self.tracks_off)} if self.tracks_off else {}),
            **({"tracks_locked": sorted(self.tracks_locked)} if self.tracks_locked else {}),
            "cuts": dict({"source": self.cut_combo.currentData() or "",
                          "overrides": copy.deepcopy(self.cut_overrides)},
                         **({"manual": [list(c) for c in self.manual_cuts]} if self.manual_cuts else {}),
                         **({"splits": list(self.main_splits)} if self.main_splits else {}),
                         **({"order": list(self.segment_order)} if self.segment_order else {})),
            "seam": {"type": self.seam_combo.currentData() or "", "duration": round(self.seam_spin.value(), 3),
                     **({"seams": self.seam_items()} if self.seam_overrides else {})},
            "style": clean_style(self._style),
            "bin": list(self.bin_paths),
            **({"markers": [dict(m) for m in self.markers]} if self.markers else {}),
            **({"basket": [dict(x) for x in self.basket]} if self.basket else {}),
        }

    def _normalized_project(self):
        try:
            return project_mod.normalize_state(self.project_state())
        except project_mod.ProjectError:
            return None

    def project_changed(self):
        """
        有沒有存起來才不會丟的變更。開過或存過專案：跟那時的樣子比（字幕的時間也算）。還沒有專案：
        做了換片子或關掉就沒了的編輯（素材軌、畫面調整、剪點的停用或範圍）才算；只改字幕的時間照舊
        由「存字幕」那邊問。
        """
        if self._saved_project is not None:
            return self._normalized_project() != self._saved_project
        if not self.media_path:
            return False
        return bool(self.tracks["overlays"] or self.tracks["music"] or self.tracks["texts"] or self.main_changed()
                    or any(self.cut_overrides.values()) or self.manual_cuts
                    or self.main_splits or self.segment_order or self.markers or self.basket)

    def save_project(self, path=None):
        """
        存專案。path 省略時：開過或存過專案就存回同一個檔，不然先問要存到哪。回傳是否存成功。
        """
        if not self.media_path:
            return False
        if path is None:
            path = self.project_path or self._ask_project_path(self._suggested_project_path())
            if not path:
                return False
        try:
            saved = project_mod.save(self.project_state(), path)
        except (OSError, project_mod.ProjectError) as exc:
            self._show_project_message("存專案", f"沒有存成功：{exc}")
            return False
        self.project_path = saved
        self._saved_project = self._normalized_project()
        self._project_note = f"已存到 {os.path.basename(saved)}"
        self._drop_autosaves()  # 真的存好了：自動存檔沒用了
        self._refresh_info()
        return True

    def open_project(self, path=None):
        """
        開專案：先問要不要存目前的變更，再照專案還原整條時間軸。主片找不到就不開（素材的位置、
        剪點都是照它放的）；其他檔案找不到照樣開，列出來說是哪幾個。回傳是否開成功。
        """
        if self.exporter.busy or self.track_exporter.busy:
            return False
        if not self.maybe_close():
            return False
        if path is None:
            path = self._ask_open_project_path()
            if not path:
                return False
        try:
            state, missing = project_mod.load(path)
        except project_mod.ProjectError as exc:
            self._show_project_message("開專案", f"打不開這個專案：{exc}")
            return False
        if not state["media"]:
            self._show_project_message("開專案", "這個專案裡沒有影片，播放器沒辦法打開。")
            return False
        lost_media = [where for what, where in missing if what == "主片"]
        if lost_media:
            self._show_project_message(
                "開專案", f"找不到專案的影片：\n{lost_media[0]}\n\n"
                          "素材的位置與剪點都是照這支影片放的，所以沒有打開。把影片放回原處"
                          "（或跟專案檔放在同一個資料夾裡原本的相對位置）再開一次。")
            return False
        self.apply_project(state)
        self.project_path = os.path.abspath(path)
        self._saved_project = self._normalized_project()
        self._project_note = ""
        self.last_project_missing = list(missing)
        self._offer_autosave(project_mod.newer_autosave(self.project_path))
        self._refresh_info()
        if missing:
            lines = "\n".join(f"・{what}：{where}" for what, where in missing)
            self._show_project_message(
                "開專案", f"專案打開了，但這些檔案找不到：\n{lines}\n\n"
                          "其他的都照專案還原了。找不到的素材輸出時會失敗，請放回原處再開一次專案；"
                          "字幕檔找不到不要緊，內容存在專案裡，存字幕時會再問要存到哪。"
                          + ("素材庫裡找不到的檔案先不放進素材庫（時間軸上的不受影響）。"
                             if any(what.startswith("素材庫") for what, _w in missing) else ""))
        return True

    def apply_project(self, state):
        """
        照專案狀態（subtitle/project.py 的格式）還原播放器：影片、字幕、調整、素材軌、剪點、接縫、字幕
        樣式。專案沒記樣式（第 1 版存的）就沿用目前的。樣式寫進這次開啟的設定，關掉 Qt 版時存回 config.json。
        """
        state = project_mod.normalize_state(state)
        self.open_video(state["media"])  # 會清掉上一支的素材與調整
        self.set_cues(state["cues"], state["subtitles"])
        # 「改過幾處沒存」照字幕檔本身算：專案裡的字幕可能改過還沒存回字幕檔
        if state["subtitles"] and os.path.isfile(state["subtitles"]):
            try:
                self._saved_cues = [dict(c) for c in load_subtitle_file(state["subtitles"])["cues"]]
            except (OSError, ValueError, RuntimeError):
                pass
        self.tracks = dict(copy.deepcopy(state["tracks"]), texts=copy.deepcopy(state.get("texts") or []))
        self.set_main_adjust(state["adjust"])
        self.set_main_effects(state.get("effects") or [])
        self.set_main_keys(state.get("keys") or {}, force=True)
        self.set_aspect(state.get("aspect") or canvasaspect.DEFAULT, force=True)  # E-13h2b2
        self.set_zoom_anchor(state.get("zoom_anchor") or "center", force=True)  # E-13g7
        self.set_main_volume(state.get("volume", 1.0), force=True)
        self.set_main_muted(state.get("muted", False), force=True)
        self.set_tracks_off(state.get("tracks_off") or [])
        self.set_tracks_locked(state.get("tracks_locked") or [])
        self.cut_overrides = copy.deepcopy(state["cuts"]["overrides"])
        self.manual_cuts = cutmarks.normalize_manual(state["cuts"].get("manual") or [])
        self.main_splits = cutmarks.normalize_splits(state["cuts"].get("splits") or [])
        self.segment_order = cutmarks.normalize_order(state["cuts"].get("order") or [])
        self._set_markers(state.get("markers") or [])
        self._set_basket(state.get("basket") or [])
        seam = state["seam"]
        # 專案的轉場可以比選單給的長（最多 assemble.MAX_TRANSITION）：放得下才不會悄悄被改短
        self.seam_spin.setMaximum(max(self.seam_spin.maximum(), seam["duration"]))
        self.seam_spin.setValue(seam["duration"])
        self.seam_overrides = {assemble_mod.seam_key(s["at"]): s["type"] for s in seam.get("seams") or []}
        self.seam_lengths = {assemble_mod.seam_key(s["at"]): s["duration"]  # E-13c3b2
                             for s in seam.get("seams") or [] if "duration" in s}
        self.set_seam_type(seam["type"])
        self._on_seam_changed()  # 種類沒變時下拉不會通知：個別接縫與長度欄照樣要跟上
        self.show_cut_marks(state["cuts"]["source"])
        if state["style"]:
            self._config["subtitle_style"] = dict(state["style"])
            self.set_style(state["style"])
            self.styleApplied.emit()
        self.refresh_tracks()
        self.history.forget("tracks")  # 開專案載入的素材軌是起點，不是一步可以復原的修改
        self.bin_paths = list(state["bin"])
        self.binRestored.emit(list(self.bin_paths))
        self._refresh_info()

    def maybe_close(self):
        """
        關視窗、開別的專案之前：專案有變更就先問（存專案／放棄／取消）；沒有專案時照舊問字幕。
        回傳 True＝可以繼續。
        """
        if self.project_changed():
            return self._maybe_drop_project()
        if self.project_path:  # 字幕改過的時間存在專案裡，關掉也不會丟
            return True
        return self.maybe_discard()

    def _maybe_drop_project(self):
        if not self.project_changed():
            return True
        answer = self._ask_project_discard()
        if answer == "save":
            return self.save_project()
        if answer == "discard":
            self._drop_autosaves()  # 使用者選了不要：下次開也不要再問還原
            return True
        return False

    def autosave_now(self):
        """
        自動存檔（E-11b）：有變更才存，存到旁邊的「….autosave.srtproj」（不蓋原本的專案檔）。輸出中不存
        （素材正在用）。存不進去（唯讀、磁碟滿）只記在記錄檔、不跳視窗——自動的東西不該打斷人。
        回傳存到哪（沒存回 ""）。
        """
        if not self.media_path or self.exporter.busy or self.track_exporter.busy or not self.project_changed():
            return ""
        path = project_mod.autosave_path(self.project_path, self.media_path)
        try:
            project_mod.save(self.project_state(), path)
        except (OSError, project_mod.ProjectError) as exc:
            logger.warning("自動存檔失敗（%s）：%s", path, exc)
            return ""
        self.last_autosave = path
        self._autosave_time = time.strftime("%H:%M")
        self._refresh_info()
        return path

    def _drop_autosaves(self):
        """專案存好了或使用者選了不存：把這個專案與這支影片的自動存檔都刪掉。"""
        for args in ((self.project_path, self.media_path), ("", self.media_path)):
            if args[0] or args[1]:
                project_mod.remove_autosave(*args)
        self.last_autosave, self._autosave_time = "", ""

    def offer_media_autosave(self):
        """開了影片（不是開專案）：這支影片旁邊有比影片新的自動存檔（還沒存過專案時存的），問要不要還原。"""
        if self.media_path and not self.project_path:
            return self._offer_autosave(project_mod.newer_autosave("", self.media_path))
        return False

    def _offer_autosave(self, path):
        """
        找到比較新的自動存檔：問要不要還原。還原＝照自動存檔重建整條時間軸，但專案檔還是原本那個
        （所以算「有變更還沒存」，要按〔存專案〕才寫回）；不還原＝刪掉它，下次不再問。回傳有沒有還原。
        """
        if not path:
            return False
        try:
            state, _missing = project_mod.load(path)
        except project_mod.ProjectError:
            return False  # 壞掉的自動存檔：不問、不刪（留著給人看）
        if os.path.abspath(state["media"] or "") != os.path.abspath(self.media_path):
            return False  # 不是同一支影片的（被搬過）：不套
        when = time.strftime("%m/%d %H:%M", time.localtime(os.path.getmtime(path)))
        if not self._ask_restore_autosave(when):
            project_mod.remove_autosave(self.project_path, "" if self.project_path else self.media_path)
            return False
        project_path, saved = self.project_path, self._saved_project
        self.apply_project(state)  # 會經過 open_video，清掉專案路徑：還原回來
        self.project_path, self._saved_project = project_path, saved
        self._project_note = ""
        self.last_autosave = path
        self._refresh_info()
        return True

    def _ask_restore_autosave(self, when):
        box = QMessageBox(self)
        box.setWindowTitle("還原自動存檔")
        box.setText(f"找到 {when} 自動存的一份，比上次存的新（可能是上次沒存就關掉、或程式當掉）。\n要還原嗎？")
        box.setInformativeText("還原：時間軸回到那時的樣子，按〔存專案〕才會寫回專案檔。不還原：刪掉那一份。")
        restore = box.addButton("還原", QMessageBox.AcceptRole)
        box.addButton("不還原", QMessageBox.RejectRole)
        box.exec()
        return box.clickedButton() is restore

    def _project_label(self):
        if not self.project_path:
            return ""
        name = os.path.basename(self.project_path)
        if self.project_changed():
            auto = f"；{self._autosave_time} 自動存了一份" if self._autosave_time else ""
            return f"專案：{name}（有變更還沒存{auto}）{self.info_sep}"
        if self._project_note:
            return f"專案：{name}（{self._project_note}）{self.info_sep}"
        return f"專案：{name}{self.info_sep}"

    def _suggested_project_path(self):
        return os.path.splitext(self.media_path)[0] + project_mod.SUFFIX if self.media_path else ""

    def _ask_project_path(self, suggested):
        path, _ = QFileDialog.getSaveFileName(self, "存專案", suggested, f"專案檔 (*{project_mod.SUFFIX})")
        return path

    def _ask_open_project_path(self):
        path, _ = QFileDialog.getOpenFileName(self, "開專案", "", f"專案檔 (*{project_mod.SUFFIX})")
        return path

    def _show_project_message(self, title, text):
        QMessageBox.warning(self, title, text)

    def _ask_project_discard(self):
        """回傳 "save"／"discard"／"cancel"。"""
        box = QMessageBox(self)
        box.setWindowTitle("專案還沒存")
        what = os.path.basename(self.project_path) if self.project_path else "素材軌、畫面調整、剪點的微調"
        box.setText(f"{what}有變更還沒存，不存的話這些編輯會不見。")
        save = box.addButton("存專案", QMessageBox.AcceptRole)
        discard = box.addButton("不存，放棄", QMessageBox.DestructiveRole)
        box.addButton("取消", QMessageBox.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        return "save" if clicked is save else "discard" if clicked is discard else "cancel"

    def toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def current_subtitle_text(self):
        """畫面上此刻疊著的字幕（沒有就是空字串）。給測試與之後的時間軸用。"""
        return self.subtitle_item.text() if self.subtitle_item.isVisible() else ""

    # ---- 內部 ----------------------------------------------------------

    def unsaved_changes(self):
        """跟上次存檔（或載入）時相比，改過的地方：時間不一樣的句數＋文字不一樣的句數。"""
        return sum(self._unsaved_parts())

    def _unsaved_parts(self):
        """(時間改過幾句, 文字改過幾句, 新增幾句, 刪除幾句)：沒變的句子先對齊再數。"""
        counts = cueedit.diff_counts(self.cues, self._saved_cues)
        return counts["times"], counts["texts"], counts["added"], counts["removed"]

    def _unsaved_text(self):
        """「時間改過 N 處、文字改過 M 處、新增 K 句、刪除 L 句」（沒有的那一種不寫）。"""
        labels = ("時間改過 {} 處", "文字改過 {} 處", "新增 {} 句", "刪除 {} 句")
        return "、".join(label.format(n) for label, n in zip(labels, self._unsaved_parts()) if n)

    def set_cue_text(self, index, text):
        """
        改第 index 句的文字（逐句校對）：畫面上、時間軸上立刻換，可以復原。回傳改完的文字；
        整理後是空的就拋 ValueError，原本的不動。
        """
        if not 0 <= index < len(self.cues):
            raise IndexError(index)
        before = self.cues[index].get("text", "")
        cues = cueedit.with_text(self.cues, index, text)
        after = cues[index]["text"]
        if after != before:
            self.history.record_text(index, before, after)
            self.cues = cues
            self.timeline.set_cues(self.cues, keep_selection=True)
            self._after_edit()
        return after

    def set_cue_anim(self, index, kind_in=None, kind_out=None):
        """
        E-13d2：第 index 句自己的入場、出場動畫（None＝跟著整份；"none"＝這句不要）。可以復原。
        回傳改完的那一句；不認得的種類拋 ValueError。
        """
        if not 0 <= index < len(self.cues):
            raise IndexError(index)
        if kind_in not in (None, *cueanim.IN_KINDS) or kind_out not in (None, *cueanim.OUT_KINDS):
            raise ValueError(f"不認得的動畫：{kind_in!r}、{kind_out!r}")
        before = dict(self.cues[index])
        after = {k: v for k, v in before.items() if k not in ("anim_in", "anim_out")}
        if kind_in is not None:
            after["anim_in"] = kind_in
        if kind_out is not None:
            after["anim_out"] = kind_out
        if after != before:
            self.history.record_cues([index], [before], [after])
            self.cues = [dict(c) for c in self.cues]
            self.cues[index] = after
            self.timeline.set_cues(self.cues, keep_selection=True)
            self._after_edit()
        return after

    def set_cues_anim(self, first, last, kind_in=cueanim.KEEP, kind_out=cueanim.KEEP):
        """
        E-13d3b：第 first～last 句（從 0 算）的入場、出場一起改（cueanim.with_range；KEEP＝那一邊不改），
        一步復原。回傳改了幾句；範圍或種類不對拋 ValueError。
        """
        indices, before, after = cueanim.with_range(self.cues, first, last, kind_in, kind_out)
        if indices:
            self.history.record_cues(indices, before, after)
            self.cues = [dict(c) for c in self.cues]
            for index, cue in zip(indices, after):
                self.cues[index] = cue
            self.timeline.set_cues(self.cues, keep_selection=True)
            self._after_edit()
        return len(indices)

    def new_cue_slot(self, seconds=None):
        """新的一句放哪裡（預設照播放頭）：回傳 (插在第幾個, 開始, 結束)；放不下拋 ValueError。"""
        if seconds is None:
            seconds = self.player.position() / 1000.0
        duration = self.player.duration() / 1000.0 if self.player.duration() > 0 else None
        return cueedit.place_new_cue(self.cues, seconds, duration)

    def insert_cue(self, index, start, end, text):
        """在第 index 個位置加一句（可以復原）；文字整理後是空的拋 ValueError。回傳加進去的那句。"""
        cues = cueedit.with_cue_inserted(self.cues, index, {"start": start, "end": end, "text": text})
        self.history.record_insert(index, cues[index])
        self.cues = cues
        self.timeline.set_cues(self.cues, keep_selection=True)
        self.timeline.select_cue(index, seek=False)
        self._after_edit()
        return cues[index]

    def delete_cue(self, index):
        """拿掉第 index 句（可以復原）。"""
        cues = cueedit.without_cue(self.cues, index)
        self.history.record_delete(index, self.cues[index])
        self.cues = cues
        self.timeline.set_cues(self.cues, keep_selection=True)
        self.timeline.select_cue(min(index, len(self.cues) - 1), seek=False)
        self._after_edit()

    def delete_cues(self, first, last):
        """
        拿掉第 first～last 句（從 0 數起、含 last；E-14d2 指令列的「第 3 到 5 句刪掉」）。整批一步復原。
        回傳拿掉幾句；範圍不對回傳 0、什麼都不動。
        """
        if not 0 <= first <= last < len(self.cues):
            return 0
        removed = self.cues[first:last + 1]
        self.history.record_block(first, removed)
        self.cues = self.cues[:first] + self.cues[last + 1:]
        self.timeline.set_cues(self.cues, keep_selection=True)
        if self.cues:
            self.timeline.select_cue(min(first, len(self.cues) - 1), seek=False)
        self._after_edit()
        return len(removed)

    def split_at_playhead(self):
        """
        在播放頭把字幕切成兩句（剪映、Premiere 的「分割」，剪輯器版面的 Ctrl+B；可以復原）。切的是選取的那句
        （播放頭要在它裡面），不然是播放頭底下那句；切完選後半句。回傳切的是第幾句；切不了拋 ValueError（講原因）。
        """
        t = self.player.position() / 1000.0
        index = self.timeline.selected
        if not (0 <= index < len(self.cues)
                and float(self.cues[index]["start"]) <= t < float(self.cues[index]["end"])):
            index = cueedit.cue_at(self.cues, t)
        if index < 0:
            raise ValueError("播放頭底下沒有字幕可以分割")
        cues = cueedit.split_cue(self.cues, index, t)
        self.history.record_split(index, self.cues[index], cues[index:index + 2])
        self.cues = cues
        self.timeline.set_cues(self.cues, keep_selection=True)
        self.timeline.select_cue(index + 1, seek=False)
        self._after_edit()
        return index

    def delete_selection(self):
        """
        刪掉時間軸上選取的東西（剪輯器版面的〔刪除〕、Delete）。字幕與素材可以同時選著，刪最後選的那個；
        字幕可以復原。回傳刪了什麼："track"／"cue"／"main"（主片片段，E-10b）；什麼都沒選（或輸出中不能刪素材）回傳 None。
        """
        index = self.timeline.selected
        cue_ok = 0 <= index < len(self.cues)
        if self.timeline.last_pick == "main" and self.timeline.main_selected >= 0:
            return "main" if self.delete_main_segment() else None
        if self.timeline.track_selected and not (cue_ok and self.timeline.last_pick == "cue"):
            return "track" if self.remove_selected_track() else None
        if cue_ok:
            self.delete_cue(index)
            return "cue"
        return None

    def replace_text(self, term, replacement, case_sensitive=False, only=None):
        """
        尋找取代（整批是一步復原）。回傳 (取代了幾處, 改到的句子, 因為會變空而沒改的句子)。
        """
        cues, count, changed, emptied = cueedit.replace_text(self.cues, term, replacement,
                                                             case_sensitive, only)
        if changed:
            self.history.record_cues(changed, [self.cues[i] for i in changed], [cues[i] for i in changed])
            self.cues = cues
            self.timeline.set_cues(self.cues, keep_selection=True)
            self._after_edit()
        return count, changed, emptied

    def apply_cues(self, new_cues):
        """
        整份換成 new_cues（句數一樣、只換內容，例如翻譯完的結果），整批是一步復原。
        回傳改到幾句；句數不一樣拋 ValueError、什麼都不動。
        """
        if len(new_cues) != len(self.cues):
            raise ValueError("句數對不上，沒有套用")
        changed = [i for i, (old, new) in enumerate(zip(self.cues, new_cues)) if old != new]
        if changed:
            self.history.record_cues(changed, [self.cues[i] for i in changed], [new_cues[i] for i in changed])
            self.cues = [dict(c) for c in new_cues]
            self.timeline.set_cues(self.cues, keep_selection=True)
            self._after_edit()
        return len(changed)

    def undo(self):
        if self.history.next_kind() == "tracks":
            self._step_tracks(redo=False)
            return
        if self.history.next_kind() == "cuts":
            self._step_cuts(redo=False)
            return
        self._step(self.history.undo(self.cues))

    def redo(self):
        if self.history.next_kind(redo=True) == "tracks":
            self._step_tracks(redo=True)
            return
        if self.history.next_kind(redo=True) == "cuts":
            self._step_cuts(redo=True)
            return
        self._step(self.history.redo(self.cues))

    def _step_tracks(self, redo):
        """復原／重做一筆素材軌的修改（輸出中不動，講一聲）。選取與畫面調整的小視窗跟著還在不在。"""
        if self.track_exporter.busy:
            self._show_track_error("正在輸出多軌，素材軌先不復原")
            return
        self.tracks = self.history.step_tracks(redo=redo)
        self._tracks_shadow = copy.deepcopy(self.tracks)
        selected = self.timeline.track_selected
        if selected and not 0 <= selected[1] < len(self.tracks.get(selected[0], ())):
            # 選的那段不在了：明著取消（送出 trackItemSelected，剪輯器的屬性面板跟著回專案頁；set_tracks 只會悄悄清掉）
            self.timeline.select_track_item(selected[0], -1, seek=False)
        if self.picture_dialog is not None and self.picture_dialog.target != "main":
            index = self.picture_dialog.target[1]
            self._set_picture_target(("overlays", index) if index < len(self.tracks["overlays"]) else "main")
        self.refresh_tracks()  # 也會照選取重填屬性那一行

    def split_track_at_playhead(self):
        """
        在播放頭把選取的那段素材切成兩段（剪輯器版面的〔分割〕／Ctrl+B 選到素材時；可以復原）。切完選後段。
        回傳 (哪一軌, 第幾段)；沒選素材、輸出中、播放頭不在裡面、循環的音樂拋 ValueError（講原因）。
        """
        selected = self.timeline.track_selected
        if not selected or not 0 <= selected[1] < len(self.tracks.get(selected[0], ())):
            raise ValueError("沒有選取素材")
        if self.track_exporter.busy:
            raise ValueError("正在輸出多軌")
        kind, index = selected
        if kind in self.tracks_locked:  # E-12j
            name = timeline_mod.TRACK_NAMES[kind]
            raise ValueError(f"{name}軌鎖住了：先在時間軸左邊按{name}那一列的鎖頭打開")
        try:
            head, tail = assemble_mod.split_item(kind, self.tracks[kind][index], self.player.position() / 1000.0,
                                                 self.media_duration())
        except assemble_mod.AssembleError as exc:
            raise ValueError(str(exc)) from None
        self.tracks[kind][index:index + 1] = [head, tail]
        self.refresh_tracks()
        # 選後段；畫面調整的小視窗開著的話跟著選取改調後段（_show_track_props）
        self.timeline.select_track_item(kind, index + 1, seek=False)
        return kind, index

    def save(self):
        """存回載入的字幕檔；沒有檔名（或不是 .srt／.vtt）時先問要存到哪。回傳是否存成功。"""
        path = self._subtitle_path
        if not path or os.path.splitext(path)[1].lower() not in (".srt", ".vtt"):
            path = self._ask_save_path(path or self.media_path)  # 生成的字幕還沒有檔名：建議跟影片同名
            if not path:
                return False
        try:
            result = cueedit.save_cues(self.cues, path)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "存字幕", f"沒有存成功：{exc}")
            return False
        self._subtitle_path = path
        self._saved_cues = [dict(c) for c in self.cues]
        note = f"已存到 {os.path.basename(path)}"
        if result["backup"]:
            note += f"；原檔留在 {os.path.basename(result['backup'])}"
        self._save_note = note
        self._refresh_info()
        return True

    def maybe_discard(self):
        """有沒存的修改時先問：存檔／放棄／取消。回傳 True＝可以繼續（已存或放棄）。"""
        if not self.unsaved_changes():
            return True
        answer = self._ask_discard()
        if answer == "save":
            return self.save()
        return answer == "discard"

    def _subs_note(self):
        if not len(self._index):
            return f"{self.info_sep}字幕：尚未載入"
        name = os.path.basename(self._subtitle_path) if self._subtitle_path else "（目前的字幕）"
        note = f"{self.info_sep}字幕：{name}，{len(self._index)} 句"
        if self.unsaved_changes():
            note += f"（{self._unsaved_text()}，尚未存檔）"
        elif self._save_note:
            note += f"（{self._save_note}）"
        return note

    def _refresh_info(self):
        name = os.path.basename(self.media_path)
        video = f"影片：{name}" if name else "還沒開啟影片。"
        if name and self.proxy_note:
            video += f"（{self.proxy_note}）"
        self.info_label.setText(self._project_label() + video + self._subs_note())
        self._update_edit_buttons()

    def _update_edit_buttons(self):
        self.undo_btn.setEnabled(self.history.can_undo())
        self.redo_btn.setEnabled(self.history.can_redo())
        self.save_btn.setEnabled(bool(self.cues))
        self.save_project_btn.setEnabled(bool(self.media_path))
        self.generate_btn.setEnabled(bool(self.media_path))

    def set_cue_times(self, index, start=None, end=None, merge=None):
        """
        改第 index 句的開始／結束（秒；剪輯器版面的屬性面板）：照時間軸拖邊的規則夾在鄰句與片長之間
        （先改開始、再改結束），可以復原。回傳改完的 (開始, 結束)；沒變就不記。merge：連續調整併成一筆的鍵
        （`EditHistory.record`；E-8b）。
        """
        if not 0 <= index < len(self.cues):
            raise IndexError(index)
        before = (float(self.cues[index]["start"]), float(self.cues[index]["end"]))
        duration = self.timeline.duration or None
        cues, times = self.cues, before
        for edge, value in ((cueedit.START, start), (cueedit.END, end)):
            if value is not None:
                times = cueedit.drag_edge(cues, index, edge, float(value), duration=duration)
                cues = cueedit.with_times(cues, index, *times)
        if times != before:
            self.history.record(index, before, times, merge=merge)
            self.cues = cues
            self.timeline.set_cues(self.cues, keep_selection=True)
            self._after_edit()
        return times

    def _on_cue_times(self, index, start, end):
        """時間軸上拖了某句的邊：回寫字幕清單，畫面上的那句立刻照新時間顯示。"""
        if not 0 <= index < len(self.cues):
            return
        before = (self.cues[index]["start"], self.cues[index]["end"])
        self.history.record(index, before, (start, end))
        self.cues = cueedit.with_times(self.cues, index, start, end)
        self._after_edit()

    def _step(self, result):
        """套用復原或重做的結果：時間軸重畫並選取改到的那句（看得到剛剛變了什麼）。"""
        if result is None:
            return
        self.cues, index = result
        self.timeline.set_cues(self.cues, keep_selection=True)
        self.timeline.select_cue(min(index, len(self.cues) - 1), seek=False)  # 復原「新增」時那句已經不在
        self._after_edit()

    def _after_edit(self):
        self._save_note = ""
        self._index = CueIndex(self.cues)
        self._show_at(self.player.position())
        self._refresh_info()
        self.refresh_cut_marks()  # 字幕時間變了，停頓與重講的位置跟著變
        self.cuesChanged.emit()

    def _ask_save_path(self, suggested):
        base = os.path.splitext(suggested)[0] + ".srt" if suggested else ""
        path, _ = QFileDialog.getSaveFileName(self, "存字幕", base, "SRT 字幕 (*.srt);;WebVTT 字幕 (*.vtt)")
        return path

    def _ask_discard(self):
        """回傳 "save"／"discard"／"cancel"。"""
        box = QMessageBox(self)
        box.setWindowTitle("還沒存檔")
        box.setText(f"字幕{self._unsaved_text()}，還沒存檔。")
        save = box.addButton("存檔", QMessageBox.AcceptRole)
        discard = box.addButton("不存，放棄修改", QMessageBox.DestructiveRole)
        box.addButton("取消", QMessageBox.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        return "save" if clicked is save else "discard" if clicked is discard else "cancel"

    def _choose_video(self):
        if not self._maybe_drop_project():  # 換影片會清掉素材軌與畫面調整
            return
        path = self._ask_video_path()
        if path:
            self.open_video(path)
            self.offer_media_autosave()

    def _ask_video_path(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "開啟影片", "", "影片 (*.mp4 *.mov *.mkv *.avi *.webm *.m4v);;所有檔案 (*)")
        return path

    def _choose_subtitles(self):
        if not self.maybe_discard():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "載入字幕", "", "字幕 (*.srt *.vtt)")
        if not path:
            return
        try:
            self.load_subtitles(path)
        except (OSError, ValueError, RuntimeError) as exc:
            QMessageBox.warning(self, "載入字幕", str(exc))

    def _on_position(self, ms):
        if self._preview_cuts(ms):
            return  # 跳過去之後會再送一次新的位置
        if not self.slider.isSliderDown():
            self.slider.setValue(ms)
        self.time_label.setText(
            f"{format_clock(ms)} / {format_clock(self.player.duration())}")
        self._show_at(ms)
        self.refresh_overlays(ms)
        self.timeline.set_position(ms)

    def _on_duration(self, ms):
        self.slider.setRange(0, ms)
        self.timeline.set_duration(self.media_duration())
        if ms > 0 and not self._fitted:
            # 一開片子先讓整支塞滿時間軸，要細看再拉近
            self._fitted = True
            self.timeline.zoom_to_fit()
        self._on_position(self.player.position())
        self.refresh_cut_marks()  # 知道片長之後，片尾的空白才算得出來
        self._update_track_buttons()

    def _on_peaks(self, gen, peaks):
        if gen == self.loader.generation:
            self.timeline.set_peaks(peaks)

    def _on_timeline_progress(self, gen, kind, ratio):
        """E-25c：長片載入時，波形與縮圖那兩列寫上做到幾成。"""
        if gen == self.loader.generation:
            self.timeline.set_loading(kind, ratio)

    def _on_filmstrip(self, gen, strip):
        if gen == self.loader.generation:
            self.timeline.set_filmstrip(strip)

    def _on_timeline_failed(self, gen, kind, reason):
        if gen != self.loader.generation:
            return
        if reason == FFMPEG_MISSING:  # 不是片子的問題，講清楚缺什麼
            what = "波形" if kind == "wave" else "縮圖"
            note = f"時間軸的{what}{reason}"
            if kind == "wave":
                self.timeline.set_peaks(None, note)
            else:
                self.timeline.set_filmstrip(None, note)
            return
        if kind == "wave" and reason == waveform_mod.NO_AUDIO:  # E-29a：沒有聲音軌是正常的片子，不寫成錯誤
            self.timeline.set_peaks(None, NO_AUDIO_NOTE)
        elif kind == "wave":
            self.timeline.set_peaks(None, f"這支影片沒有可畫的波形（{reason}）")
        else:
            self.timeline.set_filmstrip(None, f"這支影片抽不出縮圖（{reason}）")

    def _on_state(self, state):
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.play_btn.setText("暫停" if playing else "播放")

    def _on_media_status(self, status):
        # 剛載入時是「停止」狀態，停止狀態下跳轉不會出畫格，畫面一片黑、
        # 只有字幕（截圖實際看到）。載入好就進「暫停」：第一格出現，之後
        # 拖曳跳轉也看得到畫面。
        if status != QMediaPlayer.MediaStatus.LoadedMedia:
            return
        if self._pending_seek is not None:
            # 剛從原檔換成代理檔（或反過來）：回到換之前的位置，原本在播就接著播
            ms, playing = self._pending_seek
            self._pending_seek = None
            self.player.pause()
            self.player.setPosition(ms)
            if playing:
                self.player.play()
            return
        if self.player.playbackState() == QMediaPlayer.PlaybackState.StoppedState:
            # 不在這個訊號裡直接暫停：換開另一支影片時，訊號是 setSource 還沒返回就送出來的，這時候叫
            # pause() 偶爾會讓 Qt 卡死不回來（實測：開過一支再開一支 10 分鐘的，約五次有一次）。
            # 等 setSource 返回、回到事件迴圈再暫停。
            QTimer.singleShot(0, self._pause_when_loaded)

    def _pause_when_loaded(self):
        if (self.player.mediaStatus() == QMediaPlayer.MediaStatus.LoadedMedia
                and self.player.playbackState() == QMediaPlayer.PlaybackState.StoppedState):
            self.player.pause()

    def _on_error(self, _err, message):
        if self.proxy_path:
            # 代理檔播不了（壞掉、被刪）：退回原檔，不要讓使用者看著一片黑
            self.proxy_maker.cancel()
            self.proxy_note = f"代理檔播不了（{message}），改用原檔"
            self._swap_source("")
            self._refresh_info()
            return
        self.info_label.setText(f"無法播放：{message}")

    # ---- 代理檔 --------------------------------------------------------

    def media_duration(self):
        """原檔的片長（秒）。播代理檔時照原檔量到的，兩者可能差幾十毫秒。"""
        if self.proxy_path and self._orig_duration > 0:
            return self._orig_duration
        return max(self.player.duration(), 0) / 1000.0

    def _proxy_cache_dir(self):
        root = timeline_mod.CACHE_ROOT
        return os.path.join(root, proxy_mod.CACHE_DIR) if root else proxy_mod.CACHE_DIR

    def _find_proxy(self):
        """
        快取裡已經有代理檔就回傳它（並記下要播它）；沒有就背景做一份，回傳空字串（先播原檔）。
        """
        found = proxy_mod.cached_proxy(self.media_path, self._proxy_cache_dir())
        info = proxy_mod.probe_video(self.media_path) if found else None
        if found and info and info["duration"] > 0:
            self.proxy_path = found
            self._orig_duration = info["duration"]
            self.proxy_note = "編輯用代理檔，輸出用原檔"
            return found
        self.proxy_note = "正在準備代理檔…"
        self.proxy_maker.load(self.media_path, self._proxy_cache_dir())
        return ""

    def _swap_source(self, proxy_path):
        """換成代理檔（proxy_path）或換回原檔（空字串），停在同一個位置、保持播放狀態。"""
        if proxy_path == self.proxy_path:
            return
        playing = self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        self._pending_seek = (self.player.position(), playing)
        self.proxy_path = proxy_path
        self.player.setSource(QUrl.fromLocalFile(proxy_path or self.media_path))

    def output_spec(self):
        """E-11f：現在選的輸出規格（outputspec 的格式）。"""
        basic = {field: box.currentData() for field, box in self.spec_boxes.items()}
        return outputspec.normalize(dict(self._advanced_spec, **basic))

    def set_output_spec(self, spec):
        """E-22a：整份換掉（進階設定視窗〔套用〕、匯出用途）：四個選單＋進階欄位，寫回設定一次。"""
        spec = outputspec.normalize(spec)
        self._advanced_spec = {k: v for k, v in spec.items() if k not in outputspec.FIELDS}
        for field, box in self.spec_boxes.items():
            box.blockSignals(True)
            box.setCurrentIndex(box.findData(spec[field]))
            box.blockSignals(False)
        self._on_spec_changed()
        for box in self.spec_boxes.values():  # 匯出用途那一列聽選單的訊號對照用途：補送一次
            box.currentIndexChanged.emit(box.currentIndex())

    def open_export_settings(self):
        """E-22a：〔進階設定…〕：打開匯出設定視窗，按〔套用〕才換。回傳有沒有套用。"""
        from gui_qt.export_settings import ExportSettingsDialog
        dialog = ExportSettingsDialog(self.output_spec(), self.media_duration(), self.window())
        self.export_settings_dialog = dialog  # 給測試拿
        if not dialog.exec():  # 〔取消〕或關掉：什麼都不變
            return False
        self.set_output_spec(dialog.spec())
        return True

    def _update_spec_boxes(self, spec):
        """只輸出聲音時尺寸、幀率、品質用不到；位元率模式或 ProRes 時品質用不到；無損聲音時位元率用不到。"""
        filled = outputspec.full(spec)
        video = outputspec.has_video(spec)
        self.spec_boxes["resolution"].setEnabled(video)
        self.spec_boxes["fps"].setEnabled(video)
        self.spec_boxes["quality"].setEnabled(video and filled["rate"] == "crf" and filled["vcodec"] != "prores")
        self.spec_boxes["audio"].setEnabled(not outputspec.is_lossless_audio(spec))

    def _on_spec_changed(self):
        spec = self.output_spec()
        self._config["qt_output_spec"] = spec  # 關掉 Qt 版時存回 config.json（同 qt_burn_cuts）
        self.spec_label.setText(outputspec.summary(spec))
        self._update_spec_boxes(spec)

    def _on_burn_toggled(self, on):
        self._config["qt_burn_cuts"] = bool(on)  # 關掉 Qt 版時存回 config.json（同 qt_proxy）

    def burn_style(self):
        """〔字幕燒進畫面〕勾著：燒字幕用的樣式（字幕樣式面板那一份）；沒勾：None（只附 .srt）。"""
        if not self.burn_box.isChecked():
            return None
        return dict(self._config.get("subtitle_style") or {})

    def _on_proxy_toggled(self, on):
        # 寫進這次開啟的設定；關掉 Qt 版時只把改過的區塊存回 config.json（見 app.py 的 save_settings）
        self._config["qt_proxy"] = bool(on)
        if not self.media_path:
            return
        if on:
            self.proxy_note = ""
            found = self._find_proxy()
            if found:
                self.proxy_path = ""  # _find_proxy 先記了；交給 _swap_source 真的換
                self._swap_source(found)
        else:
            self.proxy_maker.cancel()
            self.proxy_note = ""
            self._swap_source("")
        self._refresh_info()

    def _on_proxy_progress(self, gen, ratio):
        if gen == self.proxy_maker.generation:
            self.proxy_note = f"正在做代理檔 {int(ratio * 100)}%，先用原檔"
            self._refresh_info()

    def _on_proxy_ready(self, gen, path, duration):
        if gen != self.proxy_maker.generation or not self.proxy_box.isChecked():
            return
        if not path:  # 不到 1080p，原檔就夠快
            self.proxy_note = ""
        else:
            self._orig_duration = duration
            self.proxy_note = "編輯用代理檔，輸出用原檔"
            self._swap_source(path)
        self._refresh_info()

    def _on_proxy_failed(self, gen, message):
        if gen == self.proxy_maker.generation:
            self.proxy_note = f"代理檔沒做成（{message}），用原檔編輯"
            self._refresh_info()

    def shutdown(self):
        """關視窗前：停掉還在做的代理檔與預覽抽格（不留下做一半的 ffmpeg）。"""
        self.proxy_maker.stop()
        self.overlay_preview.stop()

    def _show_at(self, ms):
        seconds = ms / 1000.0
        cue = self._index.at(seconds)
        mode = str(self._style.get("dynamic_mode") or "off")
        frame = dynamic_frame(cue, mode, seconds) if cue else None
        motion = (1.0, 0.0, 0.0)
        if frame is None:
            text, scale = (cue["text"] if cue else ""), 1.0
            if cue and cueanim.is_on(self._style, cue):
                # E-13d1：入場出場動畫，照燒錄同一套時間算這一刻（透明度、位移、縮放、打字機打出幾個字）；
                # E-13d2：這一句有自己的設定就照它的
                look = cueanim.frame(self._style, cue["start"], cue["end"], seconds, typed_count(text), cue)
                text = typed_prefix(text, look["shown"])
                scale = round(look["scale"], 3)
                motion = (round(look["opacity"], 3), round(look["dx"], 4), round(look["dy"], 4))
            state = (text, None, scale, motion)
        else:
            # 逐字動態字幕（karaoke／word）：照燒錄的規則算這一刻顯示什麼
            state = ("".join(p for p, _lit in frame["segments"]),
                     tuple(frame["segments"]), round(frame["scale"], 3), motion)
        if state == self._shown:
            return
        self._shown = state
        text, segments, scale, motion = state
        if segments is None:
            self.subtitle_item.clear_segments()
            self.subtitle_item.setText(text)
            self.subtitle_item.pop_scale = scale
        else:
            self.subtitle_item.set_segments(segments, scale)
        self.subtitle_item.setOpacity(motion[0])
        self.subtitle_item.anim_offset = motion[1:]
        self.subtitle_item.setVisible(bool(text))
        self._place_subtitle()

    def current_subtitle_segments(self):
        """逐字動態字幕此刻的片段 [(片段, 是否亮起)]；一般整句時是 None。給測試用。"""
        return self.subtitle_item.segments() if self.subtitle_item.isVisible() else None

    def canvas_size(self):
        """
        E-13h2b2：預覽的畫布大小 (寬, 高)（照畫面比例，跟輸出同一套：短邊照主片調整完的大小）；照原片、
        還沒有畫面回傳 None。預覽用的可能是代理檔，大小只拿來算比例。
        """
        native = self.video_item.nativeSize()
        if native.isEmpty() or self.aspect == canvasaspect.DEFAULT:
            return None
        disp = picture_preview.display_size(self.main_adjust, native)
        return canvasaspect.canvas_size(disp.width(), disp.height(), self.aspect)

    def _frame_rect(self):
        """輸出的畫面在場景裡占的矩形（E-13h2b2）：字幕、文字、疊加素材都照它擺。照原片＝影片的矩形。"""
        size = self.canvas_size()
        if size is None:
            return self._video_rect()
        return picture_preview.fitted_rect(QSizeF(self.view.viewport().size()), QSizeF(*size))

    def _video_rect(self):
        """影片在場景裡實際占的矩形（保持比例、置中；轉 90 度時照轉完的比例；換了畫面比例就縮進畫布）。"""
        view = QSizeF(self.view.viewport().size())
        native = self.video_item.nativeSize()
        disp = picture_preview.display_size(self.main_adjust, native)
        size = self.canvas_size()
        if size is None:
            return picture_preview.fitted_rect(view, disp)
        frame = picture_preview.fitted_rect(view, QSizeF(*size))
        x, y, w, h = canvasaspect.video_rect(disp.width(), disp.height(), *size)
        return QRectF(frame.x() + x * frame.width(), frame.y() + y * frame.height(),
                      w * frame.width(), h * frame.height())

    def set_zoom_anchor(self, key, force=False):
        """
        E-13g7：主片往哪裡放大（assemble.ZOOM_ANCHORS 的代號）：預覽、輸出一起。跟主片縮放一樣不進復原。沒開影片、
        輸出中、不認得就不改（force：換片子、開專案時）。回傳之後的代號。
        """
        if key not in assemble_mod.ZOOM_ANCHOR_POINTS or (
                not force and (not self.media_path or self.exporter.busy or self.track_exporter.busy)):
            key = self.main_zoom_anchor
        changed = key != self.main_zoom_anchor
        self.main_zoom_anchor = key
        at = self.zoom_anchor_combo.findData(key)
        if self.zoom_anchor_combo.currentIndex() != at:
            self.zoom_anchor_combo.blockSignals(True)
            self.zoom_anchor_combo.setCurrentIndex(at)
            self.zoom_anchor_combo.blockSignals(False)
        if changed:
            self._apply_main_zoom()
            self._update_export_button()
            self._refresh_info()
        return self.main_zoom_anchor

    def set_canvas_theme(self, name):
        """E-13h2b2：畫布虛線邊照主題的邊框色。E-20b：色塊外框也跟著主題。"""
        self._canvas_edge = theme_mod.tokens(name)["border"]
        self._swatch_edge = theme_mod.tokens(name)["text.secondary"]
        self._layout()
        self._show_track_props()  # 選著文字時，色塊照新主題重畫

    def _swatch(self, color):
        """
        E-20b：顏色按鈕上的色塊，外面描一圈主題的次要文字色；白字在淺色主題、黑框在深色主題也看得出色塊在哪。
        """
        pixmap = QPixmap(SWATCH_PX, SWATCH_PX)
        pixmap.fill(QColor(color))
        painter = QPainter(pixmap)
        painter.setPen(QColor(self._swatch_edge))
        painter.drawRect(0, 0, SWATCH_PX - 1, SWATCH_PX - 1)
        painter.end()
        return QIcon(pixmap)

    def set_aspect(self, key, force=False):
        """
        E-13h2b2：換專案畫面比例（canvasaspect 的代號）。預覽立刻把主片縮進新畫布、補黑邊，字幕、文字、疊加素材
        照新畫布擺；輸出一樣。不記復原（跟主片縮放一樣），專案標成有變更。沒開影片、輸出中不改（force：換片子、
        開專案時重設）。回傳之後的代號。
        """
        key = canvasaspect.normalize(key)
        if not force and (not self.media_path or self.exporter.busy or self.track_exporter.busy):
            key = self.aspect
        changed = key != self.aspect
        self.aspect = key
        at = self.aspect_combo.findData(key)
        if self.aspect_combo.currentIndex() != at:
            self.aspect_combo.blockSignals(True)
            self.aspect_combo.setCurrentIndex(at)
            self.aspect_combo.blockSignals(False)
        if changed:
            self._layout()
            self._update_track_buttons()
            self._update_export_button()
            self._refresh_info()
        return self.aspect

    def _layout(self):
        view = QSizeF(self.view.viewport().size())
        self.scene.setSceneRect(0, 0, view.width(), view.height())
        native = self.video_item.nativeSize()
        rect = self._video_rect()
        self.video_item.setPos(0, 0)
        if native.isEmpty():  # 還沒有畫面（量不到原本多大）：先照整個畫面擺，有了再重排
            self.video_clip.setRect(QRectF(0, 0, view.width(), view.height()))
            self.video_item.setSize(view)
            self.video_item.setTransform(QTransform())
            self._video_base = None
        else:
            # 裁、轉、翻：整張畫面放大到裁切範圍剛好填滿 rect，外面那一層框只露出 rect（換了畫面比例：露出整個
            # 畫布、補黑邊，主片縮放可以放大到填滿，同輸出的 pad 之後再放大）
            self.video_clip.setRect(self._frame_rect())
            canvas_on = self.aspect != canvasaspect.DEFAULT
            self.video_clip.setBrush(QBrush(QColor(0, 0, 0)) if canvas_on else QBrush(Qt.NoBrush))  # 同輸出的黑邊
            self.video_clip.setPen(QPen(QColor(self._canvas_edge), 1, Qt.DashLine) if canvas_on else QPen(Qt.NoPen))
            size, transform = picture_preview.item_geometry(self.main_adjust, native, rect)
            self.video_item.setSize(size)
            self._video_base = (transform, self._frame_rect())  # 縮放照輸出的畫面（含黑邊）算中心（E-13g7）
            self._apply_main_zoom()
        self._place_subtitle()
        self.refresh_overlays()
        self._place_vertical_frame()
        self._place_brand_mark()

    # ---- 預覽上的浮水印（E-23g） ------------------------------------------------

    def set_brand_preview(self, settings):
        """品牌套版的設定（resolve_branding_settings 的結果）；None＝不畫。回傳有沒有畫出來。"""
        self.brand_mark.set_settings(settings)
        return self._place_brand_mark()

    def _frame_pixels(self):
        """輸出畫面多大（影片像素）：換了畫面比例照畫布，不然照影片（轉 90 度照轉完的）；量不到回傳 None。"""
        size = self.canvas_size()
        if size is not None:
            return size
        native = self.video_item.nativeSize()
        if not self.media_path or native.isEmpty():
            return None
        disp = picture_preview.display_size(self.main_adjust, native)
        return (disp.width(), disp.height())

    def _place_brand_mark(self):
        return self.brand_mark.place(self._frame_rect(), self._frame_pixels())

    # ---- 直式框（E-11j1） ------------------------------------------------------

    def set_vertical_frame_visible(self, on):
        """打開／關掉預覽上的 9:16 直式框。回傳框現在有沒有畫出來（沒開影片、畫面調整過就不畫）。"""
        self.vertical_frame_on = bool(on)
        self._place_vertical_frame()
        return self.vertical_frame.isVisible()

    def set_vertical_focus(self, focus_x, mode=None):
        """智慧剪輯改了焦點或版式：框跟著移（不送 verticalFocusChanged，免得來回）。"""
        self._shared_focus = (float(focus_x), mode or self._shared_focus[1])
        self._sync_frame_focus()

    def frame_basket_index(self):
        """直式框現在改的是切片籃的哪一段（選了直式的段落、版式是裁切）；改共用的焦點回傳 -1。"""
        i = self.basket_selected
        if 0 <= i < len(self.basket) and self.basket[i].get("vertical") and self._shared_focus[1] == "crop":
            return i
        return -1

    def _sync_frame_focus(self):
        """框照現在要改的那一個焦點畫：切片籃選的直式段落（有自己的用自己的），不然用共用的。"""
        shared, mode = self._shared_focus
        i = self.frame_basket_index()
        if i >= 0:
            item = self.basket[i]
            self.vertical_frame.set_focus(clipbasket.focus_of(item, shared), mode,
                                          clipbasket.display_name(self.basket, i))
        else:
            self.vertical_frame.set_focus(shared, mode)

    def select_basket(self, index):
        """切片籃選了第 index 段（-1＝沒選）：直式框跟著換成那段的焦點（E-11j2）。"""
        self.basket_selected = index if 0 <= index < len(self.basket) else -1
        self._sync_frame_focus()

    def set_basket_focus(self, index, focus):
        """第 index 段（直式的）自己的焦點；None 改回用智慧剪輯的。回傳有沒有改。"""
        if not 0 <= index < len(self.basket) or not self.basket[index].get("vertical"):
            return False
        items = clipbasket.set_focus(self.basket, index, focus)
        if items == self.basket:
            return False
        name = clipbasket.display_name(items, index)
        note = (f"{name}的直式焦點改成 {items[index]['focus_x']:.2f}（只有這一段）" if focus is not None
                else f"{name}改回用智慧剪輯的焦點")
        self._set_basket(items, note)
        self._sync_frame_focus()
        return True

    def vertical_frame_note(self):
        """框打開了卻沒畫的原因（白話）；有畫、或沒打開回傳空字串。"""
        if not self.vertical_frame_on or self.vertical_frame.isVisible():
            return ""
        if not self.media_path or self.video_item.nativeSize().isEmpty():
            return "還沒開影片（或還沒有畫面），開了影片直式框就會出現。"
        return verticalframe.hidden_reason(self.main_adjust)

    def _place_vertical_frame(self):
        native = self.video_item.nativeSize()
        show = (self.vertical_frame_on and bool(self.media_path) and not native.isEmpty()
                and not verticalframe.hidden_reason(self.main_adjust))
        if show:
            self.vertical_frame.set_geometry(self._video_rect(), native.width(), native.height())
        self.vertical_frame.setVisible(show)

    def _on_vertical_focus(self, focus_x):
        """直式框放開了：切片籃選了直式段落就只改那一段（E-11j2）；不然寫進設定（shorts.focus_x），告訴智慧剪輯。"""
        index = self.frame_basket_index()
        if index >= 0:
            self.set_basket_focus(index, focus_x)
            return
        current = dict(self._config.get("shorts") or {})
        current["focus_x"] = round(float(focus_x), 2)
        self._config["shorts"] = current
        self.verticalFocusChanged.emit(current["focus_x"])

    # ---- 畫面調整（3.0 第 9 項第二階段） ------------------------------------

    def show_picture_dialog(self, target="main"):
        """
        開畫面調整的小視窗（不擋住播放器，可以邊播邊調）。target："main" 調主片、"overlay" 調
        時間軸上選取的那段疊加素材（沒選取疊加素材就不開，回傳 None）。
        """
        if target == "overlay":
            selected = self.timeline.track_selected
            if not selected or selected[0] != "overlays" or not 0 <= selected[1] < len(self.tracks["overlays"]):
                return None
            target = ("overlays", selected[1])
        if self.picture_dialog is None:
            self.picture_dialog = PictureDialog(self.set_main_adjust, self)
        self._set_picture_target(target)
        self.picture_dialog.show()
        self.picture_dialog.raise_()
        return self.picture_dialog

    def _set_picture_target(self, target):
        """小視窗改調 target（"main" 或 ("overlays", 第幾段)）。"""
        if target == "main":
            self.picture_dialog.set_target("main", "主片", self.set_main_adjust, self.main_adjust)
            return
        index = target[1]
        item = self.tracks["overlays"][index]
        self.picture_dialog.set_target(target, f"疊加第 {index + 1} 段：{os.path.basename(item['path'])}",
                                       lambda adjust, i=index: self.set_overlay_adjust(i, adjust),
                                       item.get("adjust"))

    def show_music_dialog(self):
        """
        開「配樂設定」小視窗（不擋住播放器）：閃避強度／靈敏度、分析選取那段音樂的節拍。
        沒選取音樂也能開（閃避設定是整支影片共用的），只是節拍那一塊要先選一段。
        """
        if self.music_dialog is None:
            self.music_dialog = MusicDialog(self)
        selected = self.timeline.track_selected
        self.music_dialog.set_target(selected[1] if selected and selected[0] == "music"
                                     and selected[1] < len(self.tracks["music"]) else None)
        self.music_dialog.show()
        self.music_dialog.raise_()
        return self.music_dialog

    def _picture_dialog_open(self):
        return self.picture_dialog is not None and not self.picture_dialog.isHidden()

    def set_overlay_adjust(self, index, adjust, merge=None):
        """
        改第 index 段疊加素材的畫面調整，播放器上的預覽跟著變。回傳之後實際的調整；沒這一段、
        輸出中、或數字不合理就不改，回傳原本的。merge：連續調整（拖滑桿）併成一筆復原的鍵（E-8d）。
        """
        if not 0 <= index < len(self.tracks["overlays"]):
            return {}
        item = self.tracks["overlays"][index]
        current = dict(item.get("adjust") or {})
        if self._locked("overlays"):  # E-12j
            return current
        if self.track_exporter.busy:
            return current
        try:
            wanted = picture.changes(adjust)
        except picture.PictureError as exc:
            self._show_track_error(str(exc))
            return current
        if wanted != current:
            item = dict(item, adjust=wanted)
            if not wanted:
                del item["adjust"]
            self.tracks["overlays"][index] = item
            self._merge_key = merge
            try:
                self.refresh_tracks()
            finally:
                self._merge_key = None
        return wanted

    def set_overlay_effects(self, index, effects):
        """
        E-13e2：改第 index 段疊加素材的畫面特效（`subtitle/vfx.py` 的清單），預覽與時間軸跟著變、可以復原。
        回傳之後實際的清單（整理過）；沒這一段、鎖住、輸出中、或不合理就不改，回傳原本的。
        """
        if not 0 <= index < len(self.tracks["overlays"]):
            return []
        item = self.tracks["overlays"][index]
        current = vfx.changes(item.get("effects") or [])
        if self._locked("overlays") or self.track_exporter.busy:
            return current
        try:
            wanted = vfx.changes(effects)
        except vfx.VfxError as exc:
            self._show_track_error(str(exc))
            return current
        if wanted != (item.get("effects") or []):
            item = dict(item, effects=wanted)
            if not wanted:
                del item["effects"]
            self.tracks["overlays"][index] = item
            self.refresh_tracks()
        return wanted

    def set_main_adjust(self, adjust):
        """
        改主片的畫面調整，播放器立刻照著畫。回傳之後實際的調整（只留改過的項目）：沒開影片、
        輸出中、或數字不合理就不改，回傳原本的。
        """
        if not self.media_path or self.exporter.busy or self.track_exporter.busy:
            return dict(self.main_adjust)
        try:
            wanted = picture.changes(adjust)
        except picture.PictureError as exc:
            self._show_track_error(str(exc))
            return dict(self.main_adjust)
        if wanted != self.main_adjust:
            self.main_adjust = wanted
            self._apply_picture_preview()
            self.refresh_tracks()
            self._update_export_button()
        return dict(self.main_adjust)

    def set_main_effects(self, effects):
        """
        E-13e1：改主片的畫面特效（`subtitle/vfx.py` 的清單），播放器立刻照著畫。回傳之後實際的清單（整理過）：
        沒開影片、輸出中、或不合理就不改，回傳原本的。跟畫面調整一樣不進復原。
        """
        if not self.media_path or self.exporter.busy or self.track_exporter.busy:
            return [dict(i) for i in self.main_effects]
        try:
            wanted = vfx.changes(effects)
        except vfx.VfxError as exc:
            self._show_track_error(str(exc))
            return [dict(i) for i in self.main_effects]
        if wanted != self.main_effects:
            self.main_effects = wanted
            self._apply_picture_preview()
            self.refresh_tracks()
            self._update_export_button()
        return [dict(i) for i in self.main_effects]

    def _apply_picture_preview(self):
        """
        顏色與畫面特效：有才掛效果（每一格都要多算）；轉、翻：影片那一項的變換（_layout 裡設）。
        """
        if picture_preview.has_color(self.main_adjust) or picture_preview.has_effects(self.main_effects):
            if self.picture_effect is None:
                self.picture_effect = picture_preview.PictureEffect(self.main_adjust, effects=self.main_effects)
                self.video_item.setGraphicsEffect(self.picture_effect)
            else:
                self.picture_effect.set_adjust(self.main_adjust)
                self.picture_effect.set_effects(self.main_effects)
        elif self.picture_effect is not None:
            self.video_item.setGraphicsEffect(None)  # Qt 會把效果刪掉
            self.picture_effect = None
        self._layout()
        if self._picture_dialog_open() and self.picture_dialog.target == "main":
            self.picture_dialog.fill(self.main_adjust)

    def picture_summary(self):
        """主片調了什麼，一句話（沒調是空字串）。"""
        adj = picture.normalize(self.main_adjust)
        parts = []
        for key, label in (("brightness", "亮度"), ("contrast", "對比"), ("saturation", "飽和度")):
            if adj[key] != picture.DEFAULTS[key]:
                value = adj[key] * 100
                parts.append(f"{label} {value:+.0f}" if key == "brightness" else f"{label} {value:.0f}%")
        if adj["crop"] != picture.DEFAULTS["crop"]:
            parts.append(f"裁成原畫面的 {adj['crop'][2]:.0%}×{adj['crop'][3]:.0%}")
        if adj["rotate"]:
            parts.append({90: "順時針轉 90°", 180: "轉 180°", 270: "逆時針轉 90°"}[adj["rotate"]])
        if adj["flip_h"]:
            parts.append("左右翻")
        if adj["flip_v"]:
            parts.append("上下翻")
        fx = vfx.describe(self.main_effects)
        if fx:
            parts.append(f"特效 {fx}")  # E-13e1
        return "、".join(parts)

    def _place_subtitle(self):
        place_subtitle(self.subtitle_item, self._frame_rect(), self._style)


class ProxyMaker(QObject):
    """
    在背景執行緒做代理檔。每次 load() 是新的一次，舊的取消、晚到的結果（編號不是
    最新的）丟掉——跟時間軸的 TimelineLoader 同一套作法。
    """

    progress = Signal(int, float)
    ready = Signal(int, str, float)  # 編號、代理檔路徑（空字串＝不需要）、原檔片長
    failed = Signal(int, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.generation = 0
        self._cancel = threading.Event()
        self._thread = None

    def load(self, media_path, cache_dir):
        self.cancel()
        self._cancel = threading.Event()
        self.generation += 1
        gen, cancel = self.generation, self._cancel
        self._thread = threading.Thread(target=self._run, args=(gen, cancel, media_path, cache_dir),
                                        daemon=True)
        self._thread.start()
        return gen

    def cancel(self):
        """取消還在做的，並換編號：取消前一刻剛好送出的結果也會被當成舊的丟掉。"""
        self._cancel.set()
        self.generation += 1

    def stop(self, timeout=5.0):
        """取消並等背景工作收尾（ffmpeg 每半秒回報一次進度，取消最慢半秒內生效）。"""
        self.cancel()
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self, gen, cancel, media_path, cache_dir):
        try:
            info = proxy_mod.probe_video(media_path)
            path = proxy_mod.load_proxy(
                media_path, cache_dir, info=info, cancel=cancel.is_set,
                progress_cb=lambda ratio: None if cancel.is_set() else self.progress.emit(gen, ratio))
        except proxy_mod.ProxyCancelled:
            return
        except (proxy_mod.ProxyError, OSError) as exc:
            if not cancel.is_set():
                self.failed.emit(gen, str(exc))
            return
        if not cancel.is_set():
            self.ready.emit(gen, path or "", float(info["duration"]) if info else 0.0)


class MainRenderWorker(QObject):
    """
    在背景輸出新的主片（`assemble.render`）：來源監看的插入（E-10f2）、接片（E-11d1）。
    給了 copy_paths（E-11d3：每一支串流規格都一樣）就先直接複製串流接起來（`concatcopy.concat`），
    失敗再照時間軸重新壓縮。last_mode 記這一次是 "copy" 還是 "render"。
    """
    progress = Signal(float)
    finished = Signal(str)
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.busy = False
        self.last_mode = ""

    def start(self, timeline, output_path, copy_paths=None, expected=None):
        self.busy = True
        threading.Thread(target=self._run, args=(timeline, output_path, copy_paths, expected), daemon=True).start()

    def _run(self, timeline, output_path, copy_paths=None, expected=None):
        if copy_paths:
            try:
                concatcopy.concat(copy_paths, output_path, expected=expected)
            except RuntimeError as exc:
                logger.info("直接接失敗，改成重新壓縮：%s", exc)
            else:
                self.last_mode = "copy"
                self.progress.emit(1.0)
                self.busy = False
                self.finished.emit(output_path)
                return
        self.last_mode = "render"
        try:
            assemble_mod.render(timeline, output_path, lambda ratio, _m: self.progress.emit(float(ratio)))
        except (OSError, ValueError, RuntimeError) as exc:
            self.busy = False
            self.failed.emit(str(exc))
            return
        self.busy = False
        self.finished.emit(output_path)


class CutExporter(QObject):
    """
    在背景執行緒照剪點剪片（ffmpeg 要跑一陣子，不能卡住畫面）；進度與結果用訊號
    送回主執行緒。影片剪好後，對齊好的字幕存成同檔名的 .srt。
    """

    progress = Signal(float, str)
    finished = Signal(object)  # {"output", "subtitles"（沒有字幕時 None）, "dropped", "cut_count", …}
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.busy = False

    def start(self, media_path, plan, output_path, burn_style=None, spec=None):
        self.busy = True
        threading.Thread(target=self._run, args=(media_path, plan, output_path, burn_style, spec), daemon=True).start()

    def _run(self, media_path, plan, output_path, burn_style=None, spec=None):
        try:
            report = lambda ratio, message: self.progress.emit(float(ratio), str(message))  # noqa: E731
            if plan.get("timeline"):  # 接縫有轉場或調過畫面：用多軌的輸出（xfade、畫面濾鏡）
                assemble_mod.render(plan["timeline"], output_path, report,
                                    burn_cues=plan["cues"] if burn_style is not None else None, burn_style=burn_style,
                                    spec=spec)
            else:
                cutmarks.render(media_path, plan, output_path, report, burn_style)
            subtitles = None
            if plan["cues"]:
                subtitles = os.path.splitext(output_path)[0] + ".srt"
                cueedit.save_cues(plan["cues"], subtitles)
            result = dict(plan, output=output_path, subtitles=subtitles,
                          burned=bool(burn_style is not None and plan["cues"]))
        except (OSError, ValueError, RuntimeError) as exc:
            self.busy = False
            self.failed.emit(str(exc))
            return
        self.busy = False
        self.finished.emit(result)


logger = logging.getLogger(__name__)
# E-29a：片子沒有聲音軌時聲音列寫的話（不是錯誤，不附 ffmpeg 原文）
NO_AUDIO_NOTE = "這支影片沒有聲音軌（只有畫面），聲音這一列沒有波形可畫"
# E-12b：疊加畫面的不透明度
OPACITY_TIP = "疊上去的畫面多不透明：100%＝完全蓋住，調低變半透明（浮水印、子母畫面），預覽與輸出一樣"


TIMELINE_EDL_TIP = ("把照剪點剪好的主片（重排過照新順序）匯出成 CMX3600 EDL，在 Premiere（檔案 → 匯入）或 Resolve"
                    "（匯入時間軸）打開接著精修，來源指到主片。29.97／59.94 的片子用丟格時間碼。"
                    "EDL 只記剪接：疊加、音樂、文字、轉場、畫面調整不會帶過去")
SWATCH_PX = 14  # 顏色按鈕上色塊的邊長
TEXT_FONT_TIP = "這段文字的字型（可以自己打字型名稱）；這台電腦沒有的字型，預覽與輸出會用替代字型"
TEXT_STROKE_TIP = "字的外框多粗（1080 高時的像素；0＝不描邊）；開了底板不畫描邊"
SILENCE_FAILED = "聽不到這支片的聲音：沒有 ffmpeg、沒有聲音軌，或還沒開影片"
REVEAL_TIP = "在檔案總管裡打開剛輸出的那個檔所在的資料夾（Windows 會選中那個檔）"
MAIN_VOLUME_TIP = ("主片聲音的大小（100%＝原本的大小，0%＝靜音，最大 200%）；照剪點輸出、輸出多軌、切片籃都照這個輸出。"
                   "預覽最大放到 100%，放大的部分輸出才聽得到")
MAIN_MUTE_TIPS = {  # E-12l：主片靜音按鈕的提示（沒靜音時, 靜音中）
    False: "主片靜音（剪映的「關閉原聲」）：照剪點輸出、輸出多軌、切片籃都不帶主片原聲，畫面照舊；預覽也靜音。"
           "音量會記著，再按一下回到原本的大小",
    True: "主片靜音中：輸出不帶原聲。按一下打開（回到原本的音量）",
}
MUSIC_FADE_TIPS = {"fade_in": "這段音樂從無聲慢慢變大聲要幾秒（0＝直接出聲）；預覽不放音樂，輸出才聽得到",
                   "fade_out": "這段音樂結束前慢慢變小聲到無聲要幾秒（0＝直接停）；兩個加起來比這段長時照比例縮短"}
FADE_TIPS = {"fade_in": "這段疊加畫面從透明慢慢淡進來要幾秒（0＝直接出現）；預覽與輸出一樣",
             "fade_out": "這段疊加畫面結束前慢慢淡到透明要幾秒（0＝直接消失）；兩個加起來比這段長時照比例縮短"}


def _fade_change(key, seconds):
    """數字框的秒數 → 素材的 fade_in／fade_out；0 拿掉這個鍵（跟沒調過的一模一樣）。"""
    return {key: round(float(seconds), 3) if seconds > 0 else None}


class KeyBar(QWidget):
    """E-13g2／g3：屬性面板「關鍵影格」那一塊——每一組一顆〔◆ …〕、◀ ▶、〔全部拿掉〕、〔緩入緩出〕、說明。"""

    def __init__(self, groups, clear_tip, parent=None):
        super().__init__(parent)
        self.buttons = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        rows = []
        for n, (group, text, tip) in enumerate(groups):
            if n % 2 == 0:  # 一行最多兩顆：屬性面板很窄
                rows.append(QHBoxLayout())
            btn = QPushButton(text)
            btn.setCheckable(True)
            btn.setToolTip(tip)
            self.buttons[group] = btn
            rows[-1].addWidget(btn)
        for row in rows:
            row.addStretch(1)
        self.prev_btn = QPushButton("◀")
        self.prev_btn.setToolTip("跳到上一個關鍵影格")
        self.next_btn = QPushButton("▶")
        self.next_btn.setToolTip("跳到下一個關鍵影格")
        self.clear_btn = QPushButton("全部拿掉")
        self.clear_btn.setToolTip(clear_tip)
        row2 = QHBoxLayout()
        for w in (self.prev_btn, self.next_btn, self.clear_btn):
            row2.addWidget(w)
        row2.addStretch(1)
        self.ease_box = QCheckBox("緩入緩出")
        self.ease_box.setToolTip("從這一刻的關鍵影格到下一個：慢慢加速、慢慢停（不勾＝等速直線）")
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setProperty("muted", True)
        for row in rows:
            lay.addLayout(row)
        lay.addLayout(row2)
        lay.addWidget(self.ease_box)  # 自己一行：屬性面板很窄（test_qt_timeline_fades 守著）
        lay.addWidget(self.label)


def _opacity_change(percent):
    """數字框的百分比 → 素材的 opacity；100% 拿掉這個鍵（跟沒調過的一模一樣，專案也不多記）。"""
    return {"opacity": round(percent / 100.0, 2)} if percent < 100 else {"opacity": None}

# E-11k2：疊加畫面的位置選單多一項「自訂」（在預覽上拖出來的位置；選它不改）
CUSTOM_POSITION_LABEL = "自訂位置（預覽上拖）"
POSITION_TIP = ("疊上去的畫面放在哪裡：蓋滿，或四個角落的小畫面。也可以在預覽上直接拖：按住框裡面搬位置、"
                "拉四個角改大小（播放頭要在這段素材裡面才看得到框）")
PROP_HINT = "（點時間軸上的素材可改屬性）"
TEXT_PLACE_TIP = "這段文字放在畫面的哪裡（「左下字條」放人名職稱）"
TEXT_Z = 0.8  # 文字軌的預覽：疊加（0.5）上面、字幕（1）底下，跟燒錄的順序一樣
AUTOSAVE_MS = 60000  # 自動存檔的間隔（E-11b）
TALK_TIP = ("一鍵剪口播：句間停頓、重講的較早那次、口頭禪（呃、嗯…）一次標成剪點，並勾「預覽剪後」——"
            "按播放就聽得到剪完的樣子。剪點不會動到原片，個別可以停用或拖邊調整，滿意了再按〔匯出〕。"
            "輸出時，字幕裡被剪掉的字（口頭禪、重講）一起拿掉（要有逐字時間；字幕改過的句子照原樣；停用剪點就回來）")
GAP_TIP = ("停頓門檻：句子之間空多久才剪（跟一般版的「最短停頓秒數」同一份設定）。"
           "調低剪得比較緊，調高只剪明顯的冷場；改了剪點馬上重算")
BURN_TIP = ("<p>勾了：〔照剪點輸出〕〔輸出多軌〕把字幕照剪後的時間燒進畫面（樣式照字幕樣式面板），"
            "做出來就能直接上傳；旁邊照樣放一份 .srt。不勾：只附 .srt、畫面上沒有字。</p>")
SPEC_MORE_TIP = ("檔案類型（MP4、MOV、MKV、WebM 或只輸出聲音）、視訊編碼器、位元率、編碼速度、"
                 "設定檔與層級、關鍵影格、音訊編碼器、採樣率、聲道、位元深度")
SPEC_TIPS = {  # E-11f：輸出規格四個選單的提示
    "resolution": "輸出的尺寸：1080p／720p 是短邊（直的片子是寬），照比例縮；原片比較小就不放大",
    "fps": "輸出的幀率：原本＝照原片；30／60 會補或丟格",
    "quality": "畫質與檔案大小：高（CRF 18，檔案大）／標準（CRF 20，照以前）／檔案小（CRF 26，傳得快）",
    "audio": "聲音的位元率（AAC）：192k 照以前；256k 音樂多的片子比較好，128k 檔案小",
}
SEAM_SECONDS = 0.5  # 接縫轉場的預設長度（秒）
ASPECT_TIP = ("專案畫面比例：橫的片子要剪成直式短片就選 9:16。主片照比例縮進畫布、上下（或左右）補黑邊，"
              "要填滿就用下面的縮放放大；字幕、文字、疊加素材照新畫布擺。預覽與輸出一樣。")
MAIN_ZOOM_TIP = ("主片放大幾倍（以畫面中心；100%＝原本）：改的是播放頭這一刻的，這一刻沒有關鍵影格就打一個。"
                 "在不同時間各打一個，畫面就會慢慢推近或拉遠（E-13g4b）")
def seam_label(plan, seams):
    """E-13c2：真的有轉場的接縫用了什麼：都一樣就是那一種的名字，不一樣就是「轉場」，沒有就是空的。"""
    kinds = {plan[k]["type"] for k, d in enumerate(seams) if d and plan[k]}
    if len(kinds) == 1:
        return assemble_mod.TRANSITIONS[kinds.pop()][0]
    return "轉場" if kinds else ""


SEAM_QUICK = ("dissolve", "fadeblack")  # 接縫下拉裡固定的幾種（E-13c1：其他的在〔更多轉場〕）


class BasketExporter(QObject):
    """
    切片籃（E-11e1）：在背景逐支輸出（`assemble.render`，每支是主片的一段），旁邊放一份對齊好的 .srt；
    給了 burn_style 就把字幕燒進畫面（同〔字幕燒進畫面〕）。進度與結果用訊號送回主執行緒。
    """

    progress = Signal(float, str)
    finished = Signal(object)  # [輸出的檔, …]
    failed = Signal(str, object)  # (原因, 失敗前已經輸出的檔)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.busy = False

    def start(self, jobs, burn_style=None, spec=None):
        self.busy = True
        threading.Thread(target=self._run, args=([dict(j) for j in jobs], burn_style, spec), daemon=True).start()

    def _run(self, jobs, burn_style, spec=None):
        outputs = []
        total = len(jobs)
        try:
            for n, job in enumerate(jobs, 1):
                name = os.path.basename(job["output"])

                def report(ratio, _message, _n=n, _name=name):
                    self.progress.emit(((_n - 1) + max(0.0, min(float(ratio), 1.0))) / total, f"[{_n}/{total}] {_name}")

                cues = job["cues"]
                vertical = job.get("vertical")
                if vertical:  # E-11e2：直式照智慧剪輯「直式短片」的版式、焦點、安全區、響度（同 ShortsWorker）
                    burn = burn_style is not None and bool(cues)
                    source, start, end, source_cues = (vertical["media"], vertical["start"], vertical["end"],
                                                       vertical["source_cues"])
                    pre = vertical.get("pre")
                    temp_dir = tempfile.mkdtemp(prefix="srt-vertical-") if pre else None
                    try:
                        if pre:  # E-19h：先照段內剪點剪成橫的暫存檔（前半進度），再從它轉直式（後半）
                            source = os.path.join(temp_dir, "cut.mp4")
                            assemble_mod.render(pre["timeline"], source,
                                                lambda r, m, _r=report: _r(0.5 * float(r), m))
                            start, end, source_cues = 0.0, pre["length"], pre["cues"]
                            half = report
                            report = lambda r, m, _h=half: _h(0.5 + 0.5 * float(r), m)  # noqa: E731
                        shorts.cut_vertical_clip(
                            source, start, end, job["output"], mode=vertical["mode"],
                            focus_x=vertical["focus_x"],
                            style=shorts.apply_font_scale(burn_style, vertical["font_scale"]) if burn else None,
                            cues=source_cues if burn else None,
                            loudnorm_target=DEFAULT_TARGET_LUFS if vertical["loudnorm"] else None,
                            safe_zone_enabled=vertical["safe_zone_enabled"], safe_zone_top=vertical["safe_zone_top"],
                            safe_zone_bottom=vertical["safe_zone_bottom"], safe_zone_side=vertical["safe_zone_side"],
                            progress_cb=report)
                    finally:
                        if temp_dir:
                            shutil.rmtree(temp_dir, ignore_errors=True)
                else:
                    assemble_mod.render(job["timeline"], job["output"], report,
                                        burn_cues=cues if burn_style is not None and cues else None,
                                        burn_style=burn_style if cues else None, spec=spec)
                if cues:
                    cueedit.save_cues(cues, os.path.splitext(job["output"])[0] + ".srt")
                outputs.append(job["output"])
        except (OSError, ValueError, RuntimeError) as exc:
            self.busy = False
            self.failed.emit(str(exc), outputs)
            return
        self.busy = False
        self.finished.emit(outputs)


class TrackExporter(QObject):
    """
    在背景執行緒照多軌時間軸合成（assemble.render）；進度與結果用訊號送回主執行緒。
    字幕存一份同檔名的 .srt（沒剪就原封不動；跟剪點一起輸出時，呼叫端先對齊好再傳進來）。
    """

    progress = Signal(float, str)
    finished = Signal(object)  # {"output", "subtitles"（沒有字幕時 None）, "duration", …}
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.busy = False

    def start(self, timeline, output_path, cues, config, info=None, burn_style=None, spec=None):
        self.busy = True
        threading.Thread(target=self._run, args=(timeline, output_path, [dict(c) for c in cues or []],
                                                 config, dict(info or {}), burn_style, spec), daemon=True).start()

    def _run(self, timeline, output_path, cues, config, info, burn_style=None, spec=None):
        try:
            result = assemble_mod.render(
                timeline, output_path,
                lambda ratio, message: self.progress.emit(float(ratio), str(message)), config,
                burn_cues=cues if burn_style is not None else None, burn_style=burn_style, spec=spec)
            subtitles = None
            if cues:
                subtitles = os.path.splitext(output_path)[0] + ".srt"
                cueedit.save_cues(cues, subtitles)
            result = dict(result, subtitles=subtitles, burned=bool(burn_style is not None and cues), **info)
        except (OSError, ValueError, RuntimeError) as exc:
            self.busy = False
            self.failed.emit(str(exc))
            return
        self.busy = False
        self.finished.emit(result)


def edit_shortcuts(undo, redo, save):
    """
    [(按鍵, 動作)]：各平台的標準按鍵，重做再補上 Ctrl+Y 與 Ctrl+Shift+Z（兩種習慣都
    有人用）。**同一組按鍵只註冊一次**——Windows 與部分 Linux 的標準「重做」本來就
    含 Ctrl+Y，重複註冊時 Qt 判定為衝突，兩個都不觸發。
    """
    wanted = (
        (QKeySequence.keyBindings(QKeySequence.StandardKey.Undo), undo),
        (QKeySequence.keyBindings(QKeySequence.StandardKey.Redo)
         + [QKeySequence("Ctrl+Y"), QKeySequence("Ctrl+Shift+Z")], redo),
        (QKeySequence.keyBindings(QKeySequence.StandardKey.Save), save),
    )
    out, seen = [], set()
    for sequences, slot in wanted:
        for seq in sequences:
            text = seq.toString(QKeySequence.PortableText)
            if text and text not in seen:
                seen.add(text)
                out.append((seq, slot))
    return out


def ass_font(family, size_px):
    """
    換算成跟 libass 一樣大的 QFont。

    ASS 的 Fontsize 是**整行高度**（字型的上伸＋下伸），Qt 的 pixelSize 是
    字身（em）。直接拿來用，字會比燒錄出來的大兩成左右（跟真的燒錄比對量
    到的）。先用 size_px 當 pixelSize 量出行高，再等比縮回去。
    """
    font = QFont(family)
    font.setPixelSize(max(1, round(size_px)))
    metrics = QFontMetricsF(font)
    line = metrics.ascent() + metrics.descent()
    if line > 0:
        font.setPixelSize(max(1, round(size_px * size_px / line)))
    return font


def typed_count(text):
    """E-13d1：打字機算幾個字（換行不算，跟 cueanim.count_chars 一樣）。"""
    return len((text or "").replace("\n", ""))


def typed_prefix(text, shown):
    """E-13d1：打字機打出前 shown 個字（換行照留、不算字）。"""
    out, count = [], 0
    for ch in text or "":
        if ch != "\n":
            if count >= shown:
                break
            count += 1
        out.append(ch)
    return "".join(out).rstrip("\n")


def place_text(item, rect, data, seconds):
    """
    E-13f1b：文字軌的一段畫在影片矩形 rect 裡燒錄時的位置（`texttrack.layout`，跟 `to_ass` 同一套）：
    對齊點照 ASS 的數字鍵位置（左中右 × 上中下），多行照同一邊對齊；動畫照 `texttrack.frame`。
    """
    look = texttrack.layout(data, rect.width(), rect.height())
    motion = texttrack.frame(data, seconds)
    text = texttrack.clean_text(data.get("text"))
    item.clear_segments()
    item.line_align = (look["align"] - 1) % 3
    font = ass_font(look["font"], look["font_px"])
    font.setBold(look["bold"])
    item.setFont(font)
    if look["box"]:
        color = QColor(look["box_color"])
        color.setAlphaF(look["box_opacity"] / 100.0)
        item.set_box(color, look["padding_px"])
    else:
        item.set_box(None)
    item.set_look(look["color"], look["stroke_color"], look["stroke_px"])
    item.setText(typed_prefix(text, motion["shown"]))
    full = OutlinedText()  # 打字機打到一半：照整段的大小對齊（字不會一個一個往旁邊跑）
    full.line_align = item.line_align
    full.setFont(font)
    if item.box():
        full.set_box(*item.box())
    full.set_look(look["color"], look["stroke_color"], look["stroke_px"])
    full.setText(text)
    box = full.text_rect()
    col, align = item.line_align, look["align"]
    ax, ay = rect.left() + look["x"], rect.top() + look["y"]
    x = ax - box.left() - box.width() * col / 2
    if align <= 3:
        y = ay - box.height() - box.top()
    elif align >= 7:
        y = ay - box.top()
    else:
        y = ay - box.height() / 2 - box.top()
    item.setPos(x + motion["dx"] * rect.width(), y + motion["dy"] * rect.height())
    origin_y = box.bottom() if align <= 3 else (box.top() if align >= 7 else box.center().y())
    item.setTransformOriginPoint(QPointF(box.left() + box.width() * col / 2, origin_y))
    item.setScale(motion["scale"])
    item.setOpacity(motion["opacity"])
    item.setVisible(bool(item.text()))


def place_subtitle(item, rect, style):
    """
    依字幕樣式把 item 擺到影片矩形 rect 裡燒錄時會出現的位置、套上燒錄時的
    大小與顏色。抽成獨立函式，測試才能拿同一套擺法畫在圖上跟真的燒錄比對。
    """
    look = burn_layout(style, rect.width(), rect.height())
    box = subbox.settings(style)  # E-13b2：底條（留邊跟邊框寬一樣照 1080 高等比縮放）
    if box["enabled"]:
        color = QColor(box["color"])
        color.setAlphaF(box["opacity"] / 100.0)
        item.set_box(color, box["padding"] * rect.height() / BURN_PLAY_RES[1])
    else:
        item.set_box(None)
    item.setFont(ass_font(look["font_family"], look["font_px"]))
    item.set_look(look["text_color"], look["stroke_color"], look["outline_px"],
                  look["emphasis_words"], look["emphasis_color"])
    # 對齊看的是字本身（不含邊框留白），跟 libass 用字的範圍對齊一樣。
    box = item.text_rect()
    x = rect.left() + look["center_x"] - box.width() / 2 - box.left()
    anchor_y = rect.top() + look["anchor_y"]
    if look["anchor"] == "bottom":
        y = anchor_y - box.height() - box.top()
    elif look["anchor"] == "top":
        y = anchor_y - box.top()
    else:
        y = anchor_y - box.height() / 2 - box.top()
    dx, dy = getattr(item, "anim_offset", (0.0, 0.0))  # E-13d1：入場出場動畫的位移（畫面寬、高的幾成）
    item.setPos(x + dx * rect.width(), y + dy * rect.height())
    # word 模式的彈出縮放：以對齊點為中心（置底縮向底邊中央、置頂縮向頂邊中央），
    # 跟 libass 排版時先縮放字形、再依對齊點擺放的結果一樣。
    scale = getattr(item, "pop_scale", 1.0)
    origin_y = {"bottom": box.bottom(), "top": box.top()}.get(look["anchor"], box.center().y())
    item.setTransformOriginPoint(QPointF(box.center().x(), origin_y))
    item.setScale(scale)

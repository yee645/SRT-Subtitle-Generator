# -*- coding: utf-8 -*-
"""
3.0 時間軸（ROADMAP_3.0 第 4 項第一階段）：縮圖列、波形、字幕塊、播放頭。

資料全部來自零 GUI 依賴的核心層——`subtitle/waveform.py`（峰值表）、
`subtitle/filmstrip.py`（縮圖條）、字幕 cue 清單——這裡只負責畫與互動：

- 場景寬度 = 片長 × 每秒像素數（`px_per_sec`）；橫向捲動交給 QGraphicsView。
- 波形與縮圖列是自繪項目，**只畫露出來的那一段**（`option.exposedRect`），
  一小時的片子拉到最近也不會一次畫幾十萬欄。
- Ctrl＋滾輪縮放，滑鼠底下那一秒維持在原地；一般滾輪照常捲動。
- 點一下或按住拖曳 → `seekRequested(毫秒)`；播放頭跑出畫面時自動捲過去。
- 背景抽波形與縮圖（Python 執行緒＋Qt 訊號跨執行緒排隊回主執行緒）；換片子
  時舊的工作被取消，晚到的結果用「第幾次載入」的編號丟掉，不會畫錯片子。

第二階段（選取與拖曳改時間）：

- 點字幕塊 → 選取（高亮）並跳到那句開頭；點字幕列的空白處 → 取消選取、照常跳轉。
- 滑鼠移到字幕塊左右邊 `EDGE_PX` 像素內，游標變成左右箭頭；按住拖曳改那一邊
  的時間，放開才送出 `cueTimesChanged(第幾句, 開始, 結束)`；拖曳中按 Esc 放棄。
- 能拖到哪裡由 `subtitle/cueedit.py` 決定（不重疊鄰句、至少 0.1 秒、不出片
  頭片尾、靠近播放頭或鄰句的邊會吸附），這裡只換算像素與畫。

第四階段（整句移動與鍵盤微調）：

- 按住字幕塊的身體拖超過 `MOVE_START_PX` → 整句前後移動（長度不變），游標是抓
  手；沒拖動就放開＝點選（放開時才跳到那句開頭）。
- 選取後 ←／→ 整句移動 `NUDGE_SEC`，按住 Shift 移動 `NUDGE_BIG_SEC`。
- 都走同一個 `cueTimesChanged`，所以復原／重做與存檔不用另外處理。

第 5 項第一階段（剪點可視化）：

- `set_cut_marks(剪點)`：`subtitle/cutmarks.py` 算出來「會剪掉的那幾段」畫成半透明
  紅色區塊，蓋過縮圖、波形與字幕列（被剪到的字幕看得出來），兩側畫剪點線；尺規列
  底下一條紅線，拉遠時也找得到。滑鼠停在上面顯示原因與剪掉幾秒。
- 只是畫：滑鼠照舊由時間軸自己處理（點擊、拖曳字幕不受影響），也不改字幕。

第 5 項第二階段（剪點可停用、可拖）：

- 字幕列底下多一條**剪點列**，每段剪點一個方塊：啟用是實心紅、停用是虛線空框（上面
  的半透明區塊也跟著變成只剩虛線，看得出「這段不剪」）。
- 點方塊 → `cutMarkToggled(第幾段, 是否啟用)`；按住左右邊拖 → 放開時送出
  `cutMarkChanged(第幾段, 開始, 結束)`，拖曳中按 Esc 放棄。能拖到哪裡由
  `cutmarks.drag_mark_edge` 決定；靠近播放頭或字幕的邊會吸附（剪在句子剛好結束
  的地方最常用）。
- 剪點的微調與字幕的時間分開：剪點列上的操作不會動到字幕。

第 7 項第二階段（疊加軌與音樂軌）：

- 剪點列底下多兩列：**疊加**（B-roll／圖片）與**音樂**，每段素材一個方塊，長度照
  `assemble.item_span`（跟輸出時一樣：超出片尾的剪掉、循環的音樂到片尾）。
- 點方塊 → 選取並跳到它開始的地方（`trackItemSelected`）；按住身體拖 → 前後移動，放開時
  送出 `trackItemMoved(哪一軌, 第幾段, 新的開始秒數)`。能放到哪裡由
  `assemble.clamp_at` 決定；靠近播放頭、字幕或別段素材的邊會吸附。拖曳中按 Esc 放棄。
- 選取後按 Delete（或 Backspace）→ `trackItemDeleteRequested`；真的刪不刪由播放器決定。

第 7 項第三階段（修頭尾）：滑鼠移到素材方塊左右邊 `EDGE_PX` 內游標變成左右箭頭，按住拖
＝修頭或修尾（規則在 `assemble.trim_item`：拖頭時素材的進點跟著動、尾巴不動；拖尾最多
到素材本身的長度）。一樣會吸附、Esc 放棄；放開時送出 `trackItemChanged(哪一軌, 第幾段,
新的 dict)`。循環的音樂一路到片尾，只有頭能修。
"""

from __future__ import annotations

import math
import os
import shutil
import threading

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPalette, QPen, QPixmap,
                           QPolygonF)
from PySide6.QtWidgets import (QGraphicsEllipseItem, QGraphicsItem, QGraphicsLineItem, QGraphicsPathItem,
                               QGraphicsPixmapItem, QGraphicsPolygonItem, QGraphicsRectItem,
                               QGraphicsScene, QGraphicsSimpleTextItem, QGraphicsView, QToolTip, QWidget)

from gui_qt import icons
from subtitle import assemble as assemble_mod
from subtitle import cliptiles
from subtitle import cueanim
from subtitle import clipwave
from subtitle import cueedit
from subtitle import keyframes as keyframes_mod
from subtitle import cutmarks as cutmarks_mod
from subtitle import designtokens
from subtitle import effectdrop
from subtitle import filmstrip as filmstrip_mod
from subtitle import mediabin
from subtitle import texttrack
from subtitle import vfx
from subtitle import playhead as playhead_mod
from subtitle import waveform as waveform_mod

# 列高（像素）
RULER_H = 22
THUMB_H = 54
WAVE_H = 64
CUE_H = 34
CUT_LANE_H = 20
GAP = 2
ROW_Y = {
    "ruler": 0,
    "thumbs": RULER_H + GAP,
    "wave": RULER_H + GAP + THUMB_H + GAP,
    "cues": RULER_H + GAP + THUMB_H + GAP + WAVE_H + GAP,
}
TRACK_H = 20
ROW_Y["cuts"] = ROW_Y["cues"] + CUE_H + GAP
ROW_Y["texts"] = ROW_Y["cuts"] + CUT_LANE_H + GAP  # E-13f1b：文字軌；四頁籤不畫（高 0，見 HEIGHTS）
ROW_Y["overlays"] = ROW_Y["texts"]
ROW_Y["music"] = ROW_Y["overlays"] + TRACK_H + GAP
TOTAL_H = ROW_Y["music"] + TRACK_H
ROW_ORDER = ("ruler", "thumbs", "wave", "cues", "cuts", "texts", "overlays", "music")
# 四頁籤的播放器頁用的列高（上面那幾個常數）；剪輯器版面（E-2）的時間軸佔整條下方，軌道加高到主流剪輯軟體的高度
# 四頁籤沒有文字列（高 0＝不排、不留縫）：多一列 1280x800 的影片畫面就矮到 300px 以下（test_qt_cutedit），
# 四頁籤也沒有〔加文字〕；文字軌在剪輯器版面（TALL_HEIGHTS）
HEIGHTS = {"ruler": RULER_H, "thumbs": THUMB_H, "wave": WAVE_H, "cues": CUE_H, "cuts": CUT_LANE_H,
           "texts": 0, "overlays": TRACK_H, "music": TRACK_H}
TALL_HEIGHTS = {"ruler": 24, "thumbs": 60, "wave": 56, "cues": 44, "cuts": 24, "texts": 28, "overlays": 32,
                "music": 32}
TRACK_ROWS = assemble_mod.EDIT_KINDS  # 時間軸上放素材方塊的列（E-13f1b 起多了文字）


def row_layout(heights=None):
    """各列的 (上緣 y, 高度, 總高)：照 ROW_ORDER 由上往下排，列與列之間留 GAP；高 0 的列不排（不留縫）。"""
    heights = dict(HEIGHTS if heights is None else heights)
    y, row_y = 0, {}
    for name in ROW_ORDER:
        row_y[name] = y
        if heights[name] > 0:
            y += heights[name] + GAP
    return row_y, heights, y - GAP


# 軌道標頭（剪輯器版面）：(列, 名稱, 色票裡的軌道色)；尺規那一列不寫
TRACK_HEADERS = (
    ("thumbs", "畫面", "track.video"), ("wave", "聲音", "track.audio"), ("cues", "字幕", "track.subtitle"),
    ("cuts", "剪點", "track.cut"), ("texts", "文字", "track.title"), ("overlays", "疊加", "track.overlay"),
    ("music", "音樂", "track.audio"),
)
HEADER_TIPS = {
    "thumbs": "畫面：影片的縮圖，點一下跳到那裡",
    "wave": "聲音：影片的音量波形",
    "cues": "字幕：拖邊改時間、拖身體整句移動、←／→ 微調",
    "cuts": None,  # 下面補上 CUT_LANE_NOTE
    "overlays": None,  # 下面補上 TRACK_NOTES
    "music": None,
}
CUT_LANE_NOTE = "剪點列：選了上面的「剪點」之後，點一下方塊停用／啟用、拖左右邊調整範圍"
TRACK_NOTES = {
    "overlays": "疊加軌：按「加入畫面…」從播放頭的位置放 B-roll 或圖片，拖方塊改位置、拖左右邊修頭尾",
    "music": "音樂軌：按「加入音樂…」從播放頭的位置放配樂，拖方塊改位置、拖左右邊修頭尾",
    "texts": "文字軌：按「加文字」從播放頭的位置放標題、字條，拖方塊改位置、拖左右邊改長度、雙擊改字",
}
TRACK_NAMES = {"overlays": "疊加", "music": "音樂", "texts": "文字"}
HEADER_TIPS.update(TRACK_NOTES, cuts=CUT_LANE_NOTE)
# E-12h：軌道標頭的開關（疊加＝眼睛隱藏、音樂＝喇叭靜音）：(開著的圖示, 關掉的圖示, 開著時的提示, 關掉時的提示)
TRACK_TOGGLES = {
    "overlays": ("eye", "eye_off", "隱藏疊加軌：預覽與輸出都不算這一軌（素材留著，再按一下顯示）",
                 "疊加軌隱藏中：預覽與輸出都不算。按一下顯示"),
    "music": ("speaker", "speaker_off", "音樂軌靜音：預覽聽不到，輸出不放配樂（素材留著，再按一下打開）",
              "音樂軌靜音中：預覽聽不到，輸出不放配樂。按一下打開"),
}
TRACK_LOCK_TIPS = {  # E-12j：軌道標頭的鎖頭（開著時的提示, 鎖住時的提示）
    kind: (f"鎖住{name}軌：不能拖、修頭尾、刪除、分割、改屬性（還是點得到、看得到屬性）",
           f"{name}軌鎖住中：不能改。按一下解鎖")
    for kind, name in (("overlays", "疊加"), ("music", "音樂"))
}
TRACK_OFF_OPACITY = 0.35  # 關掉的軌上的方塊淡成這樣（還看得到、點得到，一眼看出不算）

CACHE_ROOT = ""  # 空字串＝程式工作目錄

FFMPEG_MISSING = "需要 ffmpeg——按主視窗上方的「自動安裝 ffmpeg」即可"

MIN_PX_PER_SEC = 2.0
# E-33g：長片按〔整支〕也要塞得下（2 像素／秒時 40 分鐘要 4800 像素，視窗放不下）；
# 只有片長比視窗長時才會低於 MIN_PX_PER_SEC，最低到這裡（1100 像素寬約可放 3 小時）
FIT_MIN_PX_PER_SEC = 0.1
MAX_PX_PER_SEC = 400.0
DEFAULT_PX_PER_SEC = 40.0
ZOOM_STEP = 1.25

EDGE_PX = 6   # 字幕塊左右邊多少像素內算「抓到邊」
FADE_HANDLE_PX = 7  # 疊加塊淡入淡出把手（E-12e）：塊的上緣這麼高、把手左右這麼寬內算抓到
KEY_MARK_PX = 8     # 關鍵影格小菱形的寬高（E-13g2）
SNAP_PX = 8   # 離吸附點（播放頭、鄰句的邊）多少像素內就貼上去
MOVE_START_PX = 4  # 按住字幕塊身體移動超過這麼多像素才算「整句拖曳」，以內是點選
NUDGE_SEC = 0.1    # ←／→ 微調選取那句一次移動多少秒
NUDGE_BIG_SEC = 1.0  # 按住 Shift 時

# 刻度間距候選（秒）：挑讓兩個標籤之間至少 MIN_LABEL_PX 的最小那個。
TICK_STEPS = (0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1800, 3600)
MIN_LABEL_PX = 70


def tick_step(px_per_sec):
    """依縮放倍率挑刻度間距（秒）。"""
    for step in TICK_STEPS:
        if step * px_per_sec >= MIN_LABEL_PX:
            return step
    return TICK_STEPS[-1]


def ticks(start, end, px_per_sec):
    """[start, end] 秒之間的刻度時間（依 tick_step 對齊）。"""
    step = tick_step(px_per_sec)
    first = math.ceil(max(start, 0) / step - 1e-9)
    out = []
    k = first
    while k * step <= end + 1e-9:
        out.append(round(k * step, 3))
        k += 1
    return out


WAVE_LOADING = "正在分析波形…"
THUMB_LOADING = "正在抽縮圖…"
THUMB_WAITING = "等波形分析完就抽縮圖…"  # E-25c：縮圖排在波形後面，長片要等一陣子


def loading_note(text, ratio):
    """E-25c：「正在分析波形… 35%」。"""
    return f"{text} {int(max(0.0, min(float(ratio), 1.0)) * 100)}%"


def tick_label(seconds, step):
    """刻度標籤：一秒以下的間距帶一位小數；一小時以上加上小時（E-25b）。"""
    return playhead_mod.clock_text(seconds, 1 if step < 1 else 0)


ZOOM_SLIDER_STEPS = 100


def zoom_to_slider(px_per_sec, steps=ZOOM_SLIDER_STEPS):
    """縮放倍率 → 滑桿位置（0～steps，對數刻度：每一格放大的倍數一樣）。"""
    pps = min(max(float(px_per_sec), MIN_PX_PER_SEC), MAX_PX_PER_SEC)
    return int(round(math.log(pps / MIN_PX_PER_SEC) / math.log(MAX_PX_PER_SEC / MIN_PX_PER_SEC) * steps))


def slider_to_zoom(value, steps=ZOOM_SLIDER_STEPS):
    """滑桿位置 → 縮放倍率（zoom_to_slider 的反函數）。"""
    frac = min(max(value / steps, 0.0), 1.0)
    return MIN_PX_PER_SEC * (MAX_PX_PER_SEC / MIN_PX_PER_SEC) ** frac


def elide(text, font, width):
    """方塊放不下整段字時在尾巴加「…」（E-2；原本是硬切，看不出後面還有字）。"""
    return QFontMetrics(font).elidedText(text, Qt.ElideRight, max(int(width), 0))


def palette_theme(view):
    """時間軸照調色盤的底色判斷深淺（四頁籤與剪輯器版面的調色盤都適用）。"""
    base = view.palette().color(QPalette.ColorRole.Base)
    return "dark" if base.lightness() < 128 else "light"


def _palette_colors(view):
    """時間軸的配色：一律取 `subtitle/designtokens.py` 的色票名稱（E-2 起不寫死色碼）。"""
    t = {k: QColor(v) for k, v in designtokens.TOKENS[palette_theme(view)].items()}
    dark = palette_theme(view) == "dark"

    def alpha(color, a):
        c = QColor(color)
        c.setAlpha(a)
        return c

    return {
        "bg": t["bg.panel"],
        "row": t["bg.raised"],
        "text": t["text.secondary"],
        "tick": t["text.muted"],
        "note": t["text.secondary"],
        "wave": t["track.audio"],
        "cue": t["track.subtitle"],
        "cue_sel": t["track.subtitle"].lighter(122),
        "cue_sel_pen": t["text.primary"],
        "cue_text": t["track.text"],
        "cue_anim": t["track.text"],  # E-13d3：這句有自己的入場／出場動畫，塊的頭尾上角畫小三角
        "playhead": t["accent"],
        "snap_line": t["text.primary"],  # E-12m：吸附線（虛線，跟強調色實線的播放頭分得開）
        # 剪點：半透明（深色底要濃一點才看得到），邊線與剪點列的方塊不透明
        "cut": alpha(t["track.cut"], 80 if dark else 64),
        "cut_edge": t["track.cut"],
        # 接縫轉場重疊的那幾秒：斜線（跟剪點分得開）
        "seam": t["warning"],
        "overlays": t["track.overlay"],
        "music": t["track.audio"],
        "texts": t["track.title"],  # E-13f1b：文字軌
        "track_text": t["track.text"],
        "lock_hatch": alpha(t["track.text"], 110),  # E-12j：鎖住的軌上的斜線
        "overlay_label_bg": alpha(t["track.overlay"], 215),  # E-12n：疊加塊鋪了縮圖時，檔名底下墊一塊（看得清楚）
        "music_wave": alpha(t["track.text"], 130),  # E-12k：音樂塊上的波形（塊上的字色、半透明，檔名疊在上面看得清楚）
        # 疊加畫面的淡入淡出（E-12d）：塊的頭尾畫斜角，斜線上面「還透明」的那塊蓋上軌道底色，斜線用塊上的字色
        "fade": alpha(t["bg.raised"], 170),
        "fade_edge": t["track.text"],
        "track_sel_pen": t["text.primary"],
        # 入出點（E-10a）：強調色的淡底蓋住整個範圍，入點、出點畫實線
        "in_out": alpha(t["accent"], 46 if dark else 34),
        "in_out_edge": t["accent"],
        # 主片片段（E-10b）：片段之間用面板底色隔開（看得出切在哪），選取中的那段畫字的主色粗框
        "main_gap": t["bg.panel"],
        "main_sel": t["text.primary"],
        # 審片標記（E-10c）：尺規上的小旗子，跟剪點（紅）、入出點（強調色）分得開
        "marker": t["warning"],
    }


class _Row(QGraphicsItem):
    """一整列（寬度隨片長）；子類別實作 paint_range 只畫露出來的區間。"""

    def __init__(self, timeline, y, height):
        super().__init__()
        self.timeline = timeline
        self.row_y = y
        self.row_h = height
        self.setFlag(QGraphicsItem.ItemUsesExtendedStyleOption, True)

    def boundingRect(self):  # noqa: N802
        return QRectF(0, self.row_y, self.timeline.scene_width(), self.row_h)

    def update_geometry(self):
        self.prepareGeometryChange()
        self.update()

    def paint(self, painter, option, _widget=None):
        rect = option.exposedRect.intersected(self.boundingRect())
        if rect.isEmpty():
            return
        colors = self.timeline.colors
        painter.fillRect(rect, colors["row"])
        self.paint_range(painter, rect, colors)

    def paint_note(self, painter, text, colors):
        """在列的可見範圍左邊寫一行狀態（載入中、沒有音軌…）。"""
        left = self.timeline.visible_range()[0] * self.timeline.px_per_sec
        painter.setPen(colors["note"])
        painter.drawText(QRectF(left + 8, self.row_y, 600, self.row_h),
                         Qt.AlignVCenter | Qt.AlignLeft, text)

    def paint_range(self, painter, rect, colors):
        raise NotImplementedError


class RulerRow(_Row):
    def paint_range(self, painter, rect, colors):
        pps = self.timeline.px_per_sec
        step = tick_step(pps)
        painter.setPen(QPen(colors["tick"], 1))
        font = QFont(painter.font())
        font.setPixelSize(self.timeline.text_px(11))
        painter.setFont(font)
        for t in ticks(rect.left() / pps - step, rect.right() / pps + step, pps):
            x = t * pps
            painter.drawLine(QPointF(x, self.row_y + self.row_h - 7),
                             QPointF(x, self.row_y + self.row_h))
            painter.setPen(colors["text"])
            painter.drawText(QPointF(x + 3, self.row_y + 13), tick_label(t, step))
            painter.setPen(QPen(colors["tick"], 1))


class WaveRow(_Row):
    def paint_range(self, painter, rect, colors):
        peaks = self.timeline.peaks
        if peaks is None:
            self.paint_note(painter, self.timeline.wave_note, colors)
            return
        left, right = int(math.floor(rect.left())), int(math.ceil(rect.right()))
        if self.timeline.main_muted:  # E-12l：主片靜音，波形淡掉（跟關掉的軌一樣）
            painter.setOpacity(TRACK_OFF_OPACITY)
        columns = self.timeline.wave_columns(left, right)
        mid = self.row_y + self.row_h / 2
        half = self.row_h / 2 - 2
        painter.setPen(QPen(colors["wave"], 1))
        for i, (lo, hi) in enumerate(columns):
            if lo == 0 and hi == 0:
                continue
            x = left + i + 0.5
            painter.drawLine(QPointF(x, mid - hi / 32768.0 * half),
                             QPointF(x, mid - lo / 32768.0 * half))


class ThumbRow(_Row):
    def paint_range(self, painter, rect, colors):
        strip = self.timeline.filmstrip
        if strip is None:
            self.paint_note(painter, self.timeline.thumb_note, colors)
            return
        slot_w = self.timeline.thumb_slot_width()
        pps = self.timeline.px_per_sec
        first = int(math.floor(rect.left() / slot_w))
        last = int(math.ceil(rect.right() / slot_w))
        end = self.timeline.duration or strip.duration
        for k in range(max(first, 0), last + 1):
            x = k * slot_w
            center = (x + slot_w / 2) / pps
            if end and center > end:  # 片尾之後留空
                break
            frame = strip.nearest(center)
            if frame is None:
                continue
            pixmap = self.timeline.thumb_pixmap(frame[1])
            if pixmap is None or pixmap.isNull():
                continue
            target = QRectF(x, self.row_y, slot_w, self.row_h)
            painter.drawPixmap(target, pixmap, QRectF(pixmap.rect()))


class CutLaneRow(_Row):
    """剪點列的底色；還沒有剪點時寫一行怎麼用。方塊本身是 _make_cut_item 畫的。"""

    def paint_range(self, painter, rect, colors):
        if not self.timeline.cut_marks and self.timeline.inline_notes:
            self.paint_note(painter, CUT_LANE_NOTE, colors)


class TrackRow(_Row):
    """疊加軌／音樂軌的底色；還沒有素材時寫一行怎麼用。方塊本身是 _make_track_item 畫的。"""

    def __init__(self, timeline, kind):
        super().__init__(timeline, timeline.row_y[kind], timeline.row_h[kind])
        self.kind = kind

    def paint_range(self, painter, rect, colors):
        if not self.timeline.tracks[self.kind] and self.timeline.inline_notes:
            self.paint_note(painter, TRACK_NOTES[self.kind], colors)


class TimelineView(QGraphicsView):
    """時間軸：縮圖、波形、字幕塊、播放頭；點一下跳轉，Ctrl＋滾輪縮放。"""

    seekRequested = Signal(int)
    cueSelected = Signal(int)                    # 第幾句（set_cues 傳進來的清單位置）；-1＝取消選取
    mainSegmentSelected = Signal(int)            # 畫面軌上主片的第幾段（E-10b）；-1＝取消選取
    mainSegmentTrimmed = Signal(int, str, float)  # 主片第幾段的哪一邊（"start"／"end"）拖到第幾秒（E-10b）
    cueTimesChanged = Signal(int, float, float)  # 第幾句、新的開始、新的結束（秒）
    cutMarkToggled = Signal(int, bool)           # 第幾段剪點（set_cut_marks 的順序）、是否啟用
    cutMarkChanged = Signal(int, float, float)   # 第幾段剪點、拖完的開始、結束（秒）
    trackItemSelected = Signal(str, int)          # 哪一軌（"overlays"／"music"）、第幾段；-1＝取消選取
    trackItemMoved = Signal(str, int, float)      # 哪一軌、第幾段、拖完的開始（秒）
    trackItemDeleteRequested = Signal(str, int)   # 選取後按 Delete
    trackItemChanged = Signal(str, int, object)   # 哪一軌、第幾段、修過頭尾的新 dict
    textEditRequested = Signal(int)               # E-13f1b：雙擊文字軌的第幾段（改字）
    rowsChanged = Signal()                        # 換了列高（軌道標頭跟著重排）
    durationChanged = Signal(float)               # 換片子（片長 0＝沒有影片）
    zoomChanged = Signal(float)                   # 換了縮放（每秒幾像素）
    filesDropped = Signal(object, str, float)     # 拖進來的檔案路徑、落在哪一列（列名；列外是 ""）、第幾秒
    dropPreviewChanged = Signal(str)              # 拖曳中的落點預覽換了：一句話說會怎麼放（拖走或放下是 ""）
    trackLockRequested = Signal(str)              # 軌道標頭按了鎖頭（E-12j）：哪一軌
    trackToggleRequested = Signal(str)            # 軌道標頭按了眼睛／喇叭（E-12h）：哪一軌
    contextMenuRequested = Signal(object, str, str)  # 右鍵（E-12o）：螢幕座標、按在哪一列、選到什麼（"cue"／"track"／"main"／""）
    effectDropped = Signal(str, str, str, float)  # E-13c3a：效果區拖進來的（種類、代號、落在哪一列、第幾秒）
    mainKeyMoved = Signal(float, float)           # E-13g6：主片縮放的小菱形從第幾秒拖到第幾秒（原檔的秒數）
    fadeDragHint = Signal(str)                    # 拖淡入淡出把手（E-12e）：一句話寫現在幾秒（放開或放棄是 ""）

    def __init__(self, parent=None, heights=None, inline_notes=True):
        super().__init__(parent)
        # 列高：預設是四頁籤的；剪輯器版面傳 TALL_HEIGHTS。inline_notes＝在空的剪點列、素材軌上寫怎麼用
        # （剪輯器版面改寫在軌道標頭的提示裡，列上保持乾淨）
        self.row_y, self.row_h, self.total_h = row_layout(heights)
        self.inline_notes = inline_notes
        self.last_pick = ""        # 最後選的是字幕（"cue"）還是素材（"track"）：兩種可以同時選著，〔刪除〕刪最後選的
        # 拖檔案進來時的落點預覽（E-8c）：畫著的項目、這一次的落點與計畫、一句話的說明
        self.drop_items, self._drop_key, self._drop_plan, self.drop_hint = [], None, None, ""
        self._drop_chip_right = 0.0
        self.snap_enabled = True   # 拖曳時貼到播放頭、鄰句的邊（剪輯器工具列的〔吸附〕可以關）
        self.duration = 0.0
        self.px_per_sec = DEFAULT_PX_PER_SEC
        self.peaks = None
        self.filmstrip = None
        self.wave_note = "開啟影片後會在這裡畫出波形。"
        self.thumb_note = "開啟影片後會在這裡排出縮圖。"
        self.cues = []             # [(在 set_cues 清單裡的位置, cue)]，只放畫得出來的
        self._source = []          # set_cues 傳進來的整份清單（複本），拖曳規則要看鄰句
        self.selected = -1
        # 拖曳字幕塊：(第幾句, "start"/"end"/"body", 原本的開始, 原本的結束, 按下的秒數,
        # 按下的 x, 是否已經開始動)。抓身體要移動超過 MOVE_START_PX 才算拖（不然是點選）。
        self._edge_drag = None
        self._drag_times = None    # 拖曳中目前的 (開始, 結束)
        self.position_ms = 0
        self._fit_mode = False
        self._pixmaps = {}
        self._dragging = False

        self.scene_ = QGraphicsScene(self)
        self.setScene(self.scene_)
        self.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setRenderHint(QPainter.Antialiasing, False)
        self.setViewportUpdateMode(QGraphicsView.MinimalViewportUpdate)
        self.setFrameShape(QGraphicsView.NoFrame)
        # 沒按鍵時也要收到滑鼠移動，才能在碰到字幕塊的邊時換游標
        self.viewport().setMouseTracking(True)
        self.setFixedHeight(self.total_h + self.horizontalScrollBar().sizeHint().height() + 2)
        self.colors = _palette_colors(self)

        self.ruler = RulerRow(self, self.row_y["ruler"], self.row_h["ruler"])
        self.thumbs = ThumbRow(self, self.row_y["thumbs"], self.row_h["thumbs"])
        self.wave = WaveRow(self, self.row_y["wave"], self.row_h["wave"])
        self.cut_lane = CutLaneRow(self, self.row_y["cuts"], self.row_h["cuts"])
        for row in (self.ruler, self.thumbs, self.wave, self.cut_lane):
            self.scene_.addItem(row)
        self.cue_bg = QGraphicsRectItem()
        self.cue_bg.setPen(QPen(Qt.NoPen))
        self.scene_.addItem(self.cue_bg)
        self.cue_items = []
        self.cut_marks = []        # set_cut_marks 傳進來的剪點（複本）
        self.cut_items = []        # 每段剪點蓋在上面幾列的半透明區塊
        self.cut_lane_items = []   # 每段剪點在剪點列上的方塊（點、拖的對象）
        self.seam_spans = []       # 接縫轉場在原本時間軸上吃掉的地方（assemble.seam_overlaps）
        self.seam_items = []
        self.seam_label = ""       # 「溶接」「黑場」（寫在提示裡）
        # 拖曳剪點：(第幾段, "start"/"end"/"body", 原本的開始, 原本的結束, 按下的秒數, 按下的 x)
        self._cut_drag = None
        self.tracks = {kind: [] for kind in TRACK_ROWS}       # set_tracks 傳進來的（複本）
        self.track_items = {kind: [] for kind in TRACK_ROWS}  # 每段素材的方塊
        self.track_rows = {kind: TrackRow(self, kind) for kind in TRACK_ROWS}
        for row in self.track_rows.values():
            self.scene_.addItem(row)
        self.track_selected = None  # (哪一軌, 第幾段)
        # 拖曳素材：(哪一軌, 第幾段, 原本的開始, 按下的秒數, 按下的 x, 是否已經開始動)
        self._track_drag = None
        # 拖淡入淡出把手（E-12e）：(第幾段, "fade_in"/"fade_out", 按下時的 dict, 按下的秒, 原本幾秒)
        self._fade_drag = None
        self._key_drag = None  # E-13g5：拖關鍵影格小菱形 (哪一軌, 第幾段, 原本第幾秒, 原本的 dict, 按下的秒數)
        self._main_key_drag = None  # E-13g6：拖主片縮放的小菱形 (原本第幾秒, 按下的秒數, 原本的時間清單, 現在第幾秒)
        self._main_key_y = None  # 主片小菱形畫在哪一條（場景 y）；沒畫是 None
        self.tracks_off = set()  # 關掉的軌（E-12h；播放器那邊決定，這裡只照著畫）
        self.tracks_locked = set()  # 鎖住的軌（E-12j）：不能拖、修、拖淡入淡出把手
        # 音樂塊上的波形（E-12k）：音樂檔 → 峰值表（抽不到是 None，不再抽）；背景抽、抽好重畫音樂軌
        self.music_peaks = {}
        # 疊加塊上的縮圖（E-12n）：影片 → 縮圖條（抽不到是 None，不再抽）；背景抽、抽好重畫疊加軌
        self.overlay_strips = {}
        self.overlay_thumb_loader = OverlayThumbLoader(self)
        self.overlay_thumb_loader.ready.connect(self._on_overlay_strip)
        self.main_muted = False  # E-12l：主片靜音（「聲音」列的波形淡掉；播放器那邊決定）
        self.music_wave_loader = MusicWaveLoader(self)
        self.music_wave_loader.ready.connect(self._on_music_peaks)
        # 修頭尾：(哪一軌, 第幾段, "start"/"end", 原本的 dict, 原本那個邊的秒數, 按下的秒數)
        self._track_trim = None
        self.in_out = (None, None)  # 入點、出點（秒；None＝沒標），E-10a
        self.in_out_items = []
        self.main_segments = []     # 主片在畫面軌上的片段 [(開始, 結束)]（E-10b；cutmarks.main_segments）
        self.main_selected = -1
        self.main_items = []
        self.markers = []           # 審片標記 [{"t", "note"}]（E-10c）
        self.marker_items = []
        # 修主片片段的頭尾：(第幾段, "start"/"end", 原本的開始, 原本的結束, 按下的秒數)
        self._main_trim = None
        self.playhead = QGraphicsLineItem()
        self.playhead.setZValue(10)
        self.scene_.addItem(self.playhead)
        # 吸附線（E-12m，照剪映、Premiere）：拖曳時吸到播放頭或別的東西的邊，在吸附點畫一條貫穿各列的虛線
        self.snap_line = QGraphicsLineItem()
        self.snap_line.setZValue(11)
        self.snap_line.setVisible(False)
        self.scene_.addItem(self.snap_line)
        self.snap_line_at = None  # 吸附線在第幾秒（沒吸到是 None）
        self._relayout()

    # ---- 對外 ----------------------------------------------------------

    def set_row_heights(self, heights, inline_notes=None):
        """換列高（剪輯器版面把軌道加高）；inline_notes 給了就一起換。已經放上去的東西照新的列重排。"""
        self.row_y, self.row_h, self.total_h = row_layout(heights)
        if inline_notes is not None:
            self.inline_notes = inline_notes
        rows = {"ruler": self.ruler, "thumbs": self.thumbs, "wave": self.wave, "cuts": self.cut_lane,
                **self.track_rows}
        for name, row in rows.items():
            row.row_y, row.row_h = self.row_y[name], self.row_h[name]
        self.setFixedHeight(self.total_h + self.horizontalScrollBar().sizeHint().height() + 2)
        self._pixmaps.clear()
        self._relayout()
        self.rowsChanged.emit()

    def scene_width(self):
        return max(self.duration * self.px_per_sec, 1.0)

    def set_duration(self, seconds):
        self.duration = max(float(seconds), 0.0)
        self._relayout()
        self.durationChanged.emit(self.duration)

    def set_peaks(self, peaks, note=""):
        self.peaks = peaks
        if note:
            self.wave_note = note
        self.wave.update()

    def set_loading(self, kind, ratio):
        """E-25c：還在抽的那一列寫上做到幾成；資料已經到了就不動。回傳寫上去的字（沒寫是空字串）。"""
        if kind == "wave" and self.peaks is None:
            self.wave_note = loading_note(WAVE_LOADING, ratio)
            self.wave.update()
            return self.wave_note
        if kind == "thumbs" and self.filmstrip is None:
            self.thumb_note = loading_note(THUMB_LOADING, ratio)
            self.thumbs.update()
            return self.thumb_note
        return ""

    def set_filmstrip(self, strip, note=""):
        self.filmstrip = strip
        self._pixmaps.clear()
        if note:
            self.thumb_note = note
        self.thumbs.update()

    def set_cues(self, cues, keep_selection=False):
        """換一份字幕。keep_selection：同一份字幕改過時間後重畫，選取留著。"""
        self._source = [dict(c) for c in (cues or [])]
        self.cues = [(i, c) for i, c in enumerate(self._source)
                     if float(c.get("end", 0)) > float(c.get("start", 0))]
        if not keep_selection or not any(i == self.selected for i, _c in self.cues):
            self.selected = -1
        self._edge_drag = self._drag_times = None
        self._build_cues()

    def set_cut_marks(self, marks):
        """換一組剪點（cutmarks.plan 的 marks；空清單＝不顯示）。"""
        self.cut_marks = [dict(m) for m in (marks or [])
                          if float(m["end"]) > float(m["start"])]
        self._cut_drag = None
        self._build_cut_marks()
        self.cut_lane.update()

    def set_in_out(self, mark_in=None, mark_out=None):
        """
        畫入點、出點（E-10a，秒；None＝沒標）：兩個都有時整段範圍蓋一層淡淡的強調色，
        只標一邊時只畫那一條線。不接滑鼠（點下去照樣是移播放頭、點字幕）。
        """
        self.in_out = (None if mark_in is None else float(mark_in),
                       None if mark_out is None else float(mark_out))
        self._build_in_out()

    def in_out_rects(self):
        """入出點畫在畫面上的樣子（測試用）：[(種類, QRectF 或 線段 x)]，種類是 "range"／"in"／"out"。"""
        out = []
        for item in self.in_out_items:
            kind = item.data(0)
            out.append((kind, item.rect() if kind == "range" else item.line().x1()))
        return out

    def _build_in_out(self):
        for item in self.in_out_items:
            self.scene_.removeItem(item)
        self.in_out_items = []
        mark_in, mark_out = self.in_out
        pps = self.px_per_sec
        if mark_in is not None and mark_out is not None and mark_out > mark_in:
            band = QGraphicsRectItem(mark_in * pps, 0, (mark_out - mark_in) * pps, self.total_h)
            band.setBrush(QBrush(self.colors["in_out"]))
            band.setPen(QPen(Qt.NoPen))
            band.setZValue(8)
            band.setAcceptedMouseButtons(Qt.NoButton)
            band.setData(0, "range")  # 不設提示：蓋在字幕塊上面，會搶掉字幕塊自己的提示
            self.scene_.addItem(band)
            self.in_out_items.append(band)
        for kind, t in (("in", mark_in), ("out", mark_out)):
            if t is None:
                continue
            line = QGraphicsLineItem(t * pps, 0, t * pps, self.total_h)
            line.setPen(QPen(self.colors["in_out_edge"], 2))
            line.setZValue(9)
            line.setAcceptedMouseButtons(Qt.NoButton)
            line.setData(0, kind)
            self.scene_.addItem(line)
            self.in_out_items.append(line)

    def set_main_segments(self, segments, selected=None):
        """
        換主片在畫面軌上的片段（E-10b）。selected 給了就改選那一段（-1＝取消）；沒給時原本選的那段不在了就取消。
        """
        self.main_segments = [(float(a), float(b)) for a, b in (segments or ())]
        self._main_trim = None
        index = self.main_selected if selected is None else int(selected)
        self.select_main_segment(index if 0 <= index < len(self.main_segments) else -1)

    def select_main_segment(self, index):
        """選取主片的第 index 段（-1＝取消）。選了就是「最後選的」（〔刪除〕、Ctrl+B 跟著它）。"""
        new = index if 0 <= index < len(self.main_segments) else -1
        changed = new != self.main_selected
        self.main_selected = new
        if new >= 0:
            # 一次只選一種（字幕、素材、主片片段）：屬性面板與〔刪除〕不會對到別的東西
            if self.selected >= 0:
                self.select_cue(-1, seek=False)
            if self.track_selected is not None:
                self.select_track_item("", -1, seek=False)
            self.last_pick = "main"
        self._build_main()
        if changed:
            self.mainSegmentSelected.emit(new)

    def main_rects(self):
        """每一段主片在畫面軌上的框（測試用）：[(QRectF, 是否選取中)]。"""
        return [(item.rect(), item.data(0)) for item in self.main_items]

    def main_hit(self, view_pos):
        """視窗座標落在畫面軌主片的哪一段、哪裡：(第幾段, "start"/"end"/"body")；不在片段上（剪掉的地方）是 None。"""
        scene = self.mapToScene(int(view_pos.x()), int(view_pos.y()))
        if not self.row_y["thumbs"] <= scene.y() <= self.row_y["thumbs"] + self.row_h["thumbs"]:
            return None
        t = scene.x() / self.px_per_sec
        tol = EDGE_PX / self.px_per_sec
        hits = []
        for index, (start, end) in enumerate(self.main_segments):
            part = cueedit.edge_at(start, end, t, tol)
            if part is not None:
                hits.append((part == cueedit.BODY, not start <= t <= end, index, part))
        if not hits:
            return None
        hits.sort()
        return hits[0][2], hits[0][3]

    def _build_main(self):
        for item in self.main_items:
            self.scene_.removeItem(item)
        self.main_items = []
        self._main_key_y = None  # E-13g6：底下畫了小菱形才記
        pps = self.px_per_sec
        y, h = self.row_y["thumbs"], self.row_h["thumbs"]
        for index, (start, end) in enumerate(self.main_segments):
            selected = index == self.main_selected
            box = QGraphicsRectItem(start * pps + 1, y + 1, max((end - start) * pps - 2, 1.0), h - 2)
            box.setBrush(QBrush(Qt.NoBrush))
            box.setPen(QPen(self.colors["main_sel" if selected else "main_gap"], 2.5 if selected else 2))
            box.setZValue(7 if selected else 6)
            box.setAcceptedMouseButtons(Qt.NoButton)
            box.setData(0, selected)
            self.scene_.addItem(box)
            self.main_items.append(box)
        note = getattr(self, "main_effects_note", "")
        if note and self.main_segments:  # E-13e2b：主片有畫面特效時，畫面軌左上角一個小標籤
            font = QFont(self.font())
            font.setPixelSize(self.text_px(designtokens.FONT_PX["small"]))
            text = elide(f"特效 {note}", font, 260)
            fm = QFontMetrics(font)
            w, lh = fm.horizontalAdvance(text) + 10, fm.height() + 4
            x0 = self.main_segments[0][0] * pps + 4
            chip = QGraphicsRectItem(x0, y + 4, w, lh)
            tokens = designtokens.TOKENS[palette_theme(self)]
            chip.setBrush(QBrush(QColor(tokens["accent"])))
            chip.setPen(QPen(Qt.NoPen))
            chip.setZValue(7.5)
            chip.setAcceptedMouseButtons(Qt.NoButton)
            chip.setToolTip(f"主片的畫面特效：{note}（屬性面板「畫面特效」可以調）")
            chip.setData(0, "main_effects")
            label = QGraphicsSimpleTextItem(text, chip)
            label.setFont(font)
            label.setBrush(QBrush(QColor(tokens["accent.text"])))
            label.setPos(x0 + 5, y + 6)
            self.scene_.addItem(chip)
            self.main_items.append(chip)
        times = getattr(self, "main_key_times", [])
        if times and self.main_segments:  # E-13g4b2：主片縮放的關鍵影格（同疊加塊下緣的小菱形）
            r = KEY_MARK_PX / 2.0
            ym = y + h - r - 2
            self._main_key_y = ym
            for t in times:
                x = t * pps
                mark = QGraphicsPolygonItem(QPolygonF([QPointF(x, ym - r), QPointF(x + r, ym), QPointF(x, ym + r),
                                                       QPointF(x - r, ym)]))
                mark.setBrush(QBrush(self.colors["track_sel_pen"]))
                mark.setPen(QPen(self.colors["fade_edge"], 1))
                mark.setZValue(7.5)
                mark.setAcceptedMouseButtons(Qt.NoButton)
                mark.setToolTip(f"主片縮放的關鍵影格（{t:.2f} 秒；左右拖改時間，屬性面板「主片段」可以改值）")
                mark.setData(0, "main_key")
                mark.setData(1, x)
                self.scene_.addItem(mark)
                self.main_items.append(mark)

    def set_main_key_times(self, times):
        """E-13g4b2：主片縮放關鍵影格的時間（原檔的第幾秒）：畫面軌下緣每個一個小菱形。"""
        times = [float(t) for t in (times or ())]
        if times != getattr(self, "main_key_times", []):
            self.main_key_times = times
            self._build_main()

    def main_key_at(self, view_pos):
        """E-13g6：視窗座標有沒有抓到主片縮放的小菱形：回傳那個關鍵影格是原檔第幾秒，沒有回傳 None。"""
        times = getattr(self, "main_key_times", [])
        if not times or self._main_key_y is None or not self.main_segments:
            return None
        scene = self.mapToScene(int(view_pos.x()), int(view_pos.y()))
        r = KEY_MARK_PX / 2.0
        if abs(scene.y() - self._main_key_y) > r + 2:
            return None
        best = None
        for t in times:
            gap = abs(scene.x() - t * self.px_per_sec)
            if gap <= r + 2 and (best is None or gap < best[0]):
                best = (gap, t)
        return best[1] if best else None

    def main_key_marks(self):
        """畫面軌上畫著的縮放小菱形的 x（測試用）。"""
        return [item.data(1) for item in self.main_items if item.data(0) == "main_key"]

    def set_main_effects_note(self, note):
        """E-13e2b：主片畫面特效的一句話（vfx.describe）；空字串＝不畫標籤。"""
        if note != getattr(self, "main_effects_note", ""):
            self.main_effects_note = note
            self._build_main()

    def main_effects_chip(self):
        """畫著的主片特效標籤的字（測試用）；沒有回傳 ""。"""
        for item in self.main_items:
            if item.data(0) == "main_effects":
                return item.childItems()[0].text()
        return ""

    def set_markers(self, markers):
        """換審片標記（E-10c）：尺規上畫小旗子＋往下一條虛線，滑鼠停著看備註。不接滑鼠（點尺規照樣移播放頭）。"""
        self.markers = [dict(m) for m in (markers or ())]
        self._build_markers()

    def marker_xs(self):
        """每個標記畫在場景裡的 x（測試用）。"""
        return [item.data(0) for item in self.marker_items]

    def _build_markers(self):
        for item in self.marker_items:
            self.scene_.removeItem(item)
        self.marker_items = []
        pps = self.px_per_sec
        top = self.row_y["ruler"]
        color = self.colors["marker"]
        for i, m in enumerate(self.markers):
            x = float(m["t"]) * pps
            path = QPainterPath()
            path.moveTo(x, top + 2)
            path.lineTo(x + 7, top + 2)
            path.lineTo(x + 7, top + 9)
            path.lineTo(x + 3.5, top + 12)
            path.lineTo(x, top + 9)
            path.closeSubpath()
            flag = QGraphicsPathItem(path)
            flag.setBrush(QBrush(color))
            flag.setPen(QPen(Qt.NoPen))
            flag.setZValue(9)
            flag.setAcceptedMouseButtons(Qt.NoButton)
            flag.setData(0, x)
            flag.setToolTip(f"標記 {i + 1}：{m.get('note') or '（沒有備註）'}")
            line = QGraphicsLineItem(x, top + 12, x, self.total_h, flag)
            faint = QColor(color)
            faint.setAlpha(110)
            line.setPen(QPen(faint, 1, Qt.DashLine))
            line.setAcceptedMouseButtons(Qt.NoButton)
            self.scene_.addItem(flag)
            self.marker_items.append(flag)

    def set_seam_overlaps(self, spans, label=""):
        """
        在剪點列標出接縫轉場吃掉的地方（輸出時前後兩截疊在一起淡換）：[(開始, 結束), ...]，
        空清單＝不標。label 是轉場的名字，寫在滑鼠提示裡。
        """
        self.seam_spans = [(float(a), float(b)) for a, b in (spans or []) if float(b) > float(a)]
        self.seam_label = label
        self._build_seams()

    def seam_rects(self):
        """每一截接縫轉場在剪點列上的矩形（給測試用）。"""
        return [item.rect() for item in self.seam_items]

    def set_tracks(self, overlays, music, texts=()):
        """換一份疊加軌、音樂軌與文字軌（assemble 時間軸的 overlays／music／texts）。同一段還在就保留選取。"""
        self.tracks = {"overlays": [dict(x) for x in (overlays or [])],
                       "music": [dict(x) for x in (music or [])],
                       "texts": [dict(x) for x in (texts or [])]}
        if self.track_selected and self.track_selected[1] >= len(self.tracks[self.track_selected[0]]):
            self.track_selected = None
        self._track_drag = self._track_trim = None
        self._build_tracks()
        for row in self.track_rows.values():
            row.update()

    def set_tracks_off(self, off):
        """哪幾軌關掉了（E-12h）：上面的方塊淡掉，標頭的圖示跟著換。"""
        off = set(off or ())
        if off != self.tracks_off:
            self.tracks_off = off
            self._build_tracks()
            self.rowsChanged.emit()  # 標頭重畫

    def set_main_muted(self, muted):
        """主片靜音（E-12l）：「聲音」列的波形淡掉。"""
        muted = bool(muted)
        if muted != self.main_muted:
            self.main_muted = muted
            self.wave.update()

    def set_tracks_locked(self, locked):
        """哪幾軌鎖住了（E-12j）：上面的方塊畫斜線、不能拖，標頭的鎖頭跟著換。"""
        locked = set(locked or ())
        if locked != self.tracks_locked:
            self.tracks_locked = locked
            self._track_drag = self._track_trim = self._fade_drag = self._key_drag = self._main_key_drag = None
            self._build_tracks()
            self.rowsChanged.emit()  # 標頭重畫

    def track_rects(self, kind):
        """某一軌每段素材的方塊（給測試用；順序同 set_tracks 傳進來的）。"""
        return [item.rect() for item in self.track_items[kind]]

    def track_span(self, kind, index):
        """某一段素材目前佔的 (開始, 結束)；拖曳中回傳拖到的位置。"""
        return assemble_mod.item_span(kind, self.tracks[kind][index], self.duration)

    def track_hit(self, view_pos):
        """
        視窗座標落在哪一軌的哪一段：(哪一軌, 第幾段)，不在方塊上是 None。重疊時後加的
        在上面（跟畫面一致）。
        """
        scene = self.mapToScene(int(view_pos.x()), int(view_pos.y()))
        pps = self.px_per_sec
        for kind in TRACK_ROWS:
            if self.row_h[kind] <= 0 or not self.row_y[kind] <= scene.y() <= self.row_y[kind] + self.row_h[kind]:
                continue
            t = scene.x() / pps
            for index in range(len(self.tracks[kind]) - 1, -1, -1):
                start, end = self.track_span(kind, index)
                if start <= t <= max(end, start + 2.0 / pps):
                    return kind, index
            return None
        return None

    def track_part(self, view_pos):
        """
        視窗座標落在哪一段素材的哪裡：(哪一軌, 第幾段, "start"/"end"/"body")，不在方塊上
        是 None。抓邊照畫出來的寬度算；不能修的邊（循環音樂的尾巴）算身體。
        """
        hit = self.track_hit(view_pos)
        if hit is None:
            return None
        kind, index = hit
        pps = self.px_per_sec
        t = self.mapToScene(int(view_pos.x()), int(view_pos.y())).x() / pps
        start, end = self.track_span(kind, index)
        part = cueedit.edge_at(start, max(end, start + 2.0 / pps), t, EDGE_PX / pps) or cueedit.BODY
        if part != cueedit.BODY and part not in assemble_mod.trimmable_edges(kind, self.tracks[kind][index]):
            part = cueedit.BODY
        return kind, index, part

    def fade_handle_at(self, view_pos):
        """
        視窗座標有沒有抓到選取中那段素材的淡入淡出把手（E-12e 疊加、E-12f 音樂）：
        回傳 (第幾段, "fade_in"/"fade_out") 或 None（哪一軌就是 track_selected 那一軌）。
        把手在斜角的頂點（沒淡的時候就在塊的左上、右上角）；只算塊的上緣 FADE_HANDLE_PX 高（下面照舊是修頭尾的邊）。
        """
        sel = self.track_selected
        if not sel or sel[0] not in assemble_mod.TRACK_KINDS or not 0 <= sel[1] < len(self.tracks[sel[0]]):
            return None
        kind = sel[0]
        if kind in self.tracks_locked:  # E-12j：鎖住的軌沒有把手
            return None
        scene = self.mapToScene(int(view_pos.x()), int(view_pos.y()))
        top = self.row_y[kind] + 2
        if not top - 1 <= scene.y() <= top + FADE_HANDLE_PX:
            return None
        best = None
        for key, x in self.fade_handle_x(sel[1], kind).items():
            gap = abs(scene.x() - x)
            if gap <= FADE_HANDLE_PX and (best is None or gap < best[0]):
                best = (gap, key)
        return (sel[1], best[1]) if best else None

    def key_handle_at(self, view_pos):
        """
        E-13g5：視窗座標有沒有抓到選取中那段素材（疊加、音樂）的關鍵影格小菱形：回傳 (第幾段, 那個關鍵影格是這一段
        裡的第幾秒) 或 None。只認塊下緣那一條（菱形畫在那裡）；鎖住的軌不給拖。
        """
        sel = self.track_selected
        if not sel or sel[0] not in ("overlays", "music") or not 0 <= sel[1] < len(self.tracks[sel[0]]):
            return None
        kind, index = sel
        if kind in self.tracks_locked:
            return None
        scene = self.mapToScene(int(view_pos.x()), int(view_pos.y()))
        r = KEY_MARK_PX / 2.0
        y = self.row_y[kind] + self.row_h[kind] - 2 - r - 2  # 同 _draw_key_marks：塊的下緣往上
        if abs(scene.y() - y) > r + 2:
            return None
        pps = self.px_per_sec
        start, end = self.track_span(kind, index)
        best = None
        for t in assemble_mod.key_times(kind, self.tracks[kind][index]):
            gap = abs(scene.x() - (start + min(t, end - start)) * pps)
            if gap <= r + 2 and (best is None or gap < best[0]):
                best = (gap, t)
        return (index, best[1]) if best else None

    def fade_handle_x(self, index, kind="overlays"):
        """第幾段素材的兩個把手在場景上的 x：{"fade_in": 淡完那一點, "fade_out": 開始淡出那一點}。"""
        pps = self.px_per_sec
        start, end = self.track_span(kind, index)
        fades = assemble_mod.overlay_fades(self.tracks[kind][index], end - start)
        return {"fade_in": (start + fades.get("fade_in", 0.0)) * pps,
                "fade_out": (end - fades.get("fade_out", 0.0)) * pps}

    def _track_snap_targets(self, kind, index):
        """拖素材時的吸附點：播放頭、字幕的邊、別段素材的頭尾（兩軌都算）。"""
        targets = [self.position_ms / 1000.0]
        for _i, cue in self.cues:
            targets += [float(cue["start"]), float(cue["end"])]
        for other in TRACK_ROWS:
            for k in range(len(self.tracks[other])):
                if (other, k) != (kind, index):
                    targets += list(self.track_span(other, k))
        return targets

    # ----- 拖檔案進來（剪輯器版面 E-4：素材庫、檔案總管都行） -----
    def drop_target(self, view_pos):
        """視窗座標 → (落在哪一列, 第幾秒)：列名照 row_y（列外是 ""），秒數夾在 0～片長。"""
        scene = self.mapToScene(int(view_pos.x()), int(view_pos.y()))
        row = next((name for name, top in self.row_y.items()
                    if top <= scene.y() < top + self.row_h.get(name, 0)), "")
        seconds = max(0.0, scene.x() / self.px_per_sec)
        if self.duration > 0:
            seconds = min(seconds, self.duration)
        return row, round(seconds, 3)

    @staticmethod
    def _local_files(event):
        data = event.mimeData()
        if not data.hasUrls():
            return []
        return [u.toLocalFile() for u in data.urls() if u.isLocalFile()]

    @staticmethod
    def _effect(event):
        """效果區拖進來的 (種類, 代號)；不是就 None（E-13c3a）。"""
        data = event.mimeData()
        if not data.hasFormat(effectdrop.MIME):
            return None
        return effectdrop.decode(bytes(data.data(effectdrop.MIME)))

    def dragEnterEvent(self, event):  # noqa: N802
        self.dragMoveEvent(event)

    def dragMoveEvent(self, event):  # noqa: N802
        effect = self._effect(event)
        if self.duration > 0 and effect:
            event.acceptProposedAction()  # 落點不對也收著：預覽寫原因，放下才不做
            self.show_effect_preview(effect, event.position().toPoint())
            return
        paths = self._local_files(event)
        if self.duration > 0 and paths:
            event.acceptProposedAction()
            self.show_drop_preview(paths, event.position().toPoint())
        else:
            self.clear_drop_preview()
            event.ignore()

    def dragLeaveEvent(self, event):  # noqa: N802
        self.clear_drop_preview()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):  # noqa: N802
        self.clear_drop_preview()
        effect = self._effect(event)
        if effect and self.duration > 0:
            row, seconds = self.drop_target(event.position().toPoint())
            event.acceptProposedAction()
            self.effectDropped.emit(effect[0], effect[1], row, seconds)
            return
        paths = self._local_files(event)
        if self.duration <= 0 or not paths:
            event.ignore()
            return
        row, seconds = self.drop_target(event.position().toPoint())
        event.acceptProposedAction()
        self.filesDropped.emit(paths, row, seconds)

    # ----- 拖曳的落點預覽（E-8c） -----
    def show_drop_preview(self, paths, view_pos):
        """
        拖曳中：在會落下的那一秒畫一條直線，會放上去的軌道各畫一個標籤（幾個、從第幾秒）；這一列不收的
        在滑鼠那一列畫紅色標籤。規則跟真的放（`PlayerPanel.drop_files`）是同一套（`mediabin.drop_plan`）。
        回傳 (列, 秒, 計畫)；同一個落點不重畫。
        """
        row, seconds = self.drop_target(view_pos)
        key = (tuple(paths), row, seconds, self.px_per_sec)
        if key == self._drop_key:
            return row, seconds, self._drop_plan
        self.clear_drop_preview(notify=False)
        plan = mediabin.drop_plan(paths, row)
        self._drop_key, self._drop_plan = key, plan
        t = {k: QColor(v) for k, v in designtokens.TOKENS[palette_theme(self)].items()}
        x = seconds * self.px_per_sec
        if plan["main"] and not (plan["overlays"] or plan["music"]):
            x = self.duration * self.px_per_sec  # E-11d2：只有要接片的，線畫在主片片尾（接在那裡）
        line = QGraphicsLineItem(x, self.row_y["thumbs"], x, self.total_h)
        line.setPen(QPen(t["accent"], 2))
        line.setZValue(8)
        self.scene_.addItem(line)
        self.drop_items.append(line)
        when = tick_label(seconds, 0.1)
        for track in ("overlays", "music"):
            if plan[track]:
                self._drop_chip(track, x, f"＋{len(plan[track])} 個（從 {when}）", t["accent"], t["accent.text"],
                                "accept")
        if plan["main"]:
            end = self.duration * self.px_per_sec
            self._drop_chip("thumbs", max(0.0, end - 4), f"＋{len(plan['main'])} 支接到主片後面", t["accent"],
                            t["accent.text"], "accept")
        if plan["refused"] and row in self.row_y and row != "ruler":
            offset = self._drop_chip_right if plan.get(row) else x
            self._drop_chip(row, offset, mediabin.refused_note(row, plan["refused"]), t["track.cut"],
                            t["track.text"], "refuse")
        self.drop_hint = mediabin.drop_hint(plan, row)
        self.dropPreviewChanged.emit(self.drop_hint)
        return row, seconds, plan

    # ----- 效果區拖進來的落點預覽（E-13c3a） -----
    SEAM_SNAP_PX = 10  # 放在接縫左右幾像素內都算放在接縫上

    def effect_seam(self, seconds):
        """seconds 對到哪一個接縫（effectdrop.seam_hit 的結果）；播放器沒給接縫（還沒剪點）回傳 None。"""
        finder = getattr(self, "seam_finder", None)
        return finder(seconds, self.SEAM_SNAP_PX / self.px_per_sec) if finder else None

    def show_effect_preview(self, effect, view_pos):
        """
        拖轉場時：落在接縫上就把那一塊接縫框起來、寫「轉場改成 XX（第 k 段）」；不在接縫上在剪點列寫一句原因。
        回傳對到的接縫（effectdrop.seam_hit）或 None。同一個落點不重畫。
        """
        if effect[0] == "vfx":
            return self.show_vfx_preview(effect[1], view_pos)
        if effect[0] == "text":
            return self.show_text_preview(effect[1], view_pos)
        _row, seconds = self.drop_target(view_pos)
        hit = self.effect_seam(seconds)
        key = ("effect", effect, hit["at"] if hit else None, None if hit else round(seconds, 1), self.px_per_sec)
        if key == self._drop_key:
            return hit
        self.clear_drop_preview(notify=False)
        self._drop_key = key
        t = {k: QColor(v) for k, v in designtokens.TOKENS[palette_theme(self)].items()}
        name = effectdrop.TRANSITION_NAMES[effect[1]]
        pps = self.px_per_sec
        if hit:
            gap_start, gap_end = hit["gap"]
            rect = QRectF(gap_start * pps - 2, self.row_y["thumbs"], max((gap_end - gap_start) * pps, 0.0) + 4,
                          self.row_y["cuts"] + self.row_h["cuts"] - self.row_y["thumbs"])
            box = QGraphicsRectItem(rect)
            box.setPen(QPen(t["accent"], 2))
            box.setBrush(QBrush(Qt.NoBrush))
            box.setZValue(8)
            self.scene_.addItem(box)
            self.drop_items.append(box)
            self.drop_hint = f"放開：第 {hit['index'] + 1} 段進場的接縫改用{name}（其他接縫不變）"
            self._drop_chip("cuts", gap_end * pps, f"{name}（第 {hit['index'] + 1} 段）", t["accent"],
                            t["accent.text"], "accept")
        else:
            self.drop_hint = "轉場要放在兩段之間的接縫上（剪點那一列有斜線或缺口的地方）；先要有剪點才有接縫"
            self._drop_chip("cuts", seconds * pps, "放在接縫上", t["track.cut"], t["track.text"], "refuse")
        self.dropPreviewChanged.emit(self.drop_hint)
        return hit

    def show_text_preview(self, code, view_pos):
        """
        E-13f2：拖文字模板時，落在文字列上就在那一秒畫一條線、寫「放一段文字」；其他列寫原因（文字列高 0 的四頁籤
        一律不收）。回傳開始的秒數（effectdrop.text_target）或 None。
        """
        row, seconds = self.drop_target(view_pos)
        at = effectdrop.text_target(row, seconds, self.duration) if self.row_h["texts"] > 0 else None
        key = ("text", code, at, None if at is not None else (row, round(seconds, 1)), self.px_per_sec)
        if key == self._drop_key:
            return at
        self.clear_drop_preview(notify=False)
        self._drop_key = key
        t = {k: QColor(v) for k, v in designtokens.TOKENS[palette_theme(self)].items()}
        pps = self.px_per_sec
        if at is not None:
            line = QGraphicsLineItem(at * pps, self.row_y["texts"], at * pps, self.row_y["texts"] + self.row_h["texts"])
            line.setPen(QPen(t["accent"], 2))
            line.setZValue(8)
            self.scene_.addItem(line)
            self.drop_items.append(line)
            self.drop_hint = f"放開：從 {tick_label(at, 0.1)} 放一段文字（放好在右邊的屬性改字）"
            self._drop_chip("texts", at * pps, "放一段文字", t["accent"], t["accent.text"], "accept")
        else:
            self.drop_hint = "文字模板要放在時間軸的「文字」那一列"
            chip_row = "texts" if self.row_h["texts"] > 0 else "cuts"
            self._drop_chip(chip_row, seconds * pps, "放在文字列", t["track.cut"], t["track.text"], "refuse")
        self.dropPreviewChanged.emit(self.drop_hint)
        return at

    def show_vfx_preview(self, code, view_pos):
        """
        E-13e2b：拖畫面特效時，落在主片（畫面軌）或疊加的某一段上就框起來、寫「加上 黑白」；
        其他地方寫原因。回傳 effectdrop.vfx_target 的結果。
        """
        row, seconds = self.drop_target(view_pos)
        target = effectdrop.vfx_target(row, seconds, self.tracks["overlays"], self.duration)
        key = ("vfx", code, target, None if target else (row, round(seconds, 1)), self.px_per_sec)
        if key == self._drop_key:
            return target
        self.clear_drop_preview(notify=False)
        self._drop_key = key
        t = {k: QColor(v) for k, v in designtokens.TOKENS[palette_theme(self)].items()}
        name = vfx.KINDS[code]
        pps = self.px_per_sec
        if target:
            kind, index = target
            start, end = (0.0, self.duration) if kind == "main" else self.track_span("overlays", index)
            row_name = "thumbs" if kind == "main" else "overlays"
            box = QGraphicsRectItem(QRectF(start * pps, self.row_y[row_name], max((end - start) * pps, 2.0),
                                           self.row_h[row_name]))
            box.setPen(QPen(t["accent"], 2))
            box.setBrush(QBrush(Qt.NoBrush))
            box.setZValue(8)
            self.scene_.addItem(box)
            self.drop_items.append(box)
            who = "主片（整支）" if kind == "main" else f"第 {index + 1} 段疊加"
            self.drop_hint = f"放開：{who}加上{name}（已經有就不變；強度在屬性面板調）"
            self._drop_chip(row_name, seconds * pps, f"加上{name}", t["accent"], t["accent.text"], "accept")
        else:
            self.drop_hint = "畫面特效要放在畫面軌（主片）或疊加軌的某一段上"
            chip_row = row if row in self.row_y and row != "ruler" else "thumbs"
            self._drop_chip(chip_row, seconds * pps, "放在主片或疊加上", t["track.cut"], t["track.text"], "refuse")
        self.dropPreviewChanged.emit(self.drop_hint)
        return target

    def _drop_chip(self, row, x, text, bg, fg, kind):
        font = QFont(self.font())
        font.setPixelSize(self.text_px(designtokens.FONT_PX["small"]))
        top, height = self.row_y[row], self.row_h[row]
        h = min(height - 4, QFontMetrics(font).height() + 6)
        label = elide(text, font, 320)
        w = QFontMetrics(font).horizontalAdvance(label) + 12
        left = max(0.0, min(x + 4, self.scene_.sceneRect().width() - w))
        rect = QRectF(left, top + (height - h) / 2, w, h)
        path = QPainterPath()
        path.addRoundedRect(rect, designtokens.RADIUS["clip"], designtokens.RADIUS["clip"])
        chip = QGraphicsPathItem(path)
        chip.setBrush(QBrush(bg))
        chip.setPen(QPen(Qt.NoPen))
        chip.setZValue(9)
        chip.setData(0, kind)
        chip.setToolTip(text)
        caption = QGraphicsSimpleTextItem(label, chip)
        caption.setFont(font)
        caption.setBrush(QBrush(fg))
        caption.setPos(rect.left() + 6, rect.top() + (h - QFontMetrics(font).height()) / 2)
        self.scene_.addItem(chip)
        self.drop_items.append(chip)
        self._drop_chip_right = rect.right() + 4
        return chip

    def drop_chips(self):
        """畫著的預覽標籤：[(哪一列, "accept"／"refuse", 字)]（給測試用）。"""
        out = []
        for item in self.drop_items:
            if isinstance(item, QGraphicsPathItem):
                row = next((name for name, top in self.row_y.items()
                            if top <= item.boundingRect().center().y() < top + self.row_h.get(name, 0)), "")
                text = item.childItems()[0].text() if item.childItems() else ""
                out.append((row, item.data(0), text))
        return out

    def clear_drop_preview(self, notify=True):
        for item in self.drop_items:
            self.scene_.removeItem(item)
        had = bool(self.drop_items) or bool(self.drop_hint)
        self.drop_items, self._drop_key, self._drop_plan, self.drop_hint = [], None, None, ""
        if notify and had:
            self.dropPreviewChanged.emit("")

    def selection_active(self, what):
        """
        字幕（"cue"）或素材（"track"）的選取是不是「作用中」的那個（E-9c）：兩種都選著時只有最後點的那個算
        （〔刪除〕、屬性面板跟著它），畫成實心粗框；另一個畫虛線細框。只選一種時那一種就是作用中的。
        """
        if what == "cue":
            return self.selected >= 0 and (self.last_pick != "track" or self.track_selected is None)
        return self.track_selected is not None and (self.last_pick != "cue" or self.selected < 0)

    def select_track_item(self, kind, index, seek=True):
        """選取某一段素材（index -1＝取消）；seek 時跳到它開始的地方。"""
        new = (kind, index) if index >= 0 and 0 <= index < len(self.tracks.get(kind, ())) else None
        changed = new != self.track_selected
        self.track_selected = new
        if new:
            self.last_pick = "track"
            if self.main_selected >= 0:
                self.select_main_segment(-1)
                self.last_pick = "track"
        self._build_tracks()
        if self.selected >= 0:
            self._build_cues()  # 字幕那邊的選取框跟著變實心或虛線（E-9c）
        if changed:
            self.trackItemSelected.emit(kind if new else "", index if new else -1)
        if seek and new:
            ms = int(round(self.track_span(kind, index)[0] * 1000))
            self.set_position(ms)
            self.seekRequested.emit(ms)

    def cut_rects(self):
        """每一段剪點在場景裡的矩形（給測試用；順序同 self.cut_marks）。"""
        return [item.rect() for item in self.cut_items]

    def cut_lane_rects(self):
        """每一段剪點在剪點列上的方塊（給測試用）。"""
        return [item.rect() for item in self.cut_lane_items]

    def cut_hit(self, view_pos):
        """
        視窗座標落在剪點列的哪一段、哪裡：(第幾段, "start"/"end"/"body")，不在方塊上是
        None。只看剪點列；抓邊優先，接縫上抓滑鼠所在的那一段。
        """
        scene = self.mapToScene(int(view_pos.x()), int(view_pos.y()))
        if not self.row_y["cuts"] <= scene.y() <= self.row_y["cuts"] + self.row_h["cuts"]:
            return None
        pps = self.px_per_sec
        t = scene.x() / pps
        hits = []
        for index, mark in enumerate(self.cut_marks):
            start, end = float(mark["start"]), float(mark["end"])
            # 方塊至少 2px 寬（見 _make_cut_item），太窄的剪點照畫出來的寬度算
            end = max(end, start + 2.0 / pps)
            part = cueedit.edge_at(start, end, t, EDGE_PX / pps)
            if part is not None:
                # 兩段剪點接在一起時，接縫左邊按下＝左邊那段的右邊（反之亦然）：
                # 滑鼠落在哪一段裡面就抓哪一段
                inside = start <= t <= end
                hits.append((part == cueedit.BODY, not inside, abs(t - (start + end) / 2), index, part))
        if not hits:
            return None
        hits.sort()
        *_rank, index, part = hits[0]
        return index, part

    def select_cue(self, index, seek=True):
        """選取第 index 句（-1＝取消）；seek 時跳到那句開頭。"""
        if not any(i == index for i, _c in self.cues):
            index = -1
        changed = index != self.selected
        self.selected = index
        if index >= 0:
            self.last_pick = "cue"
            if self.main_selected >= 0:
                self.select_main_segment(-1)  # 主片片段與字幕不同時選著（E-10b）：〔刪除〕不會刪錯
                self.last_pick = "cue"
        self._build_cues()
        if self.track_selected is not None:
            self._build_tracks()  # 素材那邊的選取框跟著變實心或虛線（E-9c）
        if changed:
            self.cueSelected.emit(index)
        if seek and index >= 0:
            ms = int(round(float(self._source[index]["start"]) * 1000))
            self.set_position(ms)
            self.seekRequested.emit(ms)

    def cue_hit(self, view_pos):
        """
        視窗座標落在哪一句的哪裡：(第幾句, "start"/"end"/"body")，不在字幕塊上是
        None。只看字幕列；重疊時開始得晚的那句在上面（與畫面、CueIndex 一致）。
        """
        scene = self.mapToScene(int(view_pos.x()), int(view_pos.y()))
        if not self.row_y["cues"] <= scene.y() <= self.row_y["cues"] + self.row_h["cues"]:
            return None
        pps = self.px_per_sec
        t = scene.x() / pps
        hits = []
        for index, cue in self.cues:
            start, end = float(cue["start"]), float(cue["end"])
            part = cueedit.edge_at(start, end, t, EDGE_PX / pps)
            if part is not None:
                hits.append((start, index, part))
        if not hits:
            return None
        # 抓邊優先（兩句接在一起時，接縫上抓到的是邊不是另一句的身體），
        # 其次開始得最晚的那句。
        hits.sort(key=lambda h: (h[2] != cueedit.BODY, h[0], h[1]))
        _start, index, part = hits[-1]
        return index, part

    def reset(self, note_wave, note_thumbs):
        """換片子：清掉舊的資料，列上寫狀態。"""
        self.peaks = None
        self.filmstrip = None
        self._pixmaps.clear()
        self.wave_note = note_wave
        self.thumb_note = note_thumbs
        self.wave.update()
        self.thumbs.update()

    def set_position(self, ms, follow=True):
        """移動播放頭；follow 時播放頭跑出畫面就捲過去（留 10% 邊界）。"""
        self.position_ms = int(ms)
        x = self.position_ms / 1000.0 * self.px_per_sec
        self.playhead.setLine(x, 0, x, self.total_h)
        if follow:
            left, right = self.visible_range()
            if not left * self.px_per_sec <= x <= right * self.px_per_sec:
                width = self.viewport().width()
                self.horizontalScrollBar().setValue(int(x - width * 0.1))

    def set_zoom(self, px_per_sec, anchor_sec=None, anchor_x=None, keep_fit=False):
        """
        換縮放倍率。anchor_sec／anchor_x：縮放後讓這一秒仍落在視窗的 anchor_x
        像素處（Ctrl＋滾輪用滑鼠位置）；省略時保持畫面中央那一秒不動。
        """
        new = min(max(float(px_per_sec), self.min_px_per_sec()), MAX_PX_PER_SEC)
        if anchor_sec is None:
            left, right = self.visible_range()
            anchor_sec = (left + right) / 2
            anchor_x = self.viewport().width() / 2
        self.px_per_sec = new
        self._fit_mode = keep_fit  # 使用者自己縮放過就不再自動塞滿
        self._relayout()
        self.horizontalScrollBar().setValue(int(round(anchor_sec * new - anchor_x)))
        self.zoomChanged.emit(new)

    def _snap(self, seconds, targets):
        """吸附（`cueedit.snap`），吸到就在吸附點畫吸附線、沒吸到就收起來（E-12m）。回傳吸附後的秒數。"""
        t = cueedit.snap(seconds, targets, self.snap_tolerance())
        self._show_snap_line(t if t != seconds else None)
        return t

    def _show_snap_line(self, seconds):
        """在第 seconds 秒畫吸附線（None＝收起來）。"""
        self.snap_line_at = seconds
        if seconds is None:
            self.snap_line.setVisible(False)
            return
        x = float(seconds) * self.px_per_sec
        self.snap_line.setLine(x, self.row_y["ruler"], x, self.total_h)
        self.snap_line.setVisible(True)

    def snap_tolerance(self):
        """吸附的距離（秒）：SNAP_PX 換成秒數；關掉吸附時是 0（只有剛好落在吸附點上才算）。"""
        return SNAP_PX / self.px_per_sec if self.snap_enabled else 0.0

    def set_snap(self, enabled):
        self.snap_enabled = bool(enabled)
        return self.snap_enabled

    def zoom_in(self):
        self.set_zoom(self.px_per_sec * ZOOM_STEP)

    def zoom_out(self):
        self.set_zoom(self.px_per_sec / ZOOM_STEP)

    def fit_px_per_sec(self):
        """〔整支〕的縮放倍率：片長剛好塞滿視窗寬度（沒片子是 None）。"""
        if self.duration <= 0:
            return None
        return max(self.viewport().width() - 2, 1) / self.duration

    def min_px_per_sec(self):
        """縮放下限：平常是 MIN_PX_PER_SEC；長片放不下時降到〔整支〕那一格（E-33g），不低於 FIT_MIN_PX_PER_SEC。"""
        fit = self.fit_px_per_sec()
        if fit is None:
            return MIN_PX_PER_SEC
        return max(min(MIN_PX_PER_SEC, fit), FIT_MIN_PX_PER_SEC)

    def zoom_to_fit(self):
        """整支片子剛好塞滿視窗寬度。"""
        fit = self.fit_px_per_sec()
        if fit is not None:
            self.set_zoom(fit, 0, 0, keep_fit=True)

    def visible_range(self):
        """目前看得到的時間範圍（秒）。"""
        left = self.horizontalScrollBar().value()
        right = left + self.viewport().width()
        return left / self.px_per_sec, right / self.px_per_sec

    def seconds_at(self, view_x):
        """視窗內 x 像素對應的秒數（夾在 0～片長）。"""
        scene_x = self.mapToScene(int(view_x), 0).x()
        t = scene_x / self.px_per_sec
        return min(max(t, 0.0), self.duration) if self.duration else max(t, 0.0)

    def wave_columns(self, left_px, right_px):
        """場景 x 區間 [left_px, right_px) 每一個像素欄的 (最小, 最大)。"""
        if self.peaks is None or right_px <= left_px:
            return []
        pps = self.px_per_sec
        return waveform_mod.resample(self.peaks, left_px / pps, right_px / pps,
                                     right_px - left_px)

    def thumb_slot_width(self):
        """一格縮圖的寬度：照縮圖的長寬比（沒有縮圖時用 16:9）。"""
        ratio = 16 / 9
        if self.filmstrip is not None and self.filmstrip.frames:
            pixmap = self.thumb_pixmap(self.filmstrip.frames[0][1])
            if pixmap is not None and not pixmap.isNull() and pixmap.height():
                ratio = pixmap.width() / pixmap.height()
        return max(self.row_h["thumbs"] * ratio, 8.0)

    def thumb_pixmap(self, path):
        pixmap = self._pixmaps.get(path)
        if pixmap is None:
            pixmap = QPixmap(path)
            self._pixmaps[path] = pixmap
        return pixmap

    def cue_rects(self):
        """每一句字幕在場景裡的矩形（給測試與拖曳編輯用；順序同 self.cues）。"""
        return [item.rect() for item, _label in self.cue_items]

    def cut_times(self, index):
        """第 index 段剪點目前的 (開始, 結束)。"""
        mark = self.cut_marks[index]
        return float(mark["start"]), float(mark["end"])

    def cue_times(self, index):
        """第 index 句目前的 (開始, 結束)；拖曳中回傳拖到的位置。"""
        if self._edge_drag and self._edge_drag[0] == index and self._drag_times:
            return self._drag_times
        cue = self._source[index]
        return float(cue["start"]), float(cue["end"])

    # ---- 事件 ----------------------------------------------------------

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        # 「整支」模式下視窗變寬變窄都重新塞滿（一開片子時視窗常常還沒排好版，
        # 那時量到的寬度不是最後的寬度）。
        if self._fit_mode:
            self.zoom_to_fit()

    def changeEvent(self, event):  # noqa: N802 —— 深淺主題切換時換色
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange:
            self.colors = _palette_colors(self)
            # 整個重排：字幕列的底色（cue_bg）與播放頭的筆是在 _relayout 設的，只重畫字幕塊會留著舊的顏色
            # （第三十四階段加了執行中切換深淺色才看到）
            self._relayout()
            self.scene_.update()

    def wheelEvent(self, event):  # noqa: N802
        if event.modifiers() & Qt.ControlModifier:
            x = event.position().x()
            anchor = self.mapToScene(int(x), 0).x() / self.px_per_sec
            factor = ZOOM_STEP if event.angleDelta().y() > 0 else 1 / ZOOM_STEP
            self.set_zoom(self.px_per_sec * factor, anchor, x)
            event.accept()
            return
        # 一般滾輪：橫向捲動（時間軸只有橫的方向可捲）
        bar = self.horizontalScrollBar()
        bar.setValue(bar.value() - event.angleDelta().y())
        event.accept()

    def row_at(self, view_pos):
        """視窗座標落在哪一列（ROW_ORDER 的名稱）；列與列的縫、列外是 ""。"""
        y = self.mapToScene(int(view_pos.x()), int(view_pos.y())).y()
        for name in ROW_ORDER:
            if self.row_h[name] > 0 and self.row_y[name] <= y <= self.row_y[name] + self.row_h[name]:
                return name
        return ""

    def pick_at(self, view_pos):
        """
        右鍵（E-12o）：選取那裡的素材、字幕或主片段（跟左鍵點一下選的一樣，但播放頭不動：〔分割〕切在播放頭）。
        回傳選到什麼："track"／"cue"／"main"；空白處 ""，原本的選取不動。
        """
        track = self.track_hit(view_pos)
        if track is not None:
            if tuple(track) != self.track_selected:
                self.select_track_item(track[0], track[1], seek=False)
            else:
                self.last_pick = "track"
            return "track"
        hit = self.cue_hit(view_pos)
        if hit is not None:
            if hit[0] != self.selected:
                self.select_cue(hit[0], seek=False)
            else:
                self.last_pick = "cue"
            return "cue"
        main = self.main_hit(view_pos)
        if main is not None:
            self.select_main_segment(main[0])
            return "main"
        return ""

    def _busy(self):
        """正在拖東西（拖到一半按右鍵不跳選單）。"""
        return bool(self._main_trim or self._fade_drag or self._key_drag or self._main_key_drag or self._track_trim or self._track_drag or self._cut_drag
                    or self._edge_drag or self._dragging)

    def contextMenuEvent(self, event):  # noqa: N802
        """右鍵（E-12o）：先選那一塊，再請外面（剪輯器）跳選單。沒有片子或拖到一半不跳。"""
        if self.duration <= 0 or self._busy():
            event.ignore()
            return
        pos = event.pos()
        picked = self.pick_at(pos)
        self.contextMenuRequested.emit(event.globalPos(), self.row_at(pos), picked)
        event.accept()

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.LeftButton and self.duration > 0:
            pos = event.position()
            main_key = self.main_key_at(pos)
            if main_key is not None:
                # E-13g6：拖主片縮放的小菱形（原檔的秒數），放開才送出、Esc 放棄
                pressed = self.mapToScene(int(pos.x()), 0).x() / self.px_per_sec
                self._main_key_drag = (main_key, pressed, list(self.main_key_times), main_key)
                self.setFocus(Qt.MouseFocusReason)
                event.accept()
                return
            key = self.key_handle_at(pos)
            if key is not None:
                # E-13g5：拖關鍵影格小菱形（同一時間的每個值一起拖），放開才送出、Esc 放棄
                index, t0 = key
                kind = self.track_selected[0]
                pressed = self.mapToScene(int(pos.x()), 0).x() / self.px_per_sec
                self._key_drag = (kind, index, t0, dict(self.tracks[kind][index]), pressed)
                self.setFocus(Qt.MouseFocusReason)
                event.accept()
                return
            fade = self.fade_handle_at(pos)
            if fade is not None:
                # 淡入淡出把手（E-12e；音樂 E-12f）：照移動量改秒數，放開才送出
                index, key = fade
                kind = self.track_selected[0]
                item = dict(self.tracks[kind][index])
                start, end = self.track_span(kind, index)
                value = assemble_mod.overlay_fades(item, end - start).get(key, 0.0)
                pressed = self.mapToScene(int(pos.x()), 0).x() / self.px_per_sec
                self._fade_drag = (kind, index, key, item, pressed, value)
                self.setFocus(Qt.MouseFocusReason)  # 讓 Esc 收得到
                event.accept()
                return
            track = self.track_part(pos)
            if track is not None and track[2] != cueedit.BODY and track[0] not in self.tracks_locked:
                # 素材的邊：修頭／修尾，馬上開始拖（鎖住的軌不修，當成點選，E-12j）
                kind, index, part = track
                if (kind, index) != self.track_selected:
                    self.select_track_item(kind, index, seek=False)
                start, end = self.track_span(kind, index)
                pressed = self.mapToScene(int(pos.x()), 0).x() / self.px_per_sec
                # 照移動量算（不是滑鼠的絕對位置）：抓在邊旁邊幾 px，邊也不會跳過去
                self._track_trim = (kind, index, part, dict(self.tracks[kind][index]),
                                    start if part == cueedit.START else end, pressed)
                self.setFocus(Qt.MouseFocusReason)
                event.accept()
                return
            if track is not None:
                # 素材方塊：先選取；移動超過 MOVE_START_PX 才算拖，沒動就放開＝點選（跳過去）
                kind, index = track[:2]
                if (kind, index) != self.track_selected:
                    self.select_track_item(kind, index, seek=False)
                pressed = self.mapToScene(int(pos.x()), 0).x() / self.px_per_sec
                at = float(self.tracks[kind][index].get("at", 0.0))
                self._track_drag = (kind, index, at, pressed, pos.x(), False)
                self.setFocus(Qt.MouseFocusReason)  # 讓 Esc 與 Delete 收得到
                event.accept()
                return
            if self.track_selected and self._in_track_row(pos):
                self.select_track_item("", -1, seek=False)
            cut = self.cut_hit(pos)
            if cut is not None:
                # 剪點列：抓邊＝拖曳調整範圍；抓身體＝放開時切換停用／啟用
                index, part = cut
                start, end = self.cut_times(index)
                pressed = self.mapToScene(int(pos.x()), 0).x() / self.px_per_sec
                self._cut_drag = (index, part, start, end, pressed, pos.x())
                self.setFocus(Qt.MouseFocusReason)  # 讓 Esc 收得到
                event.accept()
                return
            hit = self.cue_hit(pos)
            if hit is not None:
                # 抓邊：馬上開始拖。抓身體：先選取，移動超過 MOVE_START_PX 才算整句
                # 拖曳；沒動就放開＝點選，放開時才跳到那句開頭（拖曳中播放頭不動，
                # 才能當吸附點）。
                index, part = hit
                start, end = self.cue_times(index)
                if index != self.selected:
                    self.select_cue(index, seek=False)
                pressed = self.mapToScene(int(pos.x()), 0).x() / self.px_per_sec
                self._edge_drag = (index, part, start, end, pressed, pos.x(),
                                   part != cueedit.BODY)
                self._drag_times = (start, end)
                self.setFocus(Qt.MouseFocusReason)  # 讓 Esc 與 ←／→ 收得到
                event.accept()
                return
            main = self.main_hit(pos)
            if main is not None:
                # 畫面軌的主片（E-10b）：點一下選那一段（照樣跳到點的地方）；抓邊＝拖曳修頭尾
                index, part = main
                self.select_main_segment(index)
                if part != cueedit.BODY:
                    start, end = self.main_segments[index]
                    pressed = self.mapToScene(int(pos.x()), 0).x() / self.px_per_sec
                    self._main_trim = (index, part, start, end, pressed)
                    self.setFocus(Qt.MouseFocusReason)
                    event.accept()
                    return
            elif self._in_thumb_row(pos) and self.main_selected >= 0:
                self.select_main_segment(-1)  # 點在剪掉的地方：取消選取
            if self._in_cue_row(pos):
                self.select_cue(-1, seek=False)
            self._dragging = True
            self._request_seek(pos.x())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        """E-13f1b：雙擊文字軌上的一段＝改字（剪輯器把焦點移到屬性面板的文字框）。其他地方照舊當成按一下。"""
        if event.button() == Qt.LeftButton and self.duration > 0:
            hit = self.track_hit(event.position())
            if hit is not None and hit[0] == "texts":
                self.select_track_item("texts", hit[1], seek=False)
                self.textEditRequested.emit(hit[1])
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802
        pos = event.position()
        if self._main_trim:
            index, part, start0, end0, pressed = self._main_trim
            pps = self.px_per_sec
            delta = self.mapToScene(int(pos.x()), 0).x() / pps - pressed
            base = start0 if part == cueedit.START else end0
            t = self._snap(base + delta, [self.position_ms / 1000.0])
            t = min(max(t, 0.0), self.duration or t)
            start, end = (min(t, end0 - 0.05), end0) if part == cueedit.START else (start0, max(t, start0 + 0.05))
            self.main_segments[index] = (start, end)
            self._build_main()
            event.accept()
            return
        if self._main_key_drag:
            t0, pressed, times0, _now = self._main_key_drag
            delta = self.mapToScene(int(pos.x()), 0).x() / self.px_per_sec - pressed
            new_t = round(min(max(t0 + delta, 0.0), self.duration), 3)
            self._main_key_drag = (t0, pressed, times0, new_t)
            others = [t for t in times0 if t != t0 and abs(t - new_t) >= keyframes_mod.NEAR]
            self.main_key_times = sorted(others + [new_t])
            self._build_main()
            self.fadeDragHint.emit(f"縮放關鍵影格 {new_t:.2f} 秒（放開套用、Esc 放棄）")
            event.accept()
            return
        if self._key_drag:
            kind, index, t0, item0, pressed = self._key_drag
            start, end = self.track_span(kind, index)
            delta = self.mapToScene(int(pos.x()), 0).x() / self.px_per_sec - pressed
            new_t = min(max(t0 + delta, 0.0), end - start)
            self.tracks[kind][index] = assemble_mod.move_track_key(kind, item0, t0, new_t, end - start)
            self._refresh_track(kind, index)
            self.fadeDragHint.emit(f"關鍵影格 {new_t:.2f} 秒（這一段裡；放開套用、Esc 放棄）")
            event.accept()
            return
        if self._fade_drag:
            kind, index, key, item0, pressed, value0 = self._fade_drag
            delta = self.mapToScene(int(pos.x()), 0).x() / self.px_per_sec - pressed
            seconds = value0 + delta if key == "fade_in" else value0 - delta  # 淡出的把手往左拖＝變長
            self.tracks[kind][index] = assemble_mod.drag_fade(item0, key, seconds, self.duration, kind=kind)
            self._refresh_track(kind, index)
            value = self.tracks[kind][index].get(key, 0.0)
            self.fadeDragHint.emit(f"{'淡入' if key == 'fade_in' else '淡出'} {value:.1f} 秒（放開套用、Esc 放棄）")
            event.accept()
            return
        if self._track_trim:
            kind, index, part, item0, edge0, pressed = self._track_trim
            pps = self.px_per_sec
            delta = self.mapToScene(int(pos.x()), 0).x() / pps - pressed
            t = self._snap(edge0 + delta, self._track_snap_targets(kind, index))
            self.tracks[kind][index] = assemble_mod.trim_item(kind, item0, part, t, self.duration)
            self._refresh_track(kind, index)
            event.accept()
            return
        if self._track_drag:
            kind, index, at0, pressed, press_x, active = self._track_drag
            if kind in self.tracks_locked:  # E-12j：鎖住的軌只能點選，拖不動
                event.accept()
                return
            if not active:
                if abs(pos.x() - press_x) < MOVE_START_PX:
                    event.accept()
                    return
                self._track_drag = (kind, index, at0, pressed, press_x, True)
                self.viewport().setCursor(Qt.ClosedHandCursor)
            pps = self.px_per_sec
            delta = self.mapToScene(int(pos.x()), 0).x() / pps - pressed
            # 吸附：播放頭、字幕的邊、別段素材的頭尾（兩軌都算）
            start0, end0 = assemble_mod.item_span(kind, dict(self.tracks[kind][index], at=at0),
                                                  self.duration)
            targets = self._track_snap_targets(kind, index)
            at = self._snap(at0 + delta, targets)
            # 尾巴也能吸：頭沒吸到時，看尾巴（at＋原本長度）有沒有靠近吸附點（吸附線畫在尾巴吸到的地方）
            if at == at0 + delta:
                length = end0 - start0
                tail = self._snap(at0 + delta + length, targets)
                at = tail - length
            self.tracks[kind][index]["at"] = assemble_mod.clamp_at(at, self.duration)
            self._refresh_track(kind, index)
            event.accept()
            return
        if self._cut_drag:
            index, part, start0, end0, pressed, _x = self._cut_drag
            if part != cueedit.BODY:
                pps = self.px_per_sec
                delta = self.mapToScene(int(pos.x()), 0).x() / pps - pressed
                base = start0 if part == cueedit.START else end0
                # 吸附：播放頭、字幕的邊（剪在句子剛好結束的地方）
                targets = [self.position_ms / 1000.0]
                for _i, cue in self.cues:
                    targets += [float(cue["start"]), float(cue["end"])]
                t = self._snap(base + delta, targets)
                marks = list(self.cut_marks)
                marks[index] = dict(marks[index], start=start0, end=end0)
                start, end = cutmarks_mod.drag_mark_edge(marks, index, part, t,
                                                         duration=self.duration or None)
                self.cut_marks[index] = dict(self.cut_marks[index], start=start, end=end)
                self._refresh_cut(index)
            event.accept()
            return
        if self._edge_drag:
            index, part, start0, end0, pressed, press_x, active = self._edge_drag
            if not active:
                if abs(pos.x() - press_x) < MOVE_START_PX:
                    event.accept()
                    return
                self._edge_drag = (index, part, start0, end0, pressed, press_x, True)
                self.viewport().setCursor(Qt.ClosedHandCursor)
            pps = self.px_per_sec
            # 移動的量＝滑鼠移動的量：抓在邊旁邊幾個像素也不會一按就跳到滑鼠上
            delta = self.mapToScene(int(pos.x()), 0).x() / pps - pressed
            common = dict(duration=self.duration or None,
                          snap_to=[self.position_ms / 1000.0], snap_tolerance=self.snap_tolerance())
            if part == cueedit.BODY:
                self._drag_times = cueedit.move_cue(self._source, index, start0 + delta, **common)
            else:
                base = start0 if part == cueedit.START else end0
                self._drag_times = cueedit.drag_edge(self._source, index, part, base + delta, **common)
            # 字幕的吸附在 cueedit 裡面做：邊剛好落在播放頭上＝吸到了（E-12m）
            head = self.position_ms / 1000.0
            raw = (start0 + delta, start0 + delta + (end0 - start0)) if part == cueedit.BODY else (base + delta,)
            hit = [e for e in self._drag_times if abs(e - head) < 1e-6 and all(abs(v - head) > 1e-6 for v in raw)]
            self._show_snap_line(head if hit and self.snap_enabled else None)
            self._refresh_cue(index)
            event.accept()
            return
        if self._dragging:
            self._request_seek(pos.x())
            event.accept()
            return
        cut = self.cut_hit(pos)
        hit = self.cue_hit(pos)
        track = self.track_part(pos)
        main = self.main_hit(pos)
        if (self.fade_handle_at(pos) is not None or self.key_handle_at(pos) is not None
                or self.main_key_at(pos) is not None):
            self.viewport().setCursor(Qt.SizeHorCursor)  # 淡入淡出把手（E-12e）、關鍵影格小菱形（E-13g5）
        elif main is not None and main[1] != cueedit.BODY:
            self.viewport().setCursor(Qt.SizeHorCursor)  # 主片片段的邊：拖曳修頭尾（E-10b）
        elif track is not None and track[0] in self.tracks_locked:
            self.viewport().unsetCursor()  # 鎖住的軌（E-12j）：不給拖的游標
        elif track is not None:
            self.viewport().setCursor(Qt.OpenHandCursor if track[2] == cueedit.BODY
                                      else Qt.SizeHorCursor)
        elif cut is not None:
            self.viewport().setCursor(Qt.PointingHandCursor if cut[1] == cueedit.BODY
                                      else Qt.SizeHorCursor)
        elif hit is None:
            self.viewport().unsetCursor()
        elif hit[1] == cueedit.BODY:
            self.viewport().setCursor(Qt.OpenHandCursor)
        else:
            self.viewport().setCursor(Qt.SizeHorCursor)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        self._dragging = False
        self._show_snap_line(None)  # E-12m：放開就收起吸附線
        if self._main_trim:
            index, part, start0, end0, _pressed = self._main_trim
            self._main_trim = None
            start, end = self.main_segments[index]
            if (start, end) != (start0, end0):
                self.mainSegmentTrimmed.emit(index, part, start if part == cueedit.START else end)
            event.accept()
            return
        if self._main_key_drag:
            t0, _pressed, times0, now = self._main_key_drag
            self._main_key_drag = None
            self.fadeDragHint.emit("")
            self.main_key_times = times0  # 播放器改好再照它送回來的畫（輸出中不給改就回到原本的）
            self._build_main()
            if abs(now - t0) >= keyframes_mod.NEAR:
                self.mainKeyMoved.emit(t0, now)
            event.accept()
            return
        if self._key_drag:
            kind, index, _t0, item0, _pressed = self._key_drag
            self._key_drag = None
            self.fadeDragHint.emit("")
            item = dict(self.tracks[kind][index])
            if item != item0:
                self.trackItemChanged.emit(kind, index, item)  # 同修頭尾：寫回、記一筆復原
            event.accept()
            return
        if self._fade_drag:
            kind, index, _key, item0, _pressed, _value0 = self._fade_drag
            self._fade_drag = None
            self.fadeDragHint.emit("")
            item = dict(self.tracks[kind][index])
            if item != item0:
                self.trackItemChanged.emit(kind, index, item)  # 跟修頭尾同一條路：寫回、記一筆復原
            event.accept()
            return
        if self._track_trim:
            kind, index, _part, item0, _edge0, _pressed = self._track_trim
            self._track_trim = None
            item = dict(self.tracks[kind][index])
            if item != item0:
                self.trackItemChanged.emit(kind, index, item)
            event.accept()
            return
        if self._track_drag:
            kind, index, at0, _pressed, _x, active = self._track_drag
            self._track_drag = None
            if not active:
                self.select_track_item(kind, index)  # 沒拖動＝點選：跳到它開始的地方
            else:
                at = float(self.tracks[kind][index]["at"])
                if at != at0:
                    self.trackItemMoved.emit(kind, index, at)
                self.viewport().setCursor(Qt.OpenHandCursor)
            event.accept()
            return
        if self._cut_drag:
            index, part, start0, end0, _pressed, press_x = self._cut_drag
            self._cut_drag = None
            if part == cueedit.BODY:
                if abs(event.position().x() - press_x) >= MOVE_START_PX:
                    event.accept()  # 按住身體拖走再放開：不算點一下，不切換
                    return
                enabled = not self.cut_marks[index].get("enabled", True)
                self.cut_marks[index]["enabled"] = enabled
                self._refresh_cut(index)
                self.cutMarkToggled.emit(index, enabled)
            else:
                start, end = self.cut_times(index)
                if (start, end) != (start0, end0):
                    self.cutMarkChanged.emit(index, start, end)
            event.accept()
            return
        if self._edge_drag:
            index, part, start0, end0, _pressed, _x, active = self._edge_drag
            start, end = self._drag_times
            self._edge_drag = self._drag_times = None
            if part == cueedit.BODY and not active:
                self.select_cue(index)  # 沒拖動＝點選：跳到那句開頭
            else:
                self._commit_times(index, (start0, end0), (start, end))
            hit = self.cue_hit(event.position())
            if hit is not None and hit[1] == cueedit.BODY:
                self.viewport().setCursor(Qt.OpenHandCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() == Qt.Key_Escape:
            self._show_snap_line(None)  # E-12m：反悔也收起吸附線
        if event.key() == Qt.Key_Escape and self._main_trim:
            # 修主片頭尾修到一半反悔：放回原樣，什麼都不送出
            index, _part, start0, end0, _pressed = self._main_trim
            self._main_trim = None
            self.main_segments[index] = (start0, end0)
            self._build_main()
            event.accept()
            return
        if event.key() == Qt.Key_Escape and self._track_trim:
            # 修頭尾修到一半反悔：放回原樣，什麼都不送出
            kind, index, _part, item0, _edge0, _pressed = self._track_trim
            self._track_trim = None
            self.tracks[kind][index] = dict(item0)
            self._refresh_track(kind, index)
            event.accept()
            return
        if event.key() == Qt.Key_Escape and self._main_key_drag:
            # 拖主片縮放的小菱形拖到一半反悔（E-13g6）：放回原本的，什麼都不送出
            self.main_key_times = self._main_key_drag[2]
            self._main_key_drag = None
            self._build_main()
            self.fadeDragHint.emit("")
            event.accept()
            return
        if event.key() == Qt.Key_Escape and self._key_drag:
            # 拖關鍵影格拖到一半反悔：放回原本的，什麼都不送出（E-13g5）
            kind, index, _t0, item0, _p = self._key_drag
            self._key_drag = None
            self.tracks[kind][index] = dict(item0)
            self._refresh_track(kind, index)
            self.fadeDragHint.emit("")
            event.accept()
            return
        if event.key() == Qt.Key_Escape and self._fade_drag:
            # 拖淡入淡出拖到一半反悔：放回原本的，什麼都不送出
            kind, index, _key, item0, _p, _v = self._fade_drag
            self._fade_drag = None
            self.tracks[kind][index] = dict(item0)
            self._refresh_track(kind, index)
            self.fadeDragHint.emit("")
            event.accept()
            return
        if event.key() == Qt.Key_Escape and self._track_drag:
            # 拖素材拖到一半反悔：回到原本的位置，什麼都不送出
            kind, index, at0, _p, _x, _active = self._track_drag
            self._track_drag = None
            self.tracks[kind][index]["at"] = at0
            self._refresh_track(kind, index)
            event.accept()
            return
        if (event.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.track_selected
                and not self._track_drag and not self._track_trim):
            self.trackItemDeleteRequested.emit(*self.track_selected)
            event.accept()
            return
        if event.key() == Qt.Key_Escape and self._cut_drag:
            # 拖剪點拖到一半反悔：回到原本的範圍，什麼都不送出
            index, _part, start0, end0, _p, _x = self._cut_drag
            self._cut_drag = None
            self.cut_marks[index] = dict(self.cut_marks[index], start=start0, end=end0)
            self._refresh_cut(index)
            event.accept()
            return
        if event.key() == Qt.Key_Escape and self._edge_drag:
            # 拖到一半反悔：回到原本的時間，什麼都不送出
            self._edge_drag = self._drag_times = None
            self._build_cues()
            event.accept()
            return
        if (event.key() in (Qt.Key_Left, Qt.Key_Right) and self.selected >= 0
                and not self._edge_drag
                and not event.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)):
            # ←／→ 微調選取的那句（整句移動，規則同拖曳、不吸附）；Shift 一次移動多一點
            step = NUDGE_BIG_SEC if event.modifiers() & Qt.ShiftModifier else NUDGE_SEC
            step = -step if event.key() == Qt.Key_Left else step
            index = self.selected
            before = self.cue_times(index)
            after = cueedit.move_cue(self._source, index, before[0] + step,
                                     duration=self.duration or None)
            self._commit_times(index, before, after)
            event.accept()
            return
        super().keyPressEvent(event)

    def _commit_times(self, index, before, after):
        """拖曳或微調結束：時間有變就寫回、重畫、送出 cueTimesChanged。"""
        if tuple(after) != tuple(before):
            self._source[index]["start"], self._source[index]["end"] = after
            self._build_cues()
            self.cueTimesChanged.emit(index, after[0], after[1])
        else:
            self._build_cues()

    # ---- 內部 ----------------------------------------------------------

    def _in_track_row(self, view_pos):
        y = self.mapToScene(int(view_pos.x()), int(view_pos.y())).y()
        return any(self.row_h[k] > 0 and self.row_y[k] <= y <= self.row_y[k] + self.row_h[k] for k in TRACK_ROWS)

    def _in_thumb_row(self, view_pos):
        y = self.mapToScene(int(view_pos.x()), int(view_pos.y())).y()
        return self.row_y["thumbs"] <= y <= self.row_y["thumbs"] + self.row_h["thumbs"]

    def _in_cue_row(self, view_pos):
        y = self.mapToScene(int(view_pos.x()), int(view_pos.y())).y()
        return self.row_y["cues"] <= y <= self.row_y["cues"] + self.row_h["cues"]

    def _request_seek(self, view_x):
        ms = int(round(self.seconds_at(view_x) * 1000))
        self.set_position(ms, follow=False)
        self.seekRequested.emit(ms)

    text_scale = 1.0  # E-18j：剪輯器的字級（標準 1.0、大 1.15、特大 1.3）；時間軸上自己畫的字跟著放大

    def text_px(self, px):
        """時間軸上自己畫的字（刻度、字幕塊、素材塊、軌道名稱）的像素大小，乘字級。"""
        return max(1, int(round(px * self.text_scale)))

    def set_text_scale(self, factor):
        """E-18j：換字級時重畫時間軸上的字。回傳套用的倍數。"""
        factor = float(factor or 1.0)
        if abs(factor - self.text_scale) > 1e-6:
            self.text_scale = factor
            self._relayout()
        return self.text_scale

    def _relayout(self):
        width = self.scene_width()
        self.scene_.setSceneRect(0, 0, width, self.total_h)
        # 列與列之間的縫露出面板底色（E-2：原本整片同色，分不出軌道）
        self.setBackgroundBrush(QBrush(self.colors["bg"]))
        for row in (self.ruler, self.thumbs, self.wave, self.cut_lane, *self.track_rows.values()):
            row.update_geometry()
        self.cue_bg.setRect(0, self.row_y["cues"], width, self.row_h["cues"])
        self.cue_bg.setBrush(QBrush(self.colors["row"]))
        self.playhead.setPen(QPen(self.colors["playhead"], 2))
        if hasattr(self, "snap_line"):
            self.snap_line.setPen(QPen(self.colors["snap_line"], 1, Qt.DashLine))
            self._show_snap_line(self.snap_line_at)
        self._build_cues()
        self._build_cut_marks()
        self._build_seams()
        self._build_tracks()
        self._build_in_out()
        self._build_main()
        self._build_markers()
        self.set_position(self.position_ms, follow=False)

    def _build_cues(self):
        for item, _label in self.cue_items:
            self.scene_.removeItem(item)  # 文字是它的子項目，會一起拿掉
        self.cue_items = [self._make_cue_item(index, cue) for index, cue in self.cues]

    def _build_cut_marks(self):
        for item in self.cut_items:
            self.scene_.removeItem(item)  # 邊線與剪點列的方塊是子項目，會一起拿掉
        built = [self._make_cut_item(m) for m in self.cut_marks]
        self.cut_items = [overlay for overlay, _lane in built]
        self.cut_lane_items = [lane for _overlay, lane in built]

    def _build_seams(self):
        if not hasattr(self, "seam_items"):
            return  # 建構中
        for item in self.seam_items:
            self.scene_.removeItem(item)
        self.seam_items = []
        pps = self.px_per_sec
        for start, end in self.seam_spans:
            rect = QRectF(start * pps, self.row_y["cuts"] + 3, max((end - start) * pps, 2.0), self.row_h["cuts"] - 6)
            item = QGraphicsRectItem(rect)
            item.setBrush(QBrush(self.colors["seam"], Qt.BDiagPattern))
            item.setPen(QPen(self.colors["seam"], 1))
            item.setZValue(2)  # 在剪點方塊底下：拖剪點邊時不擋到
            item.setAcceptedMouseButtons(Qt.NoButton)
            item.setToolTip(f"接縫{self.seam_label}：這 {end - start:.2f} 秒輸出時跟接縫另一邊疊在一起淡換"
                            "（片子會短這麼多）")
            self.scene_.addItem(item)
            self.seam_items.append(item)

    def _refresh_cut(self, index):
        """只重畫一段剪點（拖曳中每次滑鼠移動都會呼叫）。"""
        self.scene_.removeItem(self.cut_items[index])
        self.cut_items[index], self.cut_lane_items[index] = self._make_cut_item(self.cut_marks[index])

    def _make_cut_item(self, mark):
        pps = self.px_per_sec
        start, end = float(mark["start"]), float(mark["end"])
        enabled = mark.get("enabled", True)
        top, bottom = self.row_y["thumbs"], self.row_y["cues"] + self.row_h["cues"]
        # 再短的剪點也至少 2 像素寬，拉到最遠也看得到
        width = max((end - start) * pps, 2.0)
        rect = QRectF(start * pps, top, width, bottom - top)
        item = QGraphicsRectItem(rect)
        # 停用的剪點：不填色、邊線淡一點——看得出「這段本來會剪，現在不剪」
        item.setBrush(QBrush(self.colors["cut"]) if enabled else QBrush(Qt.NoBrush))
        item.setPen(QPen(Qt.NoPen))
        item.setZValue(3)  # 在字幕塊上面（被剪到的字幕看得出來）、播放頭底下
        edge_color = QColor(self.colors["cut_edge"])
        if not enabled:
            edge_color.setAlpha(120)
        edge = QPen(edge_color, 1.5, Qt.DashLine)  # 虛線：跟實線的播放頭（也是紅的）分得出來
        for x in (rect.left(), rect.right()):
            QGraphicsLineItem(x, top, x, bottom, item).setPen(edge)
        if enabled:
            # 尺規列底下的紅線：拉遠時一眼看出哪裡有剪（停用的不畫）
            bar = QGraphicsRectItem(rect.left(), self.row_y["ruler"] + self.row_h["ruler"] - 4, width, 4, item)
            bar.setBrush(QBrush(self.colors["cut_edge"]))
            bar.setPen(QPen(Qt.NoPen))
        reasons = "\n".join(f"・{r}" for r in mark.get("reasons") or ())
        head = (f"剪掉 {end - start:.2f} 秒" if enabled else f"已停用（這 {end - start:.2f} 秒不剪）")
        tip = (f"{head}（{tick_label(start, 0.1)} → {tick_label(end, 0.1)}）"
               + ("（範圍調過）" if mark.get("edited") else "")
               + (f"\n{reasons}" if reasons else ""))
        item.setToolTip(tip)
        # 剪點列上的方塊：點一下停用／啟用、拖左右邊調整
        lane = QGraphicsRectItem(rect.left(), self.row_y["cuts"] + 3, width, self.row_h["cuts"] - 6, item)
        if enabled:
            lane.setBrush(QBrush(self.colors["cut_edge"]))
            lane.setPen(QPen(self.colors["cut_edge"].darker(130), 1))
        else:
            lane.setBrush(QBrush(Qt.NoBrush))
            lane.setPen(QPen(self.colors["cut_edge"], 1, Qt.DashLine))
        lane.setToolTip(tip + ("\n點一下停用（這段不剪）" if enabled else "\n點一下重新啟用")
                        + "；拖左右邊調整範圍")
        if width > 40:
            font = QFont(self.font())
            font.setPixelSize(self.text_px(11))
            label = QGraphicsSimpleTextItem(f"{end - start:.1f}s" if enabled else "不剪", lane)
            label.setFont(font)
            label.setBrush(QBrush(self.colors["track_text"] if enabled else self.colors["cut_edge"]))
            label.setPos(rect.left() + 4, self.row_y["cuts"] + 3)
            lane.setFlag(QGraphicsItem.ItemClipsChildrenToShape, True)
        self.scene_.addItem(item)
        return item, lane

    def _build_tracks(self):
        if not hasattr(self, "track_items"):
            return  # 建構中（_relayout 比軌道先跑）
        for kind in TRACK_ROWS:
            for item in self.track_items[kind]:
                self.scene_.removeItem(item)
            # 高 0 的列（四頁籤的文字列）不畫方塊
            self.track_items[kind] = ([self._make_track_item(kind, i) for i in range(len(self.tracks[kind]))]
                                      if self.row_h[kind] > 0 else [])

    def _refresh_track(self, kind, index):
        """只重畫一段素材（拖曳中每次滑鼠移動都會呼叫）。"""
        if self.row_h[kind] <= 0:
            return
        self.scene_.removeItem(self.track_items[kind][index])
        self.track_items[kind][index] = self._make_track_item(kind, index)

    def _on_music_peaks(self, path, peaks):
        """背景抽好一個音樂檔的峰值（E-12k）：記下來，用到這個檔的音樂塊重畫。"""
        self.music_peaks[path] = peaks
        if not hasattr(self, "track_items") or self._track_drag or self._track_trim or self._fade_drag or self._key_drag:
            return  # 拖曳中不整條重建（放開時會重畫）
        for index, data in enumerate(self.tracks["music"]):
            if str(data.get("path", "")) == path and index < len(self.track_items["music"]):
                self._refresh_track("music", index)

    def _on_overlay_strip(self, path, strip):
        """背景抽好一支疊加影片的縮圖條（E-12n）：記下來，用到這支的疊加塊重畫。"""
        self.overlay_strips[path] = strip
        if not hasattr(self, "track_items") or self._track_drag or self._track_trim or self._fade_drag or self._key_drag:
            return  # 拖曳中不整條重建（放開時會重畫）
        for index, data in enumerate(self.tracks["overlays"]):
            if str(data.get("path", "")) == path and index < len(self.track_items["overlays"]):
                self._refresh_track("overlays", index)

    def overlay_thumb_items(self, index):
        """第幾段疊加塊上鋪的縮圖（給測試用）：QGraphicsPixmapItem 的清單，照左到右。"""
        items = [c for c in self.track_items["overlays"][index].childItems() if c.data(0) == "thumb"]
        return sorted(items, key=lambda c: c.pos().x())

    def _overlay_pixmap(self, path, height):
        """疊加用的一張圖縮到 height 高（快取；讀不到是空的 QPixmap）。"""
        key = ("overlay", path, int(height))
        pixmap = self._pixmaps.get(key)
        if pixmap is None:
            source = self._pixmaps.get(path)
            if source is None:
                source = QPixmap(path)
                if assemble_mod.is_image(path) and not source.isNull() and source.height() > THUMB_H * 2:
                    source = source.scaledToHeight(THUMB_H * 2, Qt.SmoothTransformation)  # 大圖不整張留在記憶體
                self._pixmaps[path] = source
            pixmap = source.scaledToHeight(int(height), Qt.SmoothTransformation) if not source.isNull() else source
            self._pixmaps[key] = pixmap
        return pixmap

    def _draw_overlay_thumbs(self, item, rect, data, start, end):
        """
        疊加塊上鋪縮圖（E-12n，照剪映的畫中畫塊）：圖片每格同一張；影片照進點取那幾秒的畫面
        （`subtitle/cliptiles.py`；縮圖條共用 `subtitle/filmstrip.py` 與快取）。還沒抽好先請背景去抽，抽好再重畫。
        回傳有沒有鋪（有鋪的話檔名要墊底色）。
        """
        path = str(data.get("path", ""))
        # 底下留一條塊的顏色（OVERLAY_BAND_PX）：鋪了縮圖也一眼看得出是疊加（跟音樂、字幕分得開）
        height = max(int(rect.height() - OVERLAY_BAND_PX), 1)
        if not path or rect.width() < 4:
            return False
        if assemble_mod.is_image(path):
            strip = None
            first = self._overlay_pixmap(path, height)
        else:
            if path not in self.overlay_strips:
                self.overlay_strips[path] = OVERLAY_STRIP_PENDING
                self.overlay_thumb_loader.load(path)
                return False
            strip = self.overlay_strips[path]
            if strip is None or strip is OVERLAY_STRIP_PENDING or not strip.frames:
                return False
            first = self._overlay_pixmap(strip.frames[0][1], height)
        if first.isNull() or not first.height():
            return False
        pps = self.px_per_sec
        tile = first.width() / pps
        drawn = False
        for left, _right, source in cliptiles.tiles(data, start, end, tile):
            pixmap = first if strip is None else self._overlay_pixmap(strip.nearest(source)[1], height)
            if pixmap.isNull():
                continue
            thumb = QGraphicsPixmapItem(pixmap, item)
            thumb.setPos(left * pps, rect.top())
            thumb.setData(0, "thumb")
            thumb.setData(1, source)
            drawn = True
        if drawn:
            item.setFlag(QGraphicsItem.ItemClipsChildrenToShape, True)  # 最後一格截在塊尾
        return drawn

    def music_wave_path(self, index):
        """第幾段音樂塊上畫的波形（給測試用）：QGraphicsPathItem；還沒抽好、抽不到是 None。"""
        for child in self.track_items["music"][index].childItems():
            if child.data(0) == "wave":
                return child
        return None

    def _draw_music_wave(self, item, rect, data, start, end):
        """
        音樂塊上的波形（E-12k，照剪映、Premiere）：照進點、循環、音量（`subtitle/clipwave.py`），
        從塊的底部往上畫（檔名在中間，不會被劃過）；峰值還沒抽好就先請背景去抽，抽好再重畫。
        """
        path = str(data.get("path", ""))
        if path not in self.music_peaks:
            self.music_peaks[path] = None if not path else MUSIC_WAVE_PENDING
            if path:
                self.music_wave_loader.load(path)
            return
        peaks = self.music_peaks[path]
        if peaks is None or peaks is MUSIC_WAVE_PENDING or rect.width() < 4:
            return
        columns = int(min(rect.width(), MUSIC_WAVE_MAX_COLUMNS))
        step = rect.width() / columns
        bottom, tall = rect.bottom() - 1, rect.height() - 3
        shape = QPainterPath()
        for i, level in enumerate(clipwave.clip_levels(peaks, data, start, end, columns)):
            if level <= 0:
                continue
            x = rect.left() + (i + 0.5) * step
            shape.moveTo(x, bottom)
            shape.lineTo(x, bottom - max(level * tall, 0.5))
        wave = QGraphicsPathItem(shape, item)
        wave.setPen(QPen(self.colors["music_wave"], max(1.0, min(step, 2.0))))
        wave.setData(0, "wave")

    def _make_track_item(self, kind, index):
        pps = self.px_per_sec
        data = self.tracks[kind][index]
        start, end = self.track_span(kind, index)
        rect = QRectF(start * pps, self.row_y[kind] + 2, max((end - start) * pps, 2.0), self.row_h[kind] - 4)
        item = QGraphicsRectItem(rect)
        if kind in self.tracks_off:
            item.setOpacity(TRACK_OFF_OPACITY)  # E-12h：關掉的軌
        color = self.colors[kind]
        item.setBrush(QBrush(color))
        if self.track_selected == (kind, index) and self.selection_active("track"):
            item.setPen(QPen(self.colors["track_sel_pen"], 2))
            item.setZValue(2)
        elif self.track_selected == (kind, index):  # 還選著、但字幕是後來點的：虛線細框
            item.setPen(QPen(self.colors["track_sel_pen"], 1, Qt.DashLine))
            item.setZValue(1.5)
        else:
            item.setPen(QPen(color.darker(140), 1))
            item.setZValue(1 + index * 0.001)  # 後加的疊在上面（跟 track_hit 一致）
        name = os.path.basename(str(data.get("path", "")))
        marks = []
        if kind == "texts":  # E-13f1b：塊上寫字本身（第一行）與位置、動畫
            name = texttrack.describe(data)
            anim = texttrack.style_of(data)
            if anim["anim_in"] != "none":
                marks.append(f"入場{cueanim.IN_KINDS[anim['anim_in']]}")
            if anim["anim_out"] != "none":
                marks.append(f"出場{cueanim.OUT_KINDS[anim['anim_out']]}")
            if anim["box"]:
                marks.append("底板")
        elif kind == "music":
            music_keys = assemble_mod.track_keys_safe("music", data).get("volume")
            if music_keys:  # E-13g3：音量會變
                marks.append(f"音量關鍵影格 {len(music_keys)} 個")
            else:
                marks.append(f"音量 {int(round(float(data.get('volume', 0)) * 100))}%")
            if data.get("loop"):
                marks.append("循環")
            if data.get("duck"):
                marks.append("講話時壓低")
            fades = assemble_mod.overlay_fades(data, end - start)
            for key, word in (("fade_in", "淡入"), ("fade_out", "淡出")):  # E-12f
                if fades.get(key):
                    marks.append(f"{word} {fades[key]:.1f} 秒")
        else:
            where = assemble_mod.overlay_position(data)
            if where != "full":
                marks.append(dict((k, label) for k, label, _r in assemble_mod.OVERLAY_POSITIONS)
                             .get(where, "自訂位置"))
            if data.get("audio"):
                marks.append("帶聲音")
            opacity = assemble_mod.overlay_opacity(data)
            if opacity < 1.0:
                marks.append(f"不透明度 {opacity * 100:.0f}%")
            key_count = len({k["t"] for v in assemble_mod.overlay_keys_safe(data).values() for k in v})
            if key_count:  # E-13g2
                marks.append(f"關鍵影格 {key_count} 個")
            effects = vfx.describe(data.get("effects")) if data.get("effects") else ""
            if effects:  # E-13e2：塊上的字與提示寫出特效
                marks.append(f"特效 {effects}")
            fades = assemble_mod.overlay_fades(data, end - start)
            for key, word in (("fade_in", "淡入"), ("fade_out", "淡出")):
                if fades.get(key):
                    marks.append(f"{word} {fades[key]:.1f} 秒")
        tip = (f"{TRACK_NAMES[kind]}：{name}\n{tick_label(start, 0.1)} → {tick_label(end, 0.1)}"
               f"（{end - start:.1f} 秒）" + (f"\n{'、'.join(marks)}" if marks else "")
               + ("\n拖方塊改時間、拖左右邊改長度、雙擊改字；選取後按 Delete 刪除" if kind == "texts" else
                  "\n拖方塊改位置、拖左右邊修頭尾；選取後按 Delete 刪除"
                  "\n選取後拖上緣的小圓點改頭尾的淡化秒數、拖下緣的小菱形改關鍵影格的時間"))
        item.setToolTip(tip)
        thumbs = False
        if kind == "music":  # E-12k：波形畫在最底下（斜角、斜線、檔名都疊在它上面）
            self._draw_music_wave(item, rect, data, start, end)
        elif kind == "overlays":  # E-12n：疊加塊鋪縮圖（也在最底下）
            thumbs = self._draw_overlay_thumbs(item, rect, data, start, end)
        # 頭尾的斜角：疊加（E-12d）、音樂（E-12f）都畫；鎖住的軌不畫把手（E-12j）；文字沒有淡入淡出（用入場出場動畫）
        if kind != "texts":
            self._draw_fades(item, rect, assemble_mod.overlay_fades(data, end - start), pps,
                             handles=self.track_selected == (kind, index) and kind not in self.tracks_locked)
        if kind in ("overlays", "music"):  # E-13g2／g3：關鍵影格畫小菱形（塊的下緣）
            self._draw_key_marks(item, rect, data, pps, kind)
        if kind in self.tracks_locked:  # E-12j：鎖住的軌畫斜線（照 Premiere）
            hatch = QGraphicsRectItem(rect, item)
            hatch.setBrush(QBrush(self.colors["lock_hatch"], Qt.BDiagPattern))
            hatch.setPen(QPen(Qt.NoPen))
            hatch.setData(0, "locked")
        if rect.width() > 24:
            font = QFont(self.font())
            font.setPixelSize(self.text_px(11))
            text = elide(name + (f"（{'、'.join(marks)}）" if marks else ""), font, rect.width() - 8)
            if thumbs:  # E-12n：鋪了縮圖，檔名底下墊一塊塊的顏色（縮圖上的字看不清楚）
                plate = QGraphicsRectItem(rect.left() + 2, rect.top() + (rect.height() - 13) / 2 - 1,
                                          min(QFontMetrics(font).horizontalAdvance(text) + 4, rect.width() - 4), 15, item)
                plate.setBrush(QBrush(self.colors["overlay_label_bg"]))
                plate.setPen(QPen(Qt.NoPen))
                plate.setData(0, "label_bg")
            label = QGraphicsSimpleTextItem(text, item)
            label.setFont(font)
            label.setBrush(QBrush(self.colors["track_text"]))
            label.setPos(rect.left() + 4, rect.top() + (rect.height() - 13) / 2)
            item.setFlag(QGraphicsItem.ItemClipsChildrenToShape, True)
        self.scene_.addItem(item)
        return item

    def _draw_key_marks(self, item, rect, data, pps, kind="overlays"):
        """E-13g2／g3：疊加、音樂塊下緣每個關鍵影格一個小菱形（同一個時間只畫一個）。回傳畫了幾個。"""
        times = assemble_mod.key_times(kind, data)
        r = KEY_MARK_PX / 2.0
        y = rect.bottom() - r - 2
        for t in times:
            x = rect.left() + min(t * pps, rect.width())
            mark = QGraphicsPolygonItem(QPolygonF([QPointF(x, y - r), QPointF(x + r, y), QPointF(x, y + r),
                                                   QPointF(x - r, y)]), item)
            mark.setBrush(QBrush(self.colors["track_sel_pen"]))
            mark.setPen(QPen(self.colors["fade_edge"], 1))
            mark.setData(0, "keyframe")
            mark.setZValue(1)
        return len(times)

    def _draw_fades(self, item, rect, fades, pps, handles=False):
        """
        疊加塊、音樂塊（E-12f）的淡入淡出（E-12d，照剪映／Premiere）：頭尾各一個斜角——淡入從塊的左下斜到淡完那一點的上緣，
        斜線上面（還透明的部分）蓋軌道底色；淡出反過來。回傳畫了幾個（測試用）。
        """
        drawn = []
        for key in ("fade_in", "fade_out"):
            width = min(fades.get(key, 0.0) * pps, rect.width())
            if width < 2:
                continue
            path = QPainterPath()
            if key == "fade_in":
                path.moveTo(rect.left(), rect.bottom())
                path.lineTo(rect.left() + width, rect.top())
                path.lineTo(rect.left(), rect.top())
            else:
                path.moveTo(rect.right(), rect.bottom())
                path.lineTo(rect.right() - width, rect.top())
                path.lineTo(rect.right(), rect.top())
            path.closeSubpath()
            shade = QGraphicsPathItem(path, item)
            shade.setBrush(QBrush(self.colors["fade"]))
            shade.setPen(QPen(Qt.NoPen))
            line = QGraphicsLineItem(path.elementAt(0).x, path.elementAt(0).y, path.elementAt(1).x,
                                     path.elementAt(1).y, item)
            line.setPen(QPen(self.colors["fade_edge"], 1))
            shade.setData(0, key)
            drawn.append(key)
        item.setData(0, tuple(drawn))
        if handles:  # 選取中：斜角頂點（沒淡就是左上、右上角）畫可以拖的小圓把手（E-12e）
            r = FADE_HANDLE_PX / 2.0
            spots = {"fade_in": rect.left() + min(fades.get("fade_in", 0.0) * pps, rect.width()),
                     "fade_out": rect.right() - min(fades.get("fade_out", 0.0) * pps, rect.width())}
            for key, x in spots.items():
                knob = QGraphicsEllipseItem(x - r, rect.top() - r + 1, 2 * r, 2 * r, item)
                knob.setBrush(QBrush(self.colors["track_sel_pen"]))
                knob.setPen(QPen(self.colors["fade_edge"], 1))
                knob.setData(0, "knob_" + key)
                knob.setZValue(1)
        return drawn

    def _refresh_cue(self, index):
        """只重畫一句（拖曳中每次滑鼠移動都會呼叫；上千句時不能每次全部重建）。"""
        for k, (i, cue) in enumerate(self.cues):
            if i == index:
                self.scene_.removeItem(self.cue_items[k][0])
                self.cue_items[k] = self._make_cue_item(index, cue)
                return

    def cue_anim_sides(self):
        """E-13d3：每一句字幕塊上標了哪幾邊有自己的動畫（("in",)、("out",)、("in", "out") 或 ()；順序同 self.cues）。"""
        return [tuple(item.data(1) or ()) for item, _label in self.cue_items]

    def _cue_anim_marks(self, cue, rect, item):
        """
        E-13d3：這句有自己的入場（左上角）／出場（右上角）動畫就畫一個小三角，回傳寫進提示的文字。
        塊太窄（不到 14 像素）只寫提示、不畫三角，免得蓋住整塊。
        """
        words = []
        size = 6.0
        draw = rect.width() >= 14
        for side, kinds, name in (("in", cueanim.IN_KINDS, "入場"), ("out", cueanim.OUT_KINDS, "出場")):
            kind = cue.get(f"anim_{side}")
            if kind not in kinds:
                continue
            words.append(f"這句自己的{name}：{kinds[kind]}")
            if not draw:
                continue
            x = rect.left() + 1 if side == "in" else rect.right() - 1
            dx = size if side == "in" else -size
            tri = QGraphicsPolygonItem(QPolygonF([QPointF(x, rect.top() + 1), QPointF(x + dx, rect.top() + 1),
                                                  QPointF(x, rect.top() + 1 + size)]), item)
            tri.setBrush(QBrush(self.colors["cue_anim"]))
            tri.setPen(QPen(Qt.NoPen))
            tri.setData(0, f"anim_{side}")
        return words

    def _make_cue_item(self, index, cue):
        pps = self.px_per_sec
        font = QFont(self.font())
        font.setPixelSize(self.text_px(12))
        start, end = self.cue_times(index)
        rect = QRectF(start * pps, self.row_y["cues"] + 3, max((end - start) * pps, 1.0), self.row_h["cues"] - 6)
        item = QGraphicsRectItem(rect)
        if index == self.selected and self.selection_active("cue"):
            item.setBrush(QBrush(self.colors["cue_sel"]))
            item.setPen(QPen(self.colors["cue_sel_pen"], 2))
            item.setZValue(2)  # 選取的那句疊在鄰句上面，邊框看得全
        elif index == self.selected:  # 還選著、但素材是後來點的：底色照常、虛線細框（E-9c）
            item.setBrush(QBrush(self.colors["cue"]))
            item.setPen(QPen(self.colors["cue_sel_pen"], 1, Qt.DashLine))
            item.setZValue(1.5)
        else:
            item.setBrush(QBrush(self.colors["cue"]))
            item.setPen(QPen(self.colors["cue"].darker(140), 1))
            item.setZValue(1)
        tip = str(cue.get("text", ""))
        marks = self._cue_anim_marks(cue, rect, item)
        if marks:
            tip += "\n" + "；".join(marks)
        item.setToolTip(tip)
        item.setData(1, tuple(side for side, kinds in (("in", cueanim.IN_KINDS), ("out", cueanim.OUT_KINDS))
                              if cue.get(f"anim_{side}") in kinds))
        self.scene_.addItem(item)
        label = None
        text = " ".join(str(cue.get("text", "")).split())
        if rect.width() > 24 and text:
            label = QGraphicsSimpleTextItem(elide(text, font, rect.width() - 8), item)
            label.setFont(font)
            label.setBrush(QBrush(self.colors["cue_text"]))
            label.setPos(rect.left() + 4, rect.top() + (rect.height() - 14) / 2)
            # 字比方塊長就截掉：子項目裁到父項目的外框
            item.setFlag(QGraphicsItem.ItemClipsChildrenToShape, True)
        return item, label


class TrackHeader(QWidget):
    """
    軌道標頭（剪輯器版面，E-2）：時間軸左邊固定的一欄，每一列寫名稱、左邊一條軌道色；滑過去的提示寫這一列怎麼用
    （原本寫在空的列上）。列的位置跟著 TimelineView 的 row_y／row_h，換列高時重排。
    """

    WIDTH = 92  # E-12j：疊加、音樂兩列各放鎖頭與眼睛／喇叭兩個開關，名稱不能被壓到

    def __init__(self, timeline, parent=None):
        super().__init__(parent)
        self.timeline = timeline
        self.setFixedWidth(self.WIDTH)
        self.setMouseTracking(True)
        timeline.rowsChanged.connect(self._sync)
        self._sync()

    def _sync(self):
        self.setFixedHeight(self.timeline.height())
        self.update()

    def row_rect(self, name):
        """某一列在標頭裡的範圍（跟時間軸同高同位置）。"""
        return QRectF(0, self.timeline.row_y[name], self.width() - 6, self.timeline.row_h[name])

    def toggle_rect(self, name):
        """這一列的開關（E-12h；只有疊加、音樂有）在標頭裡的範圍，沒有回傳 None。"""
        if name not in TRACK_TOGGLES:
            return None
        r = self.row_rect(name)
        size = min(16.0, r.height() - 4)
        return QRectF(r.right() - size - 4, r.center().y() - size / 2, size, size)

    def lock_rect(self, name):
        """這一列的鎖頭（E-12j）在標頭裡的範圍：眼睛／喇叭的左邊；沒有回傳 None。"""
        toggle = self.toggle_rect(name)
        if toggle is None:
            return None
        return QRectF(toggle.left() - toggle.width() - 4, toggle.top(), toggle.width(), toggle.height())

    def toggle_at(self, pos):
        """滑鼠在哪一列的開關上（E-12h）：回傳軌名或 None。"""
        for name in TRACK_TOGGLES:
            rect = self.toggle_rect(name)
            if rect.adjusted(-2, -3, 2, 3).contains(QPointF(pos)):
                return name
        return None

    def lock_at(self, pos):
        """滑鼠在哪一列的鎖頭上（E-12j）：回傳軌名或 None。"""
        for name in TRACK_TOGGLES:
            rect = self.lock_rect(name)
            if rect.adjusted(-2, -3, 2, 3).contains(QPointF(pos)):
                return name
        return None

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.LeftButton:
            name = self.toggle_at(event.position())
            if name:
                self.timeline.trackToggleRequested.emit(name)
                event.accept()
                return
            name = self.lock_at(event.position())
            if name:
                self.timeline.trackLockRequested.emit(name)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802
        hit = self.toggle_at(event.position()) or self.lock_at(event.position())
        self.setCursor(Qt.PointingHandCursor if hit else Qt.ArrowCursor)
        super().mouseMoveEvent(event)

    def row_at(self, y):
        for name, _label, _color in TRACK_HEADERS:
            r = self.row_rect(name)
            if r.top() <= y <= r.bottom():
                return name
        return None

    def event(self, event):  # noqa: D401 —— 每一列各自的提示
        if event.type() == QEvent.Type.ToolTip:
            name = self.row_at(event.pos().y())
            toggle = self.toggle_at(event.pos())
            lock = self.lock_at(event.pos())
            if toggle:
                QToolTip.showText(event.globalPos(), self.toggle_tip(toggle), self)
            elif lock:
                QToolTip.showText(event.globalPos(), self.lock_tip(lock), self)
            elif name:
                QToolTip.showText(event.globalPos(), HEADER_TIPS[name], self)
            else:
                QToolTip.hideText()
                event.ignore()
            return True
        return super().event(event)

    def lock_tip(self, name):
        tip_on, tip_locked = TRACK_LOCK_TIPS[name]
        return tip_locked if name in self.timeline.tracks_locked else tip_on

    def toggle_tip(self, name):
        _on, _off, tip_on, tip_off = TRACK_TOGGLES[name]
        return tip_off if name in self.timeline.tracks_off else tip_on

    def paintEvent(self, _event):  # noqa: N802
        t = designtokens.TOKENS[palette_theme(self.timeline)]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        font = QFont(self.font())
        font.setPixelSize(self.timeline.text_px(designtokens.FONT_PX["small"]))
        painter.setFont(font)
        for name, label, color in TRACK_HEADERS:
            r = self.row_rect(name)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(t["bg.raised"]))
            painter.drawRoundedRect(r, designtokens.RADIUS["clip"], designtokens.RADIUS["clip"])
            painter.setBrush(QColor(t[color]))
            painter.drawRoundedRect(QRectF(r.left() + 4, r.top() + 4, 3, max(r.height() - 8, 2)), 1.5, 1.5)
            painter.setPen(QColor(t["text.secondary"]))
            painter.drawText(r.adjusted(14, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, label)
            toggle = self.toggle_rect(name)
            if toggle is not None:  # E-12h：開著用次要字色，關掉用強調色（一眼看出這一軌不算）
                on_icon, off_icon, _a, _b = TRACK_TOGGLES[name]
                off = name in self.timeline.tracks_off
                pm = icons.pixmap(off_icon if off else on_icon, t["accent"] if off else t["text.secondary"],
                                  int(toggle.width()), self.devicePixelRatioF())
                painter.drawPixmap(toggle.topLeft(), pm)
                lock = self.lock_rect(name)  # E-12j：鎖頭，鎖住用強調色
                locked = name in self.timeline.tracks_locked
                pm = icons.pixmap("lock" if locked else "unlock", t["accent"] if locked else t["text.secondary"],
                                  int(lock.width()), self.devicePixelRatioF())
                painter.drawPixmap(lock.topLeft(), pm)
        painter.end()


OVERLAY_STRIP_PENDING = object()  # 疊加影片的縮圖條還在背景抽（E-12n）
OVERLAY_BAND_PX = 5  # 疊加塊鋪縮圖時，底下留給塊的顏色的那一條有多高（E-12n）


class OverlayThumbLoader(QObject):
    """
    背景抽疊加影片的縮圖條（E-12n）：一支一條執行緒，共用 `subtitle/filmstrip.load_filmstrip` 與快取
    （跟主片的縮圖同一個資料夾）。抽到回傳 Filmstrip，抽不到（沒有 ffmpeg、不是影片）回傳 None。
    """

    ready = Signal(str, object)  # 影片路徑、Filmstrip 或 None

    def load(self, path):
        threading.Thread(target=self._run, args=(path,), daemon=True).start()

    def _run(self, path):
        strip = None
        if shutil.which("ffmpeg"):
            try:
                root = CACHE_ROOT
                cache = os.path.join(root, filmstrip_mod.CACHE_DIR) if root else filmstrip_mod.CACHE_DIR
                strip = filmstrip_mod.load_filmstrip(path, height=THUMB_H * 2, cache_dir=cache)
            except (filmstrip_mod.FilmstripError, OSError):
                strip = None
        try:
            self.ready.emit(path, strip)
        except RuntimeError as exc:  # 視窗已經關了才抽完
            if "has been deleted" not in str(exc):
                raise


MUSIC_WAVE_PENDING = object()  # 音樂檔的峰值還在背景抽（E-12k）
MUSIC_WAVE_MAX_COLUMNS = 1500  # 一個音樂塊最多畫幾欄（拉得很近時每欄寬一點，拖曳時重畫不卡）


class MusicWaveLoader(QObject):
    """
    背景抽音樂檔的峰值（E-12k）：一個檔一條執行緒，共用 `subtitle/waveform.load_peaks` 與快取
    （跟主片的波形同一個資料夾）。抽到回傳 Peaks，抽不到（沒有 ffmpeg、不是音訊）回傳 None。
    """

    ready = Signal(str, object)  # 音樂檔路徑、Peaks 或 None

    def load(self, path):
        threading.Thread(target=self._run, args=(path,), daemon=True).start()

    def _run(self, path):
        peaks = None
        if shutil.which("ffmpeg"):
            try:
                root = CACHE_ROOT
                cache = os.path.join(root, waveform_mod.CACHE_DIR) if root else waveform_mod.CACHE_DIR
                peaks = waveform_mod.load_peaks(path, cache_dir=cache)
            except (waveform_mod.WaveformError, OSError):
                peaks = None
        try:
            self.ready.emit(path, peaks)
        except RuntimeError as exc:  # 視窗已經關了才抽完
            if "has been deleted" not in str(exc):
                raise


class TimelineLoader(QObject):
    """
    背景抽波形與縮圖。每次 load() 是一個新的「第幾次載入」；舊的工作被取消，
    晚到的結果（編號不是最新的）一律丟掉。
    """

    peaksReady = Signal(int, object)
    filmstripReady = Signal(int, object)
    failed = Signal(int, str, str)  # 編號、哪一種（"wave"／"thumbs"）、原因
    progress = Signal(int, str, float)  # E-25c：編號、哪一種、做到幾成（百分比變了才送）

    def __init__(self, parent=None, cache_root=None):
        super().__init__(parent)
        self.generation = 0
        self._cancel = threading.Event()
        # 快取放哪：預設與 Tk 版的 transcribe_cache 一樣在程式工作目錄；
        # None＝每次載入時才讀模組的 CACHE_ROOT（測試與自檢把它指到暫存資料夾，
        # 不在 repo 或程式資料夾裡留下快取）。
        self.cache_root = cache_root

    def load(self, media_path):
        self._cancel.set()
        self._cancel = threading.Event()
        self.generation += 1
        gen, cancel = self.generation, self._cancel
        threading.Thread(target=self._run, args=(gen, cancel, media_path),
                         daemon=True).start()
        return gen

    def cancel(self):
        self._cancel.set()

    def _reporter(self, gen, cancel, kind):
        """給核心層的進度回呼：百分比的整數變了才送訊號（長片解碼時不會每一小段都送）。"""
        last = [-1]

        def report(ratio):
            percent = int(max(0.0, min(float(ratio), 1.0)) * 100)
            if percent != last[0] and not cancel.is_set():
                last[0] = percent
                self.progress.emit(gen, kind, percent / 100.0)
        return report

    def _cache(self, name):
        root = CACHE_ROOT if self.cache_root is None else self.cache_root
        return os.path.join(root, name) if root else name

    def _run(self, gen, cancel, media_path):
        try:
            self._load(gen, cancel, media_path)
        except RuntimeError as exc:
            # 視窗已經關了（物件被刪掉）才做完：結果不要了。其他 RuntimeError 照常拋出
            if "has been deleted" not in str(exc):
                raise

    def _load(self, gen, cancel, media_path):
        if not shutil.which("ffmpeg"):
            for kind in ("wave", "thumbs"):
                self.failed.emit(gen, kind, FFMPEG_MISSING)
            return
        try:
            peaks = waveform_mod.load_peaks(media_path, cache_dir=self._cache(waveform_mod.CACHE_DIR),
                                            progress_cb=self._reporter(gen, cancel, "wave"),
                                            cancel=cancel.is_set)
            if not cancel.is_set():
                self.peaksReady.emit(gen, peaks)
        except waveform_mod.WaveformCancelled:
            return
        except (waveform_mod.WaveformError, OSError) as exc:
            if not cancel.is_set():
                self.failed.emit(gen, "wave", str(exc))
        try:
            strip = filmstrip_mod.load_filmstrip(
                media_path, height=THUMB_H * 2, cache_dir=self._cache(filmstrip_mod.CACHE_DIR),
                progress_cb=self._reporter(gen, cancel, "thumbs"), cancel=cancel.is_set)
            if not cancel.is_set():
                self.filmstripReady.emit(gen, strip)
        except filmstrip_mod.FilmstripCancelled:
            return
        except (filmstrip_mod.FilmstripError, OSError) as exc:
            if not cancel.is_set():
                self.failed.emit(gen, "thumbs", str(exc))

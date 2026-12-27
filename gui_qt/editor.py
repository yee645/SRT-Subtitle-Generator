# -*- coding: utf-8 -*-
"""
剪輯器版面（E 系列，`docs/ROADMAP_EDITOR.md`）：照主流剪輯軟體（剪映專業版、Premiere）的單一工作區排版。

```
頂列：程式名稱、專案名稱、開／存專案 ……………… 轉寫與金鑰、即時查譯、導覽、深淺色、〔匯出〕
左邊圖示列＋左側面板（媒體／字幕／智慧剪輯／健檢）｜預覽＋播放控制｜屬性
時間軸工具列（復原、重做、存字幕、刪除選取 …… 拉遠、拉近、整支）＋時間軸
```

E-1 只換外殼：**功能一個不少、也不另寫一份**。`EditorWindow` 繼承四頁籤的 `MainWindow`，建好之後把同一批面板與
按鈕搬到新的位置（Qt 的元件搬家後訊號照舊接著），關視窗前的詢問、自動更新、一鍵安裝、設定存檔全部沿用。
四頁籤那份外殼收起來不顯示（`legacy_central`），裡面已經空了。

播放器面板（`PlayerPanel`）本身不顯示，它的畫面、時間軸、按鈕分散到各區；它與逐句校對原本「焦點在面板裡才有效」
的復原／重做／存字幕／尋找快捷鍵因此改掛在整個視窗上（同一組按鍵、同樣的動作）。

3.1 起（E-7b）新介面預設就是這個版面；`python main.py --qt --tabs`（或狀態列的〔改用四頁籤版面…〕）開回四頁籤。
"""
import copy
import os
import shutil
import tempfile

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer, Signal
from PySide6 import QtGui
from PySide6.QtGui import QActionGroup, QKeySequence, QShortcut, QTextDocumentFragment
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import (
    QAbstractItemView, QAbstractSlider, QAbstractSpinBox, QApplication, QBoxLayout, QButtonGroup, QComboBox, QDialog,
    QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPlainTextEdit, QTextEdit,
    QAbstractButton, QInputDialog, QListWidgetItem, QMenu, QMessageBox, QPushButton,
    QScrollArea, QSizePolicy, QSlider, QSplitter, QStackedWidget, QToolButton, QToolTip, QVBoxLayout, QWidget,
)

from gui_qt import ai_dialog, icons, project_templates, theme
from gui_qt.effects_panel import EffectsPanel
from gui_qt.text_templates import TextTemplatesPanel
from gui_qt import timeline as timeline_mod
from gui_qt.app import MainWindow, apply_theme
from gui_qt.cut_strip import CutStrip
from gui_qt.ripple_view import RippleView
from gui_qt.source_monitor import SourceMonitor
from gui_qt.basket_list import BasketList
from gui_qt.marker_list import MarkerList
from gui_qt import export_purpose
from gui_qt import timecode_entry
from gui_qt.name_label import ProjectNameLabel
from gui_qt import media_bin as media_bin_mod
from gui_qt.media_bin import MediaBin
from gui_qt.picture_panel import PictureControls
from gui_qt.vfx_panel import EffectControls
from gui_qt.flow_layout import flow_grid, flow_tree
from gui_qt.places import EDITOR, LAYOUT_PROPERTY, relabel_tree
from subtitle import assemble as assemble_mod
from subtitle import cueanim
from subtitle import assetlib as assetlib_mod
from subtitle import collect as collect_mod
from subtitle import aiassist, designtokens, editorguide, freeassets, itpolicy, netpolicy, plainterms
from subtitle import effectdrop, projtemplates, texttemplates, vfx
from subtitle import playhead
from updater import APP_VERSION

EDITOR_FLAG = editorguide.EDITOR_FLAG
EDITOR_TITLE = f"SRT 字幕生成器（v{APP_VERSION}）"
# 狀態列的開場白（E-7b 起是預設版面，拿掉「試用」）
STATUS_INTRO = "左邊選媒體、字幕、文字、效果、智慧剪輯、健檢；右上角〔匯出〕。第一次用可以按頂列的〔說明〕看剪輯器版面介紹。"
GUIDE_TITLE = "剪輯器版面介紹"
EDITOR_SIZE = (1440, 900)
EDITOR_MIN = (1100, 700)
LEFT_WIDTH = 400
# 左側面板各區想要的寬度：審片助手、健檢原本是整頁寬，切過去時把左側面板拉寬（從預覽借），切回來還原
SECTION_WIDTH = {"media": 340, "subtitles": 420, "text": 340, "effects": 340, "smart": 660, "health": 660}
INSPECTOR_WIDTH = 300
INSPECTOR_FIRST_WIDTH = 240  # 剛打開時屬性面板的寬（E-1 起實際一直是這個寬；E-12a 寫明，預覽才夠寬）
RAIL_WIDTH = 64
SAVE_SUBS_TIP = ("<p>只存字幕檔（存回載入的 .srt／.vtt，第一次覆蓋前把原檔留一份 .bak；Ctrl+Alt+S）。"
                 "〔存專案〕（Ctrl+S）已經包含字幕內容與剪點，一般存專案就好；要把字幕交給別人或上傳才用這個。</p>")
SPLIT_KEY = "Ctrl+B"
# 快捷鍵（E-6a；照 ROADMAP 第四節）。E-11b2：剪輯器裡 Ctrl+S＝存專案（照剪映／Premiere；沒開影片時照舊存字幕，
# 綁在 edit_shortcuts 的標準「存檔」鍵上，見 save_shortcut），Ctrl+Shift+S 照樣是存專案，存字幕改 Ctrl+Alt+S。四頁籤不變。
AI_COMMAND_KEY = "Ctrl+K"  # E-14d2：AI 指令列（跟 VS Code、Premiere 的指令面板習慣一樣）
KEYS = {"play": ("Space",), "rewind": ("J",), "pause": ("K",), "forward": ("L",),
        "prev_frame": ("Left",), "next_frame": ("Right",),
        "zoom_in": ("Ctrl+=", "Ctrl++"), "zoom_out": ("Ctrl+-",), "fit": ("Shift+Z",),
        "export": ("Ctrl+E",), "save_project": ("Ctrl+Shift+S",), "save_subtitles": ("Ctrl+Alt+S",),
        # E-10a：人工剪掉一段（Premiere／剪映的入出點）：I 入點、O 出點、X 剪掉、Shift+X 恢復、Alt+X 清掉入出點
        "mark_in": ("I",), "mark_out": ("O",), "cut_range": ("X",), "restore_range": ("Shift+X",),
        "clear_in_out": ("Alt+X",),
        # E-10c：審片標記（Premiere 的 M；下一個／上一個標記）
        "add_marker": ("M",), "next_marker": ("Shift+M",), "prev_marker": ("Ctrl+Shift+M",),
        # E-11e1：入點到出點加進切片籃
        "add_to_basket": ("B",),
        # E-19g：跳到指定時間（同點預覽下方的時間碼）
        "goto_time": ("Ctrl+G",)}
# 選單列（E-6b）：(選單, [(項目, 目標, 快捷鍵提示) 或 None＝分隔線])。目標是元件路徑（按了＝按那顆，能不能按也照它）
# 或 "@方法名稱"。快捷鍵只寫在選單上給人看，真正的按鍵在 _install_shortcuts（同一組鍵註冊兩次 Qt 會兩個都不觸發）。
MENUS = (
    ("檔案", (("開啟影片…", "player_panel.open_btn", ""), ("載入字幕…", "player_panel.subs_btn", ""),
              ("匯入素材…", "media_bin.import_btn", ""), ("找免費素材…", "media_bin.free_btn", ""),
              ("遊戲錄影…", "@open_game_clip", ""), None,
              ("開專案…", "player_panel.open_project_btn", ""), ("存專案", "player_panel.save_project_btn", "Ctrl+S"),
              ("把素材收進專案資料夾…", "@collect_assets", ""),
              ("專案模板…", "@open_project_templates", ""),
              ("AI 助手設定…", "@open_ai_settings", ""), ("AI 產生發佈資訊…", "@open_ai_publish", ""),
              ("設定包匯出…", "@open_settings_pack_export", ""), ("設定包匯入…", "@open_settings_pack_import", ""),
              ("存字幕", "player_panel.save_btn", "Ctrl+Alt+S"), None,
              ("匯出…", "export_button", "Ctrl+E"), ("時間軸匯出 EDL…", "player_panel.timeline_edl_btn", ""), ("切片籃匯出 EDL…", "basket_list.edl_btn", ""),
              ("審片標記匯出 EDL…", "marker_list.edl_btn", ""), ("審片標記複製成 YouTube 章節", "marker_list.chapters_btn", ""),
              None, ("關閉視窗", "@close", ""))),
    ("編輯", (("復原", "player_panel.undo_btn", "Ctrl+Z"), ("重做", "player_panel.redo_btn", "Ctrl+Shift+Z"), None,
              ("在播放頭分割", "split_tool", "Ctrl+B"), ("刪除選取", "delete_tool", "Delete"),
              ("複製素材", "@copy_selection", "Ctrl+C"), ("貼上素材到播放頭", "@paste_at_playhead", "Ctrl+V"),
              ("在播放頭加文字", "player_panel.add_text_btn", ""), None,
              ("標入點", "@mark:in", "I"), ("標出點", "@mark:out", "O"), ("剪掉入點到出點", "@mark:cut", "X"),
              ("恢復入點到出點", "@mark:restore", "Shift+X"), ("清掉入出點", "@mark:clear", "Alt+X"),
              ("清掉全部手動剪點", "@mark:clear_cuts", ""), ("一鍵剪口播", "player_panel.talk_btn", ""), ("AI 建議剪點…", "@open_ai_cuts", ""), ("片段照時間排回", "@reset_order", ""), None,
              ("加審片標記", "@add_marker", "M"), ("下一個標記", "@step_marker:1", "Shift+M"),
              ("上一個標記", "@step_marker:-1", "Ctrl+Shift+M"), None,
              ("入點到出點加進切片籃", "@add_to_basket", "B"), ("AI 找精華片段…", "@open_ai_highlights", ""),
              ("AI 推薦配樂與音效…", "@open_ai_sound", ""),
              ("切片籃全部輸出…", "basket_list.export_btn", ""), None,
              ("尋找取代", "@_find", "Ctrl+F"), ("AI 校對字幕…", "@open_ai_proof", ""), ("AI 指令…", "@open_ai_command", "Ctrl+K"))),
    ("檢視", (("媒體", "@show_section:media", ""), ("字幕", "@show_section:subtitles", ""),
              ("文字", "@show_section:text", ""),  # E-17g：左邊圖示列有「文字」，選單原本漏了
              ("效果", "@show_section:effects", ""), ("智慧剪輯", "@show_section:smart", ""), ("健檢", "@show_section:health", ""), None,
              ("拉近", "player_panel.zoom_in_btn", "Ctrl+="), ("拉遠", "player_panel.zoom_out_btn", "Ctrl+-"),
              ("整支", "player_panel.fit_btn", "Shift+Z"), None,
              ("切換深淺色", "theme_tool", ""), None,
              ("切換下次開啟的版面（四頁籤／剪輯器）", "layout_btn", ""))),
    ("播放", (("播放／暫停", "play_tool", "Space"), ("上一格", "prev_frame_tool", "←"),
              ("下一格", "next_frame_tool", "→"), None,
              ("倒退 1 秒", "@jkl:J", "J"), ("暫停", "@jkl:K", "K"), ("播放／快轉", "@jkl:L", "L"), None,
              ("跳到時間…", "@start_timecode_entry", "Ctrl+G"))),
    ("說明", (("剪輯器版面介紹", "guide_tool", ""), ("不用金鑰也能生字幕", "@explain_free_subtitles", ""),
              ("轉寫與金鑰", "transcription_tool", ""),
              ("即時查譯", "lookup_tool", ""))),
)
# E-16c：常用入口外移（第二次群體試用評估）
SMART_TALK_NOTE = "停頓、重講、口頭禪一次標好（同屬性面板「剪點」那一顆）"
ASPECT_QUICK_NAMES = {"source": "原片比例"}  # 其他就寫比例本身（16:9、9:16、1:1、4:5）
ASPECT_QUICK_TIP = "畫面比例（16:9 橫式、9:16 直式、1:1、4:5）：主片縮進畫布補黑邊，預覽與輸出一樣；同屬性面板那一格"
FREE_SUBS_NOTE = ("生成字幕預設用本機 Whisper：在你的電腦上跑，不用金鑰、不用付費，聲音不會送出去。"
                  "第一次用會下載語音模型（之後不用）。只有在〔轉寫與金鑰〕裡改用 OpenAI 才要金鑰、照用量收費。\n\n"
                  "開好影片後，按左側「字幕」區的〔生成字幕…〕就能開始；已經有講稿或歌詞，選「文字稿對齊」只對時間。")
FREE_SUBS_LOCAL_NOW = "\n\n你現在用的就是本機 Whisper。"
# E-33b：打包好的版本沒有內建 Whisper（第 5 次群體試用：照「不用付費」按下去才發現要裝東西）
FREE_SUBS_INSTALL = ("\n\n這台電腦還沒裝本機 Whisper：打包好的版本沒有內建，第一次用要先裝 Python 與 openai-whisper"
                     "（使用說明「方式 B：使用本地 Whisper」有步驟），再到〔轉寫與金鑰〕的「本地 Python」指到那個 python.exe；"
                     "不想裝的話可以改用 OpenAI（要金鑰）。")
FREE_SUBS_API_NOW = "\n\n你現在設定成 OpenAI（要金鑰）：想改回免費的本機 Whisper，到〔轉寫與金鑰〕取消「改用 OpenAI」。"
# 預覽放大（E-6b）：看字幕邊緣、畫面細節；放大時可以用滑鼠拖著看別的地方
PREVIEW_ZOOMS = (("符合視窗", 1.0), ("放大 2 倍", 2.0), ("放大 4 倍", 4.0))
# 預覽上的 9:16 直式框（E-11j1）
VERTICAL_FRAME_LABEL = "顯示直式框（9:16）"
VERTICAL_FRAME_TIP = ("預覽上畫出直式短片（9:16）會留下的範圍，框外調暗。左右拖框改焦點，"
                      "智慧剪輯「直式短片」與切片籃的直式輸出跟著用這個焦點。")
# 右上角圖示旁邊的字（E-11g）
# E-19e：右上角原本只寫「金鑰」，字幕辨識的模型、語言、專有名詞提示都在裡面卻看不出來
TRANSCRIPTION_TOOL_TIP = ("轉寫與金鑰：字幕辨識用的 Whisper 模型、語言、專有名詞提示（提示詞），和 OpenAI API 金鑰"
                          "（跟一般版「轉寫設定」同一份）")
TOP_TOOL_TEXT = {"key": "轉寫與金鑰", "translate": "查譯", "help": "說明", "moon": "深淺色"}

# 這些元件自己要用方向鍵（清單、數字欄、選單、滑桿、打字的地方）：焦點在它們上面時 ←／→ 不拿去逐格
ARROW_OWNERS = (QAbstractItemView, QAbstractSpinBox, QComboBox, QAbstractSlider, QLineEdit, QPlainTextEdit, QTextEdit)
# 時間碼（E-9f）：量寬度用的樣本（等寬字，每一位都一樣寬）與提示
TIMECODE_SAMPLE = "00:00:00.00"
TIMECODE_TIP = "播放頭／片長（時:分:秒.百分之一秒）；點一下可以輸入時間跳過去（Ctrl+G）"
TIMECODE_EDIT_TIP = "打時間按 Enter 跳過去：1:23、00:01:23.50 或 83（秒）都可以；Esc 取消"
TIMELINE_EMPTY_TEXT = "開啟影片後，縮圖、波形與字幕會排在這裡。"
INSPECTOR_EMPTY_TEXT = "開啟影片後，可以在這裡調整主片段的音量、畫面、比例與剪點。"

# 左邊圖示列：(鍵, 圖示, 名稱, 提示)
RAIL = (
    ("media", "media", "媒體", "開啟影片與字幕、加入畫面與音樂、音訊轉影片、批次處理"),
    ("subtitles", "subtitles", "字幕", "生成字幕、逐句校對、尋找取代、翻譯、字幕樣式"),
    ("text", "text", "文字", "加文字與文字模板：標題卡、下方字條、章節標題、重點標註、片尾感謝、字卡"),
    ("effects", "effects", "效果", "轉場：拖到時間軸上兩段之間的接縫，只改那一個接縫"),
    ("smart", "smart", "智慧剪輯", "審片助手：分析、段落清單、粗剪、精彩合輯、章節、封面候選、直式短片"),
    ("health", "health", "健檢", "上架前的 18 項檢查與一鍵修復、發佈文字、封面圖"),
)

# 匯出視窗（E-5）：四段的說明
EXPORT_SIZE = (1080, 760)
CREDITS_TITLE = "素材出處"  # E-13a3c
UNLIMITED_HEIGHT = 16777215  # Qt 的 QWIDGETSIZE_MAX：不限最大高度
# E-10a〔剪掉〕的說明；E-19d：按不下去時前面先講下一步（保留業界術語「入點」「出點」）
CUT_RANGE_TIP = ("<p>剪掉入點到出點那一段（X）：播放時跳過、照剪點輸出照它剪，Ctrl+Z 可以復原。"
                 "只標入點＝剪到播放頭；Shift+X 把那一段恢復。</p>")
CUT_NEEDS_MARKS = ("<p><b>還不能剪：先把播放頭移到要剪掉那段的開頭，按〔入點〕（I）；"
                   "再移到結尾，按〔出點〕（O）；然後按〔剪掉〕（X）。</b></p>")
CUT_NEEDS_VIDEO = "<p><b>還不能剪：先開影片。</b></p>"

EXPORT_NOTES = {
    "finish": "照下面的輸出設定一次做完：勾選的字幕檔、燒錄硬字幕影片。檔名跟著影片、同名加編號，不問存到哪裡。"
              "時間軸上有剪輯（剪點、素材軌、轉場、畫面調整…）就照時間軸輸出剪好的影片，字幕照剪後的時間；沒有剪輯照原片。",
    "video": "照剪點輸出：照時間軸上啟用中的剪點剪成新影片。輸出多軌：連同疊加的畫面與音樂、轉場、畫面調整合成一支。"
             "勾〔字幕燒進畫面〕：字幕照剪後的時間燒進去，做出來就能上傳（旁邊照樣附 .srt）。原始影片都不動。",
    "subtitles": "一次匯出一種格式，會問存到哪裡；不看上面的勾選，也不必開影片。要好幾種語言用〔多語字幕包…〕。",
    "credits": "用了 CC BY 這類要附出處的素材（從〔找免費素材…〕下載的），把下面這段貼到影片說明。"
               "只列主片、疊加與音樂軌真的用到、而且記得授權的素材；CC0、公眾領域不用附。",
    # E-26a：品牌套版框裡原本那段說明跟這段重複，框裡的藏起來，細節併到這裡
    "branding": "接上片頭、片尾，疊上浮水印（Logo），設定一次、之後每支沿用。輸出成新檔（檔名加「_套版」），原檔不動；"
                "輸出到一半不能停。要燒字幕就先燒錄再套版：燒錄完，來源會自動換成剛燒好的那一支。"
                "來源旁邊有字幕檔（或來源就是開著的影片）時，字幕照片頭長度往後推，另存一份在套版影片旁邊。",
}

# 屬性面板（E-3a）
TIMELINE_MIN_HEIGHT = 120  # E-18h：軌道區最矮（再矮就捲）
TIMELINE_SHARE = 0.5       # E-18h：第一次顯示時時間軸最多佔上下的一半
INSPECTOR_HINT = "點時間軸上的字幕或素材，這裡會換成它的屬性。"
TRACK_TITLES = {"overlays": "疊加的畫面", "music": "音樂", "texts": "文字"}
# 逐句清單下面那行只講位置（E-9b）；怎麼套用寫在屬性面板編輯框的提示裡，不整段攤在畫面上
# E-21b：四頁籤有寫「清單上的字也可以雙擊直接改」、剪輯器漏了；E-17 要求一行放得下，寫短
CUE_EDIT_HINT = "文字與時間在右邊屬性裡改，也可以雙擊直接改字。"
# E-17j：沒有字幕時那一行——四頁籤寫「在播放器那邊按〔載入字幕〕」，剪輯器裡沒有「播放器那邊」，也沒講最常用的〔生成字幕…〕
CUE_EMPTY_HINT = "還沒有字幕：開好影片按上面的〔生成字幕…〕；已經有字幕檔，到左邊「媒體」按〔載入字幕〕；或按〔新增一句〕自己打。"
CUE_APPLY_TIP = "改完按 Ctrl+Enter、點別句或離開編輯框就套用，Esc 放回原本的。"
# 健檢頁兩個收合區塊在剪輯器裡的字（E-9d）：短的放按鈕上，括號裡的說明放提示
HEALTH_PUBLISH_LABELS = ("▸ 發佈文字與章節（選填）", "▾ 發佈文字與章節（選填）")
HEALTH_THUMB_LABELS = ("▸ 封面圖（可多選）", "▾ 封面圖（可多選）")
HEALTH_PUBLISH_TIP = "填什麼檢什麼：標題、說明欄、hashtag、標籤、章節；點一下展開或收合"
HEALTH_THUMB_TIP = "封面圖可以加好幾張，會依分數排名；點一下展開或收合"
# 媒體頁〔加入畫面…〕〔加入音樂…〕的提示多一句放上去之後怎麼調（原本是按鈕下面一整段說明；E-9b）
TRACK_ADD_TIP = "；放上去之後在時間軸上拖動、在右邊的屬性裡調整"

# 現有功能在新版面的哪裡（PR 的對照表與測試都照這一份）：(功能, 元件的路徑, 區塊)
# 路徑從視窗算起，例如 "player_panel.open_btn"。區塊：top／left:<鍵>／preview／inspector／timeline／export。
FEATURE_MAP = (
    ("開專案", "player_panel.open_project_btn", "top"),
    ("存專案", "player_panel.save_project_btn", "top"),
    ("轉寫與金鑰", "transcription_tool", "top"),
    ("即時查譯", "lookup_tool", "top"),
    ("新介面導覽（剪輯器裡打開的是剪輯器版面介紹，E-7b）", "guide_tool", "top"),
    ("深淺色", "theme_tool", "top"),
    ("匯出", "export_button", "top"),
    ("素材庫（匯入一批、縮圖、拖到時間軸、加到播放頭、開成主片；E-4）", "media_bin", "left:media"),
    ("來源監看（E-10f，新功能：素材庫〔看素材〕播素材本身、I／O 標一段、放到畫面軌或音樂軌的播放頭；E-10f2 插入到主片）",
     "media_bin.preview_btn", "left:media"),
    ("接到主片後面（E-11d1，新功能：多支影片整支接在主片後面，輸出成新的主片）", "media_bin.append_btn", "left:media"),
    ("全域素材庫（E-13a1a，新功能：素材庫上面〔全域〕＝每個專案都看得到的素材，匯入時複製一份；用了自動記進專案）",
     "media_bin.global_btn", "left:media"),
    ("內建素材（E-13a2，新功能：素材庫上面〔內建〕＝程式自己產生的純色底、漸層底、3-2-1 倒數、箭頭與框等圖形）",
     "media_bin.builtin_btn", "left:media"),
    ("素材搜尋與分類（E-13a1a，新功能：專案找檔名、全域找名稱與標籤；分類下拉）", "media_bin.search_box", "left:media"),
    ("找免費素材（E-13a3a，新功能：Openverse 官方 API，預設只列 CC0、公眾領域、CC BY；下載到全域或這個專案；"
     "只限本機時停用）", "media_bin.free_btn", "left:media"),
    ("開啟影片", "player_panel.open_btn", "left:media"),
    ("載入字幕", "player_panel.subs_btn", "left:media"),
    ("加入畫面", "player_panel.add_overlay_btn", "left:media"),
    ("加入音樂", "player_panel.add_music_btn", "left:media"),
    ("加文字（E-13f1b，新功能：文字軌——標題、字條，時間軸上拖、雙擊改字，屬性改位置大小顏色動畫）",
     "player_panel.add_text_btn", "left:text"),
    ("文字模板（E-13f2，新功能：左側「文字」區；標題卡、下方字條、章節標題、重點標註、片尾感謝、字卡，"
     "拖到時間軸的文字列或〔放到播放頭〕，〔套用到選取的文字〕，選取的文字可以存成自己的模板）",
     "text_templates", "left:text"),
    ("音訊轉影片", "audiovis_btn", "left:media"),
    ("批次一鍵完成", "batch_btn", "left:media"),
    ("生成字幕", "player_panel.generate_btn", "left:subtitles"),
    ("逐句校對（新增、刪除、尋找取代、翻譯、字幕樣式、自動修正）", "cue_panel", "left:subtitles"),
    ("審片助手（分析、粗剪、精彩合輯、章節、封面候選、直式短片）", "review_panel", "left:smart"),
    ("健檢中心（18 項檢查、一鍵修復、發佈文字、封面圖、系列一致性）", "health_panel", "left:health"),
    ("影片畫面與字幕疊加", "player_panel.view", "preview"),
    ("直式框（E-11j1，新功能：檢視 →〔顯示直式框（9:16）〕，框外調暗、左右拖框改直式短片的焦點）",
     "player_panel.view", "preview"),
    ("播放／暫停", "play_tool", "preview"),
    ("播放進度", "player_panel.slider", "preview"),
    ("時間（E-6a 改成時:分:秒.百分之一秒）", "timecode_label", "preview"),
    ("上一格（E-6a）", "prev_frame_tool", "preview"),
    ("預覽放大（E-6b）", "preview_zoom_combo", "preview"),
    ("畫面比例快速切換（E-16c：時間軸工具列，同屬性面板那一格）", "aspect_quick", "timeline"),
    ("專注預覽：收起左右面板（E-6b）", "focus_tool", "preview"),
    ("下一格（E-6a）", "next_frame_tool", "preview"),
    ("影片與字幕狀態（改過幾處沒存）", "player_panel.info_label", "inspector"),
    ("畫面調整（E-8d 攤在屬性面板，不另開小視窗）", "main_picture", "inspector"),
    ("主片音量（E-12g 新增，四頁籤也有）", "player_panel.main_volume_spin", "inspector"),
    ("主片靜音（E-12l 新增：主片音量右邊的喇叭；四頁籤在播放控制那一列）", "player_panel.main_mute_btn", "inspector"),
    ("軌道的隱藏／靜音（E-12h 新增：疊加軌的眼睛、音樂軌的喇叭；四頁籤沒有軌道標頭）", "track_header", "timeline"),
    ("軌道鎖定（E-12j 新增：疊加、音樂兩列的鎖頭；四頁籤沒有軌道標頭）", "track_header", "timeline"),
    ("編輯用代理檔", "player_panel.proxy_box", "inspector"),
    ("一鍵剪口播（E-11c：停頓＋重講＋口頭禪一次標好、勾預覽剪後）", "player_panel.talk_btn", "inspector"),
    ("一鍵剪口播（E-16c：智慧剪輯最上面也有一顆）", "smart_talk_btn", "left:smart"),
    ("停頓門檻（E-11c：原本只在一般版設定「最短停頓秒數」）", "player_panel.gap_spin", "inspector"),
    ("剪點種類", "player_panel.cut_combo", "inspector"),
    ("預覽剪後", "player_panel.preview_cut_box", "inspector"),
    ("接縫轉場", "player_panel.seam_combo", "inspector"),
    ("更多轉場（E-13c1 新增：白場、擦除、左推、右推、圓形展開、柔和擦除，選了加在接縫下拉最後一項）",
     "player_panel.seam_more_btn", "inspector"),
    ("轉場長度", "player_panel.seam_spin", "inspector"),
    ("還原剪點", "player_panel.cut_reset_btn", "inspector"),
    ("素材屬性：音量、循環、講話時壓低、配樂設定", "player_panel.volume_spin", "inspector"),
    ("素材屬性：位置、帶聲音", "player_panel.position_combo", "inspector"),
    ("素材屬性：不透明度（E-12b 新增，四頁籤也有）", "player_panel.opacity_spin", "inspector"),
    ("素材屬性：疊加畫面的上下層（E-21c 新增；四頁籤寫在檔名的提示裡）", "player_panel.layer_label", "inspector"),
    ("素材屬性：關鍵影格（E-13g2 新增：疊加的位置、不透明度在時間上變化，E-13g4a 加大小；◆ 打、◀ ▶ 跳、緩入緩出）", "player_panel.overlay_keys_box", "inspector"),
    ("素材屬性：音量關鍵影格（E-13g3 新增：音樂的音量在時間上變化，講話前壓低、片尾拉高）", "player_panel.music_keys_box", "inspector"),
    ("專案畫面比例（E-13h2b 新增：16:9／9:16／1:1／4:5，主片縮進畫布補黑邊，預覽與輸出一樣）", "player_panel.aspect_combo", "inspector"),
    ("縮放中心（E-13g7 新增：主片往哪裡放大，左上到右下九個位置）", "player_panel.zoom_anchor_combo", "inspector"),
    ("主片縮放（E-13g4b 新增：整支主片慢慢推近、拉遠；◆ 縮放打關鍵影格）", "player_panel.main_keys_box", "inspector"),
    ("素材屬性：淡入淡出（E-12c 新增，四頁籤也有）", "player_panel.fade_in_spin", "inspector"),
    ("素材屬性：音樂的淡入淡出（E-12f 新增，四頁籤也有）", "player_panel.music_fade_in_spin", "inspector"),
    ("疊加素材的畫面調整（E-8d 攤在屬性面板）", "overlay_picture", "inspector"),
    ("審片標記清單（E-10c，新功能：M 加、Shift+M／Ctrl+Shift+M 跳、寫備註）", "marker_list", "inspector"),
    ("切片籃（E-11e1，新功能：I／O 標好按 B 加進來、取名、排順序、一次輸出多支）", "basket_list", "inspector"),
    ("審片段落加進切片籃（E-11e2，新功能：選取的段落一段一支）", "review_panel.basket_btn", "left:smart"),
    ("切片籃匯出 EDL（E-11e3，新功能：Premiere／Resolve）", "basket_list.edl_btn", "inspector"),
    ("時間軸匯出 EDL（E-16e：剪好的主軌給 Premiere／Resolve 精修，29.97 丟格）", "player_panel.timeline_edl_btn", "export"),
    ("切片籃照時間軸輸出（E-16d2：段內剪點照剪、可以帶上疊加、文字、音樂）", "basket_list.tracks_box", "inspector"),
    ("輸出規格（E-11f，新功能：尺寸、幀率、品質、聲音）", "player_panel.spec_label", "export"),
    ("進階匯出設定（E-22a，新功能：檔案類型、編碼器、位元率、採樣率、聲道）", "player_panel.spec_more_btn", "export"),
    ("審片標記匯出章節與 EDL（E-11e3，新功能：YouTube 章節、Resolve 標記）", "marker_list.chapters_btn", "inspector"),
    ("預覽畫面素材", "player_panel.preview_box", "inspector"),
    ("剪後條（E-10d，新功能：剪掉的地方收起來看剪完多長、接幾刀，點了跳過去；E-10e 拖一塊換片段順序）", "cut_strip", "preview"),
    ("字幕的文字（逐句校對的編輯框，E-3a 搬到屬性面板）", "cue_panel.editor", "inspector"),
    ("字幕的開始／結束時間（E-3a；原本只能在時間軸上拖）", "cue_start_spin", "inspector"),
    ("字幕的開始／結束時間（結束）", "cue_end_spin", "inspector"),
    ("字幕樣式（屬性面板的捷徑，同逐句校對那顆）", "cue_style_btn", "inspector"),
    ("這一句的入場動畫（E-13d2 新增：整份的在字幕樣式視窗〔動畫〕）", "cue_anim_in_combo", "inspector"),
    ("好幾句一起改動畫（E-13d3b 新增：屬性面板動畫底下〔套到好幾句…〕，從第幾句到第幾句，一步復原）",
     "cue_anim_range_btn", "inspector"),
    ("這一句的出場動畫（E-13d2 新增）", "cue_anim_out_combo", "inspector"),
    ("主片的畫面特效（E-13e1 新增：黑白、懷舊、冷暖色、高對比、模糊、暈影、銳利）", "main_effects", "inspector"),
    ("疊加素材的畫面特效（E-13e2 新增：選一段疊加，屬性面板「畫面特效」）", "overlay_effects", "inspector"),
    ("字幕樣式模板（E-13b1 新增：字幕樣式視窗最上面一排縮圖，一鍵套用、套完能微調、可存成習慣設定）", "cue_style_btn", "inspector"),
    ("復原", "player_panel.undo_btn", "timeline"),
    ("重做", "player_panel.redo_btn", "timeline"),
    ("存字幕（E-11b2：從時間軸工具列移進匯出「字幕檔」；存專案就含字幕，Ctrl+S 改存專案）", "player_panel.save_btn", "export"),
    ("在播放頭分割字幕（E-2b）", "split_tool", "timeline"),
    ("刪除選取（字幕或素材；原本只刪素材）", "delete_tool", "timeline"),
    ("標入點、出點（E-10a，新功能：I、O）", "mark_in_tool", "timeline"),
    ("標出點（E-10a）", "mark_out_tool", "timeline"),
    ("剪掉入點到出點那一段（E-10a，新功能：X；跟自動剪點一起決定預覽剪後與照剪點輸出）", "cut_range_tool", "timeline"),
    ("吸附開關（E-2b）", "snap_tool", "timeline"),
    ("吸附線（E-12m 新增：拖曳吸到東西時在吸附點畫虛線；四頁籤的時間軸也有）", "player_panel.timeline", "timeline"),
    ("剪後檢視（E-10g，新功能：整條時間軸換成剪後的座標，跟輸出一樣；點了跳過去。E-10g2：字幕、素材可以選、拖曳改時間）",
     "ripple_tool", "timeline"),
    ("縮放滑桿（E-2b）", "zoom_slider", "timeline"),
    ("時間軸縮放（拉遠、拉近、整支）", "player_panel.fit_btn", "timeline"),
    ("時間軸（字幕、波形、縮圖、剪點、素材軌）", "player_panel.timeline", "timeline"),
    ("音樂塊上的波形（E-12k 新增：照進點、循環、音量；四頁籤的時間軸也有）", "player_panel.timeline", "timeline"),
    ("疊加塊上的縮圖（E-12n 新增：圖片每格同一張、影片照進點取畫面；四頁籤的時間軸也有）", "player_panel.timeline", "timeline"),
    ("素材複製貼上（E-12p 新增：選疊加或音樂的一段 Ctrl+C，Ctrl+V 貼在播放頭；編輯選單與右鍵選單也有）",
     "player_panel.timeline", "timeline"),
    ("時間軸右鍵選單（E-12o 新增：分割、刪除、這一列的鎖定與隱藏／靜音，接工具列與軌道標頭現有的動作）",
     "player_panel.timeline", "timeline"),
    ("效果區（E-13c3a 新增：左側圖示列「效果」；轉場清單拖到時間軸兩段之間的接縫＝只改那一個接縫，"
     "或〔套到播放頭這一段〕〔整支都用這個〕；同時間軸右鍵〔這一段怎麼接進來〕與屬性面板接縫那一列）",
     "effects_panel", "left:effects"),
    ("預覽這個轉場（E-13c3b2b 新增：時間軸右鍵〔預覽這個轉場（第 N 段）〕，用 ffmpeg 只產生那個接縫前後一小段，"
     "在小視窗播、可重播）", "player_panel.timeline", "timeline"),
    ("每個接縫自己的轉場長度（E-13c3b2 新增：播放頭在有轉場的接縫後，時間軸右鍵〔這個接縫的長度〕；"
     "跟著整支或 0.3～2 秒，專案檔記得）", "player_panel.timeline", "timeline"),
    ("AI 找素材（E-14b1 新增：素材庫搜尋框旁〔AI 找〕；開了 AI 助手才出現，只送那句話，在本機照標籤與名稱排序）",
     "media_bin.ai_btn", "left:media"),
    ("專案模板（E-13h1 新增：檔案選單；直式短片、口播、教學、Vlog、電影感一鍵套好字幕外觀、底條、字幕動畫、轉場、"
     "畫面特效，E-13h2a 再放片頭片尾的文字模板，可以還原；目前的樣子可以存成自己的模板）", "player_panel.save_project_btn", "top"),
    ("AI 助手設定（E-14a 新增：檔案選單；不使用／本機開源模型／雲端 Claude、Gemini、OpenAI、自訂，各家金鑰分開記，可測試連線）",
     "player_panel.save_project_btn", "top"),
    ("把素材收進專案資料夾（E-13a1c 新增：檔案選單；專案用到的檔案複製到專案旁邊的「素材」資料夾，整個資料夾搬走也打得開）",
     "player_panel.save_project_btn", "top"),
    ("遊戲錄影（E-15a 新增：檔案選單；背景一直錄最近幾十秒，玩遊戲時按熱鍵（預設 Ctrl+Alt+F10）存剛剛那段成 mp4，"
     "放進全域素材庫的「遊戲精彩」；E-15b1 遊戲清單、遊戲在前景就自動開始錄；E-15b2 系統匣、關掉剪輯器照錄、E-15c1 聲音突然變大就自動存、E-15d1 片段標場次與觸發方式、"
     "E-15d2 一場的片段接成精彩合輯、時間軸標觸發點、E-15f2 CS2／Dota 2 擊殺與勝利自動存、E-15h2 聲音與畫面一起投票、E-15i2 精彩合輯照興奮程度排、E-15c2b 錄電腦播出的聲音、E-15e2 有人笑就存、"
     "開機在背景開好；只有 Windows 能錄、只在本機）", "player_panel.save_project_btn", "top"),
    ("照剪點輸出", "player_panel.export_btn", "export"),
    ("輸出多軌", "player_panel.assemble_btn", "export"),
    ("打開輸出的資料夾", "player_panel.reveal_btn", "export"),
    ("字幕燒進畫面（E-11a，新功能：剪好的影片照剪後時間燒字幕，照剪點輸出與輸出多軌都看它）", "player_panel.burn_box", "export"),
    ("一鍵完成輸出（輸出設定、字幕檔、燒錄）", "output_panel", "export"),
    ("匯出用途（E-19a，新功能：選上傳 YouTube、社群短影音、傳 LINE 或手機、自己留存，一次設好尺寸、品質與字幕壓不壓進畫面）",
     "export_purpose", "export"),
    ("單獨匯出一種字幕檔（E-5 獨立成「字幕檔」一段）", "output_panel.single_section", "export"),
    ("素材出處（E-13a3c，新功能：用到 CC BY 等要附出處的線上素材，整理成一段文字，可以複製、存成文字檔；"
     "輸出完沒附就提醒）", "credits_box", "export"),
    ("多語字幕包（E-5 在匯出視窗多一顆捷徑，同〔翻譯字幕…〕）", "export_pack_btn", "export"),
    ("品牌套版（片頭／片尾／浮水印）", "output_panel.branding", "export"),
    ("完成輸出做完接著套品牌套版（E-23e1 新增）", "output_panel.brand_after_box", "export"),
    ("品牌套版：在預覽上看浮水印位置（E-23g 新增）", "output_panel.branding.preview_box", "export"),
    ("輸出進度與結果（E-5 釘在匯出視窗最下面）", "output_panel.status_area", "export"),
)


# 四頁籤時代的按鈕，在新版面換成別的元件（同一個動作）：(舊的, 新的)
REPLACED = (
    ("player_panel.play_btn", "play_tool"),
    ("transcription_btn", "transcription_tool"),
    ("lookup_btn", "lookup_tool"),
    ("guide_btn", "guide_tool"),
    ("theme_btn", "theme_tool"),
    ("player_panel.remove_track_btn", "delete_tool"),
    ("player_panel.time_label", "timecode_label"),  # E-6a：時間碼換寫法（四頁籤照舊）  # E-2b：刪素材也刪字幕（刪最後選的那個）
)


def region(win, name):
    """FEATURE_MAP 的區塊名稱 → 那一區的容器。"""
    if name.startswith("left:"):
        return win.left_pages[name[5:]]
    return {"top": win.top_bar, "preview": win.preview_panel, "inspector": win.inspector_panel,
            "timeline": win.timeline_panel, "export": win.export_dialog}[name]


def resolve(win, path):
    """FEATURE_MAP 的路徑 → 元件。"""
    obj = win
    for part in path.split("."):
        obj = getattr(obj, part)
    return obj


class _FpsProbe(QObject):
    """背景量影格率（ffprobe），量好送回主執行緒；逐格照它走。"""

    done = Signal(str, float)

    def start(self, path):
        import threading

        def run():
            from subtitle.media import probe_fps
            try:
                fps = probe_fps(path)
            except Exception:  # noqa: BLE001 — 量不到就用預設的 30
                fps = playhead.DEFAULT_FPS
            try:
                self.done.emit(path, float(fps))
            except RuntimeError:
                pass  # 量好之前視窗已關掉（物件已刪），結果沒人要了

        threading.Thread(target=run, daemon=True).start()


class _EnabledMirror(QObject):
    """把一顆（藏起來的）按鈕能不能按，同步到另一顆。"""

    def __init__(self, src, dst):
        super().__init__(dst)
        self._dst = dst
        dst.setEnabled(src.isEnabled())
        src.installEventFilter(self)

    def eventFilter(self, obj, event):  # noqa: N802
        if event.type() == QEvent.EnabledChange:
            self._dst.setEnabled(obj.isEnabled())
        return False


def _title(text, name="panelTitle"):
    label = QLabel(text)
    label.setObjectName(name)
    return label


def _secondary(label):
    label.setProperty("secondary", True)
    label.setWordWrap(True)
    return label


class ReflowGrid(QObject):
    """
    一格一格的勾選項依可用寬度排幾欄（E-9d）：盯著捲動區的可視寬度，放得下幾欄就排幾欄（最多 max_columns），
    窄的面板不用撐出橫捲軸。四頁籤不用這個（那邊照舊固定欄數）。
    """

    def __init__(self, grid, widgets, viewport, max_columns=3, reserve=48):
        super().__init__(viewport)
        self.grid, self.widgets, self.max_columns, self.reserve = grid, list(widgets), max_columns, reserve
        self.columns = None
        viewport.installEventFilter(self)
        self.relayout(viewport.width())

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize:
            self.relayout(obj.width())
        return False

    def columns_for(self, width):
        cell = max(w.sizeHint().width() for w in self.widgets) + max(self.grid.horizontalSpacing(), 0)
        return max(1, min(self.max_columns, (width - self.reserve) // max(cell, 1)))

    def relayout(self, width):
        columns = self.columns_for(width)
        if columns == self.columns:
            return
        self.columns = columns
        for w in self.widgets:
            self.grid.removeWidget(w)
        for i, w in enumerate(self.widgets):
            self.grid.addWidget(w, i // columns, i % columns)


def plain_tip(tip):
    """提示的純文字：長的提示用 <p> 包起來才會換行（E-9n），念給螢幕閱讀器時去掉標記。"""
    tip = tip or ""
    return QTextDocumentFragment.fromHtml(tip).toPlainText() if QtGui.Qt.mightBeRichText(tip) else tip


def accessible_label(tip):
    """提示文字的第一段當按鈕的名字（給螢幕閱讀器）：「復原：復原上一次…（Ctrl+Z）」→「復原」（E-9l）。"""
    head = plain_tip(tip).split("：")[0].split("（")[0].split("\n")[0]
    return head.strip()


class _IconNames(QObject):
    """
    只有圖示、沒有字的按鈕：用提示文字的第一段當名字、整段當說明（給螢幕閱讀器），提示換了就跟著換
    （播放／暫停、切換深淺色會換提示）（E-9l）。之後才變成只有圖示的按鈕不管，那時它本來就有字。
    """

    def __init__(self, root, skip=(), also=()):
        super().__init__(root)
        self.buttons = []
        for btn in root.findChildren(QAbstractButton):
            if (btn.text().strip() and btn not in also) or any(s.isAncestorOf(btn) for s in skip):
                continue
            self.buttons.append(btn)
            btn.installEventFilter(self)
            self.name(btn)

    @staticmethod
    def name(btn):
        tip = btn.toolTip()
        btn.setAccessibleName(accessible_label(tip))
        btn.setAccessibleDescription(plain_tip(tip))

    def eventFilter(self, obj, event):
        if event.type() == QEvent.ToolTipChange:
            self.name(obj)
        return False


class _OnResize(QObject):
    """widget 改變大小時呼叫 callback（E-9f：預覽區變寬變窄時重算時間碼）。"""

    def __init__(self, widget, callback):
        super().__init__(widget)
        self._callback = callback
        widget.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize:
            self._callback()
        return False


def _scroll(widget):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setWidget(widget)
    return area


class EditorWindow(MainWindow):
    """主流剪輯軟體排版的主視窗（E 系列）。"""

    LAYOUT = editorguide.EDITOR
    gameClipAdded = Signal(dict)  # E-15a2：遊戲片段放進全域素材庫了（那一筆）
    game_clip_dialog = None
    _quitting = False      # E-15b2：系統匣〔結束程式〕＝真的關，不再縮到系統匣
    _tray_mode = False     # 縮到系統匣過或開機在背景開：最後一個視窗關掉時 Qt 不會自己結束，要自己叫

    def __init__(self, config_data=None, persist=None):
        super().__init__(config_data, persist)
        # 面板的說明文字照剪輯器的位置講（「②字幕頁」→「左邊「字幕」」…，gui_qt/places.py）；之後才顯示的字由 here() 換
        self.setProperty(LAYOUT_PROPERTY, EDITOR)
        self.setWindowTitle(EDITOR_TITLE)
        self.resize(*EDITOR_SIZE)
        self.setMinimumSize(*EDITOR_MIN)
        self._icon_buttons = []   # [(按鈕, 圖示名稱)]：換主題時重畫
        self.page_info = {}       # 頁首說明收進提示的〔說明〕鈕：{標題: 按鈕}（E-9n）
        p = self.player_panel

        # 四頁籤的外殼收起來（面板搬走之後是空的）；不刪，舊程式碼與自檢讀得到 tabs
        self.legacy_central = self.takeCentralWidget()
        root = QWidget()
        root.setObjectName("editorRoot")
        self.legacy_central.setParent(root)
        self.legacy_central.hide()
        # 播放器面板不顯示（裡面的元件搬到各區），播放器、匯出工作這些照舊掛在它底下
        p.setParent(root)
        p.hide()
        for btn in (self.guide_btn, self.theme_btn):  # 搬到頂列，改成圖示按鈕
            self.statusBar().removeWidget(btn)
            btn.setParent(self.legacy_central)
        for banner in (self.ffmpeg_banner, self.update_banner):
            banner.setStyleSheet("")  # 改用設計基準的提示列顏色

        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.top_bar = self._build_top_bar()
        outer.addWidget(self.top_bar)
        outer.addWidget(self.ffmpeg_banner)
        outer.addWidget(self.update_banner)
        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(6, 6, 6, 6)
        body_layout.setSpacing(6)
        self.rail = self._build_rail()
        body_layout.addWidget(self.rail)
        self.hsplit = QSplitter(Qt.Horizontal)
        self.hsplit.setHandleWidth(6)
        self.left_panel = self._build_left()
        self.preview_panel = self._build_preview()
        self.inspector_panel = self._build_inspector()
        for w in (self.left_panel, self.preview_panel, self.inspector_panel):
            self.hsplit.addWidget(w)
        self.hsplit.setCollapsible(1, False)
        self.hsplit.setStretchFactor(0, 0)
        self.hsplit.setStretchFactor(1, 1)
        self.hsplit.setStretchFactor(2, 0)
        self.hsplit.setSizes([LEFT_WIDTH, EDITOR_SIZE[0] - LEFT_WIDTH - INSPECTOR_WIDTH - RAIL_WIDTH,
                              INSPECTOR_WIDTH])
        self.vsplit = QSplitter(Qt.Vertical)
        self.vsplit.setHandleWidth(6)
        self.vsplit.addWidget(self.hsplit)
        self.timeline_panel = self._build_timeline()
        self.vsplit.addWidget(self.timeline_panel)
        self.vsplit.setCollapsible(0, False)
        self.vsplit.setCollapsible(1, False)
        self.vsplit.setStretchFactor(0, 1)
        self.vsplit.setStretchFactor(1, 0)
        body_layout.addWidget(self.vsplit, 1)
        outer.addWidget(body, 1)
        self.setCentralWidget(root)
        self.export_dialog = self._build_export_dialog()
        # E-13a3c：輸出完提醒附素材出處（接在播放器自己的處理之後）
        self.player_panel.exporter.finished.connect(self._remind_credits)
        self.player_panel.track_exporter.finished.connect(self._remind_credits)
        self._build_menus()
        relabel_tree(self, skip=(self.legacy_central,))  # 已經建好的字換成剪輯器的說法；收起來的外殼不動

        self._install_shortcuts()
        p.player.playbackStateChanged.connect(lambda _s: self._update_play_icon())
        self._project_timer = QTimer(self)
        self._project_timer.setInterval(700)
        self._project_timer.timeout.connect(self.refresh_project_name)
        self._project_timer.start()
        self.show_section("media")
        self.apply_editor_theme(self.config_data.get("theme", "light"))
        self.refresh_project_name()
        self.statusBar().showMessage(STATUS_INTRO)
        if netpolicy.local_only(self.config_data):  # E-11h1：開著只限本機，一開窗就講
            self.statusBar().showMessage(netpolicy.status_text(self.config_data))
        if netpolicy.policy_note():  # E-16g：管理員的政策
            self.statusBar().showMessage(netpolicy.policy_note())
        self._quiet_panel_notes()  # 要在換成剪輯器的說法之後：分頁的提示 relabel_tree 不管
        self.explain_terms()  # E-11g：提示裡的術語補一行白話（要在提示都定好之後）
        # E-11g 右上角四顆加了字，名字仍照提示（「切換為淺色」比「深淺色」清楚）
        self.icon_names = _IconNames(self, skip=(self.legacy_central,),
                                     also=(self.transcription_tool, self.lookup_tool, self.guide_tool, self.theme_tool))  # 只有圖示的按鈕給螢幕閱讀器一個名字（E-9l）
        # 開窗時焦點放在時間軸區（照主流剪輯軟體）：剛開窗還沒有片子，是空狀態的〔開啟影片…〕；開了片子它藏起來，
        # Qt 照焦點順序交給時間軸。不設的話 Qt 會落在第一顆能拿焦點的元件——狀態列角落的〔改用四頁籤版面…〕（E-9m）
        self.timeline_open_btn.setFocus(Qt.OtherFocusReason)

    # ----- 各區 -----
    def _tool(self, icon_name, tip, slot, checkable=False, text=""):
        btn = QToolButton()
        btn.setToolTip(tip)
        btn.setCheckable(checkable)
        btn.setAutoRaise(True)
        if text:
            btn.setText(text)
        btn.clicked.connect(lambda _c=False: slot())
        self._icon_buttons.append((btn, icon_name))
        return btn

    def _iconify(self, btn, icon_name, text=None, role=None):
        """現有的按鈕加上圖示（`text` 給空字串＝只留圖示，說明在提示文字裡）。"""
        if text is not None:
            if not text and btn.text():
                tip = btn.toolTip()
                btn.setToolTip(btn.text() + ("：" + tip if tip else ""))
            btn.setText(text)
        if role:
            btn.setProperty("role", role)
        self._icon_buttons.append((btn, icon_name))
        return btn

    def _build_top_bar(self):
        p = self.player_panel
        bar = QFrame()
        bar.setObjectName("topBar")
        bar.setFixedHeight(48)
        row = QHBoxLayout(bar)
        row.setContentsMargins(12, 0, 12, 0)
        row.setSpacing(6)
        self.logo_label = QLabel()
        row.addWidget(self.logo_label)
        name = QLabel("SRT 字幕生成器")
        name.setObjectName("appName")
        row.addWidget(name)
        row.addSpacing(16)
        self.project_name_label = ProjectNameLabel()
        self.project_name_label.setObjectName("projectName")
        row.addWidget(self.project_name_label)
        row.addSpacing(8)
        for btn, icon_name in ((p.open_project_btn, "open"), (p.save_project_btn, "save")):
            self._iconify(btn, icon_name, role="ghost")
            row.addWidget(btn)
        row.addStretch(1)
        self.transcription_tool = self._tool("key", TRANSCRIPTION_TOOL_TIP,
                                             self.open_transcription_settings, text=TOP_TOOL_TEXT["key"])
        self.lookup_tool = self._tool("translate", "即時查譯：" + self.lookup_btn.toolTip(), self.open_lookup,
                                      text=TOP_TOOL_TEXT["translate"])
        self.guide_tool = self._tool("help", "剪輯器版面介紹：版面、這一版多了什麼、四頁籤的東西在哪、快捷鍵", self.open_guide,
                                     text=TOP_TOOL_TEXT["help"])
        self.theme_tool = self._tool("moon", "切換深色／淺色", self.toggle_theme, text=TOP_TOOL_TEXT["moon"])
        for btn in (self.transcription_tool, self.lookup_tool, self.guide_tool, self.theme_tool):
            # E-11g：右上角圖示旁邊加字（林老師：看不懂就不敢按）
            btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            row.addWidget(btn)
        row.addSpacing(8)
        self.export_button = QPushButton("匯出")
        self.export_button.setProperty("role", "primary")
        self.export_button.setToolTip("匯出字幕檔、燒錄硬字幕、照剪點輸出、輸出多軌、品牌套版、多語字幕包")
        self.export_button.clicked.connect(lambda _c=False: self.open_export())
        self._icon_buttons.append((self.export_button, "export"))
        row.addWidget(self.export_button)
        return bar

    def _build_rail(self):
        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(RAIL_WIDTH)
        col = QVBoxLayout(rail)
        col.setContentsMargins(4, 8, 4, 8)
        col.setSpacing(4)
        self.rail_group = QButtonGroup(self)
        self.rail_group.setExclusive(True)
        self.rail_buttons = {}
        for key, icon_name, label, tip in RAIL:
            btn = QToolButton()
            btn.setText(label)
            btn.setToolTip(tip)
            btn.setCheckable(True)
            btn.setProperty("role", "rail")
            btn.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            btn.clicked.connect(lambda _c=False, k=key: self.show_section(k))
            self.rail_group.addButton(btn)
            self.rail_buttons[key] = btn
            self._icon_buttons.append((btn, icon_name))
            col.addWidget(btn)
        col.addStretch(1)
        return rail

    def _build_left(self):
        p = self.player_panel
        panel = QFrame()
        panel.setObjectName("leftPanel")
        panel.setMinimumWidth(300)
        col = QVBoxLayout(panel)
        col.setContentsMargins(0, 0, 0, 0)
        self.left_stack = QStackedWidget()
        col.addWidget(self.left_stack)
        self.left_pages = {}

        # 媒體
        media = QWidget()
        m = QVBoxLayout(media)
        m.setContentsMargins(12, 12, 12, 12)
        m.setSpacing(6)
        m.addWidget(_title("媒體"))
        m.addWidget(_title("素材庫", "sectionTitle"))
        # E-18d：沒有縮圖的素材（聲音）畫成跟縮圖一樣大的底色塊＋音符，名字跟旁邊的影片、圖片對齊
        self.media_bin = MediaBin(p, icon_for=lambda name: icons.tile(
            name, theme.tokens(getattr(self, "_theme", "light"))["text.secondary"],
            theme.tokens(getattr(self, "_theme", "light"))["bg.raised"],
            media_bin_mod.THUMB_SIZE.width(), media_bin_mod.THUMB_SIZE.height(), size=32))
        p.timeline.durationChanged.connect(lambda _d: self.media_bin._update_buttons())
        self.source_monitor = None  # E-10f：第一次〔看素材〕才建
        self.seam_preview = None  # E-13c3b2b：第一次〔預覽這個轉場〕才建
        self.cue_anim_range = None  # E-13d3b：〔套到好幾句…〕開著的那一個
        self.media_bin.previewRequested.connect(self.open_source_monitor)
        m.addWidget(self.media_bin, 1)
        m.addWidget(_title("匯入", "sectionTitle"))
        for btn, icon_name in ((p.open_btn, "film"), (p.subs_btn, "subtitles"),
                               (p.add_overlay_btn, "image"), (p.add_music_btn, "music")):
            m.addWidget(self._iconify(btn, icon_name, role="list"))
        for btn in (p.add_overlay_btn, p.add_music_btn):
            btn.setToolTip(btn.toolTip() + TRACK_ADD_TIP)
        m.addWidget(_title("素材準備", "sectionTitle"))
        for btn, icon_name in ((self.audiovis_btn, "wave"), (self.batch_btn, "batch")):
            m.addWidget(self._iconify(btn, icon_name, role="list"))
        self._add_page("media", _scroll(media))  # 多出來的高度給素材庫

        # 字幕
        subs = QWidget()
        s = QVBoxLayout(subs)
        s.setContentsMargins(12, 12, 12, 4)
        s.setSpacing(6)
        head = QHBoxLayout()
        head.addWidget(_title("字幕"))
        head.addStretch(1)
        # 翻譯、樣式從逐句校對那一排搬上來：左側面板比原本的②頁窄，五顆擠一排會被截掉
        for btn in (self.cue_panel.translate_btn, self.cue_panel.style_btn):
            head.addWidget(btn)
        head.addWidget(self._iconify(p.generate_btn, "generate"))
        s.addLayout(head)
        self.cue_panel.layout().setContentsMargins(0, 0, 0, 0)
        self.cue_panel.title.hide()  # 「逐句校對」那行標題：上面已經有「字幕」
        s.addWidget(self.cue_panel, 1)
        self._add_page("subtitles", subs)

        # 文字（E-13f2）：〔加文字〕與文字模板，拖到時間軸的文字列
        text_page = QWidget()
        x = QVBoxLayout(text_page)
        x.setContentsMargins(12, 12, 12, 12)
        x.setSpacing(6)
        x.addWidget(_title("文字"))
        x.addWidget(self._iconify(p.add_text_btn, "text", role="list"))
        x.addWidget(_title("文字模板", "sectionTitle"))
        self.text_templates = TextTemplatesPanel()
        self.text_templates.addRequested.connect(lambda code: self.add_text_template(code))
        self.text_templates.applyRequested.connect(self.apply_text_template)
        self.text_templates.saveRequested.connect(self.save_text_template)
        self.text_templates.deleteRequested.connect(self.delete_text_template)
        p.timeline.trackItemSelected.connect(lambda *_a: self._sync_text_templates())
        p.timeline.durationChanged.connect(lambda _d: self._sync_text_templates())
        p.pictureChanged.connect(self._sync_text_templates)  # 素材軌每次改完（改字、改樣式、復原）都會送
        x.addWidget(self.text_templates)
        x.addStretch(1)
        self._add_page("text", _scroll(text_page))
        self._sync_text_templates()

        # 效果（E-13c3a）：轉場清單，拖到時間軸的接縫上
        fx_page = QWidget()
        f = QVBoxLayout(fx_page)
        f.setContentsMargins(12, 12, 12, 12)
        f.setSpacing(6)
        f.addWidget(_title("效果"))
        f.addWidget(_title("轉場", "sectionTitle"))  # 畫面特效那一段（E-13e2b）在 EffectsPanel 裡
        self.effects_panel = EffectsPanel()
        self.effects_panel.applyHere.connect(self.apply_transition_here)
        self.effects_panel.applyAll.connect(self.apply_transition_all)
        self.effects_panel.vfxToMain.connect(self.add_vfx_to_main)
        self.effects_panel.vfxToOverlay.connect(self.add_vfx_to_selected)
        p.timeline.trackItemSelected.connect(lambda *_a: self._sync_effects_panel())
        f.addWidget(self.effects_panel, 1)
        self._add_page("effects", _scroll(fx_page))
        p.timeline.effectDropped.connect(self._on_effect_dropped)
        p.player.positionChanged.connect(lambda _ms: self._sync_effects_panel())
        p.timeline.durationChanged.connect(lambda _d: self._sync_effects_panel())
        self._sync_effects_panel()

        # 智慧剪輯、健檢：原本整頁寬，放進可以捲的區塊
        # 智慧剪輯：原本整頁寬（偵測設定一列五組數字框、輸出分頁一列四到六顆按鈕，最小 1113px），左側面板放不下——
        # 橫排改成放不下就換行（E-9e；四頁籤照舊）
        rp = self.review_panel
        self.smart_flows = [flow_grid(next(iter(rp.spins.values())).parentWidget())] + flow_tree(rp)
        # 封面候選：設定與縮圖列原本左右並排（兩邊的最窄寬度加起來 519px），左側面板放不下——改成上下排（E-9j）
        rp.thumb_cols.setDirection(QBoxLayout.TopToBottom)
        # 還沒分析時段落色條與圖例是空的，〔開始分析〕下面空出一大塊：有結果才露出來（E-9p；四頁籤照舊）
        rp.basket_btn.setVisible(True)  # 選取的段落加進切片籃（E-11e2；四頁籤沒有切片籃）
        # 偵測設定一框十幾個數字框佔掉大半頁，段落清單只露出表頭：收成一列，預設收起、記住開或關（E-17a）
        rp.collapsible_settings()
        rp.compact_when_empty()  # E-18b：還沒分析時清單不佔一大塊空白，底下的操作列整列看得到
        self.smart_result_rows = (rp.strip, rp.stats_label.parentWidget())
        rp.itemsChanged.connect(self._sync_smart_empty)
        self._sync_smart_empty()
        # E-16c：最常用的〔一鍵剪口播〕放在智慧剪輯最上面（屬性面板「剪點」那一顆照留，同一個動作）
        smart = QWidget()
        smart_col = QVBoxLayout(smart)
        smart_col.setContentsMargins(0, 0, 0, 0)
        smart_col.setSpacing(6)
        self.smart_talk_btn = QPushButton("一鍵剪口播")
        self.smart_talk_btn.setObjectName("smartTalkBtn")
        self.smart_talk_btn.setToolTip(p.talk_btn.toolTip())
        self.smart_talk_btn.clicked.connect(lambda _c=False: p.talk_btn.click())
        self._smart_talk_mirror = _EnabledMirror(p.talk_btn, self.smart_talk_btn)
        talk_row = QHBoxLayout()
        talk_row.addWidget(self._iconify(self.smart_talk_btn, "cut"))
        talk_note = _secondary(QLabel(SMART_TALK_NOTE))
        talk_note.setWordWrap(True)
        talk_row.addWidget(talk_note, 1)
        smart_col.addLayout(talk_row)
        smart_col.addWidget(_scroll(rp), 1)
        self._add_page("smart", self._titled("智慧剪輯", smart, rp.page_note))
        health_area = _scroll(self.health_panel)
        self._add_page("health", self._titled("健檢", health_area, self.health_panel.page_note))
        # 健檢的勾選項：原本固定三欄（最小 787px），左側面板放不下——依寬度排欄（E-9d）
        hp = self.health_panel
        # 十幾個勾選框佔掉大半頁，〔開始健檢〕與結果要往下捲才看得到：收成一列，預設收起、記住開或關（E-17d）
        hp.collapsible_checks()
        # 收合區塊的字縮短，括號裡的說明放提示（最小視窗時這兩行原本撐出橫捲軸）
        hp.publish_labels = HEALTH_PUBLISH_LABELS
        hp.thumb_labels = HEALTH_THUMB_LABELS
        hp.publish_toggle.setToolTip(HEALTH_PUBLISH_TIP)
        hp.thumb_toggle.setToolTip(HEALTH_THUMB_TIP)
        hp.show_publish(hp.publish_body.isVisible())
        hp.show_thumbs(hp.thumb_body.isVisible())
        self.health_reflow = ReflowGrid(hp.filename_box.parentWidget().layout(),
                                        list(hp.check_boxes.values()) + [hp.filename_box], health_area.viewport())
        return panel

    def _sync_smart_empty(self):
        """智慧剪輯：有分析結果才露出段落色條與圖例。回傳現在是不是空的。"""
        empty = not self.review_panel.items
        for w in self.smart_result_rows:
            w.setVisible(not empty)
        return empty

    def _titled(self, text, widget, note=None):
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(12, 12, 4, 4)
        col.setSpacing(6)
        if note is None:
            col.addWidget(_title(text))
        else:
            # 頁首那段五、六行的說明收進標題旁〔說明〕的提示（點了也會跳出來）；四頁籤照舊攤開（E-9n）
            note.hide()
            info = self._tool("help", f"<p>{text}說明：{note.text()}</p>", lambda: self.show_page_info(text))
            self.page_info[text] = info
            head = QHBoxLayout()
            head.setSpacing(4)
            head.addWidget(_title(text))
            head.addWidget(info)
            head.addStretch(1)
            col.addLayout(head)
        col.addWidget(widget, 1)
        return page

    def _quiet_panel_notes(self):
        """
        智慧剪輯、健檢裡面還攤著的說明段收進旁邊那個元件的提示（E-9o；頁首那段見 E-9n）：
        偵測設定 → 那一框；輸出四個分頁 → 分頁標籤；系列一致性 → 那顆按鈕；發佈文字、封面圖 → 收合列。四頁籤照舊攤開。
        """
        rp, hp = self.review_panel, self.health_panel
        self.quiet_notes = []  # [(說明標籤, 提示放在哪, 取提示的方法)]

        def move(note, owner, get, put, head=""):
            note.hide()
            put(f"<p>{head}</p><p>{note.text()}</p>" if head else f"<p>{note.text()}</p>")
            self.quiet_notes.append((note, owner, get))

        box = rp.settings_hint.parentWidget()
        move(rp.settings_hint, box, box.toolTip, box.setToolTip)
        tabs = rp.out_tabs
        for key, note in rp.out_notes.items():
            i = tabs.indexOf(rp.out_pages[key])
            move(note, tabs, lambda i=i: tabs.tabToolTip(i), lambda t, i=i: tabs.setTabToolTip(i, t))
        for note, btn in ((hp.series_note, hp.series_btn), (hp.publish_note, hp.publish_toggle),
                          (hp.thumb_note, hp.thumb_toggle)):
            move(note, btn, btn.toolTip, btn.setToolTip, head=btn.toolTip())
        # 那一列原本是按鈕＋撐開的說明；說明收起來後按鈕會被拉滿整列：後面補一段撐開的空白，按鈕照字寬靠左
        hp.series_row.addStretch(1)

    def show_page_info(self, title):
        """點〔說明〕：在按鈕下面跳出那段說明（同滑過去的提示）。"""
        btn = self.page_info[title]
        QToolTip.showText(btn.mapToGlobal(btn.rect().bottomLeft()), btn.toolTip(), btn)

    def _add_page(self, key, widget):
        self.left_pages[key] = widget
        self.left_stack.addWidget(widget)

    def _build_preview(self):
        p = self.player_panel
        panel = QFrame()
        panel.setObjectName("previewPanel")
        col = QVBoxLayout(panel)
        col.setContentsMargins(8, 8, 8, 8)
        col.setSpacing(6)
        p.view.setObjectName("previewView")
        p.view.setMinimumSize(320, 180)
        col.addWidget(p.view, 1)
        col.addWidget(p.slider)
        # E-10d：剪後條（剪掉的地方收起來、保留片段接在一起；有剪點才出現）
        self.cut_strip = CutStrip()
        col.addWidget(self.cut_strip)
        p.cutsChanged.connect(self._sync_cut_strip)
        p.timeline.durationChanged.connect(lambda _d: self._sync_cut_strip())
        p.player.positionChanged.connect(lambda ms: self.cut_strip.set_position(ms / 1000.0))
        self.cut_strip.seekRequested.connect(self._seek_from_strip)
        self.cut_strip.segmentMoved.connect(self.move_segment)
        self.cut_strip.resetOrderRequested.connect(self.reset_order)
        row = QHBoxLayout()
        # E-6a：時間碼改成「時:分:秒.百分之一秒」（播放器原本那個「分:秒.十分之一秒」收起來，四頁籤照舊）
        p.time_label.setParent(self.legacy_central)  # 換父元件就藏起來了（收起來的外殼）
        self.timecode_label = timecode_entry.ClickableTimecode()  # E-19g：點一下可以輸入時間跳過去
        self.timecode_label.setObjectName("timecode")
        self.timecode_label.setToolTip(TIMECODE_TIP)
        self.timecode_label.clicked.connect(self.start_timecode_entry)
        row.addWidget(self.timecode_label)
        self.timecode_edit = timecode_entry.TimecodeEdit()
        self.timecode_edit.setObjectName("timecodeEdit")
        self.timecode_edit.setToolTip(TIMECODE_EDIT_TIP)
        self.timecode_edit.hide()
        self.timecode_edit.submitted.connect(self.finish_timecode_entry)
        self.timecode_edit.cancelled.connect(self.cancel_timecode_entry)
        row.addWidget(self.timecode_edit)
        row.addStretch(1)
        self.prev_frame_tool = self._tool("step_back", "上一格（←）", lambda: self.step_frame(-1))
        self.prev_frame_tool.setProperty("role", "ghost")
        row.addWidget(self.prev_frame_tool)
        self.play_tool = QToolButton()
        self.play_tool.setProperty("role", "play")
        self.play_tool.setFixedSize(36, 36)
        self.play_tool.setToolTip("播放／暫停")
        self.play_tool.clicked.connect(lambda _c=False: p.toggle_play())
        self._play_mirror = _EnabledMirror(p.play_btn, self.play_tool)
        p.play_btn.setParent(self.legacy_central)
        row.addWidget(self.play_tool)
        self.next_frame_tool = self._tool("step_forward", "下一格（→）", lambda: self.step_frame(1))
        self.next_frame_tool.setProperty("role", "ghost")
        row.addWidget(self.next_frame_tool)
        row.addStretch(1)
        self.media_fps = playhead.DEFAULT_FPS
        self._fps_probe = _FpsProbe(self)
        self._fps_probe.done.connect(self._on_fps)
        p.player.positionChanged.connect(lambda _ms: self._update_timecode())
        p.player.durationChanged.connect(lambda _ms: self._update_timecode())
        p.timeline.durationChanged.connect(lambda _d: self._probe_fps())
        self._update_timecode()
        # 右邊：預覽放大、專注預覽（E-6b）；跟左邊的時間一樣寬，播放鍵才會在正中間
        right = QWidget()
        tools = QHBoxLayout(right)
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(4)
        tools.addStretch(1)
        self.preview_zoom_combo = QComboBox()
        for label, factor in PREVIEW_ZOOMS:
            self.preview_zoom_combo.addItem(label, factor)
        self.preview_zoom_combo.setToolTip("預覽放大（看字幕邊緣、畫面細節；放大時用滑鼠拖著看別的地方）")
        self.preview_zoom_combo.currentIndexChanged.connect(
            lambda i: self.set_preview_zoom(self.preview_zoom_combo.itemData(i)))
        tools.addWidget(self.preview_zoom_combo)
        view = self.player_panel.view  # 放大時收起／放回面板，預覽變寬變窄，還是看正中間
        view.resized.connect(lambda: view.centerOn(view.sceneRect().center())
                             if self.preview_zoom_combo.currentIndex() > 0 else None)
        self.focus_tool = self._tool("fit", "專注預覽：收起左側面板與屬性面板（再按一次放回來）",
                                     lambda: self.set_focus_preview(self.focus_tool.isChecked()), checkable=True)
        self.focus_tool.setProperty("role", "ghost")
        tools.addWidget(self.focus_tool)
        row.addWidget(right)
        col.addLayout(row)
        # 時間碼左右兩邊一樣寬，播放鍵才在正中間；寬度要等樣式表（等寬字）套上才量得準，預覽區變窄時改成只寫播放頭
        # （片長放提示），不然會被切成「00:0」（E-9f）
        self._timecode_side = right
        self._timecode_short = False
        self._preview_panel = panel
        self._preview_watch = _OnResize(panel, self._fit_timecode)
        self._fit_timecode()
        return panel

    def _sync_aspect_quick(self, index):
        """屬性面板的畫面比例改了（或開專案、復原）：時間軸工具列那一格跟著（不再回頭觸發一次）。"""
        if self.aspect_quick.currentIndex() != index:
            self.aspect_quick.blockSignals(True)
            self.aspect_quick.setCurrentIndex(index)
            self.aspect_quick.blockSignals(False)

    def explain_free_subtitles(self):
        """
        E-16c：說明選單〔不用金鑰也能生字幕〕——白話講清楚預設是本機 Whisper、不用付費；不擋畫面（不是對話框
        等著按），左側切到「字幕」區讓人看到〔生成字幕…〕。回傳那段說明。
        """
        self.show_section("subtitles")
        from subtitle import transcriber  # noqa: PLC0415 —— 用到才載
        cfg = self.player_panel._config.get("transcription") or {}
        use_api = bool(cfg.get("use_api"))
        install = FREE_SUBS_INSTALL if not use_api and transcriber.local_needs_install(cfg) else ""
        text = FREE_SUBS_NOTE + install + (FREE_SUBS_API_NOW if use_api else FREE_SUBS_LOCAL_NOW)
        box = QMessageBox(QMessageBox.Information, "不用金鑰也能生字幕", text, QMessageBox.Ok, self)
        box.setAttribute(Qt.WA_DeleteOnClose)
        box.open()
        self.free_subs_box = box
        return text

    def _inspector_page(self, key, title):
        """屬性面板的一頁（可以捲）：回傳那一頁的直排。"""
        content = QWidget()
        col = QVBoxLayout(content)
        col.setContentsMargins(12, 12, 12, 12)
        col.setSpacing(6)
        head = _title(title)
        col.addWidget(head)
        self.inspector_pages[key] = _scroll(content)
        self.inspector_stack.addWidget(self.inspector_pages[key])
        return col, head

    def _build_inspector(self):
        """
        屬性面板跟著選取換頁（E-3a）：沒選＝專案（主片段、剪點、疊加與音樂的摘要），選字幕＝那一句的時間與文字，
        選素材＝那一段的屬性。時間軸上字幕與素材都選著時，看最後點的那個（`TimelineView.last_pick`）。
        """
        p = self.player_panel
        panel = QFrame()
        panel.setObjectName("inspector")
        panel.setMinimumWidth(240)
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(0, 0, 0, 0)
        self.inspector_stack = QStackedWidget()
        outer.addWidget(self.inspector_stack)
        self.inspector_pages = {}

        # 專案（沒選東西）
        col, _head = self._inspector_page("project", "專案")
        p.info_sep = "\n"  # 窄的面板裡一項一行（E-9i）；四頁籤照舊一整行
        p._refresh_info()
        col.addWidget(_secondary(p.info_label))
        # E-17b：還沒開影片時，主片段那一排全是停用的控制項，看起來像壞掉——換成一句話＋〔開啟影片…〕，開了才露出來
        self.inspector_empty = QWidget()
        self.inspector_empty.setObjectName("inspectorEmpty")
        ecol = QVBoxLayout(self.inspector_empty)
        ecol.setContentsMargins(0, 8, 0, 0)
        ecol.setSpacing(8)
        empty_label = _secondary(QLabel(INSPECTOR_EMPTY_TEXT))
        empty_label.setWordWrap(True)
        ecol.addWidget(empty_label)
        self.inspector_open_btn = QPushButton("開啟影片…")
        self.inspector_open_btn.setToolTip(p.open_btn.toolTip() or "開啟要上字幕或剪輯的影片")
        self.inspector_open_btn.clicked.connect(p.open_btn.click)
        ecol.addWidget(self._iconify(self.inspector_open_btn, "open"), 0, Qt.AlignLeft)
        col.addWidget(self.inspector_empty)
        self.inspector_body = QWidget()
        self.inspector_body.setObjectName("inspectorBody")
        bcol = QVBoxLayout(self.inspector_body)
        bcol.setContentsMargins(0, 0, 0, 0)
        bcol.setSpacing(6)
        bcol.addWidget(_title("主片段", "sectionTitle"))
        volume_row = QHBoxLayout()  # E-12g：主片音量（四頁籤在底下那一列）；E-12l：右邊一顆靜音
        volume_row.setSpacing(4)
        volume_row.addWidget(p.main_volume_spin, 1)
        p.main_mute_btn.setText("")  # 只留圖示（說明在提示文字裡）
        p.main_mute_btn.setObjectName("mainMute")
        volume_row.addWidget(p.main_mute_btn)
        bcol.addLayout(volume_row)
        # E-8d：畫面調整直接攤在這裡（四頁籤照舊開小視窗）。原本那顆按鈕留在這一頁、藏起來（能不能調照它）
        bcol.addWidget(self._iconify(p.picture_btn, "picture", role="list"))
        p.picture_btn.setVisible(False)
        self.main_picture = PictureControls(p.set_main_adjust, compact=True)
        self.main_picture.setObjectName("mainPicture")
        self._main_picture_mirror = _EnabledMirror(p.picture_btn, self.main_picture)
        bcol.addWidget(self.main_picture)
        # E-13e1：畫面特效（黑白、懷舊、模糊、暈影…）；能不能改跟畫面調整一樣照那顆按鈕
        bcol.addWidget(_title("畫面特效", "sectionTitle"))
        self.main_effects = EffectControls(p.set_main_effects)
        self.main_effects.setObjectName("mainEffects")
        self._main_effects_mirror = _EnabledMirror(p.picture_btn, self.main_effects)
        bcol.addWidget(self.main_effects)
        # E-13h2b2：專案畫面比例（9:16 直式等；主片縮進畫布補黑邊，下面的縮放可以放大填滿）
        bcol.addWidget(_title("畫面比例", "sectionTitle"))
        bcol.addWidget(p.aspect_combo)
        # E-13g4b2：主片縮放（關鍵影格）：框改這一刻的倍數，〔◆ 縮放〕打或拿掉
        bcol.addWidget(_title("縮放", "sectionTitle"))
        bcol.addWidget(p.main_zoom_spin)
        bcol.addWidget(p.zoom_anchor_combo)  # E-13g7：往哪裡放大
        bcol.addWidget(p.main_keys_box)
        bcol.addWidget(p.proxy_box)
        bcol.addWidget(_title("剪點", "sectionTitle"))
        bcol.addWidget(p.talk_btn)
        gap = QHBoxLayout()
        gap_label = QLabel("停頓門檻")
        gap_label.setToolTip(p.gap_spin.toolTip())
        gap.addWidget(gap_label, 1)
        gap.addWidget(p.gap_spin)
        bcol.addLayout(gap)
        bcol.addWidget(p.cut_combo)
        p.cut_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bcol.addWidget(_secondary(p.cut_label))
        bcol.addWidget(p.preview_cut_box)
        seam = QHBoxLayout()
        seam.addWidget(p.seam_combo, 1)
        seam.addWidget(p.seam_spin)
        bcol.addLayout(seam)
        p.seam_more_btn.setText("更多轉場…")
        p.seam_more_btn.setProperty("role", "menu")  # 有外框、箭頭在右邊置中，跟上面的下拉選單同一個樣子（E-17e）
        p.seam_more_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)  # 自己一列：面板窄，跟下拉擠會截字
        bcol.addWidget(p.seam_more_btn)
        bcol.addWidget(p.cut_reset_btn)
        # E-10c：審片標記（M 加、Shift+M／Ctrl+Shift+M 跳下一個／上一個、寫備註）
        bcol.addWidget(_title("審片標記", "sectionTitle"))
        self.marker_list = MarkerList(p)
        bcol.addWidget(self.marker_list)
        # E-11e1：切片籃（I／O 標好按 B 加進來、取名、排順序、一次輸出多支）
        bcol.addWidget(_title("切片籃", "sectionTitle"))
        self.basket_list = BasketList(p)
        bcol.addWidget(self.basket_list)
        bcol.addWidget(_title("疊加與音樂", "sectionTitle"))
        p.track_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bcol.addWidget(_secondary(p.track_label))
        bcol.addWidget(p.preview_box)
        col.addWidget(self.inspector_body)
        # E-18a：「點時間軸上的…」那句沒片子時藏起來（還沒有時間軸可以點），跟空狀態一起換
        self.inspector_hint = _secondary(QLabel(INSPECTOR_HINT))
        p.timeline.durationChanged.connect(self._sync_inspector_empty)
        self._sync_inspector_empty()
        col.addStretch(1)
        col.addWidget(self.inspector_hint)

        # 字幕（選了一句，或「新增一句」打字中）
        col, self.cue_page_title = self._inspector_page("cue", "字幕")
        self.cue_pos_label = _secondary(QLabel(""))
        col.addWidget(self.cue_pos_label)
        col.addWidget(_title("時間", "sectionTitle"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        self.cue_start_spin = self._time_spin("這句從幾秒開始（不會蓋到前一句；可以復原）")
        self.cue_end_spin = self._time_spin("這句到幾秒結束（不會蓋到下一句、不超過片長；可以復原）")
        self.cue_length_label = QLabel("")
        for row, (name, widget) in enumerate((("開始", self.cue_start_spin), ("結束", self.cue_end_spin),
                                               ("長度", self.cue_length_label))):
            grid.addWidget(_secondary(QLabel(name)), row, 0)
            grid.addWidget(widget, row, 1)
        grid.setColumnStretch(1, 1)
        col.addLayout(grid)
        self.cue_start_spin.valueChanged.connect(lambda v: self._set_cue_time(start=v))
        self.cue_end_spin.valueChanged.connect(lambda v: self._set_cue_time(end=v))
        # 按住上下鍵、滾輪連續改：一連串只記一筆復原，按 Enter 或離開才算一筆結束（E-8b）
        self.cue_start_spin.editingFinished.connect(p.history.end_merge)
        self.cue_end_spin.editingFinished.connect(p.history.end_merge)
        col.addWidget(_title("文字", "sectionTitle"))
        col.addWidget(self.cue_panel.editor)  # 逐句校對的編輯框搬過來（同一個，套用、Esc、新增都照舊）
        self.cue_panel.hint = CUE_EDIT_HINT
        self.cue_panel.empty_hint = CUE_EMPTY_HINT
        self.cue_panel.editor.setToolTip(CUE_APPLY_TIP)
        self.cue_panel._load_editor(self.cue_panel.selected_index())
        # E-13d2：這一句自己的入場、出場動畫（第一項「跟著整份」＝字幕樣式視窗〔動畫〕的設定）
        col.addWidget(_title("動畫", "sectionTitle"))
        anim = QGridLayout()
        anim.setHorizontalSpacing(8)
        anim.setVerticalSpacing(6)
        self.cue_anim_in_combo = QComboBox()
        self.cue_anim_out_combo = QComboBox()
        for row, (name, combo, kinds, tips) in enumerate((
                ("入場", self.cue_anim_in_combo, cueanim.IN_KINDS, cueanim.IN_TIPS),
                ("出場", self.cue_anim_out_combo, cueanim.OUT_KINDS, cueanim.OUT_TIPS))):
            combo.addItem("跟著整份", None)
            for key, label in kinds.items():
                combo.addItem(label, key)
                combo.setItemData(combo.count() - 1, tips[key], Qt.ToolTipRole)
            combo.setToolTip(f"只改這一句的{name}動畫；「跟著整份」用字幕樣式視窗〔動畫〕的設定（長度也照那裡）")
            combo.currentIndexChanged.connect(lambda _i: self._set_cue_anim())
            anim.addWidget(_secondary(QLabel(name)), row, 0)
            anim.addWidget(combo, row, 1)
        anim.setColumnStretch(1, 1)
        col.addLayout(anim)
        p.styleChanged.connect(self._refresh_cue_anim)
        # E-13d3b：好幾句一起改（從第幾句到第幾句），一步復原
        self.cue_anim_range_btn = QPushButton("套到好幾句…")
        self.cue_anim_range_btn.setObjectName("cueAnimRangeBtn")
        self.cue_anim_range_btn.setToolTip("從第幾句到第幾句一起改入場、出場動畫（一步就能復原）")
        self.cue_anim_range_btn.clicked.connect(lambda _c=False: self.open_cue_anim_range())
        col.addWidget(self.cue_anim_range_btn)
        col.addWidget(_title("全部字幕", "sectionTitle"))
        self.cue_style_btn = QPushButton("字幕樣式…")
        self.cue_style_btn.setToolTip(self.cue_panel.style_btn.toolTip() or "字型、大小、顏色、位置（套用到全部字幕）")
        self.cue_style_btn.clicked.connect(lambda _c=False: self.cue_panel.style_btn.click())
        _EnabledMirror(self.cue_panel.style_btn, self.cue_style_btn)
        col.addWidget(self.cue_style_btn)
        col.addStretch(1)

        # 素材（疊加或音樂）
        col, self.track_page_title = self._inspector_page("track", "素材")
        p.prop_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        col.addWidget(_secondary(p.prop_label))
        col.addWidget(p.layer_label)  # E-21c：疊加畫面的上下層（只在選了疊加、有重疊時顯示）
        p.layer_label.hide()
        for widgets in p._prop_widgets.values():
            for w in widgets:
                col.addWidget(w)
        # E-8d：疊加素材的〔調畫面…〕換成直接攤開的控件（選疊加時才顯示，跟其他屬性一起切換）
        self.overlay_picture = PictureControls(self._apply_overlay_picture, compact=True)
        self.overlay_picture.setObjectName("overlayPicture")
        col.addWidget(self.overlay_picture)
        # E-13e2：疊加素材自己的畫面特效（跟主片同一個控件；選疊加時才顯示）
        self.overlay_effects_title = _title("畫面特效", "sectionTitle")
        col.addWidget(self.overlay_effects_title)
        self.overlay_effects = EffectControls(self._apply_overlay_effects)
        self.overlay_effects.setObjectName("overlayEffects")
        col.addWidget(self.overlay_effects)
        # E-13g2：關鍵影格（位置、不透明度）放在特效後面
        self.overlay_keys_title = _title("關鍵影格", "sectionTitle")
        col.addWidget(self.overlay_keys_title)
        col.addWidget(p.overlay_keys_box)
        p._prop_widgets["overlays"] = tuple(w for w in p._prop_widgets["overlays"]
                                           if w is not p.overlay_picture_btn) + (
            self.overlay_picture, self.overlay_effects_title, self.overlay_effects,
            self.overlay_keys_title, p.overlay_keys_box)
        # E-13g3：音樂的音量關鍵影格（選音樂時才顯示）
        self.music_keys_title = _title("關鍵影格", "sectionTitle")
        col.addWidget(self.music_keys_title)
        col.addWidget(p.music_keys_box)
        p._prop_widgets["music"] = tuple(p._prop_widgets["music"]) + (self.music_keys_title, p.music_keys_box)
        p.overlay_picture_btn.setVisible(False)
        col.addStretch(1)
        # 一串連續調整只記一筆復原（E-8b 的做法）：放開滑桿、裁切數字框按 Enter 或離開才算一筆；
        # 旋轉、翻轉一次就是一筆
        for controls in (self.main_picture, self.overlay_picture):
            controls.sliderReleased.connect(p.history.end_merge)
            for spin in controls.crop_spins.values():
                spin.editingFinished.connect(p.history.end_merge)
            controls.rotate_combo.currentIndexChanged.connect(lambda _i: p.history.end_merge())
            controls.flip_h_box.toggled.connect(lambda _on: p.history.end_merge())
            controls.flip_v_box.toggled.connect(lambda _on: p.history.end_merge())
            controls.reset_btn.clicked.connect(lambda _c=False: p.history.end_merge())
        p.pictureChanged.connect(self._fill_pictures)

        p.timeline.cueSelected.connect(lambda _i: self.sync_inspector())
        p.timeline.contextMenuRequested.connect(self._show_timeline_menu)  # E-12o
        p.timeline.trackItemSelected.connect(lambda _k, _i: self.sync_inspector())
        p.timeline.textEditRequested.connect(lambda _i: self.edit_selected_text())  # E-13f1b：雙擊文字塊
        # 拖檔案到時間軸：狀態列講會怎麼放（E-8c；時間軸上同時畫落點與標籤）
        p.timeline.dropPreviewChanged.connect(
            lambda text: self.statusBar().showMessage(text) if text else self.statusBar().clearMessage())
        # 拖淡入淡出把手：狀態列寫現在幾秒（E-12e）
        p.timeline.fadeDragHint.connect(
            lambda text: self.statusBar().showMessage(text) if text else self.statusBar().clearMessage())
        # 字幕改了（拖邊、復原、分割…）逐句校對會重載編輯框，editorChanged 就涵蓋了
        self.cue_panel.editorChanged.connect(self.sync_inspector)
        self.sync_inspector()
        return panel

    def edit_selected_text(self):
        """E-13f1b：改選取的那段文字——叫出屬性面板、游標放進文字框、整段選起來（直接打就換掉）。"""
        p = self.player_panel
        if p.selected_text() < 0:
            return False
        self.sync_inspector()
        if hasattr(self, "inspector_action") and not self.inspector_action.isChecked():
            self.inspector_action.setChecked(True)  # 屬性面板收起來了：打開（同〔檢視〕選單）
        p.text_edit.setFocus(Qt.OtherFocusReason)
        p.text_edit.selectAll()
        return True

    def _apply_overlay_picture(self, adjust):
        """屬性面板的疊加畫面調整：改選取的那段疊加；拖滑桿的一連串併成一筆復原。回傳收下的調整。"""
        p = self.player_panel
        sel = p.timeline.track_selected
        if not sel or sel[0] != "overlays" or not 0 <= sel[1] < len(p.tracks["overlays"]):
            return {}
        return p.set_overlay_adjust(sel[1], adjust, merge=("adjust", "overlays", sel[1]))

    def _apply_overlay_effects(self, effects):
        """E-13e2：屬性面板的疊加畫面特效——改選取的那段疊加（每改一次一筆復原）。回傳收下的清單。"""
        p = self.player_panel
        sel = p.timeline.track_selected
        if not sel or sel[0] != "overlays" or not 0 <= sel[1] < len(p.tracks["overlays"]):
            return []
        return p.set_overlay_effects(sel[1], effects)

    def _fill_pictures(self):
        """屬性面板的兩組畫面調整照現在的值填（復原、開專案、四頁籤的小視窗改了都會跟著變）。"""
        p = self.player_panel
        if self.main_picture.current() != p.main_adjust:
            self.main_picture.fill(p.main_adjust)
        if self.main_effects.current() != p.main_effects:
            self.main_effects.fill(p.main_effects)
        sel = p.timeline.track_selected
        if sel and sel[0] == "overlays" and 0 <= sel[1] < len(p.tracks["overlays"]):
            adjust = p.tracks["overlays"][sel[1]].get("adjust") or {}
            if self.overlay_picture.target != sel or self.overlay_picture.current() != adjust:
                self.overlay_picture.set_target(sel, self._apply_overlay_picture, adjust)
            effects = p.tracks["overlays"][sel[1]].get("effects") or []
            if self.overlay_effects.current() != effects:
                self.overlay_effects.fill(effects)

    def _time_spin(self, tip):
        spin = QDoubleSpinBox()
        spin.setDecimals(3)
        spin.setRange(0.0, 24 * 3600.0)
        spin.setSingleStep(0.1)
        spin.setSuffix(" 秒")
        spin.setKeyboardTracking(False)  # 打字打到一半不改；按 Enter、離開或按上下才改
        spin.setToolTip(tip)
        return spin

    def inspector_mode(self):
        """屬性面板該顯示哪一頁："project"／"cue"／"track"。"""
        p = self.player_panel
        tl = p.timeline
        if self.cue_panel._adding is not None:
            return "cue"
        cue = 0 <= tl.selected < len(p.cues)
        sel = tl.track_selected
        track = bool(sel) and 0 <= sel[1] < len(p.tracks.get(sel[0], ()))
        if cue and track:
            return "cue" if tl.last_pick == "cue" else "track"
        return "cue" if cue else "track" if track else "project"

    def sync_inspector(self):
        """照選取換頁、填這一頁的值（填的時候不送出修改）。"""
        p = self.player_panel
        mode = self.inspector_mode()
        self.inspector_stack.setCurrentWidget(self.inspector_pages[mode])
        self._fill_pictures()
        if mode == "track":
            kind = p.timeline.track_selected[0]
            self.track_page_title.setText(TRACK_TITLES.get(kind, "素材"))
        if mode != "cue":
            return
        adding = self.cue_panel._adding
        index = p.timeline.selected
        if adding is not None:
            self.cue_page_title.setText("新增一句")
            self.cue_pos_label.setText("打好字按 Ctrl+Enter 或離開編輯框就加進去，Esc 取消；"
                                       "加進去之後才能改時間。")
            start = end = float(adding)
        else:
            cue = p.cues[index]
            start, end = float(cue["start"]), float(cue["end"])
            self.cue_page_title.setText("字幕")
            self.cue_pos_label.setText(f"第 {index + 1} 句，共 {len(p.cues)} 句")
        for spin, value in ((self.cue_start_spin, start), (self.cue_end_spin, end)):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.setEnabled(adding is None)
            spin.blockSignals(False)
        self.cue_length_label.setText("" if adding is not None else f"{end - start:.3f} 秒")
        self._fill_cue_anim(None if adding is not None else p.cues[index])

    def _fill_cue_anim(self, cue):
        """E-13d2：屬性面板的動畫照這一句擺（「跟著整份」寫出整份現在是什麼；新增中不能改）。"""
        whole = cueanim.settings(self.player_panel._style)
        dynamic = str(self.player_panel._style.get("dynamic_mode") or "off") != "off"
        for combo, key, kinds in ((self.cue_anim_in_combo, "anim_in", cueanim.IN_KINDS),
                                  (self.cue_anim_out_combo, "anim_out", cueanim.OUT_KINDS)):
            combo.blockSignals(True)
            combo.setItemText(0, f"跟著整份（{kinds[whole[key[5:]]]}）")
            own = (cue or {}).get(key)
            combo.setCurrentIndex(combo.findData(own) if own in kinds else 0)
            combo.setEnabled(cue is not None and not dynamic)
            combo.blockSignals(False)
        self.cue_anim_range_btn.setEnabled(cue is not None and not dynamic)
        self.cue_anim_range_btn.setToolTip(
            "逐字動態字幕開著時不能改動畫" if dynamic else "從第幾句到第幾句一起改入場、出場動畫（一步就能復原）")

    def _refresh_cue_anim(self):
        """字幕樣式換了：選著一句的話，「跟著整份（…）」照新的寫。"""
        p = self.player_panel
        index = p.timeline.selected
        if self.cue_panel._adding is None and 0 <= index < len(p.cues):
            self._fill_cue_anim(p.cues[index])

    def _set_cue_anim(self):
        """屬性面板改了這一句的動畫：記進字幕（可以復原），狀態列講一聲。"""
        p = self.player_panel
        index = p.timeline.selected
        if self.cue_panel._adding is not None or not 0 <= index < len(p.cues):
            return
        cue = p.set_cue_anim(index, self.cue_anim_in_combo.currentData(), self.cue_anim_out_combo.currentData())
        text = cueanim.describe(dict(p._style, **{k: v for k, v in cue.items() if k in ("anim_in", "anim_out")}))
        self.statusBar().showMessage(f"第 {index + 1} 句：{text}（可以復原）", 5000)

    def open_cue_anim_range(self):
        """E-13d3b：〔套到好幾句…〕小視窗，範圍預設是選著的那一句。回傳小視窗；沒選句子是 None。"""
        p = self.player_panel
        index = p.timeline.selected
        if not 0 <= index < len(p.cues):
            return None
        from gui_qt.cue_anim_range import CueAnimRangeDialog  # noqa: PLC0415 — 用到才載
        dialog = CueAnimRangeDialog(p, index, self)
        dialog.applied.connect(lambda count, text: self.statusBar().showMessage(text, 5000))
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        dialog.show()
        self.cue_anim_range = dialog
        return dialog

    def _set_cue_time(self, start=None, end=None):
        """屬性面板改了開始或結束：照拖邊的規則夾好、記進復原，夾過的值填回去。"""
        p = self.player_panel
        index = p.timeline.selected
        if self.cue_panel._adding is not None or not 0 <= index < len(p.cues):
            return
        before = (float(p.cues[index]["start"]), float(p.cues[index]["end"]))
        after = p.set_cue_times(index, start=start, end=end, merge=("start" if start is not None else "end", index))
        wanted = start if start is not None else end
        got = after[0] if start is not None else after[1]
        if after == before:
            self.statusBar().showMessage("時間沒有變：會蓋到鄰句、超過片長，或短於 0.1 秒。")
        elif abs(got - wanted) > 0.0005:
            self.statusBar().showMessage(f"已改到 {got:.3f} 秒（不能蓋到鄰句、超過片長，或短於 0.1 秒）。")
        else:
            self.statusBar().showMessage(f"第 {index + 1} 句：{after[0]:.3f} → {after[1]:.3f} 秒（可以復原）。")
        self.sync_inspector()

    def _build_timeline(self):
        p = self.player_panel
        panel = QFrame()
        panel.setObjectName("timelinePanel")
        col = QVBoxLayout(panel)
        col.setContentsMargins(8, 4, 8, 8)
        col.setSpacing(4)
        bar = QHBoxLayout()
        bar.setSpacing(2)
        for btn, icon_name, text in ((p.undo_btn, "undo", ""), (p.redo_btn, "redo", "")):
            bar.addWidget(self._iconify(btn, icon_name, text, role="ghost"))
        bar.addWidget(self._separator())
        # E-2b：分割、刪除（字幕或素材）、吸附、縮放滑桿（照剪映的工具列）
        self.split_tool = self._tool("split", "<p>在播放頭分割（Ctrl+B）：選著素材切素材、選著畫面軌的主片切主片，"
                                              "不然切字幕</p>", self.split_at_playhead, text="分割")
        self.delete_tool = self._tool("delete", "刪除時間軸上選取的字幕、素材或主片片段（Delete）", self.delete_selection,
                                      text="刪除")
        p.remove_track_btn.setParent(self.legacy_central)  # 換成 delete_tool（同一個動作再加上刪字幕）
        p.remove_track_btn.hide()
        for tool in (self.split_tool, self.delete_tool):
            bar.addWidget(tool)
        bar.addWidget(self._separator())
        # E-10a：人工剪掉一段（入點、出點、剪掉；Premiere／剪映的 I、O 與擷取）
        self.mark_in_tool = self._tool("mark_in", "在播放頭標入點（I）", lambda: self.mark("in"), text="入點")
        self.mark_out_tool = self._tool("mark_out", "在播放頭標出點（O）", lambda: self.mark("out"), text="出點")
        self.cut_range_tool = self._tool("cut", CUT_RANGE_TIP, lambda: self.mark("cut"), text="剪掉")
        self.mark_tools = (self.mark_in_tool, self.mark_out_tool, self.cut_range_tool)
        for tool in self.mark_tools:
            tool.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            bar.addWidget(tool)
        p.inOutChanged.connect(self._update_timeline_tools)
        bar.addStretch(1)
        self.snap_tool = self._tool("magnet", "拖曳時貼到播放頭與鄰句的邊（關掉就自由拖）", lambda: None,
                                    checkable=True, text="吸附")
        self.snap_tool.setChecked(p.timeline.snap_enabled)
        self.snap_tool.toggled.connect(p.timeline.set_snap)
        for tool in (self.split_tool, self.delete_tool, self.snap_tool):
            tool.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        bar.addWidget(self.snap_tool)
        # E-10g：剪後檢視（整條時間軸換成剪後的座標，跟輸出一樣）
        self.ripple_tool = self._tool("cut", "<p>剪後檢視：整條時間軸換成剪後的座標（剪掉的收起來、片段照排序接好，"
                                             "字幕與素材跟著位移，跟輸出一樣）。點了跳過去；字幕、素材可以選、左右拖改時間；再按一次回原片時間軸。"
                                             "有剪點或重排過才能用。</p>",
                                      lambda: None, checkable=True, text="剪後檢視")
        self.ripple_tool.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.ripple_tool.toggled.connect(self.set_ripple_view)
        bar.addWidget(self.ripple_tool)
        # E-16c：畫面比例快速切換（同屬性面板「畫面比例」那一格，兩邊跟著變）
        src = p.aspect_combo
        self.aspect_quick = QComboBox()
        self.aspect_quick.setObjectName("aspectQuick")
        for i in range(src.count()):
            key = src.itemData(i)  # 工具列擠：寫短的（「原片比例」「9:16」），完整名稱在提示與屬性面板
            self.aspect_quick.addItem(ASPECT_QUICK_NAMES.get(key, key), key)
        self.aspect_quick.setToolTip(ASPECT_QUICK_TIP)
        self.aspect_quick.setCurrentIndex(src.currentIndex())
        self._aspect_mirror = _EnabledMirror(src, self.aspect_quick)
        self.aspect_quick.currentIndexChanged.connect(lambda i: src.setCurrentIndex(i))
        src.currentIndexChanged.connect(self._sync_aspect_quick)
        bar.addWidget(self.aspect_quick)
        bar.addWidget(self._separator())
        self.zoom_slider = QSlider(Qt.Horizontal)
        self.zoom_slider.setRange(0, timeline_mod.ZOOM_SLIDER_STEPS)
        self.zoom_slider.setFixedWidth(120)
        self.zoom_slider.setToolTip("縮放時間軸（Ctrl＋滾輪也可以）")
        self.zoom_slider.setValue(timeline_mod.zoom_to_slider(p.timeline.px_per_sec))
        self.zoom_slider.valueChanged.connect(self._zoom_from_slider)
        p.timeline.zoomChanged.connect(self._sync_zoom_slider)
        self.timeline_zoom_controls = (p.zoom_out_btn, self.zoom_slider, p.zoom_in_btn, p.fit_btn)
        for btn, icon_name in ((p.zoom_out_btn, "zoom_out"), (self.zoom_slider, None), (p.zoom_in_btn, "zoom_in"),
                               (p.fit_btn, "fit")):
            bar.addWidget(btn if icon_name is None else self._iconify(btn, icon_name, "", role="ghost"))
        col.addLayout(bar)
        for signal in (p.timeline.cueSelected, p.timeline.trackItemSelected, p.cuesChanged, p.timeline.durationChanged,
                       p.timeline.mainSegmentSelected):
            signal.connect(self._update_timeline_tools)
        self._update_timeline_tools()
        # E-2：軌道加高、列上不寫說明（改寫在軌道標頭的提示裡）、左邊一欄軌道標頭
        p.timeline.set_row_heights(timeline_mod.TALL_HEIGHTS, inline_notes=False)
        self.track_header = timeline_mod.TrackHeader(p.timeline)
        tracks = QWidget()
        row = QHBoxLayout(tracks)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self.track_header, 0, Qt.AlignTop)
        row.addWidget(p.timeline, 1, Qt.AlignTop)
        # 還沒開影片：一句話＋〔開啟影片〕（同一顆按鈕的動作），不攤一排空的列
        self.timeline_empty = QWidget()
        self.timeline_empty.setObjectName("timelineEmpty")
        empty = QVBoxLayout(self.timeline_empty)
        empty.addStretch(1)
        self.timeline_empty_label = _secondary(QLabel(TIMELINE_EMPTY_TEXT))
        self.timeline_empty_label.setAlignment(Qt.AlignCenter)
        empty.addWidget(self.timeline_empty_label)
        self.timeline_open_btn = QPushButton("開啟影片…")
        self.timeline_open_btn.setToolTip(p.open_btn.toolTip() or "開啟要上字幕或剪輯的影片")
        self.timeline_open_btn.clicked.connect(p.open_btn.click)
        self._iconify(self.timeline_open_btn, "open")
        empty.addWidget(self.timeline_open_btn, 0, Qt.AlignHCenter)
        empty.addStretch(1)
        self.timeline_stack = QStackedWidget()
        self.timeline_stack.addWidget(self.timeline_empty)
        self.timeline_stack.addWidget(tracks)
        self.ripple_view = RippleView()
        self.ripple_view.seekRequested.connect(self._seek_from_strip)
        self.ripple_view.itemSelected.connect(self._ripple_selected)
        self.ripple_view.itemMoved.connect(self.ripple_move)
        p.timeline.cueSelected.connect(lambda i: self.ripple_view.select("cues", i) if i >= 0
                                       else self._ripple_unselect("cues"))
        p.timeline.trackItemSelected.connect(lambda k, i: self.ripple_view.select(k, i) if i >= 0
                                             else self._ripple_unselect(("overlays", "music", "texts")))
        self.timeline_stack.addWidget(self.ripple_view)
        for signal in (p.cutsChanged, p.cuesChanged, p.pictureChanged):
            signal.connect(self._sync_ripple)
        p.player.positionChanged.connect(lambda ms: self.ripple_view.set_position(ms / 1000.0)
                                         if self.ripple_tool.isChecked() else None)
        self.timeline_stack.setFixedHeight(p.timeline.height())
        p.timeline.durationChanged.connect(self._sync_timeline_empty)
        p.timeline.rowsChanged.connect(lambda: self.timeline_stack.setFixedHeight(p.timeline.height()))
        self._sync_timeline_empty()
        # E-18h：軌道包進只能上下捲的區域——視窗矮（1280×720 筆電）時時間軸可以縮、軌道上下捲，
        # 預覽不會被擠到剩一條；夠高時整條攤開，跟之前一樣
        self.timeline_scroll = _scroll(self.timeline_stack)
        self.timeline_scroll.setObjectName("timelineScroll")
        self.timeline_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.timeline_scroll.setMinimumHeight(TIMELINE_MIN_HEIGHT)
        col.addWidget(self.timeline_scroll)
        return panel

    def fit_timeline_height(self):
        """
        E-18h：第一次顯示時上下怎麼分：時間軸要整條攤開的高度（工具列＋全部軌道），但最多佔一半（TIMELINE_SHARE），
        剩下的給預覽與兩側面板。夠高的視窗照舊整條攤開；之後使用者拖中間那條分隔線就照拖的。回傳 [上, 下]。
        """
        sizes = self.vsplit.sizes()
        total = sum(sizes)
        if len(sizes) != 2 or total <= 0:
            return sizes
        panel = self.timeline_panel
        chrome = panel.height() - self.timeline_scroll.height()  # 工具列、內距
        want = chrome + self.timeline_stack.height() + 2
        low = chrome + TIMELINE_MIN_HEIGHT
        bottom = max(low, min(want, int(total * TIMELINE_SHARE)))
        self.vsplit.setSizes([total - bottom, bottom])
        return self.vsplit.sizes()

    def _sync_cut_strip(self):
        keep, duration, has_cuts = self.player_panel.kept_view()
        self.cut_strip.set_cuts(keep, duration, has_cuts)
        self.cut_strip.set_position(self.player_panel.player.position() / 1000.0)

    def _seek_from_strip(self, seconds):
        """點剪後條：跳到剪後那個位置對應的原片秒數（停在保留片段裡，不會落進剪掉的地方）。"""
        ms = int(round(seconds * 1000))
        self.player_panel.player.setPosition(ms)
        self.player_panel.timeline.set_position(ms)
        self.cut_strip.set_position(seconds)

    def set_ripple_view(self, on):
        """〔剪後檢視〕（E-10g）：時間軸換成剪後的座標／換回原片。沒有剪點也沒重排時不換、講一聲。回傳現在是不是剪後檢視。"""
        p = self.player_panel
        _keep, _duration, has = p.kept_view()
        if on and not has:
            self.ripple_tool.blockSignals(True)
            self.ripple_tool.setChecked(False)
            self.ripple_tool.blockSignals(False)
            self.statusBar().showMessage("還沒有剪點也沒重排：剪後跟原片一樣，不用切剪後檢視", 4000)
            on = False
        elif on:
            self._sync_ripple()
            self.statusBar().showMessage("剪後檢視：跟輸出一樣的樣子。點了跳過去；字幕、素材可以選、左右拖改時間；"
                                         "改剪點請再按〔剪後檢視〕回原片時間軸", 6000)
        self._sync_timeline_empty()
        return on

    def _sync_ripple(self, *_args):
        """剪後檢視照目前的剪點、排序、轉場、字幕與素材重算（只在開著時算）。剪點都沒了就自動切回原片。"""
        if not (hasattr(self, "ripple_tool") and self.ripple_tool.isChecked()):
            return
        p = self.player_panel
        keep, _duration, has = p.kept_view()
        if not has:
            self.ripple_tool.setChecked(False)  # 走 set_ripple_view：換回原片時間軸
            return
        try:
            model = assemble_mod.cut_preview(p.timeline_for_export(), keep, p.seam_transition(), p.cues)
            self.ripple_view.set_model(model)
        except ValueError as exc:  # AssembleError 也是 ValueError（例如剪完什麼都不剩）
            self.ripple_view.set_model(None, str(exc))
        self.ripple_view.set_position(p.player.position() / 1000.0)

    def _ripple_unselect(self, keys):
        """時間軸那邊取消選取：剪後檢視選的是同一類才跟著取消。"""
        sel = self.ripple_view.selected
        if sel is not None and sel[0] in keys:
            self.ripple_view.select(None, -1)

    def _ripple_selected(self, key, index):
        """剪後檢視點了字幕或素材（E-10g2）：時間軸那邊跟著選（屬性面板跟著換），不跳播放頭。"""
        timeline = self.player_panel.timeline
        if key == "cues":
            timeline.select_cue(index, seek=False)
        else:
            timeline.select_track_item(key, index, seek=False)

    def ripple_move(self, key, index, delta):
        """
        剪後檢視拖了字幕或素材（E-10g2）：原片時間移 delta 秒，走跟原片時間軸拖曳同一條路寫回
        （可以 Ctrl+Z；素材照原本的規則夾在片長內）。回傳有沒有改。
        """
        p = self.player_panel
        if key == "cues":
            if not 0 <= index < len(p.cues):
                return False
            start, end = float(p.cues[index]["start"]), float(p.cues[index]["end"])
            delta = min(max(delta, -start), max(p.media_duration() - end, 0.0))  # 不拖出片頭片尾
            if not delta:
                return False
            p._on_cue_times(index, round(start + delta, 3), round(end + delta, 3))
            p.timeline.set_cues(p.cues, keep_selection=True)
            p.timeline.select_cue(index, seek=False)
            what = f"字幕「{str(p.cues[index].get('text', ''))[:12]}」"
        elif key in ("overlays", "music", "texts"):
            items = p.tracks.get(key, ())
            if not 0 <= index < len(items) or p.track_exporter.busy:
                return False
            p._on_track_moved(key, index, float(items[index].get("at", 0.0)) + delta)
            p.timeline.select_track_item(key, index, seek=False)
            what = {"overlays": "疊加素材", "music": "背景音樂", "texts": "文字"}[key]
        else:
            return False
        self._sync_ripple()  # 剪後檢視的選取（按下時選的）不動
        self.statusBar().showMessage(f"剪後檢視：{what}往{'後' if delta > 0 else '前'}移了 {abs(delta):.2f} 秒"
                                     "（原片時間；Ctrl+Z 可以復原）", 5000)
        return True

    def open_source_monitor(self, path):
        """〔看素材〕（E-10f）：在來源監看開這個檔（不動主片）。回傳開了沒有。"""
        if self.source_monitor is None:
            self.source_monitor = SourceMonitor(self.player_panel, self)
            self.source_monitor.setStyleSheet(self._stylesheet())
        if not self.source_monitor.load(path):
            return False
        self.source_monitor.show()
        self.source_monitor.raise_()
        self.source_monitor.activateWindow()
        return True

    def move_segment(self, index, target):
        """剪後條拖曳放開（E-10e）：把剪後第 index 段搬到第 target 個，狀態列講搬了什麼、怎麼復原。"""
        p = self.player_panel
        if not p.move_segment(index, target):
            return False
        self.statusBar().showMessage(
            f"片段 {index + 1} 搬到第 {target + 1} 個：預覽與「照剪點輸出」照新順序（Ctrl+Z 復原；"
            "右鍵剪後條〔照時間排回〕）", 6000)
        return True

    def reset_order(self):
        """片段照時間排回（E-10e）。"""
        if not self.player_panel.reset_order():
            self.statusBar().showMessage("片段本來就照時間排", 3000)
            return False
        self.statusBar().showMessage("片段照時間排回了（Ctrl+Z 復原）", 4000)
        return True

    def _zoom_from_slider(self, value):
        self.player_panel.timeline.set_zoom(timeline_mod.slider_to_zoom(value))

    def _sync_zoom_slider(self, px_per_sec):
        """時間軸的縮放（按鈕、Ctrl＋滾輪、整支）變了，滑桿跟著移（不再回頭觸發縮放）。"""
        self.zoom_slider.blockSignals(True)
        self.zoom_slider.setValue(timeline_mod.zoom_to_slider(px_per_sec))
        self.zoom_slider.blockSignals(False)

    def _update_timeline_tools(self, *_args):
        """分割：有字幕或選了素材就能按（切不了會講原因）；刪除：時間軸上選了字幕或素材才能按。"""
        p = self.player_panel
        t = p.timeline
        self.split_tool.setEnabled((bool(p.cues) or t.track_selected is not None or t.main_selected >= 0)
                                   and t.duration > 0)  # 選著畫面軌的主片時切主片（E-10b）
        self.delete_tool.setEnabled(t.track_selected is not None or 0 <= t.selected < len(p.cues)
                                    or t.main_selected >= 0)
        for tool in (self.mark_in_tool, self.mark_out_tool):
            tool.setEnabled(t.duration > 0)
        can_cut = t.duration > 0 and p.marked_range() is not None
        self.cut_range_tool.setEnabled(can_cut)
        # E-19d：按不下去時，提示先講下一步（還沒開影片、還沒標入出點），再接原本的說明
        need = "" if can_cut else (CUT_NEEDS_VIDEO if t.duration <= 0 else CUT_NEEDS_MARKS)
        self.cut_range_tool.setToolTip(plainterms.annotate(need + CUT_RANGE_TIP, "剪掉"))

    # E-12o：時間軸右鍵選單。項目都接現有的動作（工具列的〔分割〕〔刪除〕、軌道標頭的鎖頭與眼睛／喇叭），不另寫一份
    TIMELINE_MENU_LOCKED = "（軌道鎖住了）"

    def timeline_menu(self, row, picked):
        """
        右鍵選單的內容：按在字幕、素材、主片段上（picked）有分割、刪除；按在疊加或音樂那一列有鎖定、隱藏／靜音。
        回傳 QMenu；沒有東西可列是 None。鎖住的軌上的素材，分割、刪除停用並寫明原因。
        """
        p = self.player_panel
        t = theme.tokens(self._theme)
        menu = QMenu(self)
        menu.setObjectName("timelineMenu")

        def add(icon_name, text, slot, enabled=True):
            action = menu.addAction(icons.icon(icon_name, t["text.primary"], t["text.muted"], size=16), text)
            action.setEnabled(enabled)
            action.triggered.connect(lambda _c=False: slot())
            return action

        if picked:
            locked = picked == "track" and p.timeline.track_selected is not None \
                and p.timeline.track_selected[0] in p.tracks_locked
            note = self.TIMELINE_MENU_LOCKED if locked else ""
            add("split", f"在播放頭分割{note}\t{SPLIT_KEY}", self.split_at_playhead, not locked)
            add("delete", f"刪除{note}\tDelete", self.delete_selection, not locked)
            if picked == "track":
                add("copy", "複製\tCtrl+C", self.copy_selection)  # E-12p：鎖住的軌也能複製（只是讀）
        if picked or row in timeline_mod.TRACK_NAMES:
            error = p.paste_error()  # E-12p：貼在播放頭；貼不上就停用、寫原因
            add("paste", "貼上到播放頭" + (f"（{error}）" if error and p.track_clipboard is not None else "")
                + "\tCtrl+V", self.paste_at_playhead, not error)
        if row not in timeline_mod.TRACK_NAMES:
            self._add_seam_menu(menu)
        if row == "texts":  # E-13f1b：文字那一列（沒有鎖頭、眼睛）
            if not menu.isEmpty():
                menu.addSeparator()
            add("text", "在播放頭加文字", p.add_text, p.add_text_btn.isEnabled())
        if row in timeline_mod.TRACK_TOGGLES:
            if not menu.isEmpty():
                menu.addSeparator()
            name = timeline_mod.TRACK_NAMES[row]
            locked = row in p.tracks_locked
            add("unlock" if locked else "lock", f"解鎖{name}軌" if locked else f"鎖住{name}軌",
                lambda: p.toggle_lock(row))
            on_icon, off_icon = timeline_mod.TRACK_TOGGLES[row][:2]
            off = row in p.tracks_off
            word = ("顯示", "隱藏") if row == "overlays" else ("打開", "靜音")
            add(on_icon if off else off_icon, f"{word[0] if off else word[1]}{name}軌", lambda: p.toggle_track(row))
        if menu.isEmpty():
            menu.deleteLater()
            return None
        return menu

    SEAM_MENU = "這一段怎麼接進來"

    def _add_seam_menu(self, menu):
        """
        E-13c2：播放頭在第二段以後的保留片段裡，右鍵多一個子選單，只改這一段進場的接縫：
        跟著整支（屬性面板的接縫設定）、硬切、或任一種轉場。回傳子選單；播放頭不在接縫後的片段裡是 None。
        """
        p = self.player_panel
        found = p.seam_at(p.player.position() / 1000.0)
        if found is None:
            return None
        k, at = found
        kind, own = p.seam_kind_at(at)
        if not menu.isEmpty():
            menu.addSeparator()
        sub = menu.addMenu(f"{self.SEAM_MENU}（第 {k + 1} 段）")
        sub.setObjectName("seamMenu")
        sub.setToolTipsVisible(True)
        base = p.seam_combo.currentData() or ""
        base_name = assemble_mod.TRANSITIONS[base][0] if base else "硬切"

        def add(text, value, checked, tip=""):
            action = sub.addAction(text)
            action.setCheckable(True)
            action.setChecked(checked)
            if tip:
                action.setToolTip(tip)
            action.triggered.connect(lambda _c=False: self.set_seam_here(at, value))
            return action

        add(f"跟著整支（{base_name}）", None, not own, "用屬性面板接縫那一列的設定")
        sub.addSeparator()
        add("硬切", "", own and kind == "", "直接接上")
        for key, (label, _ffmpeg) in assemble_mod.TRANSITIONS.items():
            add(label, key, own and kind == key, assemble_mod.TRANSITION_TIPS[key])
        if kind:
            self._add_seam_length_menu(menu, k, at)
            preview = menu.addAction(f"{self.SEAM_PREVIEW}（第 {k + 1} 段）")
            preview.setObjectName("seamPreviewAction")
            preview.setToolTip("用 ffmpeg 只產生這個接縫前後一小段來播（跟輸出時一樣）")
            preview.triggered.connect(lambda _c=False: self.preview_seam_here())
        return sub

    SEAM_PREVIEW = "預覽這個轉場"

    def preview_seam_here(self):
        """
        E-13c3b2b：播放頭那一段進場的接縫，開〔預覽這個轉場〕小視窗產生來播（gui_qt/seam_preview.py）。
        回傳有沒有開始產生；不能預覽的寫在狀態列。
        """
        p = self.player_panel
        found = p.seam_at(p.player.position() / 1000.0)
        if found is None:
            self.statusBar().showMessage("播放頭要停在第二段以後（剪點之後）才有接縫可以預覽", 5000)
            return False
        if self.seam_preview is None:
            from gui_qt.seam_preview import SeamPreviewDialog  # noqa: PLC0415 — 用到才載
            self.seam_preview = SeamPreviewDialog(p, self)
        started = self.seam_preview.start(found[0])
        if not started:
            self.statusBar().showMessage(self.seam_preview.status.text(), 5000)
            return False
        self.seam_preview.show()
        self.seam_preview.raise_()
        return True

    SEAM_LENGTH_MENU = "這個接縫的長度"
    SEAM_LENGTHS = (0.3, 0.5, 0.8, 1.0, 1.5, 2.0)

    def _add_seam_length_menu(self, menu, k, at):
        """
        E-13c3b2：這個接縫有轉場時，右鍵再多一個子選單改它自己的長度：跟著整支（屬性面板那一格）或
        幾個常用長度。前後兩段太短照舊自動縮短（assemble.seam_durations）。
        """
        p = self.player_panel
        length, own = p.seam_length_at(at)
        sub = menu.addMenu(f"{self.SEAM_LENGTH_MENU}（第 {k + 1} 段）")
        sub.setObjectName("seamLengthMenu")
        sub.setToolTipsVisible(True)

        def add(text, value, checked, tip=""):
            action = sub.addAction(text)
            action.setCheckable(True)
            action.setChecked(checked)
            if tip:
                action.setToolTip(tip)
            action.triggered.connect(lambda _c=False: self.set_seam_length_here(at, value))
            return action

        add(f"跟著整支（{p.seam_spin.value():g} 秒）", None, not own, "用屬性面板接縫那一格的長度")
        sub.addSeparator()
        for seconds in sorted({*self.SEAM_LENGTHS, *([length] if own else [])}):
            add(f"{seconds:g} 秒", seconds, own and abs(seconds - length) < 1e-6,
                "前後兩段太短時自動縮短，短到放不下就改硬切")
        return sub

    def set_seam_length_here(self, at, seconds):
        """改一個接縫的長度（None＝跟著整支），狀態列講一聲。"""
        p = self.player_panel
        if not p.set_seam_length(at, seconds):
            return False
        if seconds is None:
            text = "這個接縫的長度改回跟著整支"
        else:
            text = f"這個接縫的轉場改成 {seconds:g} 秒（其他接縫不變）"
        self.statusBar().showMessage(text, 5000)
        return True

    def set_seam_here(self, at, kind):
        """改一個接縫的轉場（None＝跟著整支），狀態列講一聲。"""
        p = self.player_panel
        p.set_seam_override(at, kind)
        if kind is None:
            text = "這個接縫改回跟著整支的設定"
        else:
            text = f"這個接縫改用{assemble_mod.TRANSITIONS[kind][0] if kind else '硬切'}（其他接縫不變）"
        self.statusBar().showMessage(text, 5000)

    # ---- 左側「效果」區（E-13c3a）----
    def _sync_effects_panel(self):
        """效果區按鈕能不能按：沒開影片整區不能用；播放頭不在接縫後的片段裡不能〔套到播放頭這一段〕。"""
        p = self.player_panel
        here = bool(p.media_path) and p.seam_at(p.player.position() / 1000.0) is not None
        sel = p.timeline.track_selected
        overlay = bool(sel and sel[0] == "overlays") and "overlays" not in p.tracks_locked
        self.effects_panel.set_state(bool(p.media_path), here, overlay)
        return here

    def apply_transition_here(self, code):
        """〔套到播放頭這一段〕：播放頭那一段進場的接縫改用 code。回傳有沒有改。"""
        p = self.player_panel
        found = p.seam_at(p.player.position() / 1000.0)
        if found is None:
            self.statusBar().showMessage("播放頭要停在第二段以後（剪點之後）才有接縫可以改", 5000)
            return False
        self.set_seam_here(found[1], code)
        return True

    def apply_transition_all(self, code):
        """〔整支都用這個〕：同屬性面板接縫那一列（個別改過的接縫照留）。回傳有沒有改。"""
        p = self.player_panel
        if not p.set_seam_type(code):
            return False
        p._on_seam_changed()
        self.statusBar().showMessage(f"整支的接縫都用{effectdrop.TRANSITION_NAMES[code]}（個別改過的接縫照留）", 5000)
        return True

    def add_vfx(self, code, target):
        """
        E-13e2b：把畫面特效 code 加到 target（("main", -1) 主片、("overlays", i) 那一段疊加）；已經有就不變。
        回傳有沒有加上（已經有也算）。
        """
        p = self.player_panel
        name = vfx.KINDS[code]
        if target[0] == "main":
            if not p.media_path:
                return False
            got = p.set_main_effects(vfx.with_effect(p.main_effects, code, on=True))
            who = "主片"
        else:
            index = target[1]
            if not 0 <= index < len(p.tracks["overlays"]):
                return False
            # 鎖住的軌：set_overlay_effects 不改、狀態列講怎麼打開（E-12j 現有的）
            current = p.tracks["overlays"][index].get("effects") or []
            got = p.set_overlay_effects(index, vfx.with_effect(current, code, on=True))
            who = f"第 {index + 1} 段疊加"
            if got != current or any(i["kind"] == code for i in got):
                p.timeline.select_track_item("overlays", index, seek=False)
        ok = any(i["kind"] == code and i.get("on", True) for i in got)
        if ok:
            self.statusBar().showMessage(f"{who}加上{name}，強度在屬性面板「畫面特效」調", 5000)
        self._fill_pictures()
        return ok

    def add_vfx_to_main(self, code):
        """效果區〔加到主片〕。"""
        return self.add_vfx(code, ("main", -1))

    def add_vfx_to_selected(self, code):
        """效果區〔加到選取的疊加〕。"""
        sel = self.player_panel.timeline.track_selected
        if not sel or sel[0] != "overlays":
            self.statusBar().showMessage("先在疊加軌點一段，再按〔加到選取的疊加〕", 5000)
            return False
        return self.add_vfx(code, ("overlays", sel[1]))

    # ----- 文字模板（E-13f2） -----
    def _text_template_items(self):
        return self.config_data.get(texttemplates.CONFIG_KEY)

    def _sync_text_templates(self):
        """文字區：清單（內建＋自己的、選取的文字正好是哪一個）與按鈕能不能按。"""
        if not hasattr(self, "text_templates"):
            return
        p = self.player_panel
        index = p.selected_text()
        item = p.tracks["texts"][index] if index >= 0 else None
        templates = texttemplates.all_templates(self._text_template_items())
        self.text_templates.set_templates(templates, texttemplates.current(templates, item))
        self.text_templates.set_state(bool(p.media_path) and p.media_duration() > 0, index >= 0)

    def add_text_template(self, code, at=None):
        """照模板在播放頭（或 at 秒）放一段文字、選起來。回傳有沒有放。"""
        p = self.player_panel
        t = texttemplates.find(code, self._text_template_items())
        if t is None or not p.media_path or p.media_duration() <= 0:
            return False
        at = p.player.position() / 1000.0 if at is None else float(at)
        item = texttemplates.item_for(t, at, p.media_duration())
        style = {k: v for k, v in item.items() if k not in ("text", "at")}
        if not p.add_text(at=item["at"], text=item["text"], style=style):
            return False
        self._sync_text_templates()
        self.statusBar().showMessage(f"放了一段「{t['name']}」：在右邊的屬性改字（Ctrl+Z 復原）", 5000)
        return True

    def apply_text_template(self, code):
        """〔套用到選取的文字〕：選的那段換成模板的樣子（字、時間照留；一筆復原）。回傳有沒有改。"""
        p = self.player_panel
        index = p.selected_text()
        t = texttemplates.find(code, self._text_template_items())
        if index < 0 or t is None:
            return False
        new = texttemplates.apply(t, p.tracks["texts"][index])
        changes = {k: new.get(k) for k in set(new) | set(p.tracks["texts"][index])
                   if new.get(k) != p.tracks["texts"][index].get(k)}
        if not changes:
            self._sync_text_templates()
            return False
        if not p.set_track_props(**changes):  # 鎖住、輸出中不改；拿掉的欄位傳 None
            return False
        self._sync_text_templates()
        self.statusBar().showMessage(f"這段文字換成「{t['name']}」的樣子（Ctrl+Z 復原）", 5000)
        return True

    def _ask_text_template_name(self, suggestion):
        """問模板名稱（測試換掉）。回傳名稱；取消回傳 ""。"""
        name, ok = QInputDialog.getText(self, "存成文字模板", "模板名稱：", text=suggestion)
        return name if ok else ""

    def save_text_template(self):
        """〔把選取的文字存成模板…〕。回傳存好的模板；沒選、取消或不合理回傳 None。"""
        p = self.player_panel
        index = p.selected_text()
        if index < 0:
            return None
        n = len(texttemplates.normalize_user(self._text_template_items())) + 1
        name = self._ask_text_template_name(f"我的文字 {n}")
        if not name.strip():
            return None
        try:
            result = texttemplates.capture(name, self._text_template_items(), p.tracks["texts"][index])
        except texttemplates.TemplateError as exc:
            self.text_templates.note.setText(f"沒有存：{exc}")
            return None
        self.config_data[texttemplates.CONFIG_KEY] = result["items"]
        self.text_templates.note.setText(f"已存成「{result['template']['name']}」，關程式時寫進設定檔。")
        self._sync_text_templates()
        self.text_templates.select(result["template"]["code"])
        return result["template"]

    def delete_text_template(self, code):
        """〔刪除〕自己的文字模板。回傳有沒有刪。"""
        if not code.startswith(texttemplates.USER_PREFIX):
            return False
        t = texttemplates.find(code, self._text_template_items())
        self.config_data[texttemplates.CONFIG_KEY] = texttemplates.remove(code, self._text_template_items())
        self.text_templates.note.setText(f"已刪掉「{t['name'] if t else code}」。")
        self._sync_text_templates()
        return True

    def _on_effect_dropped(self, kind, code, row, seconds):
        """時間軸收到效果區（E-13f2 起也有文字區）拖來的東西。回傳有沒有套上。"""
        if kind == "text":
            at = effectdrop.text_target(row, seconds, self.player_panel.media_duration())
            if at is None:
                self.statusBar().showMessage("文字模板要放在時間軸的「文字」那一列", 5000)
                return False
            return self.add_text_template(code, at)
        if kind == "vfx":
            p = self.player_panel
            target = effectdrop.vfx_target(row, seconds, p.tracks["overlays"], p.media_duration())
            if target is None:
                self.statusBar().showMessage("畫面特效要放在畫面軌（主片）或疊加軌的某一段上", 5000)
                return False
            return self.add_vfx(code, target)
        if kind != "transition":
            return False
        hit = self.player_panel.seam_near(seconds, self.player_panel.timeline.SEAM_SNAP_PX
                                          / self.player_panel.timeline.px_per_sec)
        if hit is None:
            self.statusBar().showMessage("轉場要放在兩段之間的接縫上；先要有剪點才有接縫", 5000)
            return False
        self.set_seam_here(hit["at"], code)
        return True

    def _show_timeline_menu(self, global_pos, row, picked):
        """時間軸按了右鍵：照按的地方跳選單（選取已經在時間軸那邊換好）。回傳跳出的選單（測試用）。"""
        self._update_timeline_tools()
        menu = self.timeline_menu(row, picked)
        if menu is not None:
            self._exec_menu(menu, global_pos)
            menu.deleteLater()
        return menu

    def _exec_menu(self, menu, global_pos):
        menu.exec(global_pos)

    # ---- AI 助手設定（E-14a）----
    def _exec_ai_dialog(self, dlg):
        """開對話框（測試換掉）。"""
        dlg.exec()

    def open_ai_settings(self):
        """檔案 →〔AI 助手設定…〕。按〔儲存〕才寫回設定（存到 config.json 是關程式時）。回傳對話框。"""
        dlg = ai_dialog.AIDialog(self.config_data, self)
        dlg.saved.connect(self._save_ai_settings)
        self._exec_ai_dialog(dlg)
        return dlg

    def _save_ai_settings(self, section):
        self.config_data[aiassist.CONFIG_KEY] = section
        self.media_bin.refresh_ai()  # E-14b1：〔AI 找〕跟著設定出現或藏起來
        self.statusBar().showMessage(aiassist.status_text(section), 8000)

    # ---- AI 校對字幕（E-14c2）----
    def open_ai_proof(self):
        """編輯 →〔AI 校對字幕…〕。不擋住剪輯器（邊看建議邊對照時間軸）；再開是同一個。回傳對話框。"""
        from gui_qt import ai_proof  # noqa: PLC0415 — 用到才載入
        dlg = getattr(self, "ai_proof_dialog", None)
        if dlg is None:
            dlg = self.ai_proof_dialog = ai_proof.AIProofDialog(self.player_panel, self)
        dlg.refresh()
        dlg.show()
        dlg.raise_()
        return dlg

    def open_ai_cuts(self):
        """編輯 →〔AI 建議剪點…〕（E-14c4b）。不擋住剪輯器（邊聽邊決定）；再開是同一個。回傳對話框。"""
        from gui_qt import ai_cuts  # noqa: PLC0415 — 用到才載入
        dlg = getattr(self, "ai_cuts_dialog", None)
        if dlg is None:
            dlg = self.ai_cuts_dialog = ai_cuts.AICutsDialog(self.player_panel, self)
        dlg.refresh()
        dlg.show()
        dlg.raise_()
        return dlg

    def open_ai_command(self):
        """編輯 →〔AI 指令…〕（Ctrl+K，E-14d2）。不擋住剪輯器；再開是同一個、游標在輸入框。回傳對話框。"""
        from gui_qt import ai_command  # noqa: PLC0415 — 用到才載入
        dlg = getattr(self, "ai_command_dialog", None)
        if dlg is None:
            dlg = self.ai_command_dialog = ai_command.AICommandDialog(self, self)
        dlg.refresh()
        dlg.show()
        dlg.raise_()
        dlg.command_edit.setFocus()
        return dlg

    def open_ai_highlights(self):
        """編輯 →〔AI 找精華片段…〕（E-14c5）。不擋住剪輯器（邊看邊決定）；再開是同一個。回傳對話框。"""
        from gui_qt import ai_highlights  # noqa: PLC0415 — 用到才載入
        dlg = getattr(self, "ai_highlights_dialog", None)
        if dlg is None:
            dlg = self.ai_highlights_dialog = ai_highlights.AIHighlightsDialog(self.player_panel, self)
        dlg.refresh()
        dlg.show()
        dlg.raise_()
        return dlg

    def open_ai_sound(self):
        """編輯 →〔AI 推薦配樂與音效…〕（E-14b3）。不擋住剪輯器；再開是同一個。回傳對話框。"""
        from gui_qt import ai_sound  # noqa: PLC0415 — 用到才載入
        dlg = getattr(self, "ai_sound_dialog", None)
        if dlg is None:
            dlg = self.ai_sound_dialog = ai_sound.AISoundDialog(self.player_panel, self.media_bin.sound_items, self)
        dlg.refresh()
        dlg.show()
        dlg.raise_()
        return dlg

    def open_settings_pack_export(self):
        """檔案 →〔設定包匯出…〕（E-16h2）：勾幾組、存成一個檔給同事。回傳小視窗。"""
        from gui_qt.settings_pack import SettingsPackDialog  # noqa: PLC0415 — 用到才載
        dialog = SettingsPackDialog(self.config_data, "export", parent=self)
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        dialog.show()
        self.settings_pack_dialog = dialog
        return dialog

    def open_settings_pack_import(self, path=None):
        """
        檔案 →〔設定包匯入…〕（E-16h2）：先選檔（path 省略時問），讀得出來才開小視窗勾要套哪幾組。
        讀不了在狀態列講原因。回傳小視窗（取消或讀不了是 None）。
        """
        from gui_qt import settings_pack  # noqa: PLC0415 — 用到才載
        path = path or settings_pack.ask_open_path(self)
        if not path:
            return None
        pack, problem, error = settings_pack.read_pack(path)
        if error:
            self.statusBar().showMessage(f"設定包沒有匯入：{error}", 8000)
            return None
        dialog = settings_pack.SettingsPackDialog(self.config_data, "import", pack, problem, self)
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        dialog.show()
        self.settings_pack_dialog = dialog
        return dialog

    def open_ai_publish(self):
        """檔案 →〔AI 產生發佈資訊…〕（E-14c3b）。不擋住剪輯器；再開是同一個。回傳對話框。"""
        from gui_qt import ai_publish  # noqa: PLC0415 — 用到才載入
        dlg = getattr(self, "ai_publish_dialog", None)
        if dlg is None:
            dlg = self.ai_publish_dialog = ai_publish.AIPublishDialog(self.player_panel, self)
        dlg.refresh()
        dlg.show()
        dlg.raise_()
        return dlg

    # ---- 遊戲錄影（E-15a2）----
    def open_game_clip(self):
        """檔案 →〔遊戲錄影…〕。不擋住剪輯器；關掉對話框錄影照跑，再開是同一個。回傳對話框。"""
        from gui_qt import game_clip  # noqa: PLC0415 — 用到才載入
        dlg = self._game_clip()
        dlg.show()
        self.game_clip_dialog.raise_()
        self.game_clip_dialog.activateWindow()
        return self.game_clip_dialog

    def _game_clip(self):
        from gui_qt import game_clip  # noqa: PLC0415
        if self.game_clip_dialog is None:
            self.game_clip_dialog = game_clip.GameClipDialog(self.config_data, self)
            self.game_clip_dialog.clipSaved.connect(self._on_game_clip_saved)
            self.game_clip_dialog.sessionRequested.connect(self.show_game_session)
            self.game_clip_dialog.highlightRequested.connect(self.make_game_highlight)
            self.game_clip_dialog.scorer.finished.connect(self._on_highlight_scored)
            self.game_clip_dialog.scorer.progress.connect(lambda text: self.statusBar().showMessage(text, 10000))
            self.game_clip_dialog.tray.openEditorRequested.connect(self.show_from_tray)
            self.game_clip_dialog.tray.quitRequested.connect(self.quit_from_tray)
            self.game_clip_dialog.load_mics()
        return self.game_clip_dialog

    def start_game_clip_background(self):
        """E-15b2：開機叫起來（--game-clip）：剪輯器不顯示，遊戲錄影縮在系統匣、遊戲在前景就錄。"""
        from gui_qt import game_clip  # noqa: PLC0415
        dlg = self._game_clip()
        if not dlg.start_background():
            return False
        self._enter_tray_mode()
        return True

    def _enter_tray_mode(self):
        from gui_qt import game_clip  # noqa: PLC0415
        self._tray_mode = True
        game_clip.set_quit_on_last_window(False)

    def show_from_tray(self):
        self.show()
        self.raise_()
        self.activateWindow()

    def quit_from_tray(self):
        """系統匣〔結束程式〕：走一般的關視窗（改過沒存的照樣問）；按取消就照舊縮在系統匣。"""
        self._quitting = True
        self.show()
        if not self.close():
            self._quitting = False
            return False
        return True

    def closeEvent(self, event):  # noqa: N802 —— Qt 的命名
        """E-15b2：錄影中或開著自動錄、又開著「縮到系統匣」：只把視窗藏起來，錄影照常。"""
        dlg = self.game_clip_dialog
        if dlg is not None and not self._quitting and dlg.keep_running():
            event.ignore()
            dlg.hide()
            self.hide()
            if not self._tray_mode:
                self._enter_tray_mode()
                dlg.tray.notify_hidden()
            return
        super().closeEvent(event)
        if event.isAccepted() and self.seam_preview is not None:
            self.seam_preview.close()  # E-13c3b2b：停播、刪暫存檔
        if event.isAccepted() and self._tray_mode:
            from gui_qt import game_clip  # noqa: PLC0415
            game_clip.quit_app()

    def show_game_session(self, tag):
        """E-15d1：在素材庫（全域）找這一場的片段：切到左邊「媒體」、全域、搜尋框打場次。"""
        self.show_section("media")
        self.media_bin.set_scope("global")
        self.media_bin.search_box.setText(tag)
        return self.media_bin.search_box.text()

    def make_game_highlight(self, tag, scores=None):
        """
        E-15i2：對話框勾了〔照興奮程度排〕又還沒有分數（scores 是 None）：先在背景轉寫每支片段（只走本機），
        回傳 ""；轉好了 `_on_highlight_scored` 再叫一次，帶著 {路徑: (分數, [詞])}，分數高的排前面、
        標記的備註多寫興奮詞。

        E-15d2〔做成精彩合輯〕：素材庫裡這一場的片段照順序直接接成一支（不重新壓縮），放進全域素材庫
        （標上場次與「精彩合輯」），開成主片，時間軸上每次觸發的地方加標記。只有一支就直接開那一支。
        回傳開的檔案路徑；沒開成（沒片段、接失敗、使用者不放棄改到一半的專案）回傳 ""。
        """
        from subtitle import concatcopy, gameclip, gamewords  # noqa: PLC0415
        mb = self.media_bin
        mb._load_library()
        items = [i for i in gameclip.highlight_sources(mb.library, tag)
                 if os.path.isfile(assetlib_mod.path_of(mb.library_root, i))]
        if not items:
            self.statusBar().showMessage(f"素材庫裡找不到 {tag} 的片段（刪掉了？）", 10000)
            return ""
        paths = [assetlib_mod.path_of(mb.library_root, i) for i in items]
        dlg = self.game_clip_dialog
        if scores is None and dlg is not None and dlg.rank_box.isChecked():
            if dlg.scorer.start(tag, paths, self.config_data):
                dlg._update_buttons()
            return ""
        unheard = 0
        if scores is not None:
            values = [scores.get(p, (None, []))[0] for p in paths]
            unheard = sum(v is None for v in values)
            order = gamewords.rank(list(range(len(items))), values)
            items, paths = [items[k] for k in order], [paths[k] for k in order]
        seconds = [i.get("seconds") if i.get("seconds") is not None else concatcopy.duration(p)
                   for i, p in zip(items, paths)]
        try:
            markers, total = gameclip.trigger_markers(
                [(s, gameclip.trigger_names(i.get("tags", ()))) for s, i in zip(seconds, items)])
        except gameclip.GameClipError as exc:
            self.statusBar().showMessage(f"做不了精彩合輯：{exc}", 10000)
            return ""
        if scores is not None:
            for mark, path in zip(markers, paths):
                score, words = scores.get(path, (None, []))
                if score:
                    shown = "、".join(dict.fromkeys(words))
                    mark["note"] += f"（興奮 {score:g}：{shown}）"
        if not self.player_panel._maybe_drop_project():  # 換主片會清掉素材軌與畫面調整：同〔開啟影片〕
            return ""
        target = paths[0]
        if len(paths) > 1:
            staging = tempfile.mkdtemp(prefix="highlight-")
            out = os.path.join(staging, gameclip.highlight_name(tag))
            try:
                self._concat_highlight(paths, out, total)
                info = self.game_clip_dialog.recorder.last_info if self.game_clip_dialog is not None else {}
                game = gameclip.game_tag(info.get("game", "")) if info.get("session") == tag else ""
                item, why = mb.add_game_clip(out, tags=[t for t in (tag, game, gameclip.HIGHLIGHT_TAG) if t])
            except RuntimeError as exc:
                item, why = None, str(exc)
            finally:
                shutil.rmtree(staging, ignore_errors=True)
            if item is None:
                self.statusBar().showMessage(f"做不了精彩合輯：{why}", 10000)
                return ""
            target = assetlib_mod.path_of(mb.library_root, item)
        else:
            mb.note_used(paths)
        p = self.player_panel
        p.open_video(target)
        p._set_markers(markers)
        self.show_from_tray()
        ranked = "，照興奮程度排" if scores is not None else ""
        unheard_text = f"（{unheard} 支聽不出來，放後面）" if unheard else ""
        message = f"精彩合輯：{len(paths)} 支、{total:.0f} 秒{ranked}{unheard_text}，時間軸上標了 {len(markers)} 個觸發點"
        self.statusBar().showMessage(message, 10000)
        if dlg is not None:
            dlg.status_label.setText(message + "。")
        return target

    def _on_highlight_scored(self, tag, results):
        """E-15i2：背景轉寫好了：照分數做合輯。"""
        return self.make_game_highlight(tag, scores=dict(results))

    def _concat_highlight(self, paths, out, total):
        """接合輯（測試換掉）。失敗丟 RuntimeError。"""
        from subtitle import concatcopy  # noqa: PLC0415
        concatcopy.concat(paths, out, expected=total)

    def _on_game_clip_saved(self, path, info=None):
        """片段存好了：複製進全域素材庫的「遊戲精彩」（標上場次、遊戲、觸發方式），暫存的那份刪掉，狀態列講。"""
        from subtitle import gameclip  # noqa: PLC0415
        info = info or {}
        tags = gameclip.clip_tags(info.get("session", ""), info.get("game", ""), info.get("triggers", ()))
        item, why = self.media_bin.add_game_clip(path, tags=tags)
        try:
            os.remove(path)
        except OSError:
            pass
        if item is None:
            self.statusBar().showMessage(f"遊戲片段沒放進素材庫：{why}", 10000)
            return
        self.statusBar().showMessage(f"存好了：{item['name']}（全域素材庫「遊戲精彩」）", 10000)
        self.gameClipAdded.emit(dict(item))

    # ---- 專案模板（E-13h1）----
    def _exec_templates_dialog(self, dlg):
        """開對話框（測試換掉）。"""
        dlg.exec()

    def open_project_templates(self):
        """檔案 →〔專案模板…〕。回傳對話框。"""
        dlg = project_templates.ProjectTemplatesDialog(self, self)
        self._exec_templates_dialog(dlg)
        return dlg

    def project_look(self):
        """
        模板管的那幾項現在的樣子：{"style", "seam", "effects", "texts", "total"}（給 projtemplates 比對、存成模板、
        還原）。texts＝文字軌（E-13h2a）；total＝片長，還沒開影片是 0（不放文字）。
        """
        p = self.player_panel
        seam = {"type": p.seam_combo.currentData() or "", "duration": round(p.seam_spin.value(), 3)}
        total = p.media_duration() if p.media_path else 0
        return {"style": dict(p._style), "seam": seam, "effects": [dict(i) for i in p.main_effects],
                "texts": copy.deepcopy(p.tracks["texts"]), "total": total if total > 0 else 0,
                "aspect": p.aspect}  # E-13h2b3：畫面比例

    def restore_project_look(self, look):
        """
        把字幕外觀、整支轉場、主片特效、畫面比例（E-13h2b3）設成 look（project_look 的格式）。個別接縫自己改過的照留。
        輸出中不改、回傳 False。還沒開影片時特效沒有對象：只換字幕與轉場。
        """
        p = self.player_panel
        if p.exporter.busy or p.track_exporter.busy:
            return False
        style = dict(look["style"])
        self.config_data["subtitle_style"] = style
        p.set_style(style)
        p.styleApplied.emit()  # 字幕樣式的小視窗開著就跟著換
        seam = look["seam"]
        p.seam_spin.setMaximum(max(p.seam_spin.maximum(), seam["duration"]))
        p.seam_spin.setValue(seam["duration"])
        p.set_seam_type(seam["type"])
        p._on_seam_changed()  # 種類沒變時下拉不會通知
        if p.media_path:
            p.set_main_effects(look["effects"])
            if look.get("aspect") is not None:  # E-13h2b3：模板的畫面比例（還沒開影片沒有畫布可換）
                p.set_aspect(look["aspect"])
        texts = look.get("texts")
        if p.media_path and texts is not None and texts != p.tracks["texts"]:
            p.tracks["texts"] = copy.deepcopy(texts)  # 文字軌照樣進 Ctrl+Z（refresh_tracks 記一筆）
            p.refresh_tracks()
            self._sync_text_templates()
        self._fill_pictures()
        return True

    def apply_project_template(self, template):
        """套用專案模板（`projtemplates.apply`）。回傳有沒有套上。"""
        new = projtemplates.apply(template, **self.project_look())
        if not self.restore_project_look(new):
            return False
        texts = self.player_panel.media_path and projtemplates.normalize(template)["texts"]
        aspect = "、畫面比例" if new.get("aspect", "source") != "source" else ""  # E-13h2b3
        self.statusBar().showMessage(f"已套用專案模板「{template['name']}」：字幕外觀、轉場、畫面特效{aspect}"
                                     + ("、片頭片尾的字都換好了" if texts else "都換好了"), 6000)
        return True

    # ---- 把素材收進專案資料夾（E-13a1c）----
    def _confirm_collect(self, text):
        """問一聲（測試換掉）。"""
        box = QMessageBox(QMessageBox.Question, "把素材收進專案資料夾", text, parent=self)
        go = box.addButton("複製並存專案", QMessageBox.AcceptRole)
        box.addButton("取消", QMessageBox.RejectRole)
        box.setDefaultButton(go)
        box.exec()
        return box.clickedButton() is go

    def collect_assets(self):
        """
        檔案 →〔把素材收進專案資料夾…〕：專案用到的檔案複製到專案檔旁邊的「素材」資料夾、專案改指那一份並存檔。
        先列出要複製幾個、多大。回傳 {"copied", "failed", "missing"}；沒做（沒專案、不要、沒東西要搬）回傳 None。
        """
        p = self.player_panel
        if not p.media_path:
            self.statusBar().showMessage("先開影片、存成專案，才能把素材收進專案資料夾", 5000)
            return None
        if not p.project_path:
            self.statusBar().showMessage("先存專案（Ctrl+S）：素材會收進專案檔旁邊的「素材」資料夾", 5000)
            return None
        if p.exporter.busy or p.track_exporter.busy:
            self.statusBar().showMessage("正在輸出，先不搬素材", 5000)
            return None
        state = p.project_state()
        planned = collect_mod.plan(state, p.project_path)
        lost = "".join(f"\n・{where}：{os.path.basename(path)}" for where, path in planned["missing"][:5])
        lost_note = f"\n\n找不到、不會搬的：{lost}" if lost else ""
        if not planned["copy"]:
            self.statusBar().showMessage("素材都已經在專案資料夾裡了" + ("（有幾個找不到）" if lost else ""), 5000)
            return None
        folder = os.path.join(os.path.dirname(p.project_path), collect_mod.FOLDER)
        names = "、".join(os.path.basename(i["src"]) for i in planned["copy"][:4])
        more = f" 等 {len(planned['copy'])} 個" if len(planned["copy"]) > 4 else ""
        text = (f"要把 {len(planned['copy'])} 個檔案（共 {collect_mod.size_label(collect_mod.total_size(planned))}）"
                f"複製到\n{folder}\n\n{names}{more}\n\n原本的檔案不動；專案改用複製過去的那一份並存檔，"
                f"整個專案資料夾搬到別台電腦也打得開。{lost_note}")
        if not self._confirm_collect(text):
            return None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            mapping, failed = collect_mod.copy_files(planned)
        finally:
            QApplication.restoreOverrideCursor()
        if mapping:
            path = p.project_path
            p.apply_project(collect_mod.retarget(state, mapping))
            p.project_path = path
            p.save_project(path)
        note = f"收好了：複製 {len(mapping)} 個檔案到「{collect_mod.FOLDER}」資料夾，專案已存"
        if failed:
            note += f"；{len(failed)} 個沒複製成功（{os.path.basename(failed[0][0])}：{failed[0][1]}），照舊用原檔"
        self.statusBar().showMessage(note, 8000)
        return {"copied": len(mapping), "failed": failed, "missing": planned["missing"]}

    def copy_selection(self):
        """Ctrl+C（E-12p）：複製選取的疊加或音樂。回傳哪一軌；不能複製回傳 ""，狀態列講原因。"""
        try:
            kind = self.player_panel.copy_selected_track()
        except ValueError as exc:
            self.statusBar().showMessage(f"不能複製：{exc}", 5000)
            return ""
        self.statusBar().showMessage(f"已複製這段{TRACK_TITLES.get(kind, '素材')}：把播放頭移到要放的地方，按 Ctrl+V 貼上",
                                     5000)
        return kind

    def paste_at_playhead(self):
        """Ctrl+V（E-12p）：把複製的素材貼在播放頭。回傳 (哪一軌, 第幾段)；貼不了回傳 None，狀態列講原因。"""
        try:
            kind, index = self.player_panel.paste_track()
        except ValueError as exc:
            self.statusBar().showMessage(f"不能貼上：{exc}", 5000)
            return None
        self.statusBar().showMessage(f"已貼上{TRACK_TITLES.get(kind, '素材')}，選著貼上的那段（Ctrl+Z 可以復原）", 5000)
        self._update_timeline_tools()
        return kind, index

    def split_at_playhead(self):
        """
        〔分割〕、Ctrl+B：最後點的是素材就切那段素材（E-3b）；最後點的是畫面軌的主片（選著一段）就切主片
        （E-10b）；不然切字幕。切不了就在狀態列講原因。回傳切的是第幾句（或第幾段素材、主片；切不了是 -1）。
        """
        p = self.player_panel
        if p.timeline.last_pick == "main" and p.timeline.main_selected >= 0:
            try:
                index = p.split_main_at_playhead()
            except ValueError as exc:
                self.statusBar().showMessage(f"不能分割：{exc}", 5000)
                return -1
            self.statusBar().showMessage(f"已把主片切開，選著第 {index + 1} 段（Delete 刪掉這段、拖邊修剪；"
                                         "Ctrl+Z 可以復原）", 5000)
            return index
        sel = p.timeline.track_selected
        if sel and p.timeline.last_pick == "track" and 0 <= sel[1] < len(p.tracks.get(sel[0], ())):
            try:
                kind, index = p.split_track_at_playhead()
            except ValueError as exc:
                self.statusBar().showMessage(f"不能分割：{exc}", 5000)
                return -1
            self.statusBar().showMessage(f"已把{TRACK_TITLES.get(kind, '素材')}第 {index + 1} 段切成兩段"
                                         "（Ctrl+Z 可以復原）", 5000)
            return index
        try:
            index = self.player_panel.split_at_playhead()
        except ValueError as exc:
            self.statusBar().showMessage(f"不能分割：{exc}", 5000)
            return -1
        self.statusBar().showMessage(f"已把第 {index + 1} 句切成兩句（Ctrl+Z 可以復原）", 5000)
        return index

    def delete_selection(self):
        """〔刪除〕、Delete：刪時間軸上最後選的字幕或素材。"""
        what = self.player_panel.delete_selection()
        if what == "cue":
            self.statusBar().showMessage("已刪除選取的字幕（Ctrl+Z 可以復原）", 5000)
        elif what == "track":
            self.statusBar().showMessage("已刪除選取的素材", 5000)
        elif what == "main":
            self.statusBar().showMessage("已刪掉主片的那一段：播放跳過、輸出照剪（Ctrl+Z 可以復原）", 5000)
        self._update_timeline_tools()
        return what

    def _sync_inspector_empty(self, *_args):
        """E-17b：屬性面板「專案」頁沒有片子時只寫一句話＋〔開啟影片…〕。回傳現在是不是空狀態。"""
        empty = self.player_panel.timeline.duration <= 0
        self.inspector_empty.setVisible(empty)
        self.inspector_body.setVisible(not empty)
        self.inspector_hint.setVisible(not empty)
        return empty

    def _sync_timeline_empty(self, *_args):
        """時間軸沒有片子時顯示空狀態，有片長就換回軌道。回傳現在是不是空狀態。"""
        empty = self.player_panel.timeline.duration <= 0
        # E-18a：〔剪後檢視〕沒片子時停用（按了只會在狀態列講一句）；開著的時候片子關了就先切回原片
        if hasattr(self, "ripple_tool"):
            if empty and self.ripple_tool.isChecked():
                self.ripple_tool.setChecked(False)
            self.ripple_tool.setEnabled(not empty)
        ripple = hasattr(self, "ripple_tool") and self.ripple_tool.isChecked()
        self.timeline_stack.setCurrentIndex(0 if empty else (2 if ripple else 1))
        # 沒有片子就沒有東西可以縮放：拉近、拉遠、整支、縮放滑桿跟著停用（E-9g）
        for w in self.timeline_zoom_controls:
            w.setEnabled(not empty)
        return empty

    def _separator(self):
        holder = QWidget()
        holder.setFixedWidth(13)
        row = QHBoxLayout(holder)
        row.setContentsMargins(6, 6, 6, 6)
        line = QWidget()
        line.setObjectName("vsep")
        line.setAttribute(Qt.WA_StyledBackground, True)
        line.setFixedWidth(1)
        row.addWidget(line)
        return holder

    def _build_export_dialog(self):
        """
        〔匯出〕（E-5）：原本分在三個地方的出口合成一個視窗，照常用的順序排四段，左邊目錄點了捲過去：
        一鍵完成輸出（字幕檔＋燒錄，依輸出設定）、剪好的影片（照剪點、多軌）、單獨匯出字幕檔與多語字幕包、品牌套版。
        進度與結果釘在最下面，捲到哪一段都看得到。
        """
        p = self.player_panel
        out = self.output_panel
        dialog = QDialog(self)
        dialog.setWindowTitle("匯出")
        dialog.resize(EXPORT_SIZE[0], EXPORT_SIZE[1])
        row = QHBoxLayout(dialog)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        self.export_nav = QListWidget()
        self.export_nav.setObjectName("exportNav")
        self.export_nav.setFixedWidth(168)
        self.export_nav.setFrameShape(QFrame.NoFrame)
        row.addWidget(self.export_nav)

        right = QWidget()
        col = QVBoxLayout(right)
        col.setContentsMargins(16, 16, 16, 12)
        col.setSpacing(8)
        col.addWidget(_title("匯出"))
        out.target_label.setProperty("secondary", True)
        col.addWidget(out.target_label)
        # E-18c：這個視窗唯一該按的那一顆用主要按鈕（強調色實心）；四頁籤的④照舊
        out.finish_btn.setProperty("role", "primary")
        body = QWidget()
        sections = QVBoxLayout(body)
        sections.setContentsMargins(0, 0, 8, 0)
        sections.setSpacing(16)
        self.export_sections = {}

        def section(key, title, note, *widgets):
            frame = QFrame()
            frame.setObjectName("exportSection")
            lay = QVBoxLayout(frame)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(6)
            lay.addWidget(_title(title, "sectionTitle"))
            if note:
                lay.addWidget(_secondary(QLabel(note)))
            for w in widgets:
                if isinstance(w, QHBoxLayout):
                    lay.addLayout(w)
                else:
                    lay.addWidget(w)
            sections.addWidget(frame)
            self.export_sections[key] = frame
            item = QListWidgetItem(title)
            item.setData(Qt.UserRole, key)
            self.export_nav.addItem(item)

        out.page_note.hide()  # 寫的是四頁籤的位置（②④）；各段自己有說明
        # E-19a：最上面先選用途，一次設好下面兩段的規格與燒錄
        self.export_purpose = export_purpose.PurposeRow(p, out)
        out.unwrap_scroll()  # E-30a：這個視窗自己會捲動，④的捲動區域不用
        section("finish", "一鍵完成輸出", EXPORT_NOTES["finish"], self.export_purpose, out)
        out.show()  # 原本在④頁籤裡（收起來的那一份外殼）
        out.output_box.setTitle("")  # 段落標題已經寫了
        videos = QHBoxLayout()
        for btn, icon_name in ((p.export_btn, "cut"), (p.assemble_btn, "batch")):
            videos.addWidget(self._iconify(btn, icon_name))
        videos.addWidget(p.burn_box)
        videos.addWidget(self._iconify(p.timeline_edl_btn, "export"))  # E-16e
        videos.addStretch(1)
        # E-11f：輸出規格（解析度、幀率、品質、聲音），預設照原片
        spec_row = QHBoxLayout()
        spec_row.setSpacing(6)
        for field, label in (("resolution", "尺寸"), ("fps", "幀率"), ("quality", "品質"), ("audio", "聲音")):
            spec_row.addWidget(QLabel(label))
            spec_row.addWidget(p.spec_boxes[field])
        spec_row.addWidget(p.spec_more_btn)  # E-22a：檔案類型、編碼器、採樣率等細節
        spec_row.addStretch(1)
        # E-16b：剛輸出的檔（完整路徑）＋〔打開資料夾〕
        reveal_row = QHBoxLayout()
        reveal_row.addWidget(_secondary(p.output_note), 1)
        reveal_row.addWidget(self._iconify(p.reveal_btn, "open"))
        section("video", "剪好的影片", EXPORT_NOTES["video"], videos, spec_row, p.spec_label, reveal_row)
        out.single_heading.hide()  # 這一段的標題、說明就是它
        out.single_note.hide()
        self.export_pack_btn = QPushButton("多語字幕包…")
        self.export_pack_btn.setToolTip("一次翻成好幾個語言、每個語言存一份上傳用的字幕檔（開翻譯視窗，同〔翻譯字幕…〕）")
        self.export_pack_btn.clicked.connect(lambda _c=False: self.cue_panel.translate_btn.click())
        _EnabledMirror(self.cue_panel.translate_btn, self.export_pack_btn)
        pack = QHBoxLayout()
        pack.addWidget(self._iconify(p.save_btn, "save", "存字幕"))  # E-11b2：從時間軸工具列移來
        pack.addWidget(self._iconify(self.export_pack_btn, "translate"))
        pack.addStretch(1)
        section("subtitles", "字幕檔", EXPORT_NOTES["subtitles"], out.single_section, pack)
        # E-13a3c：素材出處
        self.credits_status = _secondary(QLabel())
        self.credits_status.setWordWrap(True)
        self.credits_box = QPlainTextEdit()
        self.credits_box.setReadOnly(True)
        self.credits_box.setMaximumHeight(120)
        self.credits_copy_btn = QPushButton("複製出處")
        self.credits_copy_btn.setToolTip("把這段素材出處複製起來，貼到影片說明")
        self.credits_copy_btn.clicked.connect(lambda _c=False: self.copy_credits())
        self.credits_save_btn = QPushButton("存成文字檔…")
        self.credits_save_btn.setToolTip("把素材出處存成 .txt（跟影片放在一起）")
        self.credits_save_btn.clicked.connect(lambda _c=False: self.save_credits())
        self._credits_ack = ""   # 複製或存過的那一份出處（之後沒變就不再提醒）
        credit_row = QHBoxLayout()
        credit_row.addWidget(self.credits_copy_btn)
        credit_row.addWidget(self.credits_save_btn)
        credit_row.addStretch(1)
        section("credits", CREDITS_TITLE, EXPORT_NOTES["credits"], self.credits_status, self.credits_box, credit_row)
        out.branding.setTitle("")  # 段落標題已經寫了
        out.branding.note_label.hide()  # E-26a：跟段落說明重複
        section("branding", "品牌套版", EXPORT_NOTES["branding"], out.branding)
        sections.addStretch(1)
        self.export_scroll = _scroll(body)
        col.addWidget(self.export_scroll, 1)
        out.status_area.setMaximumHeight(128)
        col.addWidget(out.status_area)
        out.result_box.textChanged.connect(self.fit_export_results)  # E-26c
        row.addWidget(right, 1)
        self.export_nav.currentRowChanged.connect(
            lambda r: self.show_export_section(self.export_nav.item(r).data(Qt.UserRole)) if r >= 0 else None)
        self.export_nav.setCurrentRow(0)
        return dialog

    def fit_export_results(self):
        """
        E-26c：匯出視窗下方的輸出結果框還沒有內容時只佔一行（只寫「輸出的檔案會列在這裡」），
        有結果再長高（最高照外框 128px）。回傳結果框現在的最大高度。
        """
        box = self.output_panel.result_box
        if box.toPlainText():
            box.setMaximumHeight(UNLIMITED_HEIGHT)
        else:
            margin = box.document().documentMargin() * 2 + box.frameWidth() * 2
            box.setMaximumHeight(int(box.fontMetrics().lineSpacing() + margin + 0.999))
        return box.maximumHeight()

    # ----- 素材出處（E-13a3c） -----
    def credits_paths(self):
        """出處要看的檔：主片、疊加軌、音樂軌（字幕檔、只放在素材庫沒用上的不算）。"""
        state = self.player_panel.project_state()
        return [path for where, path in collect_mod.used_files(state) if where.startswith(("主片", "疊加軌", "音樂軌"))]

    def project_credits(self):
        """這個專案用到、有授權資料的素材：[(路徑, 素材資料)]（全域素材庫的索引與下載紀錄）。"""
        from gui_qt import free_assets, media_bin  # noqa: PLC0415 — 測試會換 LIBRARY_ROOT
        root = media_bin.library_root()
        items, _note = assetlib_mod.load_index(root)
        folders = [os.path.join(os.path.dirname(os.path.abspath(root)), free_assets.UNSAVED_FOLDER)]
        if self.player_panel.project_path:
            folders.append(os.path.join(os.path.dirname(os.path.abspath(self.player_panel.project_path)),
                                        free_assets.PROJECT_FOLDER))
        return freeassets.credits_for(self.credits_paths(), root, items, folders)

    def refresh_credits(self):
        """重算素材出處那一段：文字、要附幾個、按鈕、目錄上的字。回傳出處文字（不用附是空字串）。"""
        metas = [meta for _path, meta in self.project_credits()]
        need = [meta for meta in metas if freeassets.needs_credit(meta)]
        text = freeassets.credits_text(metas)
        if self.credits_box.toPlainText() != text:
            self.credits_box.setPlainText(text)
        if need:
            done = "（已經複製或存過）" if text == self._credits_ack else "：輸出後記得貼到影片說明"
            self.credits_status.setText(f"用到 {len(need)} 個要附出處的素材{done}。")
        elif metas:
            self.credits_status.setText(f"用到 {len(metas)} 個線上素材，都不用附出處（CC0、公眾領域）。")
        else:
            self.credits_status.setText("沒有用到要附出處的素材。")
        self.credits_copy_btn.setEnabled(bool(text))
        self.credits_save_btn.setEnabled(bool(text))
        # E-26b：沒有出處文字時只留狀態那一行（空框的提示字跟狀態同一句、兩顆按鈕也按不了）
        for widget in (self.credits_box, self.credits_copy_btn, self.credits_save_btn):
            widget.setVisible(bool(text))
        for i in range(self.export_nav.count()):
            item = self.export_nav.item(i)
            if item.data(Qt.UserRole) == "credits":
                item.setText(f"{CREDITS_TITLE}（{len(need)}）" if need else CREDITS_TITLE)
        return text

    def copy_credits(self):
        text = self.refresh_credits()
        if not text:
            return ""
        QApplication.clipboard().setText(text)
        self._credits_ack = text
        self.refresh_credits()
        self.statusBar().showMessage("素材出處複製好了：貼到影片說明。", 5000)
        return text

    def _credits_save_path(self):
        """存出處的檔名（測試換掉）：預設跟主片放一起、叫「片名_素材出處.txt」。"""
        from PySide6.QtWidgets import QFileDialog  # noqa: PLC0415
        media = self.player_panel.media_path
        base = (os.path.splitext(media)[0] + "_素材出處.txt") if media else "素材出處.txt"
        path, _f = QFileDialog.getSaveFileName(self.export_dialog, "存素材出處", base, "文字檔 (*.txt)")
        return path

    def save_credits(self, path=None):
        """存成文字檔；回傳存好的路徑（沒存回傳空字串）。"""
        text = self.refresh_credits()
        if not text:
            return ""
        path = path or self._credits_save_path()
        if not path:
            return ""
        try:
            with open(path, "w", encoding="utf-8") as fp:
                fp.write(text + "\n")
        except OSError as exc:
            self.statusBar().showMessage(f"素材出處存不進去：{exc}", 8000)
            return ""
        self._credits_ack = text
        self.refresh_credits()
        self.statusBar().showMessage(f"素材出處存好了：{path}", 5000)
        return path

    def _remind_credits(self, *_args):
        """輸出完：用了要附出處的素材、這份出處還沒複製或存過，就在狀態列提醒。回傳有沒有提醒。"""
        text = self.refresh_credits()
        if not text or text == self._credits_ack:
            return False
        count = text.count("\n")
        self.statusBar().showMessage(f"這支影片用了 {count} 個要附出處的素材：到〔匯出 → {CREDITS_TITLE}〕"
                                     "複製出處、貼到影片說明。", 20000)
        return True

    def show_export_section(self, key):
        """匯出視窗捲到某一段（finish／video／subtitles／credits／branding），目錄跟著選。"""
        frame = self.export_sections[key]
        bar = self.export_scroll.verticalScrollBar()
        bar.setValue(min(frame.y(), bar.maximum()))
        for i in range(self.export_nav.count()):
            if self.export_nav.item(i).data(Qt.UserRole) == key and self.export_nav.currentRow() != i:
                self.export_nav.blockSignals(True)
                self.export_nav.setCurrentRow(i)
                self.export_nav.blockSignals(False)
        return key

    # ----- 動作 -----
    def show_section(self, key):
        """左邊圖示列切到某一區（media／subtitles／text／effects／smart／health）。"""
        self.rail_buttons[key].setChecked(True)
        self.left_stack.setCurrentWidget(self.left_pages[key])
        sizes = self.hsplit.sizes()
        total = sum(sizes)
        if total > 0:
            # 預覽至少留 360（影片看得到），屬性面板不動；E-18i：寬度照字級放大（跟第一次顯示時同一個算法）
            factor = designtokens.font_scale(self.font_scale)
            want = min(int(round(SECTION_WIDTH[key] * factor)), total - sizes[2] - 360)
            if want > 0:
                self.hsplit.setSizes([want, total - want - sizes[2], sizes[2]])
        return key

    def showEvent(self, event):  # noqa: N802 —— Qt 的命名
        super().showEvent(event)
        if not getattr(self, "_widths_fitted", False):
            self._widths_fitted = True
            self.fit_panel_widths()
            self.fit_timeline_height()

    def fit_panel_widths(self):
        """
        E-12a：第一次顯示時左側照目前那一頁的寬度（SECTION_WIDTH，乘字級）擺。建構時 splitter 還沒拿到真實寬度，
        setSizes 的值會被等比例縮掉（左側只剩 300、媒體頁要 312 → 橫捲軸、按鈕被切）。屬性面板照一直以來的
        INSPECTOR_FIRST_WIDTH（乘字級）：預覽是主角，不跟它搶。放不下時 QSplitter 自己守住預覽區的最窄寬度
        （setMinimumWidth，E-9f）；使用者已經拉得更寬的不動。回傳新的三欄寬。
        """
        sizes = self.hsplit.sizes()
        total = sum(sizes)
        if len(sizes) != 3 or total <= 0:
            return sizes
        factor = designtokens.font_scale(self.font_scale)
        left = max(sizes[0], int(round(SECTION_WIDTH[self.current_section()] * factor)))
        right = max(sizes[2], int(round(INSPECTOR_FIRST_WIDTH * factor)))
        if [left, right] != [sizes[0], sizes[2]]:
            self.hsplit.setSizes([left, total - left - right, right])
        return self.hsplit.sizes()

    def current_section(self):
        page = self.left_stack.currentWidget()
        return next(k for k, w in self.left_pages.items() if w is page)

    def open_export(self, section=None):
        """打開匯出視窗（不擋主視窗）；字幕編輯框改到一半的先套用。section：直接捲到哪一段。"""
        self.cue_panel.commit()
        self.refresh_credits()  # E-13a3c
        self.export_dialog.show()
        self.fit_export_results()  # E-26c：字級可能換過，開視窗時照現在的字重算
        self.export_dialog.raise_()
        self.export_dialog.activateWindow()
        if section:
            QApplication.processEvents()  # 版面排好才知道每一段在哪
            self.show_export_section(section)
        return self.export_dialog

    def _find(self):
        self.show_section("subtitles")
        self.cue_panel.show_find()

    def _install_shortcuts(self):
        """播放器、逐句校對自己那份（焦點在面板裡才有效）停掉，改成整個視窗都有效的同一組。"""
        from gui_qt.player import edit_shortcuts

        for owner in (self.player_panel, self.cue_panel):
            for sc in owner.findChildren(QShortcut, options=Qt.FindDirectChildrenOnly):
                sc.setEnabled(False)
        p = self.player_panel
        bindings = list(edit_shortcuts(p.undo, p.redo, self.save_shortcut))
        bindings.append((QKeySequence(QKeySequence.Find), self._find))
        # E-2b：剪映的分割、刪除（Delete 在打字的地方是那個欄位自己的，不會被這裡搶走）
        bindings.append((QKeySequence(SPLIT_KEY), self.split_at_playhead))
        bindings.append((QKeySequence(QKeySequence.Delete), self.delete_selection))
        # E-12p：素材複製貼上（打字的地方 Ctrl+C／V 是那個欄位自己的複製貼上，不會被這裡搶走）
        bindings.append((QKeySequence(QKeySequence.Copy), self.copy_selection))
        bindings.append((QKeySequence(QKeySequence.Paste), self.paste_at_playhead))
        bindings.append((QKeySequence(AI_COMMAND_KEY), self.open_ai_command))  # E-14d2：AI 指令列
        # E-6a：播放、J／K／L、逐格、縮放、匯出、存專案（打字的地方會自己留下這些字，不會被搶走）
        actions = {"play": p.toggle_play, "rewind": lambda: self.jkl("J"), "pause": lambda: self.jkl("K"),
                   "forward": lambda: self.jkl("L"), "prev_frame": lambda: self.step_frame(-1),
                   "next_frame": lambda: self.step_frame(1), "zoom_in": p.timeline.zoom_in,
                   "zoom_out": p.timeline.zoom_out, "fit": p.timeline.zoom_to_fit, "export": self.open_export,
                   "save_project": p.save_project_btn.click, "save_subtitles": self.cue_panel.save,
                   "mark_in": lambda: self.mark("in"), "mark_out": lambda: self.mark("out"),
                   "cut_range": lambda: self.mark("cut"), "restore_range": lambda: self.mark("restore"),
                   "clear_in_out": lambda: self.mark("clear"),
                   "add_marker": self.add_marker, "next_marker": lambda: self.step_marker(1),
                   "prev_marker": lambda: self.step_marker(-1), "add_to_basket": self.add_to_basket,
                   "goto_time": self.start_timecode_entry}
        self.key_shortcuts = {}
        for name, keys in KEYS.items():
            for key in keys:
                bindings.append((QKeySequence(key), actions[name]))
                self.key_shortcuts.setdefault(name, []).append(len(bindings) - 1)
        self.shortcuts = []
        for seq, slot in bindings:
            sc = QShortcut(seq, self)
            sc.setContext(Qt.WindowShortcut)
            sc.setAutoRepeat(True)
            sc.activated.connect(slot)
            self.shortcuts.append(sc)
        self.key_shortcuts = {name: [self.shortcuts[i] for i in idx] for name, idx in self.key_shortcuts.items()}
        # 接綁定的方法（不是 lambda）：視窗刪掉時 Qt 會自動斷開，不會再去動已經刪掉的快捷鍵（E-9a 修）
        QApplication.instance().focusChanged.connect(self._on_focus_changed)
        p.timeline.cueSelected.connect(lambda _i: self._update_arrow_keys())
        self._update_arrow_keys()
        for btn, name, text in ((p.zoom_in_btn, "zoom_in", "拉近"), (p.zoom_out_btn, "zoom_out", "拉遠"),
                                (p.fit_btn, "fit", "整支"), (self.export_button, "export", "匯出")):
            tip = btn.toolTip() or text
            btn.setToolTip(f"{tip}（{KEYS[name][0]}）")
        p.save_project_btn.setToolTip(f"{p.save_project_btn.toolTip()}（Ctrl+S）")
        p.save_btn.setToolTip(SAVE_SUBS_TIP)

    def save_shortcut(self):
        """
        Ctrl+S（E-11b2）：開著影片＝存專案（字幕、剪點、素材都在裡面；還沒存過就問存到哪），跟剪映／Premiere 一樣；
        還沒開影片（只載了字幕）＝存字幕。回傳有沒有存成功。
        """
        p = self.player_panel
        if p.media_path:
            self.cue_panel.commit()  # 編輯框裡改到一半的先套用（同存字幕）
            return p.save_project()
        return self.cue_panel.save()

    def _on_focus_changed(self, _old, _new):
        self._update_arrow_keys()

    def _update_arrow_keys(self):
        """←／→ 逐格只在焦點不在「自己要用方向鍵」的元件上時有效；時間軸選了字幕時留給它微調那句。"""
        w = QApplication.focusWidget()
        tl = self.player_panel.timeline
        ok = not isinstance(w, ARROW_OWNERS)
        if ok and w is not None and (w is tl or tl.isAncestorOf(w)) and tl.selected >= 0:
            ok = False
        for name in ("prev_frame", "next_frame"):
            for sc in self.key_shortcuts[name]:
                sc.setEnabled(ok)
        return ok

    # ----- 選單列、面板收合、預覽放大（E-6b） -----
    def _build_menus(self):
        """選單列：每一項都是現有的按鈕或動作（按了＝按那顆；打開選單時照那顆能不能按）。"""
        bar = self.menuBar()
        self.menu_actions = {}
        self._menu_sources = []
        for title, entries in MENUS:
            menu = bar.addMenu(title)
            for entry in entries:
                if entry is None:
                    menu.addSeparator()
                    continue
                text, target, key = entry
                action = menu.addAction(f"{text}\t{key}" if key else text)
                if target.startswith("@"):
                    name, _, arg = target[1:].partition(":")
                    slot = getattr(self, name)
                    action.triggered.connect(lambda _c=False, f=slot, a=arg: f(a) if a else f())
                else:
                    widget = resolve(self, target)
                    action.triggered.connect(lambda _c=False, w=widget: w.click())
                    self._menu_sources.append((action, widget))
                self.menu_actions[f"{title}/{text}"] = action
            menu.aboutToShow.connect(self._sync_menus)
            if title == "檔案":
                # E-11h1：隱私與連線（只限本機、啟動時查新版），存設定 qt_privacy
                menu.addSeparator()
                privacy = menu.addMenu(netpolicy.MENU_TITLE)
                privacy.setToolTipsVisible(True)
                self.local_only_action = privacy.addAction(netpolicy.LOCAL_ONLY_LABEL)
                self.update_check_action = privacy.addAction(netpolicy.UPDATE_LABEL)
                for action, key, tip in ((self.local_only_action, "local_only", netpolicy.LOCAL_ONLY_TIP),
                                         (self.update_check_action, "update_check", netpolicy.UPDATE_TIP)):
                    action.setCheckable(True)
                    action.setToolTip(tip)
                    action.toggled.connect(lambda on, k=key: self.set_privacy(k, on))
                self._sync_privacy_actions()
            if title == "檢視":
                menu.addSeparator()
                self.left_panel_action = menu.addAction("顯示左側面板")
                self.inspector_action = menu.addAction("顯示屬性面板")
                for action, key in ((self.left_panel_action, "left"), (self.inspector_action, "inspector")):
                    action.setCheckable(True)
                    action.setChecked(True)
                    action.toggled.connect(lambda on, k=key: self.set_panel_visible(k, on))
                zoom = menu.addMenu("預覽放大")
                self.preview_zoom_actions = []
                for i, (label, _factor) in enumerate(PREVIEW_ZOOMS):
                    act = zoom.addAction(label)
                    act.setCheckable(True)
                    act.triggered.connect(lambda _c=False, n=i: self.preview_zoom_combo.setCurrentIndex(n))
                    self.preview_zoom_actions.append(act)
                self._sync_zoom_actions()
                # E-11g：介面字級（標準／大／特大），存設定 qt_font_scale
                sizes = menu.addMenu("字級")
                group = QActionGroup(self)
                self.font_scale_actions = {}
                for key, label, _factor in designtokens.FONT_SCALES:
                    act = sizes.addAction(label)
                    act.setCheckable(True)
                    act.setChecked(key == self.font_scale)
                    group.addAction(act)
                    act.triggered.connect(lambda _c=False, k=key: self.set_font_scale(k))
                    self.font_scale_actions[key] = act
                # E-11j1：預覽上的 9:16 直式框（拖框改直式短片的焦點）
                menu.addSeparator()
                self.vertical_frame_action = menu.addAction(VERTICAL_FRAME_LABEL)
                self.vertical_frame_action.setCheckable(True)
                self.vertical_frame_action.setToolTip(VERTICAL_FRAME_TIP)
                self.vertical_frame_action.toggled.connect(self.set_vertical_frame)
        self._sync_menus()

    def set_vertical_frame(self, on):
        """檢視 →〔顯示直式框（9:16）〕：預覽上畫直式短片會裁到的範圍。沒畫出來時狀態列講原因。回傳有沒有畫。"""
        shown = self.player_panel.set_vertical_frame_visible(on)
        if on:
            note = self.player_panel.vertical_frame_note()
            self.statusBar().showMessage(note or "直式框：框外是直式短片會裁掉的部分；左右拖框改焦點"
                                         "（智慧剪輯「直式短片」的焦點跟著改）", 6000)
        return shown

    def _sync_menus(self):
        for action, widget in self._menu_sources:
            action.setEnabled(widget.isEnabled())

    def _sync_zoom_actions(self):
        for i, act in enumerate(getattr(self, "preview_zoom_actions", ())):
            act.setChecked(i == self.preview_zoom_combo.currentIndex())

    def set_panel_visible(self, which, shown):
        """收起或放回左側面板（"left"）／屬性面板（"inspector"）；空出來的寬度給預覽。回傳之後是否顯示。"""
        panel = self.left_panel if which == "left" else self.inspector_panel
        panel.setVisible(bool(shown))
        action = self.left_panel_action if which == "left" else self.inspector_action
        if action.isChecked() != bool(shown):
            action.blockSignals(True)
            action.setChecked(bool(shown))
            action.blockSignals(False)
        both_hidden = not self.left_panel.isVisible() and not self.inspector_panel.isVisible()
        if self.focus_tool.isChecked() != both_hidden:
            self.focus_tool.setChecked(both_hidden)
        return bool(shown)

    def set_focus_preview(self, on):
        """專注預覽：左側面板與屬性面板一起收起來（或一起放回來）。"""
        self.set_panel_visible("left", not on)
        self.set_panel_visible("inspector", not on)
        self.statusBar().showMessage("專注預覽：再按一次放回左側面板與屬性面板" if on else "", 3000)
        return bool(on)

    def set_preview_zoom(self, factor):
        """預覽放大（1＝符合視窗）。放大時可以用滑鼠拖著看；字幕與疊加的預覽跟著一起放大（同一個畫面）。"""
        view = self.player_panel.view
        factor = float(factor or 1.0)
        view.resetTransform()
        if factor != 1.0:
            view.scale(factor, factor)
        view.setDragMode(view.DragMode.ScrollHandDrag if factor > 1.0 else view.DragMode.NoDrag)
        view.centerOn(view.sceneRect().center())  # 從畫面正中間開始看，不是從左上角
        index = next((i for i, (_l, f) in enumerate(PREVIEW_ZOOMS) if f == factor), 0)
        if self.preview_zoom_combo.currentIndex() != index:
            self.preview_zoom_combo.setCurrentIndex(index)
        self._sync_zoom_actions()
        return factor

    # ----- 播放頭（E-6a） -----
    def _update_timecode(self):
        pl = self.player_panel.player
        full = f"{playhead.format_timecode(pl.position())} / {playhead.format_timecode(pl.duration())}"
        text = playhead.format_timecode(pl.position()) if getattr(self, "_timecode_short", False) else full
        if self.timecode_label.text() != text:
            self.timecode_label.setText(text)
            self.timecode_label.setToolTip(f"{TIMECODE_TIP}：{full}")
        return text

    def start_timecode_entry(self):
        """E-19g：時間碼換成輸入框（點時間碼或 Ctrl+G）。沒開影片講原因。回傳有沒有換。"""
        p = self.player_panel
        if not p.media_path or p.player.duration() <= 0:
            self.statusBar().showMessage("先開影片，才能跳到指定時間", 3000)
            return False
        edit = self.timecode_edit
        edit.setFixedWidth(max(self.timecode_label.width(), edit.fontMetrics().horizontalAdvance(TIMECODE_SAMPLE) + 24))
        edit.setText(playhead.format_timecode(p.player.position()))
        self.timecode_label.hide()
        edit.show()
        edit.setFocus()
        edit.selectAll()
        return True

    def finish_timecode_entry(self, text):
        """Enter：看得懂就跳過去（超過片長停在片尾）、換回時間碼；看不懂講原因、留在輸入框。回傳跳到的毫秒或 None。"""
        ms = playhead.parse_timecode(text)
        if ms is None:
            self.statusBar().showMessage(f"看不懂「{str(text).strip()}」：請打 1:23、00:01:23.50 或 83（秒）", 5000)
            self.timecode_edit.selectAll()
            return None
        pl = self.player_panel.player
        ms = min(ms, max(0, pl.duration()))
        pl.setPosition(ms)
        self.cancel_timecode_entry()
        self.statusBar().showMessage(f"跳到 {playhead.format_timecode(ms)}", 2000)
        return ms

    def cancel_timecode_entry(self):
        """Esc、點到別處：換回時間碼（不跳）。"""
        if not self.timecode_edit.isVisible():
            return
        self.timecode_edit.hide()
        self.timecode_label.show()

    def _fit_timecode(self):
        """
        依預覽區的寬度決定時間碼寫「播放頭 / 片長」還是只寫播放頭，左右兩邊設成一樣寬（E-9f）。
        回傳是不是短的。換主題（字型可能變）、預覽區變寬變窄都會重算。
        """
        lab, side = self.timecode_label, self._timecode_side
        lab.ensurePolished()
        fm = lab.fontMetrics()
        full_w = fm.horizontalAdvance(TIMECODE_SAMPLE + " / " + TIMECODE_SAMPLE) + 8
        short_w = fm.horizontalAdvance(TIMECODE_SAMPLE) + 8
        tools_w = side.layout().sizeHint().width()
        middle = (self.prev_frame_tool.sizeHint().width() + self.play_tool.width()
                  + self.next_frame_tool.sizeHint().width() + 32)
        m = self._preview_panel.contentsMargins()
        avail = self._preview_panel.width() - m.left() - m.right() - 8
        short = avail < 2 * max(full_w, tools_w) + middle
        # 預覽區最窄照短的算：完整的時間碼不能把預覽區撐寬、擠掉左側面板（放不下時改寫短的）
        self._preview_panel.setMinimumWidth(2 * max(short_w, tools_w) + middle + m.left() + m.right() + 8)
        width = max(short_w if short else full_w, tools_w)
        lab.setFixedWidth(width)
        side.setFixedWidth(width)
        self._timecode_short = short
        self._update_timecode()
        return short

    def _probe_fps(self):
        path = self.player_panel.media_path
        self.media_fps = playhead.DEFAULT_FPS
        self.player_panel.media_fps = self.media_fps
        if path:
            self._fps_probe.start(path)

    def _on_fps(self, path, fps):
        if path == self.player_panel.media_path:
            self.media_fps = playhead.clean_fps(fps)
            self.player_panel.media_fps = self.media_fps  # EDL 時間碼用（E-11e3）

    def step_frame(self, frames):
        """上一格（-1）／下一格（+1）：先暫停，再照影格率走；回傳新的位置（毫秒），沒開影片是 None。"""
        pl = self.player_panel.player
        if pl.duration() <= 0:
            return None
        pl.pause()
        ms = playhead.step_frames(pl.position(), frames, self.media_fps, pl.duration())
        pl.setPosition(ms)
        self.player_panel.timeline.set_position(ms)
        return ms

    def mark(self, action):
        """
        E-10a 人工剪掉一段：action 是 "in"／"out"（在播放頭標入點、出點）、"cut"（X：剪掉）、
        "restore"（Shift+X：恢復）、"clear"（Alt+X：清掉入出點）、"clear_cuts"（清掉全部手動剪點）。
        結果寫在狀態列；回傳有沒有做（沒開影片、範圍不對時是 False）。
        """
        p = self.player_panel
        if not p.media_path or p.timeline.duration <= 0:
            self.statusBar().showMessage("先開影片，才能標入出點、剪掉一段", 3000)
            return False
        if action in ("in", "out"):
            (p.set_mark_in if action == "in" else p.set_mark_out)()
            self.statusBar().showMessage(self._in_out_text(), 4000)
            return True
        if action == "clear":
            p.clear_in_out()
            self.statusBar().showMessage("入點、出點清掉了", 2000)
            return True
        if action == "clear_cuts":
            if not p.manual_cuts:
                self.statusBar().showMessage("沒有手動剪點", 2000)
                return False
            count = len(p.manual_cuts)
            p.clear_manual_cuts()
            self.statusBar().showMessage(f"清掉 {count} 段手動剪點（Ctrl+Z 可以復原）", 4000)
            return True
        span = p.marked_range()
        done = p.cut_marked_range() if action == "cut" else p.restore_marked_range()
        if not done:
            self.statusBar().showMessage(p.cut_label.text(), 4000)
            return False
        verb = "剪掉" if action == "cut" else "恢復"
        self.statusBar().showMessage(
            f"{verb} {self._tc(span[0])}～{self._tc(span[1])}（{span[1] - span[0]:.2f} 秒；Ctrl+Z 可以復原）", 5000)
        return True

    def add_marker(self):
        """M：在播放頭加審片標記，選它（屬性面板回到專案頁，可以直接寫備註）。回傳第幾個；沒開影片 -1。"""
        p = self.player_panel
        if not p.media_path or p.timeline.duration <= 0:
            self.statusBar().showMessage("先開影片，才能加審片標記", 3000)
            return -1
        index = p.add_marker()
        self.marker_list.select(index)
        self.statusBar().showMessage(f"加了標記 {index + 1}（{self._tc(p.markers[index]['t'])}；在屬性面板的「審片標記」"
                                     "寫備註，Shift+M 跳下一個）", 5000)
        return index

    def add_to_basket(self):
        """B：入點到出點加進切片籃（屬性面板回到專案頁）。回傳第幾個；加不進去 -1（原因寫在切片籃下面與狀態列）。"""
        p = self.player_panel
        index = self.basket_list.add()
        if index < 0:
            self.statusBar().showMessage(p.basket_note, 4000)
        else:
            self.statusBar().showMessage(f"{p.basket_note}（在屬性面板的「切片籃」取名、全部輸出）", 5000)
        return index

    def step_marker(self, direction):
        """Shift+M／Ctrl+Shift+M：跳到下一個／上一個標記。回傳第幾個；沒有了 -1（狀態列講）。"""
        direction = int(direction)
        index = self.marker_list.step(direction)
        p = self.player_panel
        if index < 0:
            word = "下一個" if direction > 0 else "上一個"
            self.statusBar().showMessage(f"沒有{word}標記了" if p.markers else "還沒有標記：按 M 加", 3000)
            return -1
        note = p.markers[index]["note"]
        self.statusBar().showMessage(f"標記 {index + 1}／{len(p.markers)}：{self._tc(p.markers[index]['t'])}"
                                     + (f"　{note}" if note else ""), 5000)
        return index

    @staticmethod
    def _tc(seconds):
        return playhead.format_timecode(int(round(float(seconds) * 1000)))

    def _in_out_text(self):
        p = self.player_panel
        parts = [f"入點 {self._tc(p.mark_in)}" if p.mark_in is not None else "",
                 f"出點 {self._tc(p.mark_out)}" if p.mark_out is not None else ""]
        text = "、".join(x for x in parts if x) or "沒有入出點"
        span = p.marked_range()
        if span is not None:
            text += f"　按 X 剪掉 {span[1] - span[0]:.2f} 秒"
        return text

    def jkl(self, key):
        """J 倒退 1 秒、K 暫停（速度回 1 倍）、L 播放（在播再按一次快一級：1→2→4 倍）。回傳之後的速度或位置。"""
        pl = self.player_panel.player
        if pl.duration() <= 0:
            return None
        if key == "K":
            pl.pause()
            pl.setPlaybackRate(1.0)
            self.statusBar().showMessage("暫停", 1500)
            return 1.0
        if key == "L":
            playing = pl.playbackState() == QMediaPlayer.PlayingState
            rate = playhead.next_rate(pl.playbackRate(), playing)
            pl.setPlaybackRate(rate)
            if not playing:
                pl.play()
            self.statusBar().showMessage(f"播放 {rate:g} 倍速（K 暫停）", 1500)
            return rate
        ms = playhead.rewind(pl.position())
        pl.setPosition(ms)
        self.player_panel.timeline.set_position(ms)
        return ms

    def refresh_project_name(self):
        """頂列的專案名稱：沒開專案寫影片名稱；有變更還沒存加「•」。"""
        p = self.player_panel
        if p.project_path:
            path, suffix = p.project_path, ("  •" if p.project_changed() else "")
        elif p.media_path:
            path, suffix = p.media_path, "（還沒存成專案）"
        else:
            path, suffix = "", ""
        name = os.path.basename(path) if path else "未命名專案"
        text = name + suffix
        if self.project_name_label.text() != text or self.project_name_label.toolTip() != path:
            # E-25a：名稱太長從中間省略，「•」與「（還沒存成專案）」一定留著；滑鼠停上去看完整路徑
            self.project_name_label.set_name(name, suffix, path)
        return text

    def _update_play_icon(self):
        p = self.player_panel
        playing = p.player.playbackState() == QMediaPlayer.PlayingState
        t = theme.tokens(self._theme)
        self.play_tool.setIcon(icons.icon("pause" if playing else "play", t["accent.text"], t["text.muted"], size=18))
        self.play_tool.setToolTip("暫停（Space、K）" if playing else "播放（Space、L）")

    def apply_editor_theme(self, name):
        """套用設計基準的調色盤與樣式表，圖示照主題重畫。"""
        self._theme = name if name in ("dark", "light") else "light"
        app = QApplication.instance()
        app.setPalette(theme.palette(self._theme))
        self.setStyleSheet(self._stylesheet())
        self._fit_font_scale()
        if hasattr(self, "_timecode_side"):
            self._fit_timecode()  # 樣式表換了，時間碼的字寬跟著重量
        t = theme.tokens(self._theme)
        if hasattr(self, "cut_strip"):
            self.cut_strip.set_theme(self._theme)
        if hasattr(self, "player_panel"):
            self.player_panel.vertical_frame.set_theme(self._theme)
            self.player_panel.set_canvas_theme(self._theme)  # E-13h2b2：畫布虛線邊
            self.player_panel.overlay_handles.set_theme(self._theme)
        if hasattr(self, "ripple_view"):
            self.ripple_view.set_theme(self._theme)
        if getattr(self, "source_monitor", None) is not None:
            self.source_monitor.setStyleSheet(self._stylesheet())
        for btn, icon_name in self._icon_buttons:
            if btn is self.export_button:
                btn.setIcon(icons.icon(icon_name, t["accent.text"], size=16))
                continue
            if icon_name == "moon" and self._theme == "dark":
                icon_name = "sun"
            rail = btn.property("role") == "rail"
            btn.setIcon(icons.icon(icon_name, t["text.secondary"] if rail else t["text.primary"],
                                   t["text.muted"], t["accent"], size=22 if rail else 18))
            btn.setIconSize(QSize(22, 22) if rail else QSize(18, 18))
        # E-12l：主片靜音：沒按是喇叭、按下是打叉的喇叭（強調色）
        p = self.player_panel
        p.main_mute_btn.setIcon(icons.toggle_icon("speaker", "speaker_off", t["text.primary"], t["text.muted"],
                                                  t["accent"], size=18))
        p.main_mute_btn.setIconSize(QSize(18, 18))
        self.logo_label.setPixmap(icons.pixmap("logo", t["accent"], 22, self.devicePixelRatioF()))
        self.theme_tool.setToolTip("切換為淺色" if self._theme == "dark" else "切換為深色")
        self._update_play_icon()
        p = self.player_panel
        # E-18j：時間軸上自己畫的字（刻度、字幕塊、素材塊、軌道名稱、剪後檢視）跟著字級放大
        factor = designtokens.font_scale(self.font_scale)
        p.timeline.set_text_scale(factor)
        self.track_header.setFixedWidth(int(round(timeline_mod.TrackHeader.WIDTH * factor)))  # 名字放大了，開關不能壓到
        if hasattr(self, "ripple_view"):
            self.ripple_view.text_scale = factor
            self.ripple_view.update()
        p.timeline.update()
        self.track_header.update()
        self.media_bin._refresh()  # 沒有縮圖的素材用圖示：照新的顏色重畫
        # 智慧剪輯的分類色（色條、圖例、清單底色）照主題取色票（E-9q）
        rp = self.review_panel
        rp.set_category_colors({key: t[f"segment.{key}"] for key in rp.category_colors})
        return self._theme

    # ----- 剪輯器版面介紹（E-7b；四頁籤的導覽講的是①～④，這裡換成自己的一份、另外記看過沒） -----
    def open_guide(self):
        from gui_qt.guide_dialog import GuideDialog
        if self.guide_dialog is None:
            self.guide_dialog = GuideDialog(self, body=editorguide.body_text(), title=GUIDE_TITLE)
            self.guide_dialog.closedWith.connect(self._on_guide_closed)
        self.guide_dialog.show()
        self.guide_dialog.raise_()
        self.guide_dialog.activateWindow()
        return self.guide_dialog

    def _on_guide_closed(self, never):
        self.config_data[editorguide.CONFIG_KEY] = editorguide.remember(never)

    def maybe_show_guide(self):
        """啟動時呼叫：沒看過這一版的剪輯器版面介紹、也沒勾過「不再顯示」才跳。回傳有沒有跳。"""
        if not editorguide.should_show(self.config_data.get(editorguide.CONFIG_KEY)):
            return False
        self.open_guide()
        return True

    @property
    def font_scale(self):
        """E-11g：介面字級（standard／large／xlarge）；設定裡不認得的當標準。"""
        key = self.config_data.get("qt_font_scale", "standard")
        return key if any(k == key for k, _l, _f in designtokens.FONT_SCALES) else "standard"

    def set_font_scale(self, key):
        """換字級：整個樣式表重套（字、時間碼的寬度跟著變），寫進設定（關掉時存回 config.json）。回傳套用的字級。"""
        if not any(k == key for k, _l, _f in designtokens.FONT_SCALES):
            key = "standard"
        self.config_data["qt_font_scale"] = key
        self.apply_editor_theme(self._theme)
        if getattr(self, "export_dialog", None) is not None:
            self.fit_export_results()  # E-26c
        for k, act in getattr(self, "font_scale_actions", {}).items():
            act.setChecked(k == key)
        return key

    def _stylesheet(self):
        """E-11g：標準字級照以前呼叫 theme.stylesheet(主題)，放大才多帶字級。"""
        if self.font_scale == "standard":
            return theme.stylesheet(self._theme)
        return theme.stylesheet(self._theme, self.font_scale)

    def set_privacy(self, key, on):
        """E-11h1：改「只限本機」或「啟動時查新版」：寫進設定（關掉時存回 config.json）、狀態列講現在的狀態。"""
        if key not in netpolicy.DEFAULT:
            return netpolicy.settings_of(self.config_data)
        if netpolicy.locked(key):  # E-16g：管理員鎖住的不改
            self._sync_privacy_actions()
            self.statusBar().showMessage(netpolicy.policy_note())
            return netpolicy.settings_of(self.config_data)
        # 存使用者自己的那一份（不是套過政策的）：政策拿掉後回到使用者原本的選擇
        own = netpolicy.normalize(self.config_data.get(netpolicy.CONFIG_KEY))
        own[key] = bool(on)
        self.config_data[netpolicy.CONFIG_KEY] = own
        data = netpolicy.settings_of(self.config_data)
        self._sync_privacy_actions()
        self.media_bin.refresh_ai()  # 只限本機開著時雲端 AI 不能用
        self.media_bin._update_buttons()  # E-13a3a：〔找免費素材…〕跟著只限本機停用
        self.statusBar().showMessage(netpolicy.status_text(self.config_data))
        return data

    def _sync_privacy_actions(self):
        data = netpolicy.settings_of(self.config_data)
        for action, key in ((getattr(self, "local_only_action", None), "local_only"),
                            (getattr(self, "update_check_action", None), "update_check")):
            if action is not None and action.isChecked() != data[key]:
                action.blockSignals(True)
                action.setChecked(data[key])
                action.blockSignals(False)
        if getattr(self, "update_check_action", None) is not None:
            # 只限本機開著時查新版本來就不會查：勾選留著（關掉只限本機後照它），但灰掉免得以為會查
            self.update_check_action.setEnabled(not data["local_only"] and not netpolicy.locked("update_check"))
        # E-16g：管理員鎖住的開關灰掉、寫「由管理員設定」
        for action, key, label in ((getattr(self, "local_only_action", None), "local_only", netpolicy.LOCAL_ONLY_LABEL),
                                   (getattr(self, "update_check_action", None), "update_check", netpolicy.UPDATE_LABEL)):
            if action is None:
                continue
            if netpolicy.locked(key):
                action.setEnabled(False)
                action.setText(f"{label}（{itpolicy.LOCKED_NOTE}）")
            elif action.text() != label:
                action.setText(label)
                action.setEnabled(key != "update_check" or not data["local_only"])

    def _fit_font_scale(self):
        """
        E-11g：字放大了，左邊圖示列與左右兩個面板跟著放寬（照字級倍數），中間預覽讓出來；
        面板已經比這個寬（使用者拉寬過）就不動。回傳 (圖示列寬, 左側面板寬, 屬性面板寬)。
        """
        factor = designtokens.font_scale(self.font_scale)
        rail_w = int(round(RAIL_WIDTH * factor))
        if hasattr(self, "rail"):
            self.rail.setFixedWidth(rail_w)
        # 只有字級換了才動面板寬度（換主題、字級沒變不動，不搶各頁自己要的寬度）
        changed = self.font_scale != getattr(self, "_fitted_scale", "standard")
        self._fitted_scale = self.font_scale
        if not hasattr(self, "hsplit") or not changed:
            return rail_w, 0, 0
        left_w, inspector_w = int(round(LEFT_WIDTH * factor)), int(round(INSPECTOR_WIDTH * factor))
        sizes = self.hsplit.sizes()
        if len(sizes) == 3 and sum(sizes) > 0:
            want_left, want_right = max(sizes[0], left_w), max(sizes[2], inspector_w)
            extra = (want_left - sizes[0]) + (want_right - sizes[2])
            if extra:
                self.hsplit.setSizes([want_left, max(1, sizes[1] - extra), want_right])
        return rail_w, left_w, inspector_w

    def explain_terms(self):
        """E-11g：所有元件的提示裡出現術語（代理檔、入點、LUFS、ASS、燒錄…）就補一行白話。回傳補了幾個。"""
        count = 0
        skip = set(getattr(self, "page_info", {}).values())  # 頁首〔說明〕是整段說明，不再補
        for w in [self, *self.findChildren(QWidget)]:
            if w in skip:
                continue
            tip = w.toolTip()
            label = w.text() if hasattr(w, "text") and callable(w.text) else ""
            new = plainterms.annotate(tip, label if isinstance(label, str) else "")
            if new != tip:
                w.setToolTip(new)
                count += 1
        return count

    def _style_banners(self, theme):
        """提示列的顏色在設計基準樣式表裡（#ffmpegBanner、#updateBanner），不另外設。"""

    def toggle_theme(self):
        new = super().toggle_theme()
        self.apply_editor_theme(new)
        return new


def editor_requested(argv, stored=None):
    """開不開剪輯器版面：--editor／--tabs 優先，其次設定的 qt_layout，都沒有就是剪輯器（3.1 起的預設，E-7b）。"""
    return editorguide.choose_layout(argv, stored) == editorguide.EDITOR


def apply_initial_theme(app, theme_name):
    """`main()` 開剪輯器版面時的主題：先照舊套 Fusion，再換成設計基準的調色盤。"""
    apply_theme(app, theme_name)
    app.setPalette(theme.palette(theme_name))

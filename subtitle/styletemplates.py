# -*- coding: utf-8 -*-
"""
字幕樣式模板（剪輯器 E-13b1，像剪映的「文字模板」）：幾組現成的字幕外觀，一鍵套用、套完照樣能微調，
要留著就存成自己的「習慣設定」（字幕樣式視窗上面那一塊，沿用現有的）。

模板只換「外觀」：字級、文字與邊框顏色、邊框寬、上下位置、重點字顏色、動態字幕。
**不動使用者自己的內容**：字型（每台電腦裝的字型不一樣）、重點字詞清單、水平位置（燒錄不用）。
套用後的樣式過 `exporter.clean_style` 整理（範圍、顏色格式跟手調的一樣）。

模板裡的顏色是字幕本身的顏色（素材內容），不是介面顏色，所以不走 designtokens。
零 GUI 依賴、不 import config。縮圖在 gui_qt/style_templates.py 畫。
"""
from subtitle import exporter

# 使用者自己的內容：套模板不換
KEEP = ("font_family", "emphasis_words", "position_x")
# 預覽縮圖用的字（有重點字的模板，縮圖上「重點」兩字上色給人看）
SAMPLE_TEXT = "字幕重點"
SAMPLE_EMPHASIS = "重點"

TEMPLATES = (
    {"code": "classic", "name": "白字黑邊", "tip": "最常見、哪種畫面都看得清楚",
     "style": {"font_size": 26, "text_color": "#FFFFFF", "stroke_color": "#000000", "stroke_width": 2,
               "position_y": 0.88, "emphasis_enabled": False, "dynamic_mode": "off"}},
    {"code": "variety", "name": "綜藝黃字", "tip": "黃字粗黑邊、重點字紅色，綜藝與開箱常用",
     "style": {"font_size": 34, "text_color": "#FFE14D", "stroke_color": "#000000", "stroke_width": 5,
               "position_y": 0.86, "emphasis_enabled": True, "emphasis_color": "#FF4040", "dynamic_mode": "off"}},
    {"code": "cinema", "name": "電影細字", "tip": "小一點、細邊、壓低，不搶畫面",
     "style": {"font_size": 22, "text_color": "#F2F2F2", "stroke_color": "#101010", "stroke_width": 1,
               "position_y": 0.93, "emphasis_enabled": False, "dynamic_mode": "off"}},
    {"code": "vertical", "name": "直式大字", "tip": "短影音（9:16）用：大字、粗邊、放高一點避開下方按鈕",
     "style": {"font_size": 44, "text_color": "#FFFFFF", "stroke_color": "#000000", "stroke_width": 5,
               "position_y": 0.72, "emphasis_enabled": True, "emphasis_color": "#FFD400", "dynamic_mode": "off"}},
    {"code": "talk", "name": "口播重點色", "tip": "白字、重點字詞上亮黃色（重點字詞在下面填）",
     "style": {"font_size": 30, "text_color": "#FFFFFF", "stroke_color": "#000000", "stroke_width": 3,
               "position_y": 0.88, "emphasis_enabled": True, "emphasis_color": "#FFD400", "dynamic_mode": "off"}},
    {"code": "karaoke", "name": "逐字上色", "tip": "整句顯示、講到的字換成藍色（要有逐字時間軸）",
     "style": {"font_size": 30, "text_color": "#FFFFFF", "stroke_color": "#000000", "stroke_width": 3,
               "position_y": 0.88, "emphasis_enabled": False, "emphasis_color": "#4DD2FF", "dynamic_mode": "karaoke"}},
    {"code": "top", "name": "頂部字幕", "tip": "放在畫面上方：下方有字卡、人名條或手機按鈕時用",
     "style": {"font_size": 26, "text_color": "#FFFFFF", "stroke_color": "#1A1A1A", "stroke_width": 2,
               "position_y": 0.12, "emphasis_enabled": False, "dynamic_mode": "off"}},
)
TEMPLATE = {t["code"]: t for t in TEMPLATES}


def apply(current, code):
    """把模板 code 套在現在的樣式上：外觀換成模板的，使用者自己的內容（KEEP）照留。回傳整理好的新 dict。"""
    current = exporter.clean_style(current)
    merged = dict(current)
    merged.update(TEMPLATE[code]["style"])
    for key in KEEP:
        merged[key] = current[key]
    return exporter.clean_style(merged)


def matches(style, code):
    """style 的外觀是不是正好是模板 code（使用者微調過就不算）。"""
    style = exporter.clean_style(style)
    want = exporter.clean_style(dict(TEMPLATE[code]["style"]))
    return all(style[key] == want[key] for key in TEMPLATE[code]["style"])


def current_template(style):
    """現在的樣式正好是哪一個模板；都不是回傳 ""。"""
    return next((t["code"] for t in TEMPLATES if matches(style, t["code"])), "")


def preview_style(code, current=None):
    """縮圖用的樣式：套上模板，有重點字的模板用固定的示範字詞（不拿使用者的字詞去猜）。"""
    style = apply(current or {}, code)
    if style["emphasis_enabled"]:
        style["emphasis_words"] = SAMPLE_EMPHASIS
    return style

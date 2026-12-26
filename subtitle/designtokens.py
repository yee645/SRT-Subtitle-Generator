# -*- coding: utf-8 -*-
"""
剪輯器版面改版（E 系列）的設計基準：色票、間距、圓角、字級，以及對比度的算法。

只放資料與純計算（零 GUI 依賴、不 import config），新介面的樣式表（`gui_qt/theme.py`）照這裡的名稱取色，
測試也拿這裡的對比度算法檢查每一組「字 × 底」。規格與每個顏色的用途寫在 `docs/ROADMAP_EDITOR.md` 第三節。
"""

THEMES = ("dark", "light")

# 同一組名稱、兩套顏色；程式只用名稱。
TOKENS = {
    "dark": {
        "bg.window": "#141519",
        "bg.panel": "#1d1e23",
        "bg.raised": "#272930",
        "bg.hover": "#30333b",
        "border": "#2f3138",
        "text.primary": "#e9eaee",
        "text.secondary": "#a3a7b0",
        "text.muted": "#6c707a",
        "accent": "#20b6c4",
        "accent.hover": "#3cc6d3",
        "accent.text": "#0b1416",
        "accent.soft": "#173a3f",
        "danger": "#e5534b",
        "warning": "#d9a441",
        "warning.bg": "#3a2f18",
        "track.subtitle": "#c9902f",
        "track.video": "#3f72b0",
        "track.audio": "#3a9a72",
        "track.overlay": "#8a67cc",
        "track.cut": "#d9534f",
        "track.title": "#d4729a",  # E-13f1b：文字軌（標題、字條）
        "track.text": "#0b0c0f",
        "segment.highlight": "#3fae5a",
        "segment.review": "#d9a441",
        "segment.silence": "#7d828c",
        "segment.normal": "#5b8fd0",
        "preview.bg": "#000000",
    },
    "light": {
        "bg.window": "#e6e8ec",
        "bg.panel": "#ffffff",
        "bg.raised": "#f2f3f5",
        "bg.hover": "#e4e6ea",
        "border": "#d4d7dd",
        "text.primary": "#1c1e22",
        "text.secondary": "#555a63",
        "text.muted": "#9298a2",
        "accent": "#0a7f8b",
        "accent.hover": "#086f79",
        "accent.text": "#ffffff",
        "accent.soft": "#d6eff1",
        "danger": "#c9372f",
        "warning": "#8a5a00",
        "warning.bg": "#fdf3d7",
        "track.subtitle": "#d9a03c",
        "track.video": "#5b8fd0",
        "track.audio": "#4fb08a",
        "track.overlay": "#9f80dd",
        "track.cut": "#e06a66",
        "track.title": "#e28bb0",  # E-13f1b：文字軌（標題、字條）
        "track.text": "#0b0c0f",
        "segment.highlight": "#2e9e44",
        "segment.review": "#e6a817",
        "segment.silence": "#9a9a9a",
        "segment.normal": "#4a90d9",
        "preview.bg": "#0f1012",
    },
}

SPACING = (4, 8, 12, 16, 24)
PANEL_PADDING = 12
PANEL_GAP = 2          # 面板之間的縫，露出 bg.window
RADIUS = {"control": 6, "panel": 8, "clip": 4}
FONT_PX = {"ui": 13, "small": 12, "title": 13, "timecode": 14}
# E-11g：介面字級（林老師：13px 看不清楚）——標準／大／特大，整個樣式表的字一起放大
FONT_SCALES = (("standard", "標準", 1.0), ("large", "大", 1.15), ("xlarge", "特大", 1.3))
EXTRA_FONT_PX = {"app_name": 14, "rail": 11}  # 樣式表裡另外寫的兩個字級（專案名稱、左邊圖示列）


def font_scale(key):
    """字級的倍數；不認得的當標準。"""
    return next((f for k, _label, f in FONT_SCALES if k == key), 1.0)


def font_px(key="standard"):
    """照字級放大的字級表（FONT_PX 加 EXTRA_FONT_PX，四捨五入成整數 px）。"""
    f = font_scale(key)
    return {name: int(round(px * f)) for name, px in dict(FONT_PX, **EXTRA_FONT_PX).items()}

# 需要 ≥ 4.5:1 的「字 × 底」組合（WCAG AA 一般字級）。text.muted 只用在停用與提示，不在這裡。
TEXT_PAIRS = (
    ("text.primary", "bg.window"), ("text.primary", "bg.panel"), ("text.primary", "bg.raised"),
    ("text.primary", "bg.hover"),
    ("text.secondary", "bg.panel"), ("text.secondary", "bg.raised"),
    ("accent.text", "accent"), ("accent.text", "accent.hover"),
    ("warning", "warning.bg"),
    ("text.primary", "accent.soft"),  # E-32a：四頁籤「有新版」提示列
    # 時間軸方塊上的字（E-2）：字幕塊、疊加、音樂與波形同色、剪點列的方塊
    ("track.text", "track.subtitle"), ("track.text", "track.overlay"), ("track.text", "track.audio"),
    ("track.text", "track.cut"), ("track.text", "track.title"),
)
MIN_CONTRAST = 4.5


def token(theme, name):
    """取一個顏色；不認得的主題當淺色（同 `gui_qt.app.theme_scheme`），不認得的名稱丟 KeyError。"""
    return TOKENS[theme if theme in TOKENS else "light"][name]


def _channel(c):
    c /= 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_color):
    """WCAG 2.x 的相對亮度（0＝黑、1＝白）。"""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        raise ValueError(f"不是 #rrggbb：{hex_color!r}")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast(fg, bg):
    """WCAG 對比度（1～21）。"""
    a, b = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def contrast_report(theme):
    """[(字, 底, 對比度)]，照 TEXT_PAIRS 的順序。"""
    t = TOKENS[theme]
    return [(fg, bg, round(contrast(t[fg], t[bg]), 2)) for fg, bg in TEXT_PAIRS]

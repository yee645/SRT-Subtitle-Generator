# -*- coding: utf-8 -*-
"""
顏色的白話名字（剪輯器 E-17i，`docs/ROADMAP_EDITOR.md`）。

文字模板、字幕底條、文字軌的說明原本直接寫色碼（「顏色：#FFFFFF」），不懂網頁色碼的人看不出是什麼顏色。
這裡把色碼換成「白色（#FFFFFF）」：常見的顏色寫名字（照色相分，暗的加「深」、淡的加「淺」），色碼留在括號裡（要精準對色的人照樣看得到）。
看不懂的色碼原樣傳回，不猜。

零 GUI 依賴、不 import config。
"""
from __future__ import annotations

import re

_HEX = re.compile(r"^#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})$")
# 色相（度）→ 名字：照常見的字幕、標題配色分；飽和度低的看亮度（白、灰、黑）
HUES = ((15, "紅色"), (44, "橘色"), (52, "金色"), (70, "黃色"), (160, "綠色"), (200, "青色"), (255, "藍色"),
        (315, "紫色"), (345, "粉紅色"), (360, "紅色"))


def parse(code):
    """'#RRGGBB'／'#RGB'（# 可省）→ (r, g, b)；看不懂回傳 None。"""
    m = _HEX.match(str(code or "").strip())
    if not m:
        return None
    h = m.group(1)
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def name(code) -> str:
    """色碼的白話名字；看不懂回傳空字串。"""
    rgb = parse(code)
    if rgb is None:
        return ""
    r, g, b = (v / 255.0 for v in rgb)
    high, low = max(r, g, b), min(r, g, b)
    sat = 0.0 if high == 0 else (high - low) / high
    if sat < 0.18:  # 幾乎沒有顏色：看亮度
        if high >= 0.93:
            return "白色"
        if high >= 0.7:
            return "淺灰色"
        if high >= 0.35:
            return "灰色"
        if high >= 0.15:
            return "深灰色"
        return "黑色"
    if high < 0.15:
        return "黑色"
    span = high - low
    if high == r:
        hue = (60 * ((g - b) / span)) % 360
    elif high == g:
        hue = 60 * ((b - r) / span) + 120
    else:
        hue = 60 * ((r - g) / span) + 240
    base = next(label for top, label in HUES if hue < top)
    if base in ("橘色", "金色") and high < 0.6:
        return "棕色"
    if high < 0.55:
        return "深" + base
    if sat < 0.45 and high > 0.85 and base not in ("粉紅色",):
        return "淺" + base
    return base


def label(code) -> str:
    """給人看的寫法：「白色（#FFFFFF）」；看不懂的原樣傳回。"""
    rgb = parse(code)
    if rgb is None:
        return str(code or "")
    return f"{name(code)}（#{''.join(f'{v:02X}' for v in rgb)}）"

# -*- coding: utf-8 -*-
"""
字幕底條（剪輯器 E-13b2；剪映的「文字背景」、口播常用的半透明黑底）。

記在字幕樣式裡（`exporter.clean_style` 不認得的欄位原樣留著；沒開就不寫）：
`box_enabled`、`box_color`（#RRGGBB）、`box_opacity`（0～100，底條有多不透明）、`box_padding`（字跟底條邊緣
留多少，PlayRes 的像素，跟邊框寬同一個單位）。

* 燒進畫面：`apply_ass` 把 `exporter.cues_to_ass` 寫好的 ASS 裡 Default 樣式改成 BorderStyle 3（libass 的
  「不透明方塊」）：方塊用 OutlineColour 畫（顏色＋透明度），Outline 是方塊比字多出來的寬度，Shadow 歸零。
  每一行字各自一塊、上下相連（libass 的畫法；實測過）。
* 開了底條，字本身的邊框就不畫了（BorderStyle 3 沒有字的外框；預覽照同樣畫）。

零 GUI 依賴、不 import config。
"""
from __future__ import annotations

import re
from typing import Mapping

from subtitle import colornames

DEFAULTS = {"enabled": False, "color": "#000000", "opacity": 60, "padding": 10}
OPACITY_RANGE = (0, 100)
PADDING_RANGE = (0, 40)
_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
KEYS = ("box_enabled", "box_color", "box_opacity", "box_padding")


def settings(style: Mapping | None) -> dict:
    """整理樣式裡的底條設定 {"enabled", "color", "opacity", "padding"}；看不懂的換回預設、數字夾在範圍裡。"""
    style = style or {}
    out = dict(DEFAULTS)
    out["enabled"] = style.get("box_enabled") is True  # 只認 True（"false" 這種字串不算開）
    color = style.get("box_color")
    if isinstance(color, str) and _COLOR.match(color.strip()):
        out["color"] = color.strip().upper()

    def number(key, low, high, default):
        value = style.get(key, default)
        if isinstance(value, bool):
            return default
        try:
            value = int(round(float(value)))
        except (TypeError, ValueError, OverflowError):
            return default
        return max(low, min(value, high))

    out["opacity"] = number("box_opacity", *OPACITY_RANGE, DEFAULTS["opacity"])
    out["padding"] = number("box_padding", *PADDING_RANGE, DEFAULTS["padding"])
    return out


def style_fields(box: Mapping) -> dict:
    """要寫進字幕樣式的欄位：沒開就是空的（樣式跟以前一模一樣）。"""
    box = settings({f"box_{k}": v for k, v in box.items()})
    if not box["enabled"]:
        return {}
    return {"box_enabled": True, "box_color": box["color"], "box_opacity": box["opacity"],
            "box_padding": box["padding"]}


def describe(style: Mapping | None) -> str:
    """一句話講現在的底條（字幕樣式視窗用）。"""
    box = settings(style)
    if not box["enabled"]:
        return "沒有底條"
    return f"底條 {colornames.label(box['color'])}、不透明度 {box['opacity']}%、留邊 {box['padding']}；開了底條字就不畫邊框"


def ass_colour(color: str, opacity: int) -> str:
    """#RRGGBB＋不透明度 → ASS 的 &HAABBGGRR（AA：00 不透明、FF 全透明）。"""
    color = color.lstrip("#")
    alpha = round(255 * (100 - int(opacity)) / 100)
    return f"&H{alpha:02X}{color[4:6]}{color[2:4]}{color[0:2]}".upper()


def apply_ass(ass: str, style: Mapping | None) -> str:
    """ASS 的 Default 樣式改成底條（沒開原樣回傳）。"""
    box = settings(style)
    if not box["enabled"]:
        return ass
    fields = None
    lines = ass.split("\n")
    for n, line in enumerate(lines):
        if line.startswith("Format:") and "BorderStyle" in line and fields is None:
            fields = [f.strip() for f in line.split(":", 1)[1].split(",")]
        elif line.startswith("Style:") and fields:
            values = [v.strip() for v in line.split(":", 1)[1].split(",")]
            if len(values) != len(fields) or values[0] != "Default":
                continue
            row = dict(zip(fields, values))
            row.update(BorderStyle="3", Outline=str(box["padding"]), Shadow="0",
                       OutlineColour=ass_colour(box["color"], box["opacity"]))
            lines[n] = "Style: " + ",".join(row[f] for f in fields)
    return "\n".join(lines)

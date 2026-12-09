# -*- coding: utf-8 -*-
"""
文字軌（剪輯器 E-13f1a；剪映的「文字」、Premiere 的「基本圖形」）：字幕以外、自己放在時間軸上的字——
標題卡、下方字條（人名＋職稱）、章節標題、片尾感謝、重點標註。

一段文字是一個 dict（存在時間軸的 `texts` 清單裡，跟疊加軌一樣用輸出時間軸的秒數）：

* `text`：字（可以換行；前後空白不算，空的不收）。`at`、`duration`：從第幾秒開始、放幾秒。
* `place`：位置預設（`PLACES`：正中間、上方、下方、左下字條、右下、左上、右上）；`pos`（選填）：
  自己拖過的位置 `[x, y]`（畫面寬高的 0～1），擺字的那一點照 `place` 的對齊。
* `size`：字多大（畫面高的百分比）。`color`、`stroke_color`（#RRGGBB）、`stroke`（邊框寬，1080 高時的像素）、
  `bold`、`font`（字型名稱；省略＝跟字幕預設一樣）。
* `box`、`box_color`、`box_opacity`、`box_padding`：底板（跟字幕底條 `subbox` 同一種畫法；開了底板不畫邊框）。
* `anim_in`、`anim_out`、`anim_seconds`：入場出場動畫，種類與時間規則跟字幕動畫（`cueanim`）一樣。

這裡放純規則：

- `new_text(at, total, text)`：在 at 秒加一段（預設 `DEFAULT_SECONDS` 秒、正中間）。
- `normalize_item(item, total, where)`：檢查並補齊預設，不合理拋 `TextError`（訊息寫哪一段哪裡不對）；
  跟預設一樣的欄位不記（存檔小、舊資料一模一樣）。
- `layout(item, w, h)`：在 w×h 的畫面上擺在哪、字多大（輸出與預覽共用，兩邊對得上）。
- `to_ass(texts, w, h)`：寫成一份 ASS（每段一個樣式、`\\pos` 定位、動畫標籤）；`burn_filter` 寫暫存檔、
  交出 ffmpeg 的 `ass='…'` 濾鏡（同 `burner.burn_filter`）。

零 GUI 依賴、不 import config。
"""
from __future__ import annotations

import contextlib
import math
import os
import re
import tempfile
from typing import Mapping, Optional

from . import cueanim, subbox
from .exporter import STYLE_DEFAULTS, format_ass_timestamp

DEFAULT_SECONDS = 3.0
MIN_SECONDS = 0.05          # 跟 assemble.MIN_CLIP 一樣
MAX_CHARS = 500
MAX_TEXTS = 200             # 跟 assemble.MAX_MAIN_CLIPS 同一個量級
SIZE_RANGE = (2.0, 25.0)    # 畫面高的百分比
STROKE_RANGE = (0, 12)
PADDING_RANGE = subbox.PADDING_RANGE
OPACITY_RANGE = subbox.OPACITY_RANGE
BASE_HEIGHT = 1080          # stroke、box_padding 的單位：1080 高時的像素

# (代號, 名稱, ASS 對齊（數字鍵位置）, x, y)：擺字的那一點，畫面寬高的比例
PLACES = (
    ("center", "正中間", 5, 0.5, 0.5),
    ("top", "上方", 8, 0.5, 0.07),
    ("bottom", "下方", 2, 0.5, 0.80),
    ("lower_left", "左下字條", 1, 0.06, 0.80),
    ("lower_right", "右下", 3, 0.94, 0.80),
    ("upper_left", "左上", 7, 0.06, 0.07),
    ("upper_right", "右上", 9, 0.94, 0.07),
)
PLACE = {code: (align, x, y) for code, _name, align, x, y in PLACES}
PLACE_NAMES = {code: name for code, name, *_rest in PLACES}

DEFAULTS = {
    "place": "center", "size": 8.0, "color": "#FFFFFF", "stroke_color": "#000000", "stroke": 3,
    "bold": True, "font": STYLE_DEFAULTS["font_family"],
    "box": False, "box_color": subbox.DEFAULTS["color"], "box_opacity": subbox.DEFAULTS["opacity"],
    "box_padding": subbox.DEFAULTS["padding"],
    "anim_in": "none", "anim_out": "none", "anim_seconds": cueanim.DEFAULT_SECONDS,
}
STYLE_KEYS = tuple(DEFAULTS)
_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
_FONT_BAD = re.compile(r"[,{}\\\r\n]")  # ASS 樣式一行用逗號分欄位；這些字放進字型名稱會把那一行弄壞


class TextError(ValueError):
    """文字軌的資料不合理（訊息寫哪一段哪裡不對）。"""


def _number(item, key, where, low, high, kind=float):
    value = item[key] if key in item else DEFAULTS[key]
    if isinstance(value, bool):
        raise TextError(f"{where}的 {key} 要是數字")
    try:
        value = kind(float(value))
    except (TypeError, ValueError, OverflowError):
        raise TextError(f"{where}的 {key} 要是數字") from None
    if not math.isfinite(value):
        raise TextError(f"{where}的 {key} 不是有限的數字")
    if not low <= value <= high:
        raise TextError(f"{where}的 {key} 要在 {low:g}～{high:g} 之間")
    return round(value, 3) if kind is float else value


def _color(item, key, where):
    value = item.get(key, DEFAULTS[key])
    if not isinstance(value, str) or not _COLOR.match(value.strip()):
        raise TextError(f"{where}的 {key} 要是 #RRGGBB 的顏色")
    return value.strip().upper()


def clean_text(text) -> str:
    """字本身：統一換行、去掉前後空白（中間的空白與空行照留）。"""
    if not isinstance(text, str):
        return ""
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def normalize_item(item, total: float, where: str = "文字") -> dict:
    """
    檢查一段文字，回傳整理過的新 dict（不改原本的）：時間要在片內，at 秒起放 duration 秒（超過片尾的輸出時剪掉，
    跟疊加一樣）；跟預設一樣的樣式欄位不記。不認得的欄位原樣留著（以後多加的設定不會被洗掉）。
    """
    if not isinstance(item, Mapping):
        raise TextError(f"{where}要是 dict")
    text = clean_text(item.get("text"))
    if not text:
        raise TextError(f"{where}沒有字")
    if len(text) > MAX_CHARS:
        raise TextError(f"{where}太長（{len(text)} 個字，上限 {MAX_CHARS}）")
    at = _number(item, "at", where, 0.0, float("inf")) if "at" in item else 0.0
    total = float(total)
    if at >= total:
        raise TextError(f"{where}的 at（{at} 秒）要在 0～{total:.3f} 秒（片長）之間")
    if "duration" not in item:
        raise TextError(f"{where}少了 duration（放幾秒）")
    duration = _number(item, "duration", where, 0.0, float("inf"))
    if duration < MIN_SECONDS:
        raise TextError(f"{where}太短（{duration:.3f} 秒），至少要 {MIN_SECONDS} 秒")
    out = dict(item, text=text, at=at, duration=duration)
    style = {}
    place = item.get("place", DEFAULTS["place"])
    if place not in PLACE:
        raise TextError(f"{where}的位置 {place!r} 不認得")
    style["place"] = place
    if item.get("pos") is not None:
        pos = item["pos"]
        try:
            pos = [round(float(v), 4) for v in pos]
        except (TypeError, ValueError):
            raise TextError(f"{where}的 pos 要是兩個數字 [x, y]") from None
        if len(pos) != 2 or not all(math.isfinite(v) and 0.0 <= v <= 1.0 for v in pos):
            raise TextError(f"{where}的 pos 要在畫面裡（0～1 的比例，[x, y]）")
        out["pos"] = pos
    style["size"] = _number(item, "size", where, *SIZE_RANGE)
    style["stroke"] = _number(item, "stroke", where, *STROKE_RANGE, kind=int)
    style["box_opacity"] = _number(item, "box_opacity", where, *OPACITY_RANGE, kind=int)
    style["box_padding"] = _number(item, "box_padding", where, *PADDING_RANGE, kind=int)
    for key in ("color", "stroke_color", "box_color"):
        style[key] = _color(item, key, where)
    for key in ("bold", "box"):
        value = item.get(key, DEFAULTS[key])
        if not isinstance(value, bool):
            raise TextError(f"{where}的 {key} 要是 true 或 false")
        style[key] = value
    font = item.get("font", DEFAULTS["font"])
    if not isinstance(font, str) or not font.strip() or _FONT_BAD.search(font) or len(font) > 100:
        raise TextError(f"{where}的字型名稱不合理")
    style["font"] = font.strip()
    if item.get("anim_in", "none") not in cueanim.IN_KINDS:
        raise TextError(f"{where}的入場動畫 {item.get('anim_in')!r} 不認得")
    if item.get("anim_out", "none") not in cueanim.OUT_KINDS:
        raise TextError(f"{where}的出場動畫 {item.get('anim_out')!r} 不認得")
    style["anim_in"] = item.get("anim_in", "none")
    style["anim_out"] = item.get("anim_out", "none")
    style["anim_seconds"] = _number(item, "anim_seconds", where, *cueanim.SECONDS_RANGE)
    for key, value in style.items():
        if value == DEFAULTS[key]:
            out.pop(key, None)
        else:
            out[key] = value
    return out


def style_of(item: Mapping) -> dict:
    """這段文字完整的樣式（缺的補預設）。item 要先 normalize。"""
    return {key: item.get(key, value) for key, value in DEFAULTS.items()}


def new_text(at: float, total: float, text: str = "文字") -> dict:
    """在 at 秒加一段文字：預設放 DEFAULT_SECONDS 秒（片尾不夠就放到片尾）、正中間、白字黑邊。"""
    total = float(total)
    at = round(max(0.0, min(float(at), total - MIN_SECONDS)), 3)
    duration = round(max(min(DEFAULT_SECONDS, total - at), MIN_SECONDS), 3)
    return {"text": clean_text(text) or "文字", "at": at, "duration": duration}


def span(item: Mapping, total: float) -> tuple:
    """這段文字佔輸出時間軸的 (開始, 結束)，超出片尾的剪掉。"""
    at = float(item.get("at", 0.0))
    return round(at, 3), round(min(at + float(item.get("duration", DEFAULT_SECONDS)), float(total)), 3)


def describe(item: Mapping) -> str:
    """一句話講這段文字（時間軸塊、屬性面板用）：第一行字＋位置。"""
    first = clean_text(item.get("text")).split("\n")[0]
    if len(first) > 20:
        first = first[:20] + "…"
    where = "自訂位置" if item.get("pos") is not None else PLACE_NAMES.get(item.get("place", "center"), "")
    return f"{first}（{where}）"


def layout(item: Mapping, width: float, height: float) -> dict:
    """
    在 width×height 的畫面上這段文字怎麼擺：{"align"（ASS 數字鍵位置）, "x", "y"（擺字那一點的像素）,
    "font_px", "stroke_px", "padding_px", "font", "bold", "color", "stroke_color", "box", "box_color",
    "box_opacity"}。輸出（`to_ass`）與預覽共用這一個。
    """
    style = style_of(item)
    align, x, y = PLACE[style["place"]]
    if item.get("pos") is not None:
        x, y = (float(v) for v in item["pos"])
    scale = float(height) / BASE_HEIGHT
    return {
        "align": align, "x": round(x * float(width), 1), "y": round(y * float(height), 1),
        "font_px": max(1.0, round(float(style["size"]) / 100.0 * float(height), 1)),
        "stroke_px": round(style["stroke"] * scale, 2), "padding_px": round(style["box_padding"] * scale, 2),
        "font": style["font"], "bold": style["bold"], "color": style["color"],
        "stroke_color": style["stroke_color"], "box": style["box"], "box_color": style["box_color"],
        "box_opacity": style["box_opacity"],
    }


def frame(item: Mapping, t: float) -> dict:
    """預覽：t 秒時這段文字長什麼樣（透明度、位移、縮放、打出幾個字），跟字幕動畫同一套（`cueanim.frame`）。"""
    style = style_of(item)
    start = float(item.get("at", 0.0))
    end = start + float(item.get("duration", DEFAULT_SECONDS))
    anim = {"anim_in": style["anim_in"], "anim_out": style["anim_out"], "anim_seconds": style["anim_seconds"]}
    return cueanim.frame(anim, start, end, t, len(clean_text(item.get("text")).replace("\n", "")))


def ass_text(text: str) -> str:
    """字放進 ASS 一行 Dialogue：換行換成 \\N；反斜線後面補一個看不見的字（不讓 \\N、\\h 被當成指令），
    大括號換成全形（ASS 沒有跳脫大括號的寫法，原樣放會被當成標籤吃掉）。"""
    text = clean_text(text).replace("\\", "\\\u2060").replace("{", "｛").replace("}", "｝")
    return text.replace("\n", "\\N")


def _ass_color(color: str, opacity: int = 100) -> str:
    return subbox.ass_colour(color, opacity)


def _anim_tags(style: dict, start: float, end: float, x: float, y: float, width: float, height: float,
               count: int) -> tuple:
    """入場出場動畫的 ASS 標籤（跟 `cueanim.animate_ass` 同一套規則，只是擺字的點用這段自己的 \\pos）。
    回傳 (標籤, 要不要逐字打字機的總厘秒)。"""
    anim = {"anim_in": style["anim_in"], "anim_out": style["anim_out"], "anim_seconds": style["anim_seconds"]}
    s = cueanim.settings(anim)
    x, y = round(x), round(y)
    if s["in"] == "none" and s["out"] == "none":
        return f"\\pos({x},{y})", 0
    length_ms = round((end - start) * 1000)
    din, dout = cueanim.durations(start, end, s["seconds"], s["in"], s["out"])
    din_ms, dout_ms = round(din * 1000), round(dout * 1000)
    rise, slide = round(height * cueanim.RISE), round(width * cueanim.SLIDE)
    tags = []
    if din_ms or dout_ms:
        tags.append(f"\\fad({din_ms},{dout_ms})")
    if s["in"] in cueanim.MOVES_IN and din_ms:
        x0, y0 = (x, y + rise) if s["in"] == "rise" else (x - slide, y)
        tags.append(f"\\move({x0},{y0},{x},{y},0,{din_ms})")
    elif s["out"] in cueanim.MOVES_OUT and dout_ms:
        x1, y1 = (x, y + rise) if s["out"] == "sink" else (x + slide, y)
        tags.append(f"\\move({x},{y},{x1},{y1},{length_ms - dout_ms},{length_ms})")
    else:
        tags.append(f"\\pos({x},{y})")
    pop = round(cueanim.POP_FROM * 100)
    if s["in"] == "pop" and din_ms:
        tags.append(f"\\fscx{pop}\\fscy{pop}\\t(0,{din_ms},\\fscx100\\fscy100)")
    if s["out"] == "shrink" and dout_ms:
        tags.append(f"\\t({length_ms - dout_ms},{length_ms},\\fscx{pop}\\fscy{pop})")
    typing = 0
    if s["in"] == "type":
        tags.append("\\2a&HFF&")
        typing = round(cueanim.typing_seconds(count, start, end, s["seconds"]) * 100)
    return "".join(tags), typing


def to_ass(texts, width: int, height: int, total: Optional[float] = None) -> str:
    """
    把文字軌寫成一份 ASS（PlayRes＝輸出畫面的大小，`\\pos` 直接用像素）。每段一個樣式（字型、大小、顏色、
    邊框或底板、對齊），一行 Dialogue。total：片長（給了就把超過片尾的剪掉、整段在片尾後的不寫）。
    texts 每段要先 normalize。
    """
    width, height = int(width), int(height)
    styles, events = [], []
    for i, item in enumerate(texts or ()):
        start = float(item["at"])
        end = start + float(item["duration"])
        if total is not None:
            end = min(end, float(total))
        if end - start < MIN_SECONDS - 1e-9:
            continue
        box = layout(item, width, height)
        name = f"T{i + 1}"
        if box["box"]:
            border, outline = 3, max(0, round(box["padding_px"]))
            outline_colour = _ass_color(box["box_color"], box["box_opacity"])
        else:
            border, outline = 1, max(0, round(box["stroke_px"]))
            outline_colour = _ass_color(box["stroke_color"])
        styles.append(
            f"Style: {name},{box['font']},{round(box['font_px'])},{_ass_color(box['color'])},&H000000FF,"
            f"{outline_colour},&H00000000,{-1 if box['bold'] else 0},0,0,0,100,100,0,0,{border},{outline},0,"
            f"{box['align']},0,0,0,1")
        body = ass_text(item["text"])
        tags, typing = _anim_tags(style_of(item), start, end, box["x"], box["y"], width, height,
                                  cueanim.count_chars(body))
        if typing:
            body = cueanim.typewriter(body, typing)
        events.append(f"Dialogue: {i},{format_ass_timestamp(start)},{format_ass_timestamp(end)},{name},,0,0,0,,"
                      f"{{{tags}}}{body}")
    return (
        "[Script Info]\nScriptType: v4.00+\nCollisions: Normal\n"
        f"PlayResX: {width}\nPlayResY: {height}\nTimer: 100.0000\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding\n"
        + "".join(line + "\n" for line in styles)
        + "\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        + "".join(line + "\n" for line in events)
    )


@contextlib.contextmanager
def burn_filter(texts, width: int, height: int, output_path: str, total: Optional[float] = None):
    """
    輸出時把文字軌寫成暫存 ASS（放輸出檔同資料夾，ffmpeg 才解析得到路徑），交出 `ass='…'` 濾鏡；
    離開時刪暫存檔。沒有文字交出 None。
    """
    from .burner import _escape_subtitle_path
    texts = list(texts or ())
    if not texts:
        yield None
        return
    out_dir = os.path.dirname(os.path.abspath(output_path)) or os.getcwd()
    fd, temp = tempfile.mkstemp(suffix=".texts.ass", dir=out_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            fp.write(to_ass(texts, width, height, total))
        yield f"ass='{_escape_subtitle_path(temp)}'"
    finally:
        try:
            os.unlink(temp)
        except OSError:
            pass

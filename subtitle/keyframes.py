# -*- coding: utf-8 -*-
"""
關鍵影格（剪輯器 E-13g1；Premiere 的效果控制、剪映的「關鍵影格」）：讓一個值在時間上變化——
疊加素材的位置、大小、不透明度，主片的縮放，音樂的音量。

一個值的關鍵影格是一串 {"t": 這一段裡的第幾秒, "v": 值, "ease": "linear"|"ease"}（照 t 排好）：

- `normalize(keys, prop, length)`：檢查、整理（夾在範圍內、同一個時間只留最後一個、最多 MAX_KEYS 個）。
- `value_at(keys, t)`：某一刻的值——第一個之前＝第一個的值、最後一個之後＝最後一個的值，中間照
  直線（linear）或緩入緩出（ease，smoothstep）補。跟輸出用同一套算法，預覽照這個畫。
- `set_key`／`remove_key`／`move_key`：打、刪、拖一個關鍵影格（回傳新的清單，不改原本的）。
- `expr(keys, offset)`：轉成 ffmpeg 的時間運算式（變數 t；offset＝這一段在輸出裡從第幾秒開始），
  疊加的 overlay x／y、scale 的 w／h（eval=frame）、音量 volume（eval=frame）都吃這種式子。
  式子裡有逗號，放進濾鏡時要用單引號包起來（`quoted`）。
- `alpha_filter(keys, offset)`：不透明度會變時用的 geq（每格的 alpha 乘上運算式）。

只放資料與純計算（零 GUI 依賴、不 import config）。
"""
from __future__ import annotations

import math
from typing import Mapping

MAX_KEYS = 50
NEAR = 0.01          # 0.01 秒內算同一個時間（打在同一格上＝改那一個）
EASES = (("linear", "直線"), ("ease", "緩入緩出"))
EASE_NAMES = dict(EASES)
# 會變的值：範圍與單位（位置是畫面寬／高的比例，跟疊加的 rect 一樣；大小、縮放是倍數）
PROPS = {
    "x": ("左右位置", 0.0, 1.0), "y": ("上下位置", 0.0, 1.0),
    "scale": ("大小", 0.05, 4.0), "opacity": ("不透明度", 0.0, 1.0),
    "zoom": ("縮放", 1.0, 4.0), "volume": ("音量", 0.0, 4.0),
}


class KeyframeError(ValueError):
    """給使用者看的中文。"""


def _fmt(v: float) -> str:
    text = f"{float(v):.4f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def normalize(keys, prop: str, length: float | None = None) -> list:
    """檢查並整理一個值的關鍵影格：照時間排、同一時間留最後一個、值夾在範圍內。不合理拋 KeyframeError。"""
    if prop not in PROPS:
        raise KeyframeError(f"不認得的值：{prop!r}")
    _name, low, high = PROPS[prop]
    if keys is None:
        return []
    if not isinstance(keys, (list, tuple)):
        raise KeyframeError("關鍵影格要是清單")
    out = []
    for k in keys:
        if not isinstance(k, Mapping):
            raise KeyframeError("關鍵影格要是 {t, v}")
        try:
            t, v = float(k.get("t")), float(k.get("v"))
        except (TypeError, ValueError):
            raise KeyframeError("關鍵影格的時間和值要是數字") from None
        if not (math.isfinite(t) and math.isfinite(v)) or t < 0:
            raise KeyframeError("關鍵影格的時間要 ≥ 0")
        if length is not None and t > float(length) + 1e-6:
            continue  # 剪短了：超出這一段的不要（不算錯）
        ease = k.get("ease", "linear")
        if ease not in EASE_NAMES:
            raise KeyframeError(f"不認得的補間：{ease!r}")
        item = {"t": round(t, 3), "v": round(min(max(v, low), high), 4), "ease": ease}
        out = [o for o in out if abs(o["t"] - item["t"]) >= NEAR] + [item]
    out.sort(key=lambda o: o["t"])
    if len(out) > MAX_KEYS:
        raise KeyframeError(f"一個值最多 {MAX_KEYS} 個關鍵影格")
    return out


def _ease(u: float, kind: str) -> float:
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u) if kind == "ease" else u


def value_at(keys, t: float, default: float | None = None):
    """某一刻的值（keys 要先 normalize）。沒有關鍵影格回傳 default。"""
    if not keys:
        return default
    t = float(t)
    if t <= keys[0]["t"]:
        return keys[0]["v"]
    for a, b in zip(keys, keys[1:]):
        if t < b["t"]:
            u = (t - a["t"]) / (b["t"] - a["t"])
            return a["v"] + (b["v"] - a["v"]) * _ease(u, a["ease"])
    return keys[-1]["v"]


def set_key(keys, t: float, v: float, prop: str, ease: str | None = None) -> list:
    """在 t 秒打一個關鍵影格（那裡已經有就改值；ease 沒給沿用那一個的）。回傳新的清單。"""
    old = next((k for k in keys or [] if abs(k["t"] - float(t)) < NEAR), None)
    ease = ease or (old["ease"] if old else "linear")
    rest = [k for k in keys or [] if k is not old]
    return normalize(rest + [{"t": t, "v": v, "ease": ease}], prop)


def remove_key(keys, t: float) -> list:
    """刪掉 t 秒（NEAR 內）的那一個。回傳新的清單。"""
    return [dict(k) for k in keys or [] if abs(k["t"] - float(t)) >= NEAR]


def move_key(keys, t: float, new_t: float, prop: str, length: float | None = None) -> list:
    """把 t 秒的那一個拖到 new_t（夾在 0～length；撞到別的就蓋掉那一個）。回傳新的清單。"""
    old = next((k for k in keys or [] if abs(k["t"] - float(t)) < NEAR), None)
    if old is None:
        return [dict(k) for k in keys or []]
    new_t = max(0.0, float(new_t))
    if length is not None:
        new_t = min(new_t, float(length))
    rest = [k for k in keys if k is not old and abs(k["t"] - new_t) >= NEAR]
    return normalize(rest + [dict(old, t=new_t)], prop)


def _ease_at(keys, t: float) -> str:
    """t 落在哪一段：那一段開頭那個的補間（拿來接在切開的地方，動作才接得上）。"""
    prev = [k for k in keys if k["t"] <= t]
    return prev[-1]["ease"] if prev else "linear"


def shift(keys, delta: float) -> list:
    """
    這一段的開頭往後挪 delta 秒（修頭）：關鍵影格跟著內容走（時間都減 delta）；挪掉的那一段有關鍵影格的話，
    在新的 0 秒補一個那一刻的值，動作才不會跳。delta ≤ 0 時整串往後移。回傳新的清單。
    """
    if not keys:
        return []
    delta = float(delta)
    moved = [dict(k, t=round(k["t"] - delta, 3)) for k in keys]
    kept = [k for k in moved if k["t"] >= 0]
    if len(kept) < len(moved) and (not kept or kept[0]["t"] > 0):
        kept.insert(0, {"t": 0.0, "v": round(value_at(keys, delta), 4), "ease": _ease_at(keys, delta)})
    return kept


def split(keys, offset: float) -> tuple:
    """在這一段的第 offset 秒切開：(前段, 後段)。切點兩邊各補一個那一刻的值（前段的尾、後段的頭）。"""
    if not keys:
        return [], []
    offset = float(offset)
    here = round(value_at(keys, offset), 4)
    head = [dict(k) for k in keys if k["t"] < offset - NEAR / 2]
    if len(head) < len(keys) and (not head or abs(head[-1]["t"] - offset) >= NEAR):
        head.append({"t": round(offset, 3), "v": here, "ease": "linear"})
    return head, shift(keys, offset)


def expr(keys, offset: float = 0.0, var: str = "t") -> str:
    """
    轉成 ffmpeg 運算式（keys 要先 normalize、至少一個）。offset：這一段在輸出裡從第幾秒開始
    （運算式裡的時間＝var−offset）。跟 value_at 同一套算法。
    """
    if not keys:
        raise KeyframeError("沒有關鍵影格")
    local = f"({var}-{_fmt(offset)})" if offset else var
    out = _fmt(keys[-1]["v"])
    for a, b in reversed(list(zip(keys, keys[1:]))):
        dt = b["t"] - a["t"]
        u = f"clip(({local}-{_fmt(a['t'])})/{_fmt(dt)},0,1)"
        if a["ease"] == "ease":
            u = f"({u}*{u}*(3-2*{u}))"
        seg = f"{_fmt(a['v'])}+({_fmt(b['v'] - a['v'])})*{u}" if b["v"] != a["v"] else _fmt(a["v"])
        out = f"if(lt({local},{_fmt(b['t'])}),{seg},{out})"
    return out


def quoted(text: str) -> str:
    """放進濾鏡參數：單引號包起來（運算式裡的逗號才不會被當成分隔）。"""
    return "'" + text.replace("'", r"\'") + "'"


def alpha_filter(keys, offset: float = 0.0) -> str:
    """不透明度會變：geq 每一格 alpha 乘上運算式（輸入要先 format=yuva420p；geq 的時間變數是 T）。"""
    e = expr(keys, offset, var="T")
    return ("geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':"
            f"a='alpha(X,Y)*({e})'")


def describe(keys, prop: str) -> str:
    """一句話：「左右位置 3 個關鍵影格（0～2.5 秒）」；沒有回傳 ""。"""
    if not keys:
        return ""
    name = PROPS[prop][0]
    span = f"{_fmt(keys[0]['t'])} 秒" if len(keys) == 1 else f"{_fmt(keys[0]['t'])}～{_fmt(keys[-1]['t'])} 秒"
    return f"{name} {len(keys)} 個關鍵影格（{span}）"

# -*- coding: utf-8 -*-
"""
左側「效果」區（剪輯器 E-13c3a，像 Premiere 的「效果」面板、剪映的「轉場」分頁）：
從清單把轉場拖到時間軸上兩段之間的接縫，只改那一個接縫（E-13c2 的個別接縫）；E-13e2b 起畫面特效也在這裡，
拖到畫面軌的主片＝加到主片、拖到疊加軌的某一段＝加到那一段。

這裡放純規則：

- `TRANSITION_ITEMS`：清單上的轉場（硬切＋ `assemble.TRANSITIONS` 八種），名稱與說明照現有的。
- `encode(kind, code)`／`decode(data)`：拖曳帶的資料（自己的 MIME 型別 `MIME`）。認不得的一律當沒拖東西，
  不會把別的程式拖進來的字串當成轉場。種類有 "transition"（轉場）與 "vfx"（畫面特效，E-13e2b）。
- `VFX_ITEMS`：清單上的畫面特效（`vfx.KINDS` 十種），名稱與說明照現有的。
- `vfx_target(row, seconds, overlays, duration)`：特效放下的地方對到誰——畫面軌＝主片、疊加軌＝那一秒的那一段
  （重疊時後加的在上面，跟時間軸一樣）、其他列不收。
- E-13f2：種類 "text"（文字模板，代號是內建的或自己的 `user:N`）：拖到時間軸的文字列＝在那一秒放一段；`text_target`。
- `seam_hit(keep, seconds, tolerance)`：放下的那一秒對到哪一個接縫。時間軸照原片時間畫，接縫是「前一段的結尾」
  到「下一段的開頭」中間被剪掉的那一塊；放在那一塊上、或離它不到 tolerance 秒都算，好幾個都近取最近的。

零 GUI 依賴、不 import config。清單在 gui_qt/effects_panel.py，時間軸的拖放在 gui_qt/timeline.py。
"""
from __future__ import annotations

import re

from subtitle import assemble, texttemplates, vfx

MIME = "application/x-srt-subtitle-generator-effect"
KINDS = ("transition", "vfx", "text")
_USER_TEXT = re.compile(r"^" + re.escape(texttemplates.USER_PREFIX) + r"[0-9]{1,3}$")
CUT = ""  # 硬切（直接接上）的代號，跟 project 的接縫種類一樣

TRANSITION_ITEMS = (
    (CUT, "硬切", "直接接上，不加轉場"),
) + tuple((code, label, assemble.TRANSITION_TIPS[code]) for code, (label, _f) in assemble.TRANSITIONS.items())
TRANSITION_NAMES = {code: name for code, name, _tip in TRANSITION_ITEMS}
VFX_ITEMS = tuple((code, name, vfx.TIPS[code]) for code, name in vfx.KINDS.items())


def encode(kind, code) -> bytes:
    """拖曳資料：b"transition:dissolve"。不認得的種類或代號拋 ValueError。"""
    if decode(f"{kind}:{code}".encode("utf-8")) is None:
        raise ValueError(f"不認得的效果：{kind!r} {code!r}")
    return f"{kind}:{code}".encode("utf-8")


def decode(data):
    """拖曳資料 → (種類, 代號)；不是這個程式拖出來的、或認不得的，回傳 None。"""
    if isinstance(data, (bytes, bytearray)):
        try:
            data = bytes(data).decode("utf-8")
        except UnicodeDecodeError:
            return None
    if not isinstance(data, str) or ":" not in data or len(data) > 64:
        return None
    kind, _, code = data.partition(":")
    if kind == "transition" and code in TRANSITION_NAMES:
        return kind, code
    if kind == "vfx" and code in vfx.KINDS:
        return kind, code
    if kind == "text" and (code in texttemplates.BUILTIN_CODES or _USER_TEXT.match(code)):
        return kind, code
    return None


def text_target(row, seconds, duration=0.0):
    """E-13f2：文字模板放在 row 的 seconds 秒——文字列上回傳開始的秒數（夾在片內），其他列 None。"""
    if row != "texts":
        return None
    try:
        t = float(seconds)
    except (TypeError, ValueError):
        return None
    if t != t or float(duration) <= assemble.MIN_CLIP:
        return None
    return assemble.clamp_at(t, duration)


def vfx_target(row, seconds, overlays=(), duration=0.0):
    """
    特效放在 row（時間軸的列名）的 seconds 秒：("main", -1) 主片、("overlays", 第幾段) 那一段疊加；
    其他列、疊加軌上沒有東西的地方回傳 None。
    """
    if row == "thumbs":
        return ("main", -1)
    if row != "overlays":
        return None
    try:
        t = float(seconds)
    except (TypeError, ValueError):
        return None
    for index in range(len(overlays or ()) - 1, -1, -1):  # 後加的在上面
        start, end = assemble.item_span("overlays", overlays[index], duration)
        if start - 1e-6 <= t <= end + 1e-6:
            return ("overlays", index)
    return None


def seam_hit(keep, seconds, tolerance=0.0):
    """
    seconds（原片秒數）對到哪一個接縫：回傳 {"index": 第幾段進場（1 起）, "at": 接縫的鍵（assemble.seam_key），
    "gap": (前一段結尾, 這一段開頭)}；不在任何接縫上（或還沒有剪點）回傳 None。
    """
    try:
        t = float(seconds)
        tol = max(float(tolerance), 0.0)
    except (TypeError, ValueError):
        return None
    best = None
    for k in range(1, len(keep or ())):
        prev_end, start = float(keep[k - 1][1]), float(keep[k][0])
        if t < prev_end:
            distance = prev_end - t
        elif t > start:
            distance = t - start
        else:
            distance = 0.0
        if distance <= tol + 1e-9 and (best is None or distance < best[0]):
            best = (distance, {"index": k, "at": assemble.seam_key(start), "gap": (prev_end, start)})
    return best[1] if best else None

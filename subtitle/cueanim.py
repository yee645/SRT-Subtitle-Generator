# -*- coding: utf-8 -*-
"""
字幕入場、出場動畫（剪輯器 E-13d1；剪映的字幕「動畫」）。

整份字幕一套設定，記在字幕樣式裡（`exporter.clean_style` 不認得的欄位原樣留著）：
`anim_in`（入場）、`anim_out`（出場）、`anim_seconds`（長度）。

* 燒進畫面：`animate_ass` 拿 `exporter.cues_to_ass` 寫好的 ASS，每一行 Dialogue 前面加 ASS 標籤——
  淡入淡出 `\\fad`、浮出／下沉／滑入滑出 `\\move`、彈出／縮小 `\\t` 改 `\\fscx\\fscy`、打字機逐字 `\\ko`
  （還沒輪到的字填色全透明、也不畫邊）。位置照 ASS 標頭（PlayRes、Default 樣式的對齊與邊界）算，
  直式短片、安全範圍改過邊界的一樣對得上。
* 預覽：`frame` 算某一刻的透明度、位移、縮放、打出幾個字，跟燒錄用同一套時間。

規則：
* 每一句動畫最多占那一句長度的 40%（入場、出場各算；短句不會整句都在動）。
* `\\move` 一行只能有一個：入場出場都要移動時，入場照移、出場改成淡出（預覽也一樣）。
* 逐字動態字幕（karaoke／word）開著時整個不套：那種字幕一句拆成很多行，每行都動會一直閃。

零 GUI 依賴、不 import config。
"""
from __future__ import annotations

import math
import re
from typing import Mapping

IN_KINDS = {"none": "無", "fade": "淡入", "rise": "往上浮出", "pop": "放大彈出", "slide": "從左滑入", "type": "打字機"}
OUT_KINDS = {"none": "無", "fade": "淡出", "sink": "往下沉", "shrink": "縮小消失", "slide": "往右滑出"}
IN_TIPS = {
    "none": "直接出現", "fade": "從透明慢慢出現", "rise": "從下面一點的地方往上浮到定位，同時淡入",
    "pop": "從小一點放大到原本大小，同時淡入", "slide": "從左邊一點的地方滑到定位，同時淡入",
    "type": "一個字一個字打出來",
}
OUT_TIPS = {
    "none": "直接消失", "fade": "慢慢變透明", "sink": "往下沉一點，同時淡出",
    "shrink": "縮小一點，同時淡出", "slide": "往右滑走一點，同時淡出",
}
MOVES_IN = ("rise", "slide")
MOVES_OUT = ("sink", "slide")
DEFAULT_SECONDS = 0.3
SECONDS_RANGE = (0.1, 1.0)
MAX_SHARE = 0.4      # 動畫最多占一句的幾成
RISE = 0.04          # 浮出／下沉：畫面高的幾成
SLIDE = 0.06         # 滑入滑出：畫面寬的幾成
POP_FROM = 0.7       # 彈出從幾成大開始、縮小縮到幾成
TYPE_PER_CHAR = 0.06  # 打字機每個字至少幾秒（字多時整段打字比動畫長度長）
TYPE_SHARE = 0.6     # 打字機最多占一句的幾成

_TIME = re.compile(r"^(\d+):(\d{2}):(\d{2})\.(\d{2})$")


def settings(style: Mapping | None) -> dict:
    """整理樣式裡的動畫設定：{"in", "out", "seconds"}；不認得的種類當「無」、長度夾在範圍裡。"""
    style = style or {}
    kind_in = style.get("anim_in") if style.get("anim_in") in IN_KINDS else "none"
    kind_out = style.get("anim_out") if style.get("anim_out") in OUT_KINDS else "none"
    try:
        seconds = float(style.get("anim_seconds", DEFAULT_SECONDS))
    except (TypeError, ValueError):
        seconds = DEFAULT_SECONDS
    if not math.isfinite(seconds):
        seconds = DEFAULT_SECONDS
    seconds = round(min(max(seconds, SECONDS_RANGE[0]), SECONDS_RANGE[1]), 3)
    return {"in": kind_in, "out": kind_out, "seconds": seconds}


def is_on(style: Mapping | None) -> bool:
    """有沒有動畫要做（逐字動態字幕開著時不做）。"""
    s = settings(style)
    if str((style or {}).get("dynamic_mode") or "off") != "off":
        return False
    return s["in"] != "none" or s["out"] != "none"


def describe(style: Mapping | None) -> str:
    """一句話講現在的設定（屬性面板與狀態列用）。"""
    s = settings(style)
    if s["in"] == "none" and s["out"] == "none":
        return "字幕沒有動畫"
    parts = []
    if s["in"] != "none":
        parts.append(f"入場{IN_KINDS[s['in']]}")
    if s["out"] != "none":
        parts.append(f"出場{OUT_KINDS[s['out']]}")
    text = "、".join(parts) + f"（{s['seconds']:g} 秒）"
    if str((style or {}).get("dynamic_mode") or "off") != "off":
        text += "：逐字動態字幕開著，先不套"
    return text


def durations(start: float, end: float, seconds: float, kind_in: str = "fade", kind_out: str = "fade") -> tuple:
    """這一句入場、出場各幾秒（沒有就是 0）：最多占一句的 MAX_SHARE。"""
    length = max(0.0, float(end) - float(start))
    cap = min(float(seconds), length * MAX_SHARE)
    return (cap if kind_in not in ("none", "type") else 0.0, cap if kind_out != "none" else 0.0)


def typing_seconds(count: int, start: float, end: float, seconds: float) -> float:
    """打字機把 count 個字打完要幾秒：至少動畫長度、每個字至少 TYPE_PER_CHAR，最多占一句的 TYPE_SHARE。"""
    length = max(0.0, float(end) - float(start))
    return min(length * TYPE_SHARE, max(float(seconds), TYPE_PER_CHAR * max(int(count), 0)))


def frame(style: Mapping | None, start: float, end: float, t: float, count: int = 0) -> dict:
    """
    預覽：t 秒時這一句長什麼樣 {"opacity", "dx", "dy", "scale", "shown"}。dx、dy 是畫面寬、高的幾成
    （往右、往下是正的）；shown 是打字機打出幾個字（count 是整句幾個字；不是打字機就是 count）。
    """
    out = {"opacity": 1.0, "dx": 0.0, "dy": 0.0, "scale": 1.0, "shown": int(count)}
    if not is_on(style):
        return out
    s = settings(style)
    din, dout = durations(start, end, s["seconds"], s["in"], s["out"])
    since, left = float(t) - float(start), float(end) - float(t)
    if din > 0 and since < din:
        k = max(0.0, since) / din  # 0 → 1
        out["opacity"] *= k
        if s["in"] == "rise":
            out["dy"] += RISE * (1.0 - k)
        elif s["in"] == "slide":
            out["dx"] -= SLIDE * (1.0 - k)
        elif s["in"] == "pop":
            out["scale"] *= POP_FROM + (1.0 - POP_FROM) * k
    if s["in"] == "type" and count > 0:
        total = typing_seconds(count, start, end, s["seconds"])
        if since < 0:
            out["shown"] = 0
        elif total > 0 and since < total:
            # 跟 libass 的 \\ko 一樣：第 i 個字在前面 i−1 個字的時間過完時出現（第一個字一開始就有）
            out["shown"] = min(count, math.floor(count * since / total + 1e-9) + 1)
    if dout > 0 and left < dout:
        k = max(0.0, left) / dout  # 1 → 0
        out["opacity"] *= k
        moving_in = s["in"] in MOVES_IN
        if s["out"] == "sink" and not moving_in:
            out["dy"] += RISE * (1.0 - k)
        elif s["out"] == "slide" and not moving_in:
            out["dx"] += SLIDE * (1.0 - k)
        elif s["out"] == "shrink":
            out["scale"] *= 1.0 - (1.0 - POP_FROM) * (1.0 - k)
    return out


# ---- 燒錄：改 ASS ----------------------------------------------------------

def _seconds(stamp: str) -> float:
    m = _TIME.match(stamp.strip())
    if not m:
        raise ValueError(f"看不懂的 ASS 時間：{stamp!r}")
    h, mi, s, cs = (int(x) for x in m.groups())
    return h * 3600 + mi * 60 + s + cs / 100.0


def _header(ass: str) -> dict:
    """ASS 標頭裡要用的：PlayRes 與 Default 樣式的對齊、左右與上下邊界。"""
    info = {"w": 1920, "h": 1080, "align": 2, "ml": 20, "mr": 20, "mv": 20}
    fields = None
    for line in ass.splitlines():
        if line.startswith("PlayResX:"):
            info["w"] = int(float(line.split(":", 1)[1]))
        elif line.startswith("PlayResY:"):
            info["h"] = int(float(line.split(":", 1)[1]))
        elif line.startswith("Format:") and "Alignment" in line and fields is None:
            fields = [f.strip() for f in line.split(":", 1)[1].split(",")]
        elif line.startswith("Style:") and fields:
            values = [v.strip() for v in line.split(":", 1)[1].split(",")]
            if len(values) == len(fields) and values[0] == "Default":
                row = dict(zip(fields, values))
                info.update(align=int(row["Alignment"]), ml=int(row["MarginL"]), mr=int(row["MarginR"]),
                            mv=int(row["MarginV"]))
    return info


def anchor(info: Mapping) -> tuple:
    """libass 照對齊與邊界擺字的那一點（\\pos、\\move 用的座標）。"""
    align = int(info["align"])
    col = (align - 1) % 3  # 0 左、1 中、2 右
    if col == 0:
        x = info["ml"]
    elif col == 2:
        x = info["w"] - info["mr"]
    else:
        x = info["ml"] + (info["w"] - info["ml"] - info["mr"]) / 2.0
    if align <= 3:
        y = info["h"] - info["mv"]
    elif align >= 7:
        y = info["mv"]
    else:
        y = info["h"] / 2.0
    return round(x), round(y)


def _typewriter(text: str, total_cs: int) -> str:
    """每個字前面加 {\\ko<厘秒>}；{…} 標籤與 \\N 原樣留著、不算字。"""
    tokens = re.findall(r"\{[^}]*\}|\\N|\\n|\\h|.", text, flags=re.S)
    chars = [i for i, tok in enumerate(tokens) if not (tok.startswith("{") or tok in ("\\N", "\\n"))]
    if not chars or total_cs <= 0:
        return text
    out, done = [], 0
    order = {i: n for n, i in enumerate(chars, 1)}
    for i, tok in enumerate(tokens):
        if i in order:
            upto = round(total_cs * order[i] / len(chars))
            out.append(f"{{\\ko{upto - done}}}")
            done = upto
        out.append(tok)
    return "".join(out)


def count_chars(text: str) -> int:
    """打字機算幾個字（不含 {…} 標籤與換行）。"""
    plain = re.sub(r"\{[^}]*\}", "", text).replace("\\N", "").replace("\\n", "").replace("\n", "")
    return len(plain)


def animate_ass(ass: str, style: Mapping | None) -> str:
    """
    在 `cues_to_ass` 寫好的 ASS 每一行 Dialogue 加動畫標籤；沒有動畫（或逐字動態字幕開著）原樣回傳。
    """
    if not is_on(style):
        return ass
    s = settings(style)
    info = _header(ass)
    x, y = anchor(info)
    rise, slide = round(info["h"] * RISE), round(info["w"] * SLIDE)
    lines = ass.split("\n")
    for n, line in enumerate(lines):
        if not line.startswith("Dialogue:"):
            continue
        head, text = line.split(",,", 1)[0], line
        parts = line.split(",", 9)
        if len(parts) < 10:
            continue
        start, end = _seconds(parts[1]), _seconds(parts[2])
        length_ms = round((end - start) * 1000)
        body = parts[9]
        din, dout = durations(start, end, s["seconds"], s["in"], s["out"])
        din_ms, dout_ms = round(din * 1000), round(dout * 1000)
        tags = []
        if din_ms or dout_ms:
            tags.append(f"\\fad({din_ms},{dout_ms})")
        if s["in"] in MOVES_IN and din_ms:
            x0, y0 = (x, y + rise) if s["in"] == "rise" else (x - slide, y)
            tags.append(f"\\move({x0},{y0},{x},{y},0,{din_ms})")
        elif s["out"] in MOVES_OUT and dout_ms:
            x1, y1 = (x, y + rise) if s["out"] == "sink" else (x + slide, y)
            tags.append(f"\\move({x},{y},{x1},{y1},{length_ms - dout_ms},{length_ms})")
        pop = round(POP_FROM * 100)
        if s["in"] == "pop" and din_ms:
            tags.append(f"\\fscx{pop}\\fscy{pop}\\t(0,{din_ms},\\fscx100\\fscy100)")
        if s["out"] == "shrink" and dout_ms:
            tags.append(f"\\t({length_ms - dout_ms},{length_ms},\\fscx{pop}\\fscy{pop})")
        if s["in"] == "type":
            count = count_chars(body)
            total = typing_seconds(count, start, end, s["seconds"])
            tags.append("\\2a&HFF&")
            body = _typewriter(body, round(total * 100))
        del head, text
        lines[n] = ",".join(parts[:9]) + ",{" + "".join(tags) + "}" + body
    return "\n".join(lines)

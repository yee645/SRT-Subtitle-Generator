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
* E-13d2：每一句可以有自己的入場、出場（字幕的 `anim_in`／`anim_out`，沒寫＝跟著整份；"none"＝這句不要），
  長度照整份的。燒錄時 Dialogue 照順序對到字幕（`cues_to_ass` 一句一行）。

* E-13d3b：一次改好幾句（`with_range`：第 first～last 句的入場、出場一起改，KEEP＝那一邊不改）。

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


def effective(style: Mapping | None, cue: Mapping | None = None) -> dict:
    """E-13d2：這一句實際用的設定：字幕自己有寫就用它的，沒寫跟著整份（長度一律照整份）。"""
    s = settings(style)
    if cue:
        if cue.get("anim_in") in IN_KINDS:
            s["in"] = cue["anim_in"]
        if cue.get("anim_out") in OUT_KINDS:
            s["out"] = cue["anim_out"]
    return s


def is_on(style: Mapping | None, cue: Mapping | None = None) -> bool:
    """有沒有動畫要做（給了 cue 就看那一句；逐字動態字幕開著時不做）。"""
    if str((style or {}).get("dynamic_mode") or "off") != "off":
        return False
    s = effective(style, cue)
    return s["in"] != "none" or s["out"] != "none"


def has_own(cue: Mapping | None) -> bool:
    """E-13d2：這一句有沒有自己的動畫設定（時間軸、屬性面板用）。"""
    return bool(cue) and (cue.get("anim_in") in IN_KINDS or cue.get("anim_out") in OUT_KINDS)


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


def frame(style: Mapping | None, start: float, end: float, t: float, count: int = 0,
          cue: Mapping | None = None) -> dict:
    """
    預覽：t 秒時這一句長什麼樣 {"opacity", "dx", "dy", "scale", "shown"}。dx、dy 是畫面寬、高的幾成
    （往右、往下是正的）；shown 是打字機打出幾個字（count 是整句幾個字；不是打字機就是 count）。
    """
    out = {"opacity": 1.0, "dx": 0.0, "dy": 0.0, "scale": 1.0, "shown": int(count)}
    if not is_on(style, cue):
        return out
    s = effective(style, cue)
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


typewriter = _typewriter  # E-13f1a：文字軌也用同一套打字機


def count_chars(text: str) -> int:
    """打字機算幾個字（不含 {…} 標籤與換行）。"""
    plain = re.sub(r"\{[^}]*\}", "", text).replace("\\N", "").replace("\\n", "").replace("\n", "")
    return len(plain)


def animate_ass(ass: str, style: Mapping | None, cues=None) -> str:
    """
    在 `cues_to_ass` 寫好的 ASS 每一行 Dialogue 加動畫標籤；沒有動畫（或逐字動態字幕開著）原樣回傳。
    cues（E-13d2）：寫這份 ASS 用的字幕，每一句自己的動畫照順序對到 Dialogue；行數對不上就只用整份的。
    """
    if str((style or {}).get("dynamic_mode") or "off") != "off":
        return ass
    cues = list(cues) if cues is not None else []
    count_lines = sum(1 for line in ass.split("\n") if line.startswith("Dialogue:"))
    if len(cues) != count_lines:
        cues = []
    if not is_on(style) and not any(is_on(style, c) for c in cues):
        return ass
    info = _header(ass)
    x, y = anchor(info)
    rise, slide = round(info["h"] * RISE), round(info["w"] * SLIDE)
    lines = ass.split("\n")
    index = -1
    for n, line in enumerate(lines):
        if not line.startswith("Dialogue:"):
            continue
        index += 1
        s = effective(style, cues[index] if cues else None)
        if s["in"] == "none" and s["out"] == "none":
            continue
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
        lines[n] = ",".join(parts[:9]) + ",{" + "".join(tags) + "}" + body
    return "\n".join(lines)


KEEP = "keep"  # E-13d3b：with_range 那一邊不改


def with_range(cues, first: int, last: int, kind_in=KEEP, kind_out=KEEP) -> tuple:
    """
    E-13d3b：第 first～last 句（從 0 算、含頭尾）的動畫一起改：kind_in／kind_out 是 KEEP（不改）、
    None（跟著整份，拿掉那句自己的）、"none"（這幾句不要）或 IN_KINDS／OUT_KINDS 的一種。
    回傳 (真的有變的句子編號, 改之前, 改之後)；原本的 cues 不動。範圍或種類不對拋 ValueError。
    """
    count = len(cues)
    for value in (first, last):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("句子編號要是整數")
    if not 0 <= first <= last < count:
        raise ValueError(f"句子範圍要在第 1～{count} 句之內，而且開始不能比結束後面")
    if kind_in != KEEP and kind_in is not None and kind_in not in IN_KINDS:
        raise ValueError(f"不認得的入場動畫：{kind_in!r}")
    if kind_out != KEEP and kind_out is not None and kind_out not in OUT_KINDS:
        raise ValueError(f"不認得的出場動畫：{kind_out!r}")
    indices, before, after = [], [], []
    for index in range(first, last + 1):
        old = dict(cues[index])
        new = dict(old)
        for key, kind in (("anim_in", kind_in), ("anim_out", kind_out)):
            if kind == KEEP:
                continue
            if kind is None:
                new.pop(key, None)
            else:
                new[key] = kind
        if new != old:
            indices.append(index)
            before.append(old)
            after.append(new)
    return indices, before, after

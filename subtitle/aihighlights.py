# -*- coding: utf-8 -*-
"""
AI 精華片段建議（剪輯器 E-14c5）：AI 讀字幕，挑出適合剪成短片的精華段落（有梗、重點、金句）→
**一條一條列出來，使用者勾了才加進切片籃**（之後照切片籃原本的流程一次輸出好幾支，直式也行）。不直接輸出。

送出去的（寧可漏翻、不可誤送）：只有字幕的**文字**（每句一行、編號是這一批裡的第幾句），**不送時間**——AI 回
「第幾句到第幾句」，時間在這台電腦上照那幾句換算。一次最多 MAX_BATCH 句、每句截到 MAX_CUE_CHARS 個字。
功能代號是「剪輯建議」。

AI 回 JSON：{"clips": [{"from": 編號, "to": 編號, "title": "短標題", "why": "為什麼精彩"}]}。讀回來的都檢查過：
編號在這一批、from ≤ to、長度在 MIN_SECONDS～MAX_SECONDS 秒、跟前面的重疊不收、一批最多 MAX_PER_BATCH 段、
標題與原因截短（沒有標題用「精華N」）。零 GUI 依賴、不 import config。
"""
from subtitle import aicuts
from subtitle.aifind import json_object

FEATURE = "edit"
MAX_BATCH = 150
MIN_SECONDS = 5.0
MAX_SECONDS = 90.0
MAX_PER_BATCH = 3
MAX_TITLE_CHARS = 20
MAX_WHY_CHARS = 40
SYSTEM = (
    "你是短影音剪輯助手。使用者給你一支影片的字幕，一行一句、前面有編號。請挑出最多 3 段最適合單獨剪成短片的精華："
    "有梗、有金句、重點講得最清楚、能獨立看懂的段落，每段大約 15 到 60 秒（連續的幾句）。"
    "只根據字幕裡有的內容，沒有適合的就少給。每段寫從第幾句到第幾句、一個很短的標題、為什麼精彩。"
    "只回一個 JSON 物件，不要其他文字："
    '{"clips": [{"from": 編號, "to": 編號, "title": "短標題", "why": "為什麼精彩"}]}'
)


class HighlightReplyError(ValueError):
    """AI 回的東西讀不懂。"""


def batches(cues, size=None):
    """[(第一句是整份的第幾句, [送出去的文字...]), ...]：送法跟建議剪點一樣（換行換成空白、截斷、不送時間）。"""
    return aicuts.batches(cues, size or MAX_BATCH)


def build_prompt(texts):
    """(system, user)：每句一行「編號. 文字」（沒有時間）。"""
    return SYSTEM, "\n".join(f"{n}. {text}" for n, text in enumerate(texts, 1))


def what_is_sent(count):
    return f"{count} 句字幕的文字（不送時間、檔名，也不送影音檔）"


def _short(text, limit):
    return " ".join(text.split())[:limit] if isinstance(text, str) else ""


def parse_reply(text, start, cues, count=MAX_BATCH, taken=()):
    """
    一批的回覆 → 建議 [{"first", "last", "start": 秒, "end": 秒, "title", "why"}]（照時間排）。
    taken＝前面幾批已經收的 (開始, 結束)，重疊的不收。讀不到 JSON 或沒有 clips 清單拋 HighlightReplyError。
    """
    data = json_object(text, HighlightReplyError("AI 的回覆裡找不到精華片段"))
    raw = data.get("clips")
    if not isinstance(raw, list):
        raise HighlightReplyError("AI 的回覆格式不對（沒有 clips 清單）")
    size = max(0, min(count, len(cues) - start))
    spans = [tuple(t) for t in taken]
    out = []
    for item in raw:
        if len(out) >= MAX_PER_BATCH:
            break
        if not isinstance(item, dict):
            continue
        try:
            a, b = int(item.get("from")), int(item.get("to"))
        except (TypeError, ValueError):
            continue
        if not 1 <= a <= b <= size:
            continue
        first, last = start + a - 1, start + b - 1
        s, e = round(float(cues[first]["start"]), 3), round(float(cues[last]["end"]), 3)
        if not MIN_SECONDS <= e - s <= MAX_SECONDS or any(s < te and e > ts for ts, te in spans):
            continue
        spans.append((s, e))
        title = _short(item.get("title"), MAX_TITLE_CHARS)
        out.append({"first": first, "last": last, "start": s, "end": e, "title": title,
                    "why": _short(item.get("why"), MAX_WHY_CHARS)})
    return sorted(out, key=lambda c: c["start"])


def describe(clip):
    """清單上一條的寫法：「標題（12.0～40.5 秒，28 秒）：原因」。"""
    why = f"：{clip['why']}" if clip["why"] else ""
    name = clip["title"] or "精華"
    return f"{name}（{clip['start']:.1f}～{clip['end']:.1f} 秒，{clip['end'] - clip['start']:.0f} 秒）{why}"


def ranges(picked):
    """勾了的建議 → 切片籃要的 [(開始, 結束, 名字)]（沒有標題用「精華N」）。"""
    return [(c["start"], c["end"], c["title"] or f"精華{n}") for n, c in enumerate(picked, 1)]

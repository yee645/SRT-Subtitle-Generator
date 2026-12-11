# -*- coding: utf-8 -*-
"""
AI 建議剪掉的段落（剪輯器 E-14c4）：AI 讀字幕，找出離題、重複講了一次、口誤講錯又重講的段落 →
**一條一條列出來，使用者勾了才變成手動剪點**（剪點本來就不動原片：可以停用、拖邊、Ctrl+Z）。不直接剪。

送出去的（寧可漏翻、不可誤送）：只有字幕的**文字**（每句一行、編號是這一批裡的第幾句），**不送時間**——AI 回
「第幾句到第幾句」，時間在這台電腦上照那幾句換算。一次最多 MAX_BATCH 句、每句截到 MAX_CUE_CHARS 個字。
功能代號是「剪輯建議」（AI 助手設定裡可以單獨關）。

AI 回 JSON：{"cuts": [{"from": 編號, "to": 編號, "kind": "offtopic|repeat|flub", "why": "..."}]}。讀回來的都檢查過：
編號在這一批、from ≤ to、一段最多 MAX_SPAN 句（AI 不准把一大段都剪掉）、全部加起來不超過這一批的 MAX_SHARE、
跟前面的建議重疊的不收、種類不認得的當「其他」。零 GUI 依賴、不 import config。
"""
from subtitle import cutmarks
from subtitle.aifind import json_object

FEATURE = "edit"
MAX_BATCH = 150
MAX_CUE_CHARS = 100
MAX_SPAN = 12          # 一段建議最多幾句
MAX_SHARE = 0.4        # 一批裡建議剪掉的句數最多占幾成
MAX_WHY_CHARS = 30
KINDS = {"offtopic": "離題", "repeat": "重複", "flub": "口誤重講", "other": "其他"}
SYSTEM = (
    "你是影片剪輯助手。使用者給你一支口說影片的字幕，一行一句、前面有編號。請找出**可以剪掉**的段落："
    "離題（跟主題無關的閒聊）、重複（同一件事講了兩次，剪掉較差的那次）、口誤（講錯了又重講，剪掉講錯的那次）。"
    "只挑有把握的，不要剪掉重點內容；每段寫出從第幾句到第幾句、種類與很短的原因。沒有就回空清單。"
    "只回一個 JSON 物件，不要其他文字："
    '{"cuts": [{"from": 編號, "to": 編號, "kind": "offtopic 或 repeat 或 flub", "why": "很短的原因"}]}'
)


class CutReplyError(ValueError):
    """AI 回的東西讀不懂。"""


def batches(cues, size=MAX_BATCH):
    """[(第一句是整份的第幾句, [送出去的文字...]), ...]。文字：換行換成空白、截斷。"""
    size = max(1, int(size))
    texts = [" ".join(str(c.get("text", "")).split())[:MAX_CUE_CHARS] for c in cues]
    return [(start, texts[start:start + size]) for start in range(0, len(texts), size)]


def build_prompt(texts):
    """(system, user)：每句一行「編號. 文字」（沒有時間）。"""
    return SYSTEM, "\n".join(f"{n}. {text}" for n, text in enumerate(texts, 1))


def what_is_sent(count):
    return f"{count} 句字幕的文字（不送時間、檔名，也不送影音檔）"


def parse_reply(text, start, cues, count=MAX_BATCH):
    """
    一批的回覆 → 建議 [{"first": 整份第幾句, "last": 第幾句, "kind", "label", "why", "start": 秒, "end": 秒}]
    （照時間排）。讀不到 JSON 或沒有 cuts 清單拋 CutReplyError。
    """
    data = json_object(text, CutReplyError("AI 的回覆裡找不到剪點建議"))
    raw = data.get("cuts")
    if not isinstance(raw, list):
        raise CutReplyError("AI 的回覆格式不對（沒有 cuts 清單）")
    size = max(0, min(count, len(cues) - start))
    budget = int(size * MAX_SHARE)
    taken, out = set(), []
    for item in raw:
        if not isinstance(item, dict):
            continue
        try:
            a, b = int(item.get("from")), int(item.get("to"))
        except (TypeError, ValueError):
            continue
        if not 1 <= a <= b <= size or b - a + 1 > MAX_SPAN:
            continue
        rows = set(range(a, b + 1))
        if rows & taken or len(taken) + len(rows) > budget:
            continue
        taken |= rows
        kind = item.get("kind") if item.get("kind") in KINDS else "other"
        why = " ".join(item["why"].split())[:MAX_WHY_CHARS] if isinstance(item.get("why"), str) else ""
        first, last = start + a - 1, start + b - 1
        out.append({"first": first, "last": last, "kind": kind, "label": KINDS[kind], "why": why,
                    "start": round(float(cues[first]["start"]), 3), "end": round(float(cues[last]["end"]), 3)})
    return sorted(out, key=lambda s: s["start"])


def describe(suggestion):
    """清單上一條的寫法：「第 3～5 句（12.0～20.5 秒）離題：講到午餐」。"""
    rows = (f"第 {suggestion['first'] + 1} 句" if suggestion["first"] == suggestion["last"]
            else f"第 {suggestion['first'] + 1}～{suggestion['last'] + 1} 句")
    why = f"：{suggestion['why']}" if suggestion["why"] else ""
    return f"{rows}（{suggestion['start']:.1f}～{suggestion['end']:.1f} 秒）{suggestion['label']}{why}"


def with_cuts(manual, picked, duration=None):
    """把勾了的建議加進手動剪點（照 cutmarks.normalize_manual 整理：重疊的併起來、夾在片長裡）。回傳新清單。"""
    return cutmarks.normalize_manual(list(manual or ()) + [(s["start"], s["end"]) for s in picked], duration)

# -*- coding: utf-8 -*-
"""
AI 字幕校對建議（剪輯器 E-14c1）：語音辨識出來的字幕 → AI 找錯字、同音字、專有名詞寫錯 → **一條一條列出來，
使用者逐條接受或略過**，接受的整批一步復原；常犯的錯可以順手存成「自動修正」規則（之後生成字幕自動改）。

送出去的（寧可漏翻、不可誤送）：只有字幕的**文字**（每句一行，編號是這一批裡的第幾句）。不送時間、檔名、路徑，
也不送影音檔。一次最多 MAX_BATCH 句；太長的句子截到 MAX_CUE_CHARS 個字（截過的那句不收建議，免得把後半截弄丟）。

AI 回 JSON：{"fixes": [{"n": 編號, "text": "改好的整句", "why": "錯字／同音字／專有名詞…"}]}，只列要改的句子。
讀回來的建議都檢查過：編號在範圍內、改完跟原本不一樣、不是空的、長度不會差太多（AI 不准改寫整句）、同一句只留最後一個。
雙行字幕送出時用「 / 」接起來，讀回來換回換行。

零 GUI 依賴、不 import config。
"""
import difflib
import re

from subtitle import cueedit
from subtitle.aifind import json_object

FEATURE = "subtitle"
MAX_BATCH = 60          # 一次送幾句（太多 AI 容易漏或亂編號）
MAX_CUE_CHARS = 200     # 一句最多送幾個字
MAX_WHY_CHARS = 20
LINE_JOIN = " / "       # 雙行字幕送出時的接法
MAX_GROWTH = 0.5        # 改完的長度最多比原本多或少一半（再多就是改寫，不收）
MIN_SLACK = 6           # 很短的句子另外放寬幾個字
MERGE_GAP = 1           # 存成規則時：兩處改動中間只隔這麼幾個字的算同一處（英文字母對調）
SYSTEM = (
    "你是中文字幕的校對助手。使用者給你一份語音辨識產生的字幕，一行一句、前面有編號。"
    "請只找出明顯的錯誤：錯字、同音字或近音字用錯（例如「在」「再」、「的」「得」）、專有名詞（人名、地名、產品名、品牌）寫錯、"
    "辨識錯的詞。不要改語氣、不要潤飾、不要加減標點的風格、不要簡繁轉換、不要翻譯；沒把握就不要改。"
    "「 / 」是字幕換行，請保留在原本的位置。"
    "只回一個 JSON 物件，不要其他文字："
    '{"fixes": [{"n": 編號, "text": "改好的整句", "why": "很短的原因，例如 同音字、錯字、專有名詞"}]}；'
    '沒有要改的就回 {"fixes": []}。'
)


class ProofReplyError(ValueError):
    """AI 回的東西讀不懂。"""


def _send_text(text):
    """一句字幕送出去的樣子：換行換成「 / 」、連續空白縮成一個。"""
    return LINE_JOIN.join(" ".join(line.split()) for line in str(text).split("\n") if line.strip())


def batches(cues, size=MAX_BATCH):
    """把整份字幕切成一批一批：[(這一批第一句是整份的第幾句, [送出去的文字, ...]), ...]。空的句子也佔一個位置。"""
    size = max(1, int(size))
    texts = [_send_text(c.get("text", "")) for c in cues]
    return [(start, texts[start:start + size]) for start in range(0, len(texts), size)]


def build_prompt(texts):
    """(system, user)。texts＝batches 裡的一批（每句已經是送出去的樣子）。太長的截斷。"""
    lines = [f"{n}. {text[:MAX_CUE_CHARS]}" for n, text in enumerate(texts, 1)]
    return SYSTEM, "\n".join(lines)


def what_is_sent(count):
    """送出前給使用者看。"""
    return f"{count} 句字幕的文字（不送時間、檔名，也不送影音檔）"


def _back(text):
    """AI 回的整句 → 字幕文字（「 / 」換回換行，整理過）。"""
    return cueedit.clean_text("\n".join(part.strip() for part in re.split(r"\s+/\s+", str(text))))


def _reasonable(old, new):
    """改得不多：長度差在原本的一半以內（短句另外放寬幾個字）。"""
    return abs(len(new) - len(old)) <= max(len(old) * MAX_GROWTH, MIN_SLACK)


def parse_reply(text, start, cues, count=MAX_BATCH):
    """
    一批的回覆 → 建議 [{"index": 整份的第幾句, "old": 原本的, "new": 改好的, "why": 原因}]（照句子順序）。
    start＝這一批第一句是整份的第幾句、count＝這一批幾句；cues＝整份字幕（拿原本的文字比對）。讀不到 JSON 拋 ProofReplyError；
    JSON 讀得到但沒有能用的建議回傳 []（AI 覺得都對也是這樣）。
    """
    data = json_object(text, ProofReplyError("AI 的回覆裡找不到校對結果"))
    fixes = data.get("fixes")
    if not isinstance(fixes, list):
        raise ProofReplyError("AI 的回覆格式不對（沒有 fixes 清單）")
    end = min(start + count, len(cues))
    found = {}
    for fix in fixes:
        if not isinstance(fix, dict):
            continue
        try:
            n = int(fix.get("n"))
        except (TypeError, ValueError):
            continue
        index = start + n - 1
        if not (n >= 1 and start <= index < end) or not isinstance(fix.get("text"), str):
            continue
        old = cueedit.clean_text(cues[index].get("text", ""))
        if len(_send_text(old)) > MAX_CUE_CHARS:
            continue  # 送出去時截斷了：AI 看到的不是整句
        new = _back(fix["text"])
        if not new or new == old or not _reasonable(old, new):
            continue
        why = fix.get("why") if isinstance(fix.get("why"), str) else ""
        found[index] = {"index": index, "old": old, "new": new, "why": " ".join(why.split())[:MAX_WHY_CHARS]}
    return [found[i] for i in sorted(found)]


def diff(old, new):
    """兩句的差別（給介面標顏色）：[(種類, 字), ...]，種類是 "same"／"del"／"add"。"""
    out = []
    for op, a1, a2, b1, b2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if op == "equal":
            out.append(("same", old[a1:a2]))
            continue
        if a2 > a1:
            out.append(("del", old[a1:a2]))
        if b2 > b1:
            out.append(("add", new[b1:b2]))
    return out


def _word_char(ch):
    return ch.isascii() and ch.isalnum()


def rule_of(old, new):
    """
    這條建議能不能存成自動修正規則：只改了一個地方才行（相隔不到 MERGE_GAP 個字的算同一處），回傳 (尋找, 換成)；
    改了好幾處、或只是加字（沒有要找的字）回傳 None。英數字擴到整個詞（拼錯的字不會只存半個）；
    中文改一個字時前後各帶一個字（「尋找」只有一個字容易誤改別句）。
    """
    ops = [o for o in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes() if o[0] != "equal"]
    if not ops:
        return None
    for prev, nxt in zip(ops, ops[1:]):
        if nxt[1] - prev[2] > MERGE_GAP:
            return None
    a1, a2, b1, b2 = ops[0][1], ops[-1][2], ops[0][3], ops[-1][4]
    if a2 <= a1:
        return None
    while a1 > 0 and b1 > 0 and _word_char(old[a1 - 1]):
        a1, b1 = a1 - 1, b1 - 1
    while a2 < len(old) and b2 < len(new) and _word_char(old[a2]):
        a2, b2 = a2 + 1, b2 + 1
    if a2 - a1 < 2:
        lead = 1 if a1 > 0 else 0
        tail = 1 if a2 < len(old) else 0
        a1, b1 = a1 - lead, b1 - lead
        a2, b2 = a2 + tail, b2 + tail
    find, replace = old[a1:a2], new[b1:b2]
    if "\n" in find or "\n" in replace or len(find) < 2:
        return None
    return find, replace


def apply(cues, picked):
    """
    套用接受的建議。picked＝建議的清單（parse_reply 的格式）。回傳 (新清單, 改了的句子編號)。
    那句現在的文字已經不是建議時的 old（使用者在中間改過）就不套。原本的清單不動。
    """
    out = [dict(c) for c in cues]
    changed = []
    for fix in picked:
        index = fix["index"]
        if not 0 <= index < len(out) or cueedit.clean_text(out[index].get("text", "")) != fix["old"]:
            continue
        out = cueedit.with_text(out, index, fix["new"])
        changed.append(index)
    return out, changed

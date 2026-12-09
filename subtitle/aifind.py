# -*- coding: utf-8 -*-
"""
AI 找素材（剪輯器 E-14b1）：用一句話找素材（「輕快的鋼琴、適合片頭」「玻璃破掉的聲音」）。

作法（送出去的越少越好——「寧可漏翻、不可誤送」）：

1. **只送使用者打的那句話**。素材的標籤也不送：匯入時自動加的標籤是從檔名與來源資料夾名稱拆出來的
   （例如「私人資料夾」），送標籤等於送檔名。檔名、路徑、作者、影音檔本身都不送。
2. AI 回一小段 JSON：搜尋詞（中文、英文同義詞都給，提高對中的機會）、種類（聲音／影片／圖片）、長度（短／中／長）。
3. **在本機**照那些詞替全域與專案素材打分數排序（標籤完全相同最高、名稱裡有次之、標籤裡有一部分再次之），
   種類、長度不合的排後面。AI 回的東西讀不懂就退回一般的關鍵字搜尋（照實講）。

零 GUI 依賴、不 import config。連線與設定在 `subtitle/aiassist.py`。
"""
import json
import re

from subtitle import assetlib, mediabin

FEATURE = "search"
MAX_WORDS = 12
MAX_WORD_CHARS = 24
MAX_QUERY_CHARS = 200
KINDS = ("audio", "video", "image")
LENGTHS = tuple(code for code, _n in assetlib.LENGTHS)
SYSTEM = (
    "你是影音素材庫的搜尋助手。使用者用一句話描述想找的素材，你把它轉成搜尋用的詞。"
    "只回一個 JSON 物件，不要其他文字："
    '{"words": ["詞", ...], "kind": "audio 或 video 或 image 或空字串", "length": "short 或 medium 或 long 或空字串"}。'
    "words 最多 10 個，每個是一個短詞（例如 鋼琴、piano、輕快、upbeat），中文與英文的同義詞都要給；"
    "聲音（音樂、音效）的 kind 是 audio；長度不確定就給空字串。"
)
# 分數
EXACT_TAG, IN_NAME, IN_TAG = 3, 2, 1


class PlanError(ValueError):
    """AI 回的東西讀不懂。"""


def clean_query(query):
    return " ".join(str(query or "").split())[:MAX_QUERY_CHARS]


def build_prompt(query):
    """(system, user)。user 只有那句話（過長截斷）。"""
    return SYSTEM, f"想找的素材：{clean_query(query)}"


def what_is_sent(query):
    """送出前給使用者看：會送什麼——只有那句話。"""
    return f"只有你打的那句話（「{clean_query(query)}」）"


def json_object(text, error=None):
    """回覆裡的第一個 JSON 物件（AI 有時會包 ```json 或多講一句）。找不到拋 error（預設 PlanError）。"""
    text = str(text or "")
    start = text.find("{")
    while start != -1:
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        value = json.loads(text[start:i + 1])
                    except ValueError:
                        break
                    if isinstance(value, dict):
                        return value
                    break
        start = text.find("{", start + 1)
    raise error or PlanError("AI 的回覆裡找不到搜尋詞")


def parse_plan(text):
    """AI 的回覆 → {"words": [...], "kind": "", "length": ""}。讀不懂拋 PlanError。"""
    data = json_object(text)
    raw = data.get("words")
    if not isinstance(raw, list):
        raise PlanError("AI 的回覆裡沒有搜尋詞")
    words = []
    for word in raw:
        if not isinstance(word, str):
            continue
        word = " ".join(word.split())[:MAX_WORD_CHARS].lower()
        if word and word not in words:
            words.append(word)
    if not words:
        raise PlanError("AI 沒有給搜尋詞")
    kind = data.get("kind") if data.get("kind") in KINDS else ""
    length = data.get("length") if data.get("length") in LENGTHS else ""
    return {"words": words[:MAX_WORDS], "kind": kind, "length": length}


def fallback_plan(query):
    """沒開 AI 或 AI 失敗：照一般搜尋把那句話拆成詞。"""
    return {"words": assetlib.query_words(query)[:MAX_WORDS], "kind": "", "length": ""}


def _score_texts(name, tags, words):
    name = name.lower()
    tags = [t.lower() for t in tags]
    score = 0
    for word in words:
        if word in tags:
            score += EXACT_TAG
        elif word in name:
            score += IN_NAME
        elif any(word in tag for tag in tags):
            score += IN_TAG
    return score


def _kind_of(item_kind):
    return "audio" if item_kind in ("audio", "music", "sfx") else item_kind


def rank(items, plan):
    """
    全域素材照 plan 排序：分數高的在前；種類或長度不合的排在合的後面；同分照星號、最近用過、新加的。
    沒有任何一個詞對得上的不列。回傳 [(分數, 素材複本)]。
    """
    ordered = assetlib.search(items)  # 先照平常的順序（星號、最近用過、新加的），排序穩定所以同分照這個順序
    out = []
    for item in ordered:
        score = _score_texts(item.get("name", ""), item.get("tags", ()), plan["words"])
        if score <= 0:
            continue
        fits = ((not plan["kind"] or _kind_of(item.get("kind", "")) == plan["kind"])
                and (not plan["length"] or assetlib.length_of(item.get("seconds")) == plan["length"]))
        out.append((score, fits, item))
    out.sort(key=lambda row: (not row[1], -row[0]))
    return [(score, item) for score, _fits, item in out]


def rank_paths(paths, plan, kind_of=mediabin.kind_of):
    """專案素材（只有路徑）：照檔名打分數。回傳 [(分數, 路徑)]。"""
    out = []
    for path in paths:
        name = re.split(r"[\\/]", path)[-1]
        score = _score_texts(name, assetlib.name_words(name), plan["words"])
        if score <= 0:
            continue
        fits = not plan["kind"] or _kind_of(kind_of(path)) == plan["kind"]
        out.append((score, fits, path))
    out.sort(key=lambda row: (not row[1], -row[0]))
    return [(score, path) for score, _fits, path in out]


def describe(plan, count):
    """結果那一行：AI 把那句話轉成什麼、找到幾個。"""
    extra = []
    if plan["kind"]:
        extra.append({"audio": "聲音", "video": "影片", "image": "圖片"}[plan["kind"]])
    if plan["length"]:
        extra.append(dict(assetlib.LENGTHS)[plan["length"]])
    tail = f"（{'、'.join(extra)}優先）" if extra else ""
    return f"AI 找：{'、'.join(plan['words'])}{tail}——{count} 個" if count else \
        f"AI 找：{'、'.join(plan['words'])}{tail}——沒有找到，換個說法或匯入更多素材"

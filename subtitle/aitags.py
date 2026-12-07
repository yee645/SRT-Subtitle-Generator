# -*- coding: utf-8 -*-
"""
AI 建議標籤（剪輯器 E-14b2）：選幾個全域素材 → 右鍵〔AI 建議標籤…〕→ AI 照名稱、種類、長度建議標籤（氣氛、用途、
樂器、場景…）→ **列出來讓使用者勾，按了才加**。

送出去的（寧可漏翻、不可誤送）：每個素材的**名稱**（檔名去掉副檔名）、種類（聲音／影片／圖片）、長度（秒，取整數）。
不送路徑、資料夾、作者、現有標籤，也不送影音檔本身。一次最多 MAX_BATCH 個。

AI 回 JSON：{"1": ["標籤", ...], "2": [...]}。讀回來的標籤整理過（去空白、去重、有長度與個數上限、
跟素材現有的標籤重複的不列——大小寫不同算同一個）。零 GUI 依賴、不 import config。
"""
from subtitle import assetlib
from subtitle.aifind import json_object

FEATURE = "tags"
MAX_BATCH = 30
MAX_TAGS = 6
MAX_TAG_CHARS = 12
MAX_NAME_CHARS = 80
KIND_NAMES = {"audio": "聲音", "video": "影片", "image": "圖片"}
SYSTEM = (
    "你是影音素材庫的標籤助手。使用者給你幾個素材的名稱、種類、長度，請替每個素材建議 3 到 6 個中文標籤，"
    "描述氣氛（輕快、溫馨、緊張…）、用途（片頭、轉場、背景…）、內容（鋼琴、雨聲、城市…）。"
    "不要把名稱原樣抄成標籤，不確定就少給。只回一個 JSON 物件，不要其他文字："
    '{"1": ["標籤", ...], "2": ["標籤", ...]}，編號照使用者給的。'
)


class TagReplyError(ValueError):
    """AI 回的東西讀不懂。"""


def entry_of(item):
    """一個素材要送的資料：只有名稱、種類、長度。"""
    seconds = item.get("seconds")
    return {"name": str(item.get("name", ""))[:MAX_NAME_CHARS], "kind": item.get("kind", ""),
            "seconds": int(round(seconds)) if isinstance(seconds, (int, float)) else None}


def build_prompt(entries):
    """(system, user)。entries 是 entry_of 的結果（最多 MAX_BATCH 個）。"""
    lines = []
    for n, entry in enumerate(entries[:MAX_BATCH], 1):
        parts = [f"名稱：{' '.join(entry['name'].split())}", f"種類：{KIND_NAMES.get(entry['kind'], '其他')}"]
        if entry["seconds"] is not None:
            parts.append(f"長度：{entry['seconds']} 秒")
        lines.append(f"{n}. " + "｜".join(parts))
    return SYSTEM, "\n".join(lines)


def what_is_sent(count):
    """送出前給使用者看。"""
    return f"{count} 個素材的名稱（檔名去掉副檔名）、種類、長度"


def clean_tags(raw):
    """一串標籤整理過：字串才算、去空白、太長截斷、去重（大小寫不同算同一個）、最多 MAX_TAGS 個。"""
    out, seen = [], set()
    for tag in raw if isinstance(raw, list) else []:
        if not isinstance(tag, str):
            continue
        tag = " ".join(tag.replace("#", " ").split())[:MAX_TAG_CHARS]
        if tag and tag.lower() not in seen:
            seen.add(tag.lower())
            out.append(tag)
    return out[:MAX_TAGS]


def parse_reply(text, count):
    """AI 的回覆 → 跟 entries 一樣長的 [[標籤, ...], ...]（沒給的是空的）。一個都沒有就拋 TagReplyError。"""
    data = json_object(text, TagReplyError("AI 的回覆裡找不到標籤"))
    out = [clean_tags(data.get(str(n))) for n in range(1, count + 1)]
    if not any(out):
        raise TagReplyError("AI 沒有給任何標籤")
    return out


def suggestions(items, replies):
    """每個素材的建議：拿掉它已經有的標籤（大小寫不同算同一個）。回傳 [(素材 id, [新標籤...])]，沒有新的也列（空的）。"""
    out = []
    for item, tags in zip(items, replies):
        have = {t.lower() for t in item.get("tags", ())}
        out.append((item["id"], [t for t in tags if t.lower() not in have]))
    return out


def apply(items, picked):
    """picked＝{素材 id: [要加的標籤]}。回傳 (新清單, 有沒有改)。"""
    changed = False
    for item_id, tags in picked.items():
        if tags:
            items, did = assetlib.edit_tags(items, [item_id], add=tags)
            changed = changed or did
    return items, changed

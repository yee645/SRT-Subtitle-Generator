# -*- coding: utf-8 -*-
"""
AI 產生發佈資訊（剪輯器 E-14c3）：照字幕內容建議標題（三個挑一個）、說明、章節、標籤與 hashtag，
**列出來讓使用者改、自己複製**；章節可以存成審片標記。產出一律過現有的發佈健檢（`publishcheck`）與章節健檢
（`chaptercheck`），不合 YouTube 規則的先修好或照實講。

送出去的（寧可漏翻、不可誤送）：只有字幕的**文字**。字幕先照順序併成一段一段（最多 MAX_BLOCKS 段，每段截到
MAX_BLOCK_CHARS 個字），每段一個編號；**不送時間**——AI 回「第幾段開始一章」，時間在這台電腦上照那一段的第一句換算。
不送檔名、路徑、影音檔。功能代號跟校對一樣是「字幕輔助」（送的東西一樣只有字幕文字）。

AI 回 JSON：{"titles": [...], "description": "...", "chapters": [{"n": 段, "title": "..."}], "tags": [...],
"hashtags": [...]}。讀回來的都整理過：標題最多 3 個、每個不超過 100 字；說明不超過 5,000 位元組（中文一字 3 位元組）；
章節照段換成時間、首章 0:00、太短的併掉（`chaptercheck.fix_chapters`），不到 3 章就不給；標籤去重、總長不超過 500 字；
hashtag 最多 5 個、補上 #、拿掉空白。零 GUI 依賴、不 import config。
"""
import math

from subtitle import chaptercheck, publishcheck
from subtitle.aifind import json_object

FEATURE = "subtitle"
MAX_BLOCKS = 200
MAX_BLOCK_CHARS = 160
MAX_TITLES = 3
MAX_CHAPTER_TITLE = 40
MAX_TAG_CHARS = 30
MAX_HASHTAGS = 5
SYSTEM = (
    "你是 YouTube 影片的發佈助手。使用者給你影片的逐字稿（字幕），依序分成好幾段、前面有段落編號。"
    "請用逐字稿的語言（中文就用繁體中文）寫："
    "三個不同風格的標題（每個不超過 60 字，不要誇大、不要釣魚）；一段影片說明（3 到 6 句，講這支影片在講什麼、適合誰看，"
    "不要放時間戳、不要放 hashtag）；章節（照內容的轉折分 3 到 10 章，每章給開始的段落編號與短標題，第一章從第 1 段開始）；"
    "8 到 12 個搜尋用的標籤；3 個 hashtag。只根據逐字稿裡有的內容，不要編造。"
    "只回一個 JSON 物件，不要其他文字："
    '{"titles": ["...", "...", "..."], "description": "...", "chapters": [{"n": 段落編號, "title": "..."}], '
    '"tags": ["..."], "hashtags": ["#..."]}'
)


class PublishReplyError(ValueError):
    """AI 回的東西讀不懂。"""


def blocks(cues, max_blocks=MAX_BLOCKS):
    """
    字幕照順序併成段：[{"start": 第一句的開始秒數, "text": 送出去的文字}]。句子比 max_blocks 多時幾句併一段
    （每段一樣多句），文字截到 MAX_BLOCK_CHARS。空的句子跳過。
    """
    cues = [c for c in cues if str(c.get("text", "")).strip()]
    if not cues:
        return []
    size = max(1, math.ceil(len(cues) / max(1, int(max_blocks))))
    out = []
    for i in range(0, len(cues), size):
        group = cues[i:i + size]
        text = " ".join(" ".join(str(c["text"]).split()) for c in group)
        out.append({"start": float(group[0].get("start", 0.0)), "text": text[:MAX_BLOCK_CHARS]})
    return out


def build_prompt(parts):
    """(system, user)。parts＝blocks 的結果：每段一行「編號. 文字」（沒有時間）。"""
    return SYSTEM, "\n".join(f"{n}. {p['text']}" for n, p in enumerate(parts, 1))


def what_is_sent(count):
    """送出前給使用者看。"""
    return f"{count} 句字幕的文字（不送時間、檔名，也不送影音檔）"


def _one_line(text, limit):
    return " ".join(str(text).split())[:limit] if isinstance(text, str) else ""


def _cut_bytes(text, limit):
    """截到 limit 個 UTF-8 位元組以內（不切半個字）。"""
    data = text.encode("utf-8")
    if len(data) <= limit:
        return text
    return data[:limit].decode("utf-8", errors="ignore").rstrip()


def _clean_tags(raw, budget):
    out, seen, used = [], set(), 0
    for tag in raw if isinstance(raw, list) else []:
        tag = _one_line(tag, MAX_TAG_CHARS).lstrip("#").strip()
        if not tag or tag.lower() in seen:
            continue
        cost = len(tag) + (2 if " " in tag else 0) + (1 if out else 0)  # 有空白的標籤 YouTube 會加引號；逗號也算
        if used + cost > budget:
            break
        seen.add(tag.lower())
        used += cost
        out.append(tag)
    return out


def _clean_hashtags(raw):
    out, seen = [], set()
    for tag in raw if isinstance(raw, list) else []:
        if not isinstance(tag, str):
            continue
        word = "".join(tag.replace("#", " ").split())
        if word and word.lower() not in seen:
            seen.add(word.lower())
            out.append("#" + word)
    return out[:MAX_HASHTAGS]


def _chapters(raw, parts, duration):
    """AI 給的 [{n, title}] → 修好的章節 [{"start", "title"}]；修完不到 3 章回傳 []。"""
    chapters = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        try:
            n = int(item.get("n"))
        except (TypeError, ValueError):
            continue
        title = _one_line(item.get("title"), MAX_CHAPTER_TITLE)
        if 1 <= n <= len(parts) and title:
            chapters.append({"start": float(int(parts[n - 1]["start"])), "title": title})
    if not chapters:
        return []
    chapters.sort(key=lambda c: c["start"])
    fixed, _changes = chaptercheck.fix_chapters(chapters, duration)  # 第一章改成 0:00、太短的併掉
    result = chaptercheck.validate_chapters(fixed, duration)
    return fixed if result["ok"] else []


def parse_reply(text, parts, duration=None):
    """
    回覆 → {"titles", "description", "chapters", "tags", "hashtags"}（都整理過）。讀不到 JSON 拋 PublishReplyError；
    標題、說明都沒有也拋（AI 沒照格式回）。
    """
    data = json_object(text, PublishReplyError("AI 的回覆裡找不到發佈資訊"))
    limits = publishcheck.DEFAULT_PUBLISHCHECK
    titles = []
    for title in data.get("titles") if isinstance(data.get("titles"), list) else []:
        title = _one_line(title, limits["title_limit"])
        if title and title not in titles:
            titles.append(title)
    titles = titles[:MAX_TITLES]
    description = data.get("description") if isinstance(data.get("description"), str) else ""
    description = "\n".join(line.strip() for line in description.strip().splitlines())
    if not titles and not description:
        raise PublishReplyError("AI 沒有給標題或說明")
    return {"titles": titles, "description": description,
            "chapters": _chapters(data.get("chapters"), parts, duration),
            "tags": _clean_tags(data.get("tags"), limits["tag_char_limit"]),
            "hashtags": _clean_hashtags(data.get("hashtags"))}


def full_description(result):
    """
    要貼進 YouTube 說明欄的整段：說明、空一行、章節、空一行、hashtag（沒有的那一塊就不放）。
    超過 5,000 位元組時先截說明本身，章節與 hashtag 照樣完整（章節缺一行整批會失效）。
    """
    tail = []
    if result.get("chapters"):
        tail.append(chaptercheck.format_chapters_text(result["chapters"]))
    if result.get("hashtags"):
        tail.append(" ".join(result["hashtags"]))
    tail_text = "\n\n".join(tail)
    room = publishcheck.DEFAULT_PUBLISHCHECK["description_byte_limit"] - len(tail_text.encode("utf-8")) - 2
    body = _cut_bytes(result.get("description", ""), max(room, 0))
    return "\n\n".join(part for part in (body, tail_text) if part)


def check(title, description, tags):
    """套現有的發佈健檢（標題、說明欄位元組、hashtag、標籤預算）：回傳不合規則（✘）的那幾條，一條一句。"""
    report = publishcheck.analyze_publish(title, description, ", ".join(tags))
    return [f"{f['title']}：{f['detail']}" for f in report["findings"] if f["level"] == publishcheck.LEVEL_BAD]


def chapter_markers(chapters):
    """章節 → 審片標記（{"t", "note"}；E-10c 的格式），給〔章節存成審片標記〕。"""
    return [{"t": float(c["start"]), "note": c["title"]} for c in chapters]

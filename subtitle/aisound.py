# -*- coding: utf-8 -*-
"""
AI 照字幕推薦配樂與音效（剪輯器 E-14b3）：AI 讀字幕，建議整支用什麼樣的配樂、哪幾句該配什麼音效
（講到「叮咚」配提示音、講到「鼓掌」配掌聲、笑點配笑聲…）→ **在這台電腦上**照建議的搜尋詞到素材庫
（全域、內建）找最對得上的聲音 → 一條一條列出來，**使用者勾了才放上音樂軌**（音效放在那一句開始的時間）。

送出去的（寧可漏翻、不可誤送）：只有字幕的**文字**（每句一行、編號是這一批裡的第幾句），**不送時間**、
不送素材庫的檔名與標籤、不送影音檔。AI 回的是「第幾句、什麼樣的聲音（搜尋詞）」，時間與素材都在本機對。
一次最多 MAX_BATCH 句（跟建議剪點同一套送法）。功能代號是「剪輯建議」。

AI 回 JSON：{"music": {"words": ["詞", ...], "why": "原因"}, "sfx": [{"n": 編號, "words": [...], "why": "原因"}]}。
讀回來的都檢查過：編號在這一批、一句最多一個音效、一批最多 MAX_SFX_PER_BATCH 個、搜尋詞整理過（同 aifind）。
找素材用 `aifind.rank`：配樂偏好長的、音效偏好短的；只挑聲音。零 GUI 依賴、不 import config。
"""
from subtitle import aicuts, aifind
from subtitle.aifind import json_object

FEATURE = "edit"
MAX_BATCH = 150
MAX_SFX_PER_BATCH = 8
MAX_WHY_CHARS = 30
SYSTEM = (
    "你是影片配樂與音效助手。使用者給你一支影片的字幕，一行一句、前面有編號。請建議："
    "一、整支影片適合的配樂（給搜尋詞：氣氛、曲風、樂器，中文與英文同義詞都給）；"
    "二、最多 8 句適合加音效的地方（講到某個聲音、動作、驚訝、笑點、轉折），每句給音效的搜尋詞（例如 叮咚、ding、掌聲、applause）。"
    "只根據字幕裡有的內容，不確定就少給。只回一個 JSON 物件，不要其他文字："
    '{"music": {"words": ["詞", ...], "why": "原因"}, "sfx": [{"n": 編號, "words": ["詞", ...], "why": "原因"}]}'
)


class SoundReplyError(ValueError):
    """AI 回的東西讀不懂。"""


def batches(cues, size=None):
    """[(第一句是整份的第幾句, [送出去的文字...]), ...]：送法跟建議剪點一樣（換行換成空白、截斷、不送時間）。"""
    return aicuts.batches(cues, size or MAX_BATCH)


def build_prompt(texts):
    """(system, user)：每句一行「編號. 文字」（沒有時間）。"""
    return SYSTEM, "\n".join(f"{n}. {text}" for n, text in enumerate(texts, 1))


def what_is_sent(count):
    return f"{count} 句字幕的文字（不送時間、檔名、素材庫的內容，也不送影音檔）"


def _short(text, limit):
    return " ".join(text.split())[:limit] if isinstance(text, str) else ""


def _words(raw):
    """搜尋詞整理過（同 aifind.parse_plan）：字串才算、去空白、小寫、去重、有長度與個數上限。"""
    out = []
    for word in raw if isinstance(raw, list) else []:
        if not isinstance(word, str):
            continue
        word = " ".join(word.split())[:aifind.MAX_WORD_CHARS].lower()
        if word and word not in out:
            out.append(word)
    return out[:aifind.MAX_WORDS]


def parse_reply(text, start, cues, count=MAX_BATCH):
    """
    一批的回覆 → {"music": {"words", "why"} 或 None, "sfx": [{"index": 整份第幾句, "at": 秒, "words", "why"}]}
    （音效照時間排）。讀不到 JSON、music 與 sfx 都沒有拋 SoundReplyError。
    """
    data = json_object(text, SoundReplyError("AI 的回覆裡找不到配樂或音效建議"))
    music_raw, sfx_raw = data.get("music"), data.get("sfx")
    if not isinstance(music_raw, dict) and not isinstance(sfx_raw, list):
        raise SoundReplyError("AI 的回覆格式不對（沒有 music 或 sfx）")
    music = None
    if isinstance(music_raw, dict):
        words = _words(music_raw.get("words"))
        if words:
            music = {"words": words, "why": _short(music_raw.get("why"), MAX_WHY_CHARS)}
    size = max(0, min(count, len(cues) - start))
    sfx, used = [], set()
    for item in sfx_raw if isinstance(sfx_raw, list) else []:
        if len(sfx) >= MAX_SFX_PER_BATCH:
            break
        if not isinstance(item, dict) or isinstance(item.get("n"), bool):
            continue
        try:
            n = int(item.get("n"))
        except (TypeError, ValueError):
            continue
        words = _words(item.get("words"))
        if not 1 <= n <= size or n in used or not words:
            continue
        used.add(n)
        index = start + n - 1
        sfx.append({"index": index, "at": round(float(cues[index]["start"]), 3), "words": words,
                    "why": _short(item.get("why"), MAX_WHY_CHARS)})
    return {"music": music, "sfx": sorted(sfx, key=lambda s: s["at"])}


def merge(parts):
    """好幾批的結果合成一份：配樂用第一個有的，音效全部照時間排。"""
    music = next((p["music"] for p in parts if p["music"]), None)
    sfx = sorted((s for p in parts for s in p["sfx"]), key=lambda s: s["at"])
    return {"music": music, "sfx": sfx}


def best_match(items, words, length=""):
    """
    素材庫（每一項要帶 "path"）裡最對得上的**聲音**：aifind.rank 照搜尋詞打分數，length 對的排前面
    （配樂 "long"、音效 "short"）。都對不上回傳 None。
    """
    plan = {"words": list(words), "kind": "audio", "length": length}
    for _score, item in aifind.rank(items, plan):
        if aifind._kind_of(item.get("kind", "")) == "audio" and item.get("path"):
            return item
    return None


def suggestions(result, items):
    """
    合好的結果 → 清單上的每一條 [{"kind": "music"／"sfx", "at": 秒, "index": 第幾句（配樂是 None）,
    "words", "why", "path": 找到的聲音（沒有是 ""）, "name": 素材名稱}]：配樂在最前面（放在 0 秒）。
    """
    rows = []
    if result["music"]:
        found = best_match(items, result["music"]["words"], "long")
        rows.append({"kind": "music", "at": 0.0, "index": None, "words": result["music"]["words"],
                     "why": result["music"]["why"], "path": found["path"] if found else "",
                     "name": found.get("name", "") if found else ""})
    for s in result["sfx"]:
        found = best_match(items, s["words"], "short")
        rows.append({"kind": "sfx", "at": s["at"], "index": s["index"], "words": s["words"], "why": s["why"],
                     "path": found["path"] if found else "", "name": found.get("name", "") if found else ""})
    return rows


def describe(row):
    """清單上一條的寫法：「音效・第 3 句（12.5 秒）：叮咚、ding → 提示音（原因）」；找不到寫「素材庫裡沒有對得上的」。"""
    where = "配樂・整支（從頭開始）" if row["kind"] == "music" else f"音效・第 {row['index'] + 1} 句（{row['at']:.1f} 秒）"
    target = f"→ {row['name']}" if row["path"] else "→ 素材庫裡沒有對得上的"
    why = f"（{row['why']}）" if row["why"] else ""
    return f"{where}：{'、'.join(row['words'][:4])} {target}{why}"


def placements(picked):
    """勾了的建議（有找到聲音的）→ 要放上音樂軌的 [(路徑, 開始秒數)]，照時間排。"""
    return sorted(((r["path"], r["at"]) for r in picked if r["path"]), key=lambda x: x[1])

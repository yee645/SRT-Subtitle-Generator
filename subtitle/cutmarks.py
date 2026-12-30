# -*- coding: utf-8 -*-
"""
剪點可視化（3.0 第 5 項第一階段）：把三種自動剪輯「會剪掉哪幾段」算成時間區間，
讓時間軸畫出來——剪之前先看得到，不再盲剪。零 GUI 依賴。

三個來源都照**真正剪片時用的同一份程式**算，畫出來的就是按下去會剪的：

* `jumpcut`（停頓跳剪）：`jumpcut.find_cut_gaps` → `compute_keep_segments`。
* `retakes`（重複片段）：`retakes.find_retakes` 的全部候選 →
  `retakes.retake_keep_segments`（一般版對話框預設全勾）。
* `review`（審片建議）：`review.analyze` → `review.kept_ranges`（建議捨棄的冷
  場、重複拍攝；設定裡開了「一併剪掉口頭禪」就連口頭禪一起）。

每個來源先得到「要保留的片段」，剪點＝保留片段以外的部分（`cut_spans`）；每一段
剪點附上原因（哪一段停頓、跟哪一句重複…），滑鼠停上去看得到。

審片原本要 Whisper 的逐字時間軸；時間軸上已經有字幕，就用字幕的逐字資料（每句
都有才用），沒有時把每一句當成一個「字」——冷場與重複拍攝只看段落的起訖與文字，
結果不受影響；口頭禪只有在字幕帶逐字資料時才分得出是哪個字。

第一階段只負責「看得到」。第二階段加上**使用者的微調**，規則一樣放在這裡：

* 每段剪點有 `key`（來源＋算出來時的起訖）與 `enabled`。使用者停用某一段、或拖了它
  的邊，記成 `overrides[key]`；字幕改了、剪點重算時，`apply_overrides` 把還對得上
  key 的微調套回去——停頓本身沒變的剪點，微調不會因為改了別句字幕就不見。剪點本身
  變了（key 對不上）的微調就放掉：原本那段已經不存在了。
* `drag_mark_edge`：拖剪點的左右邊。不能拖過相鄰的剪點、不出片頭片尾、至少
  `MIN_CUT` 秒；以毫秒為單位（同 `cueedit`）。
* `recount`／`summary`：只算啟用中的剪點；停用幾處、調過幾處另外寫出來。
* `kept_segments`：啟用中的剪點以外＝要保留的片段。

第三階段：**照時間軸上的剪點輸出**。

* `export_plan(剪點, 片長, 字幕)`：要保留的片段＋對齊到剪後時間軸的字幕。
* `remap_time`／`remap_cues`：落在剪點**裡面**的時間對到接縫（剪點開始那一刻在剪後的
  位置）。整句都在剪點裡的字幕拿掉，只被剪到一部分的縮短；逐字時間跟著對齊。
  jumpcut.remap_cues 的剪點只在停頓裡，字幕不會落在剪點中間，所以它沒處理這種情況；
  使用者拖過剪點邊以後就會發生，這裡另外處理，不動 jumpcut 的行為。
* `render`：用跳剪與去重複共用的裁切引擎 `jumpcut.cut_media_segments` 真的剪。
"""

import os

from . import burner, jumpcut, retakes, review, silencecut

JUMPCUT = "jumpcut"
RETAKES = "retakes"
REVIEW = "review"
TALK = "talk"  # E-11c：剪口播＝停頓＋重講＋口頭禪一次算
SOURCES = (TALK, JUMPCUT, RETAKES, REVIEW)
SOURCE_LABELS = {
    TALK: "剪口播",
    JUMPCUT: "停頓跳剪",
    RETAKES: "重複片段",
    REVIEW: "審片建議",
}

# 名稱放不下的說明（介面放在提示裡）
SOURCE_HINTS = {
    TALK: "停頓＋重講＋口頭禪一次標好（不照審片分數整段捨棄）",
}

# E-19b2：聽聲音找停頓（silencecut）。不放進 SOURCES：它不是從字幕算的，要先把整支片的聲音聽過一遍；
# 選單用 MENU_SOURCES（SOURCES 之後加這一種）。
SILENCE = "silence"
SOURCE_LABELS[SILENCE] = "靜音偵測"
SOURCE_HINTS[SILENCE] = ("聽聲音找沒講話的地方：字幕沒寫到的空白、句子中間的停頓也找得到；"
                         "門檻沿用「最短停頓秒數」，第一次要把整支片的聲音聽過一遍")
MENU_SOURCES = SOURCES + (SILENCE,)
SILENCE_PENDING = "正在聽這支片的聲音找停頓…"
# E-23a：剪口播也併入聽聲音找到的停頓（字幕寫不到的句中停頓）；還沒聽完或聽不到時照舊只用字幕
TALK_LISTENING = "正在聽聲音找句中停頓，聽完會再補上"
TALK_NO_AUDIO = "聽不到這支片的聲音，停頓只照字幕的時間找"
TALK_TOO_QUIET = "聲音偵測到的靜音太多（可能是聲音太小），句中停頓先不併進來"

_EPS = 0.001  # 小於 1 毫秒的剪點不算（浮點誤差）
MIN_CUT = 0.05  # 拖剪點的邊時，一段剪點至少多長（秒）


def cut_spans(keep, duration):
    """
    保留片段以外的部分：[(開始, 結束), …]，依時間排序、已合併。
    keep 是剪片函式用的 (開始, 結束) 清單；duration 是片長（0＝以最後一段保留片段為準）。
    """
    spans = []
    cursor = 0.0
    for start, end in sorted((float(s), float(e)) for s, e in keep):
        if start - cursor > _EPS:
            spans.append((cursor, start))
        cursor = max(cursor, end)
    if duration and float(duration) - cursor > _EPS:
        spans.append((cursor, float(duration)))
    return spans


# 剪點沒有蓋到任何具名原因時的說明（審片：段落前後、保留片段緩衝以外的留白）
_FALLBACK_REASON = "段落之間沒講話的空檔"


def _marks(source, spans, reasons):
    """把剪點區間配上原因：reasons 是 [(開始, 結束, 說明)]，跟剪點有重疊的都列進去。"""
    marks = []
    for start, end in spans:
        why = [text for r_start, r_end, text in reasons
               if r_start < end - _EPS and r_end > start + _EPS] or [_FALLBACK_REASON]
        start, end = round(start, 3), round(end, 3)
        marks.append({"source": source, "start": start, "end": end,
                      "reasons": list(dict.fromkeys(why)),
                      "key": f"{source}:{start:.3f}-{end:.3f}", "enabled": True})
    return marks


def _result(source, marks, note=""):
    return {
        "source": source,
        "marks": marks,
        "removed_seconds": round(sum(m["end"] - m["start"] for m in marks), 3),
        "note": note,
    }


def _playable(cues):
    return [c for c in cues or () if float(c.get("end", 0)) > float(c.get("start", 0))]


def jumpcut_marks(cues, duration, config=None):
    settings = jumpcut.resolve_jumpcut_settings(config)
    cues = _playable(cues)
    gaps = jumpcut.find_cut_gaps(cues, settings["min_gap"])
    if not duration:
        duration = max((float(c["end"]) for c in cues), default=0.0)
    keep, _count = jumpcut.compute_keep_segments(duration, gaps, settings["pad"])
    spans = cut_spans(keep, duration) if gaps else []
    reasons = [(s, e, f"句間停頓 {e - s:.1f} 秒") for s, e in gaps]
    result = _result(JUMPCUT, _marks(JUMPCUT, spans, reasons))
    if not gaps:
        result["note"] = f"沒有超過 {settings['min_gap']:g} 秒的停頓"
    elif not spans:
        result["note"] = "停頓扣掉兩側緩衝後都不夠剪"
    elif duration and result["removed_seconds"] / duration > settings["max_cut_ratio"]:
        # 照剪片時的規則：剪太多多半是誤判，一般版會拒絕剪
        result["note"] = (f"停頓總長超過片長的 {settings['max_cut_ratio'] * 100:.0f}%，"
                          "一般版會當成誤判而不剪——請調高「最短停頓秒數」")
    return result


def retake_marks(cues, duration, config=None):
    settings = retakes.resolve_retake_settings(config)
    found = retakes.find_retakes(list(cues or ()), settings)
    if not found:
        return _result(RETAKES, [], "沒有找到疑似重講的句子")
    if not duration:
        duration = max(float(c["end"]) for c in cues)
    keep = retakes.retake_keep_segments(duration, found, settings["pad"])
    reasons = [(r["start"], r["end"],
                f"跟後面「{_short(r['matched_text'])}」相似 {r['similarity'] * 100:.0f}%，"
                "剪掉較早這次") for r in found]
    return _result(RETAKES, _marks(RETAKES, cut_spans(keep, duration), reasons))


def _cue_words(cue):
    """一句的逐字（去掉前後空白、空字）；沒有逐字資料回傳 None。"""
    if not cue.get("words"):
        return None
    words = [{"word": str(w.get("word", "")).strip(), "start": float(w["start"]), "end": float(w["end"])}
             for w in cue["words"] if "start" in w and "end" in w]
    return [w for w in words if w["word"]]


def words_from_cues(cues):
    """
    審片要的逐字時間軸：有逐字資料的句子攤平用它，沒有的那句當一個「字」。

    E-33c：以前只要有一句沒有逐字資料（載入的字幕檔、手動新增的句子）就整支退回「每句一個字」，
    句中的口頭禪全部找不到；現在逐句退回，只有那幾句找不到。
    """
    cues = sorted(_playable(cues), key=lambda c: float(c["start"]))
    words = []
    for cue in cues:
        if not str(cue.get("text", "")).strip():
            continue
        own = _cue_words(cue)
        if own is None:
            own = [{"word": " ".join(str(cue["text"]).split()), "start": float(cue["start"]),
                    "end": float(cue["end"])}]
        words.extend(own)
    return sorted(words, key=lambda w: w["start"])


# E-33c：有字幕沒有逐字時間時，口頭禪剪點的說明
NO_WORDS_ALL = "字幕沒有逐字時間（載入的字幕檔或手動打的），找不到句中的口頭禪：用〔生成字幕〕重新轉寫就有"
NO_WORDS_SOME = "有 {n} 句沒有逐字時間（載入的或手動加的），那幾句不找句中的口頭禪"


def missing_words(cues):
    """有字、但沒有逐字時間的句子有幾句（零長度的不算）。"""
    return sum(1 for c in _playable(cues) if str(c.get("text", "")).strip() and not c.get("words"))


def no_words_note(cues):
    """口頭禪找不到的句子要講一聲；每句都有逐字時間回傳空字串。"""
    missing = missing_words(cues)
    if not missing:
        return ""
    texted = sum(1 for c in _playable(cues) if str(c.get("text", "")).strip())
    return NO_WORDS_ALL if missing == texted else NO_WORDS_SOME.format(n=missing)


def _add_note(result, extra):
    if extra:
        result["note"] = "；".join(filter(None, (result["note"], extra)))
    return result


def review_marks(cues, duration, config=None):
    settings = review.resolve_settings(config)
    words = words_from_cues(cues)
    if not words:
        return _result(REVIEW, [], "沒有字幕可以審")
    items = review.analyze(words, media_duration=duration or 0.0, settings=settings)
    if not duration:
        duration = max(i["end"] for i in items)
    drop_fillers = settings["cut_filler_words"]
    keep = review.kept_ranges(items, drop_filler_words=drop_fillers)
    reasons = []
    for item in items:
        if not item["keep"]:
            tags = "、".join(item["tags"]) or "建議捨棄"
            text = item["text"] if item["kind"] == "silence" else f"「{_short(item['text'])}」"
            reasons.append((item["start"], item["end"], f"{tags}：{text}"))
        elif drop_fillers:
            for s, e in item.get("filler_spans") or ():
                reasons.append((s, e, "口頭禪"))
    note = "" if keep else "沒有建議保留的段落（整支都會剪掉）"
    result = _result(REVIEW, _marks(REVIEW, cut_spans(keep, duration), reasons), note)
    if not result["marks"] and not note:
        result["note"] = "沒有建議剪掉的段落"
    return _add_note(result, no_words_note(cues) if drop_fillers else "")


def _union(spans):
    """把重疊或相接的區間併起來，依時間排序。"""
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1] + _EPS:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _speech_pauses(cues, duration, config, silences):
    """
    E-23a：聽聲音找到的停頓 → (剪點區間, 原因)。落在字幕時間內的叫「句中停頓」。
    靜音總長超過片長的 max_cut_ratio（多半是聲音太小）就整批不用，回傳 None。
    """
    settings = silencecut.resolve_settings(config)
    found = silencecut.cut_plan(silences, duration, settings)
    removed = sum(e - s for s, e in found["spans"])
    if duration and removed / float(duration) > settings["max_cut_ratio"]:
        return None
    speech = [(float(c["start"]), float(c["end"])) for c in _playable(cues)]
    reasons = []
    for start, end in found["spans"]:
        inside = any(s < end - _EPS and e > start + _EPS for s, e in speech)
        label = "句中停頓（聽聲音）" if inside else "沒有聲音（聽聲音）"
        reasons.append((start, end, label))
    return found["spans"], reasons


def talk_marks(cues, duration, config=None, silences=None):
    """
    剪口播（E-11c）：句間停頓、重講的較早那次、口頭禪，三種剪點聯集成一份。
    不照審片分數捨棄整段（那是「審片建議」）：口播只剪確定是贅肉的地方。
    E-23a：silences（silencecut.detect 的結果）有給就把聽到的停頓也併進來；None＝只用字幕。
    """
    parts = [jumpcut_marks(cues, duration, config), retake_marks(cues, duration, config)]
    pauses = _speech_pauses(cues, duration, config, silences) if silences is not None else ([], [])
    review_settings = review.resolve_settings(config)
    words = words_from_cues(cues)
    fillers = []
    if words:
        items = review.analyze(words, media_duration=duration or 0.0, settings=review_settings)
        fillers = review.filler_cuts(items, kept_only=False)
    spans, reasons = [], []
    for part in parts:
        for m in part["marks"]:
            spans.append((m["start"], m["end"]))
            reasons.extend((m["start"], m["end"], why) for why in m["reasons"])
    for start, end in fillers:
        spans.append((start, end))
        reasons.append((start, end, "口頭禪"))
    if pauses:
        spans.extend(pauses[0])
        reasons.extend(pauses[1])
    result = _result(TALK, _marks(TALK, _union(spans), reasons))
    if not result["marks"]:
        result["note"] = "沒有停頓、重講或口頭禪可以剪"
    elif "一般版會當成誤判" in parts[0]["note"]:
        result["note"] = parts[0]["note"]
    if pauses is None:
        result["note"] = "；".join(filter(None, (result["note"], TALK_TOO_QUIET)))
    return _add_note(result, no_words_note(cues))


def silence_marks(silences, duration, config=None):
    """
    E-19b2：聽聲音找到的靜音（silencecut.detect 的結果）→ 剪點。silences 是 None＝還沒聽完（或聽不到），
    回傳沒有剪點、note 寫原因。剪太多（超過片長的 max_cut_ratio）照停頓跳剪的規則在 note 警告。
    """
    settings = silencecut.resolve_settings(config)
    if silences is None:
        return _result(SILENCE, [], SILENCE_PENDING)
    found = silencecut.cut_plan(silences, duration, settings)
    result = _result(SILENCE, _marks(SILENCE, found["spans"], found["reasons"]))
    if not found["found"]:
        result["note"] = f"沒有超過 {settings['min_gap']:g} 秒的靜音（音量低於 {settings['noise_db']:g} dB）"
    elif not found["spans"]:
        result["note"] = "靜音扣掉兩側緩衝後都不夠剪"
    elif duration and result["removed_seconds"] / float(duration) > settings["max_cut_ratio"]:
        result["note"] = (f"靜音總長超過片長的 {settings['max_cut_ratio'] * 100:.0f}%，可能是聲音太小被當成靜音"
                          "——請調低靜音門檻或調高「最短停頓秒數」")
    return result


_BUILDERS = {TALK: talk_marks, JUMPCUT: jumpcut_marks, RETAKES: retake_marks, REVIEW: review_marks}


def plan(source, cues, duration, config=None, silences=None):
    """
    算某一種來源的剪點。回傳 {"source", "marks": [{"source", "start", "end",
    "reasons": [說明…]}], "removed_seconds": 剪掉的總秒數, "note": 一行說明（沒有
    剪點的原因、一般版會拒絕剪的警告），沒有就是空字串}。
    """
    if source == SILENCE:  # E-19b2：聽聲音，不需要字幕；silences 由呼叫端先跑 silencecut.detect
        return silence_marks(silences, float(duration or 0.0), config)
    if source not in _BUILDERS:
        raise ValueError(f"不認得的剪點來源：{source!r}")
    if not _playable(cues):
        return _result(source, [], "還沒有字幕——剪點是從字幕的時間算出來的")
    if source == TALK:  # E-23a：剪口播也用聽聲音找到的停頓
        return talk_marks(cues, float(duration or 0.0), config, silences=silences)
    return _BUILDERS[source](cues, float(duration or 0.0), config)


def _ms(seconds):
    return int(round(float(seconds) * 1000))


def apply_overrides(marks, overrides):
    """
    把使用者的微調套回剪點：overrides 是 {key: {"enabled": bool, "start": 秒, "end": 秒}}
    （欄位都可省略）。回傳新清單（不改傳進來的）；對不上 key 的微調不理。
    套上去的剪點多一個 "edited": True（起訖跟算出來的不一樣時）。
    """
    out = []
    for mark in marks:
        mark = dict(mark)
        change = (overrides or {}).get(mark.get("key"))
        if change:
            if "enabled" in change:
                mark["enabled"] = bool(change["enabled"])
            if "start" in change and "end" in change:
                mark["start"], mark["end"] = round(float(change["start"]), 3), round(float(change["end"]), 3)
        key_start, key_end = _key_times(mark)
        mark["edited"] = key_start is not None and (
            _ms(mark["start"]), _ms(mark["end"])) != (_ms(key_start), _ms(key_end))
        out.append(mark)
    return out


def _key_times(mark):
    try:
        span = str(mark["key"]).rsplit(":", 1)[1]
        start, end = span.split("-")
        return float(start), float(end)
    except (KeyError, IndexError, ValueError):
        return None, None


def drag_mark_edge(marks, index, edge, seconds, duration=None, min_len=MIN_CUT):
    """
    把第 index 段剪點的 edge（"start"／"end"）拖到 seconds，回傳合法的 (開始, 結束)。
    不能拖過相鄰的剪點（依開始時間排序找鄰居）、不出 0～片長、至少 min_len 秒。
    原本就超出界線的不會被硬拉回來，但也不能再往外拖。
    """
    if edge not in ("start", "end"):
        raise ValueError(f"edge 只能是 'start' 或 'end'：{edge!r}")
    me = marks[index]
    start, end = _ms(me["start"]), _ms(me["end"])
    min_ms = _ms(min_len)
    prev_end = next_start = None
    for i, other in enumerate(marks):
        if i == index:
            continue
        o_start, o_end = _ms(other["start"]), _ms(other["end"])
        if o_start < start or (o_start == start and i < index):
            prev_end = o_end if prev_end is None else max(prev_end, o_end)
        else:
            next_start = o_start if next_start is None else min(next_start, o_start)
    t = _ms(seconds)
    if edge == "start":
        low = 0 if prev_end is None else min(prev_end, start)
        low = min(max(low, 0), start)
        high = max(end - min_ms, low)
        start = min(max(t, low), high)
    else:
        highs = [h for h in (next_start, _ms(duration) if duration else None) if h is not None]
        high = max(min(highs), end) if highs else None
        low = start + min_ms
        end = max(t, low) if high is None else min(max(t, low), max(high, low))
    return start / 1000.0, end / 1000.0


def recount(result):
    """照啟用中的剪點重算 removed_seconds（改 result 本身並回傳）。"""
    result["removed_seconds"] = round(sum(m["end"] - m["start"] for m in result["marks"]
                                          if m.get("enabled", True)), 3)
    return result


def kept_segments(marks, duration):
    """啟用中的剪點以外＝要保留的 (開始, 結束) 片段（依時間排序）。"""
    cuts = sorted((float(m["start"]), float(m["end"])) for m in marks if m.get("enabled", True))
    keep, cursor = [], 0.0
    for start, end in cuts:
        if start - cursor > _EPS:
            keep.append((round(cursor, 3), round(start, 3)))
        cursor = max(cursor, end)
    if duration and float(duration) - cursor > _EPS:
        keep.append((round(cursor, 3), round(float(duration), 3)))
    return keep


PREVIEW_SLACK = 0.04  # 預覽剪後：離剪點邊不到這麼多秒就當作到了（播放器的位置大約每 1/30 秒更新一次）


def preview_jump(t, keep, slack=PREVIEW_SLACK):
    """
    「預覽剪後」播到第 t 秒時該怎麼辦：回傳 ("play", None) 照常播、("jump", 秒) 跳到下一段保留
    片段的開頭、("stop", 秒) 最後一段播完了（停在那一段的結尾）。keep 是 kept_segments 的結果。
    快到剪點的頭（不到 slack 秒）就先跳，免得剪掉的那一格閃一下。
    """
    t = float(t)
    if not keep:
        return ("play", None)
    for start, end in keep:
        if t < start - slack:
            return ("jump", float(start))
        if t < end - slack:
            return ("play", None)
    return ("stop", float(keep[-1][1]))


MIN_CUE = 0.05  # 剪後比這還短的字幕拿掉（幾乎整句都被剪掉）


def remap_time(t, keep):
    """
    原始時間 t → 剪後的時間。keep 是要保留的 (開始, 結束)（依時間排序、不重疊）。
    落在保留片段裡：照位置算；落在剪掉的地方：對到下一段保留片段的開頭（接縫）；
    最後一段之後：剪後的片尾。
    """
    t = float(t)
    new_start = 0.0
    for start, end in keep:
        if t < start:
            return round(new_start, 3)  # 在這段之前的剪點裡：接縫
        if t <= end:
            return round(new_start + (t - start), 3)
        new_start += end - start
    return round(new_start, 3)


def _in_keep(t, keep):
    return any(float(a) - _EPS <= t < float(b) + _EPS for a, b in keep)


def _squash(text):
    return "".join(str(text or "").split())


def strip_cut_words(cue, keep):
    """
    E-16f：剪掉的聲音裡的字（口頭禪、重講）從字幕文字裡一起拿掉。只在有逐字時間、而且逐字拼起來
    就是字幕文字（不算空白）時才改——字幕被人改過就照原樣（寧可漏改、不可改錯）。字的中點落在 keep 外面＝被剪掉。
    回傳新的一句（沒被剪到的字回傳原本那一句）；字全被剪光回傳 None。
    """
    words = cue.get("words") or []
    if not words or not all("start" in w and "end" in w for w in words):
        return cue
    if _squash("".join(str(w.get("word", "")) for w in words)) != _squash(cue.get("text", "")):
        return cue
    kept = [w for w in words if _in_keep((float(w["start"]) + float(w["end"])) / 2, keep)]
    if len(kept) == len(words):
        return cue
    pieces = [str(w.get("word", "")) for w in kept]
    # 英文逐字有的自帶前面的空白（Whisper），有的沒有：原文有空白、逐字又沒帶，就用空白接
    sep = " " if " " in str(cue.get("text", "")).strip() and not any(
        str(w.get("word", "")).startswith(" ") for w in words[1:]) else ""
    text = " ".join(sep.join(pieces).split())
    if not text:
        return None
    return dict(cue, text=text, words=[dict(w) for w in kept])


def remap_cues(cues, keep, min_len=MIN_CUE, mapper=None):
    """
    字幕對齊到剪後的時間軸。回傳 (新字幕, 拿掉幾句)：剪後短於 min_len 秒的拿掉。
    逐字時間（words）跟著對齊；剪掉的字從文字裡一起拿掉（E-16f，`strip_cut_words`）；其餘欄位不變。mapper：換一套「原本第幾秒 → 剪後第幾秒」
    （多軌接縫有轉場時用 `assemble.cut_time`），省略＝`remap_time`。
    """
    remap = mapper or (lambda t: remap_time(t, keep))
    out, dropped = [], 0
    for cue in cues:
        cue = strip_cut_words(cue, keep)  # E-16f：剪掉的字從文字裡拿掉
        if cue is None:
            dropped += 1
            continue
        start, end = remap(cue["start"]), remap(cue["end"])
        if end - start < min_len - 1e-9:
            dropped += 1
            continue
        new = dict(cue, start=start, end=end)
        if cue.get("words"):
            new["words"] = [dict(w, start=remap(w["start"]), end=remap(w["end"]))
                            if "start" in w and "end" in w else dict(w) for w in cue["words"]]
        out.append(new)
    return out, dropped


def export_plan(marks, duration, cues, order=(), splits=(), seam_splits=False):
    """
    照啟用中的剪點算輸出：{"keep": 保留片段, "cues": 對齊後的字幕, "dropped": 拿掉幾句,
    "cut_count": 剪幾處, "kept_seconds", "removed_seconds", "reordered": 有沒有重排}。
    order／splits（E-10e）：片段重排過時，keep 照重排的順序（保留片段再照切點切開），字幕照新順序對齊。
    seam_splits（E-33j1）：沒重排時 keep 也照切點切開（切點變成接縫，接片的交界就能放轉場）；
    這時沒有剪點、只有切點也能輸出。呼叫端在接縫有轉場時才打開（全部硬切切開也沒差，只是多幾段）。
    沒有啟用的剪點也沒重排（也沒有要當接縫的切點）、剪完沒東西、片段太多（裁切引擎的上限）時 ValueError。
    """
    duration = float(duration or 0.0)
    if duration <= 0:
        raise ValueError("還不知道片長：先開影片")
    on = [m for m in marks if m.get("enabled", True)]
    pieces = split_keep(kept_segments(marks, duration), splits)
    reordered = bool(order) and is_reordered(pieces, order)
    split_seams = bool(seam_splits) and not reordered and len(pieces) > len(kept_segments(marks, duration))
    if not on and not reordered and not split_seams:
        raise ValueError("沒有啟用中的剪點：沒有東西可剪")
    if reordered:
        keep = ordered_keep(pieces, order)
    else:
        keep = pieces if split_seams else kept_segments(marks, duration)
    if not keep:
        raise ValueError("剪完什麼都不剩：請停用幾段剪點")
    if len(keep) > jumpcut.MAX_SEGMENTS:
        raise ValueError(f"要接起來的片段太多（{len(keep)} 段，上限 {jumpcut.MAX_SEGMENTS}）："
                         "請停用一些剪點或調高門檻")
    new_cues, dropped = remap_cues_ordered(cues, keep) if reordered else remap_cues(cues, keep)
    kept = round(sum(e - s for s, e in keep), 3)
    return {"keep": keep, "cues": new_cues, "dropped": dropped, "cut_count": len(on),
            "kept_seconds": kept, "removed_seconds": round(duration - kept, 3), "reordered": reordered}


def suggest_output_path(media_path):
    """建議輸出路徑：來源檔名加「_剪輯」。"""
    base, ext = os.path.splitext(media_path)
    return f"{base}_剪輯{ext or '.mp4'}"


def render(media_path, plan, output_path, progress_cb=None, burn_style=None):
    """
    照 export_plan 的保留片段真的剪（ffmpeg）。回傳剪後秒數。
    burn_style 不是 None（E-11a）：plan["cues"]（已對齊剪後時間）照這個樣式燒進畫面，跟剪片同一次編碼。
    """
    if os.path.abspath(media_path) == os.path.abspath(output_path):
        raise ValueError("輸出檔不能跟原始影片同一個檔案")
    label = f"照時間軸剪掉 {plan['cut_count']} 處" + ("、照重排的順序接起來" if plan.get("reordered") else "")
    cues = plan.get("cues") if burn_style is not None else None
    with burner.burn_filter(cues, burn_style, output_path) as tail:
        return jumpcut.cut_media_segments(media_path, plan["keep"], output_path, progress_cb,
                                          label=label + ("、燒進字幕" if tail else ""), video_tail=tail)


def summary(result):
    """一行摘要（狀態列用）：只算啟用中的剪點；停用、調過的另外寫出來。"""
    label = SOURCE_LABELS[result["source"]]
    marks = result["marks"]
    if not marks:
        return f"{label}：{result['note'] or '沒有剪點'}"
    on = [m for m in marks if m.get("enabled", True)]
    removed = sum(m["end"] - m["start"] for m in on)
    text = f"{label}：{len(on)} 處，共剪掉 {removed:.1f} 秒"
    extra = []
    if len(on) < len(marks):
        extra.append(f"停用 {len(marks) - len(on)} 處")
    edited = sum(1 for m in marks if m.get("edited"))
    if edited:
        extra.append(f"調過 {edited} 處")
    if result["note"]:
        extra.append(result["note"])
    if extra:
        text += "（" + "；".join(extra) + "）"
    return text


def _short(text, limit=16):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit] + "…"


# ===== 剪輯器 E-10a：人工剪掉一段（I／O 標入出點、X 剪掉） =====
#
# 自動剪點（SOURCES）每次照字幕重算、使用者只能微調；手動剪點是剪輯師自己標的範圍，存的就是範圍本身，
# 一直生效（不用在選單選來源），跟自動剪點一起決定保留片段、預覽剪後與照剪點輸出。
# 不放進 SOURCES：選單只列自動算的那幾種。

MANUAL = "manual"
MANUAL_LABEL = "手動剪點"
MANUAL_REASON = "手動剪掉"


def normalize_manual(cuts, duration=None):
    """
    手動剪點清單 [(開始, 結束), …] 整理好：起訖顛倒的對調、夾在 0～片長（duration 省略或 0＝不夾片尾）、
    重疊或相接的併成一段、短於 MIN_CUT 秒的丟掉。回傳新清單（三位小數、依時間排序）。
    """
    spans = []
    for item in cuts or ():
        start, end = sorted((float(item[0]), float(item[1])))
        start = max(start, 0.0)
        if duration:
            end = min(end, float(duration))
        if end - start >= MIN_CUT - _EPS:
            spans.append((start, end))
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1] + _EPS:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return [(round(s, 3), round(e, 3)) for s, e in merged]


def add_manual_cut(cuts, start, end, duration=None):
    """
    加一段手動剪點（入點、出點，順序不拘），回傳整理過的新清單（不改傳進來的）。
    這段夾進片長之後短於 MIN_CUT 秒時 ValueError（說清楚要先標出一段範圍）。
    """
    one = normalize_manual([(start, end)], duration)
    if not one:
        raise ValueError(f"要剪掉的範圍太短（至少 {MIN_CUT:g} 秒）：先用 I、O 標出入點與出點")
    return normalize_manual(list(cuts or ()) + one, duration)


def restore_manual_range(cuts, start, end):
    """把 start～end 從手動剪點扣掉（這段恢復保留），回傳新清單；剩下短於 MIN_CUT 的碎片丟掉。"""
    start, end = sorted((float(start), float(end)))
    left = []
    for c_start, c_end in normalize_manual(cuts):
        if c_end <= start + _EPS or c_start >= end - _EPS:
            left.append((c_start, c_end))
            continue
        if start - c_start > _EPS:
            left.append((c_start, start))
        if c_end - end > _EPS:
            left.append((end, c_end))
    return normalize_manual(left)


def manual_marks(cuts):
    """手動剪點 → 跟自動剪點同樣格式的剪點（source="manual"、key="manual:開始-結束"），時間軸照樣畫。"""
    return [{"source": MANUAL, "start": s, "end": e, "reasons": [MANUAL_REASON],
             "key": f"{MANUAL}:{s:.3f}-{e:.3f}", "enabled": True}
            for s, e in normalize_manual(cuts)]


def with_manual(result, cuts):
    """
    自動剪點（plan 的結果；None＝沒選自動剪點）再加上手動剪點，回傳新的結果（剪點依開始時間排序）。
    沒選自動剪點時 source 是 MANUAL。
    """
    base = result or {"source": MANUAL, "marks": [], "removed_seconds": 0.0, "note": ""}
    marks = sorted(list(base["marks"]) + manual_marks(cuts), key=lambda m: (m["start"], m["end"]))
    return recount(dict(base, marks=marks))


def manual_at(cuts, seconds):
    """第 seconds 秒落在哪一段手動剪點裡：回傳那段 (開始, 結束)；不在任何一段裡回傳 None。"""
    t = float(seconds)
    for start, end in normalize_manual(cuts):
        if start - _EPS <= t <= end + _EPS:
            return (start, end)
    return None


def combined_summary(result):
    """with_manual 結果的一行摘要：自動那一種照 summary() 寫，手動剪點另外寫一段。"""
    manual = [m for m in result["marks"] if m.get("source") == MANUAL]
    parts = []
    if result["source"] in SOURCE_LABELS:
        parts.append(summary(dict(result, marks=[m for m in result["marks"] if m.get("source") != MANUAL])))
    if manual:
        on = [m for m in manual if m.get("enabled", True)]
        text = f"{MANUAL_LABEL}：{len(on)} 處，共剪掉 {sum(m['end'] - m['start'] for m in on):.1f} 秒"
        if len(on) < len(manual):
            text += f"（停用 {len(manual) - len(on)} 處）"
        parts.append(text)
    return "；".join(parts)


# ===== 剪輯器 E-10b：主片在畫面軌切成片段 =====
#
# 主片的片段＝手動剪點以外的部分，再照切點（Ctrl+B）切開。刪一段＝把那段加成手動剪點；
# 修剪一段的頭尾＝把多出來的加成剪點、或把剪掉的那部分恢復。所以播放跳過、輸出、復原、存專案都照手動剪點走。

def normalize_splits(splits, duration=None):
    """切點清單整理好：排序、去重（相距不到 MIN_CUT 的算同一個）、只留 0～片長之間（不含兩端）。"""
    out = []
    for t in sorted(float(s) for s in splits or ()):
        if t <= MIN_CUT or (duration and t >= float(duration) - MIN_CUT):
            continue
        if out and t - out[-1] < MIN_CUT:
            continue
        out.append(round(t, 3))
    return out


def main_segments(duration, manual=(), splits=()):
    """
    主片在畫面軌上的片段 [(開始, 結束), …]：0～片長扣掉手動剪點，再照切點切開。
    片長還不知道（0）時回傳空清單。
    """
    duration = float(duration or 0.0)
    if duration <= 0:
        return []
    keep = kept_segments(manual_marks(manual), duration)
    cuts = normalize_splits(splits, duration)
    out = []
    for start, end in keep:
        inner = [t for t in cuts if start + MIN_CUT <= t <= end - MIN_CUT]
        edges = [start] + inner + [end]
        out.extend((round(a, 3), round(b, 3)) for a, b in zip(edges, edges[1:]) if b - a > _EPS)
    return out


def segment_index_at(segments, seconds):
    """第 seconds 秒落在第幾段（頭算這一段，尾算下一段）；不在任何一段裡（剪掉的地方）回傳 -1。"""
    t = float(seconds)
    for i, (start, end) in enumerate(segments):
        if start - _EPS <= t < end - _EPS or (i == len(segments) - 1 and abs(t - end) <= _EPS):
            return i
    return -1


def add_split(splits, seconds, duration=None, manual=()):
    """
    在 seconds 切一刀，回傳新切點清單。落在剪掉的地方、離片段的頭尾不到 MIN_CUT 秒、已經有切點時 ValueError。
    """
    t = float(seconds)
    segments = main_segments(duration, manual, splits) if duration else []
    if duration:
        at = segment_index_at(segments, t)
        if at < 0:
            raise ValueError("播放頭在剪掉的地方：沒有東西可以切")
        start, end = segments[at]
        if t - start < MIN_CUT or end - t < MIN_CUT:
            raise ValueError("太靠近片段的頭或尾：往中間移一點再切")
    new = normalize_splits(list(splits or ()) + [t], duration)
    if len(new) == len(normalize_splits(splits, duration)):
        raise ValueError("這裡已經切過了")
    return new


def delete_segment(manual, segment, duration=None):
    """刪掉一段主片（把它加成手動剪點），回傳新的手動剪點。"""
    return add_manual_cut(manual, segment[0], segment[1], duration)


def trim_segment(manual, segment, edge, seconds, duration=None, neighbors=(None, None)):
    """
    把一段主片的 edge（"start"／"end"）拖到 seconds，回傳新的手動剪點：往裡縮＝多剪掉一截，往外拉＝把剪掉的恢復。
    不能拖過相鄰的片段（neighbors＝(前一段的結束, 後一段的開始)，None＝沒有）、不出 0～片長、至少留 MIN_CUT 秒。
    """
    start, end = float(segment[0]), float(segment[1])
    t = float(seconds)
    prev_end, next_start = neighbors
    if edge == "start":
        low = 0.0 if prev_end is None else float(prev_end)
        t = min(max(t, low), end - MIN_CUT)
        if t > start:
            return add_manual_cut(manual, start, t, duration)
        return restore_manual_range(manual, t, start) if t < start else normalize_manual(manual, duration)
    if edge == "end":
        high = float(duration) if duration else None
        if next_start is not None:
            high = float(next_start) if high is None else min(high, float(next_start))
        t = max(t, start + MIN_CUT)
        if high is not None:
            t = min(t, high)
        if t < end:
            return add_manual_cut(manual, t, end, duration)
        return restore_manual_range(manual, end, t) if t > end else normalize_manual(manual, duration)
    raise ValueError(f"edge 只能是 'start' 或 'end'：{edge!r}")


# ===== 剪輯器 E-10d：剪後時間軸（剪後條） =====
#
# 剪掉的地方收起來、保留片段接在一起看：剪後條上的位置是剪後的秒數，點了要換回原片的秒數（播放器播的是原片）。

def unmap_time(t, keep):
    """
    剪後的第 t 秒 → 原片的秒數（remap_time 的反方向）。keep 是保留片段（依時間排序、不重疊）。
    落在兩段的接縫上算後面那段的開頭；超過剪後片長算最後一段的結尾；沒有保留片段回傳 t。
    """
    t = max(float(t), 0.0)
    if not keep:
        return round(t, 3)
    cursor = 0.0
    for start, end in keep:
        length = end - start
        if t < cursor + length - _EPS:
            return round(start + (t - cursor), 3)
        cursor += length
    return round(float(keep[-1][1]), 3)


def cut_view(keep, duration):
    """
    剪後條要畫的東西：{"segments": [(剪後開始, 剪後結束, 原片開始, 原片結束)], "length": 剪後總長,
    "removed": 剪掉幾秒}。keep 空的（沒有剪點）＝整支一段。
    """
    duration = float(duration or 0.0)
    keep = list(keep) or ([(0.0, duration)] if duration > 0 else [])
    out, cursor = [], 0.0
    for start, end in keep:
        length = end - start
        out.append((round(cursor, 3), round(cursor + length, 3), float(start), float(end)))
        cursor += length
    return {"segments": out, "length": round(cursor, 3), "removed": round(max(duration - cursor, 0.0), 3)}


# ---- E-10e：片段排序 -------------------------------------------------------------------------
# 排序存成「保留片段的開頭秒數」照想要的順序排（`cuts.order`）。剪點改了以後，開頭秒數還對得上的照存的順序，
# 對不上的（新切出來、修剪過的）接在它在原片裡前一段的後面——不會因為多剪一刀整個順序亂掉。
# 照時間排的順序不存（跟沒有排序一樣）。


def _key(seconds):
    return round(float(seconds), 3)


def normalize_order(order):
    """整理存的排序：只留數字、三位小數、去掉重複（留第一個）。"""
    out, seen = [], set()
    for value in order or ():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        key = _key(value)
        if key < 0 or key in seen:
            continue
        seen.add(key)
        out.append(key)
    return out


def ordered_keep(keep, order):
    """照排序重排保留片段（keep 依時間排序）。沒有排序或一段都對不上：原樣。"""
    keep = [(float(a), float(b)) for a, b in keep]
    rank = {key: i for i, key in enumerate(normalize_order(order))}
    known = sorted((seg for seg in keep if _key(seg[0]) in rank), key=lambda seg: rank[_key(seg[0])])
    if not known:
        return keep
    out = list(known)
    previous = None
    for seg in keep:  # 依時間：對不上的接在原片裡前一段的後面（第一段就放最前面）
        if _key(seg[0]) in rank:
            previous = seg
            continue
        at = out.index(previous) + 1 if previous is not None else 0
        out.insert(at, seg)
        previous = seg
    return out


def is_reordered(keep, order):
    """排序後跟照時間排的不一樣。"""
    return ordered_keep(keep, order) != [(float(a), float(b)) for a, b in keep]


def order_of(ordered):
    """重排後的保留片段 → 要存的排序；照時間排的回傳 []（不存）。"""
    starts = [_key(a) for a, _b in ordered]
    return [] if starts == sorted(starts) else starts


def move_segment(keep, order, index, target):
    """
    把剪後第 index 段搬到第 target 個位置（0 起算；target 是搬完後它在第幾個）。回傳新的排序（照時間排就是 []）。
    index 超出範圍：排序不變。
    """
    ordered = ordered_keep(keep, order)
    if not 0 <= index < len(ordered):
        return order_of(ordered)
    seg = ordered.pop(index)
    target = min(max(int(target), 0), len(ordered))
    ordered.insert(target, seg)
    return order_of(ordered)


def split_keep(keep, splits):
    """保留片段再照切點（E-10b 的 Ctrl+B）切開：排序的單位。切點落在剪掉的地方或片段邊上不算。"""
    out = []
    for start, end in keep:
        cursor = float(start)
        for s in sorted(float(x) for x in splits or ()):
            if cursor + _EPS < s < float(end) - _EPS:
                out.append((round(cursor, 3), round(s, 3)))
                cursor = s
        out.append((round(cursor, 3), round(float(end), 3)))
    return out


def ordered_index_at(ordered, t):
    """原片第 t 秒在重排後第幾段（在剪掉的地方：-1）。剛好在兩段相接的地方算後面那段。"""
    t = float(t)
    for i, (start, end) in enumerate(ordered):
        if start - _EPS <= t < end - _EPS:
            return i
    for i, (start, end) in enumerate(ordered):
        if start - _EPS <= t <= end + _EPS:
            return i
    return -1


def remap_ordered(t, ordered):
    """
    原片第 t 秒 → 照重排順序接起來後的第幾秒。落在剪掉的地方：對到原片裡下一段的開頭（跟 remap_time 一樣是接縫）；
    最後面之後：那一段的結尾。ordered 照時間排時跟 remap_time 一樣。
    """
    t = float(t)
    if not ordered:
        return round(t, 3)
    starts, cursor = [], 0.0
    for start, end in ordered:
        starts.append(cursor)
        cursor += end - start
    i = ordered_index_at(ordered, t)
    if i >= 0:
        start, end = ordered[i]
        return round(starts[i] + min(max(t - start, 0.0), end - start), 3)
    later = [(start, j) for j, (start, _end) in enumerate(ordered) if start > t]
    if later:
        return round(starts[min(later)[1]], 3)
    last = max(range(len(ordered)), key=lambda j: ordered[j][1])  # 原片裡最後一段的結尾
    return round(starts[last] + ordered[last][1] - ordered[last][0], 3)


def ordered_jump(t, ordered, current=-1, slack=PREVIEW_SLACK):
    """
    重排後的「預覽剪後」：播到原片第 t 秒該怎麼辦。current 是上次在播第幾段（-1＝不知道）。回傳
    (動作, 秒, 第幾段)：("play", None, i) 照常播、("jump", 秒, i) 跳到第 i 段的開頭、("stop", 秒, i) 最後一段播完。
    - 還在 current 那一段裡：照播；快播到結尾（不到 slack 秒）：跳下一段（最後一段就停）。
    - 不在 current 裡（自己跳過去的）：在哪一段就從那一段接著播；在剪掉的地方就跳到原片裡下一段。
    """
    t = float(t)
    if not ordered:
        return ("play", None, -1)
    if 0 <= current < len(ordered):
        start, end = ordered[current]
        if start - slack <= t < end - slack:
            return ("play", None, current)
        if end - slack <= t <= end + 0.5:  # 剛播過這一段的結尾
            if current + 1 < len(ordered):
                return ("jump", float(ordered[current + 1][0]), current + 1)
            return ("stop", float(end), current)
    i = ordered_index_at(ordered, t)
    if i >= 0 and t < ordered[i][1] - slack:
        return ("play", None, i)
    if i >= 0:  # 自己跳到某一段的最尾巴：接下一段
        return ("jump", float(ordered[i + 1][0]), i + 1) if i + 1 < len(ordered) else ("stop", float(ordered[i][1]), i)
    later = sorted((start, j) for j, (start, _end) in enumerate(ordered) if start > t)
    if later:
        return ("jump", float(later[0][0]), later[0][1])
    last = len(ordered) - 1
    return ("stop", float(ordered[last][1]), last)


def remap_cues_ordered(cues, ordered, min_len=MIN_CUE, mapper=None):
    """
    字幕對到重排後的時間軸。一句字幕跨過好幾段保留片段時，只留重疊最多的那一段裡的部分（重排後兩段可能不相鄰，
    不能整句照搬）；逐字時間只留那一段裡的字。結果依新的開始時間排序。回傳 (新字幕, 拿掉幾句)。
    mapper：換一套「原片第幾秒 → 剪後第幾秒」（多軌接縫有轉場時用 `assemble.cut_time`），省略＝`remap_ordered`。
    """
    remap = mapper or (lambda t: remap_ordered(t, ordered))
    out, dropped = [], 0
    for cue in cues:
        cue = strip_cut_words(cue, ordered)  # E-16f
        if cue is None:
            dropped += 1
            continue
        best, best_len = None, 0.0
        for start, end in ordered:
            a, b = max(float(cue["start"]), start), min(float(cue["end"]), end)
            if b - a > best_len + 1e-9:
                best, best_len = (a, b), b - a
        if best is None or best_len < min_len - 1e-9:
            dropped += 1
            continue
        a, b = best
        new = dict(cue, start=remap(a), end=remap(a) + round(b - a, 3))
        new["end"] = round(new["end"], 3)
        if cue.get("words"):
            words = []
            for w in cue["words"]:
                if "start" in w and "end" in w:
                    if w["end"] <= a + _EPS or w["start"] >= b - _EPS:
                        continue
                    ws, we = max(float(w["start"]), a), min(float(w["end"]), b)
                    words.append(dict(w, start=remap(ws), end=remap(ws) + round(we - ws, 3)))
                else:
                    words.append(dict(w))
            new["words"] = words
        out.append(new)
    out.sort(key=lambda c: c["start"])
    return out, dropped

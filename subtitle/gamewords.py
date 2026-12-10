# -*- coding: utf-8 -*-
"""
興奮詞評分（剪輯器 E-15i1）：遊戲片段的麥克風逐字稿裡，有多少「笑死、OMG、太神了」這類詞。

精彩合輯（E-15d2）原本照錄的順序接；有了分數就能把最嗨的放前面。逐字稿是 `transcriber.transcribe` 的格式
（[{"word", "start", "end"}]）；中文 Whisper 常常一個字一筆，所以先把字接起來再找詞，找到的位置換回時間。

- 比對不分大小寫、不看空白與標點（「Oh my god!」「ohmygod」都算）。
- 同一個詞在一支片段裡最多算 `MAX_REPEAT` 次（一直「哈哈哈哈」不會把分數灌爆）。
- 只算分數，不判斷好不好笑；權重是大略的：笑聲類 2、驚嘆類 1.5、稱讚類 1。

**隱私**：轉寫一定走本機 Whisper（`local_config` 會把雲端 API 關掉），麥克風錄到的聲音不送出去。

只放資料與純計算（零 GUI 依賴、不 import config）。
"""
import re
import unicodedata

MAX_REPEAT = 3

# (分類, 權重, 詞)。繁簡兩種寫法都列（轉寫可能沒轉繁體）；英文小寫、不含空白。
WORDS = (
    ("笑", 2.0, ("笑死", "笑爛", "笑翻", "好好笑", "哈哈", "呵呵呵", "xd", "lol", "lmao", "rofl")),
    ("驚嘆", 1.5, ("太神", "神了", "好神", "我的天", "天啊", "天哪", "不會吧", "真的假的", "怎麼可能", "太扯",
                 "omg", "ohmygod", "wtf", "noway", "卧槽", "臥槽", "我靠")),
    ("稱讚", 1.0, ("太強", "好強", "太猛", "好猛", "漂亮", "帥啊", "好帥", "太帥", "666", "牛逼", "nice", "clutch",
                 "gg", "ace", "letsgo", "letsgoo")),
)


def _clean(text):
    """比對用：全形轉半形、小寫、拿掉空白與標點。"""
    text = unicodedata.normalize("NFKC", str(text or "")).lower()
    return "".join(ch for ch in text if not (ch.isspace() or unicodedata.category(ch)[0] in "PSZ"))


def _keywords():
    out = []
    for kind, weight, words in WORDS:
        for word in words:
            out.append((_clean(word), kind, weight))
    # 長的先比：「ohmygod」先於短的、「好好笑」先於「好笑」類的短詞，同一段字不重複算
    return sorted(out, key=lambda k: -len(k[0]))


KEYWORDS = _keywords()


def _ascii_word(word):
    return bool(re.fullmatch(r"[a-z0-9]+", word))


def find_hits(words):
    """
    逐字稿 → [(時間秒, 詞, 分類, 權重)]（照時間）。英文詞要剛好是一個詞或幾個詞接起來（「nice」不會在
    「nicely」裡被找到、「gg」不會在「egg」裡被找到）；中文照字串找。找過的字不再被別的詞用。
    """
    chars, times, starts = [], [], set()
    for w in words or ():
        if not isinstance(w, dict):
            continue
        text = _clean(w.get("word"))
        t = w.get("start")
        if not text or not isinstance(t, (int, float)) or isinstance(t, bool):
            continue
        starts.add(len(chars))
        chars.extend(text)
        times.extend([float(t)] * len(text))
    joined = "".join(chars)
    starts.add(len(joined))
    used = [False] * len(joined)
    hits = []
    for key, kind, weight in KEYWORDS:
        pos = joined.find(key)
        while pos >= 0:
            end = pos + len(key)
            ok = not any(used[pos:end])
            if ok and _ascii_word(key):
                ok = pos in starts and end in starts  # 英文要對齊詞的邊界
            if ok:
                for i in range(pos, end):
                    used[i] = True
                hits.append((times[pos], key, kind, weight))
            pos = joined.find(key, pos + 1)
    return sorted(hits)


def score(words):
    """逐字稿 → (分數, 找到的詞)。同一個詞最多算 MAX_REPEAT 次。"""
    hits = find_hits(words)
    seen, total = {}, 0.0
    for _t, key, _kind, weight in hits:
        seen[key] = seen.get(key, 0) + 1
        if seen[key] <= MAX_REPEAT:
            total += weight
    return round(total, 3), hits


def rank(items, scores):
    """
    照分數排（高的在前）；同分照原本的順序。items 跟 scores 一樣長；分數是 None（沒轉寫成）當 0。
    回傳排好的 items。
    """
    order = sorted(range(len(items)), key=lambda i: (-(scores[i] or 0.0), i))
    return [items[i] for i in order]


def local_config(config):
    """轉寫用的設定：一定走本機（雲端 API 關掉），其他照使用者的設定。"""
    out = dict(config or {})
    transcription = dict(out.get("transcription") or {})
    transcription["use_api"] = False
    out["transcription"] = transcription
    return out

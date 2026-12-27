# -*- coding: utf-8 -*-
"""
E-33c：口頭禪剪點不因一句沒有逐字時間就整支失效（`subtitle/cutmarks.py`）。

以前只要有一句字幕沒有逐字時間（載入的字幕檔、手動新增的句子），審片的逐字時間軸整支退回
「一句當一個字」，句中的「嗯、呃」全部找不到，畫面也不講。

1. words_from_cues 逐句退回：有逐字的句子照逐字、沒有的那句當一個字，照時間排序。
2. 剪口播（talk）：混了一句沒有逐字的，其他句子的口頭禪照樣畫成剪點；說明寫「有 1 句沒有逐字時間」。
3. 全部沒有逐字時間：說明寫要重新轉寫；全部都有：不多寫。
4. 審片建議（review）：開「一併剪掉口頭禪」時才寫這一句；沒開不寫。
5. 狀態列那一行（summary）看得到這句說明。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import cutmarks  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def cue(start, end, text, words=None):
    c = {"start": start, "end": end, "text": text}
    if words is not None:
        c["words"] = [{"word": w, "start": s, "end": e} for w, s, e in words]
    return c


WITH_WORDS = [
    cue(0.0, 3.0, "嗯 今天來講剪輯", [("嗯", 0.0, 0.6), ("今天", 0.7, 1.4), ("來講", 1.5, 2.2), ("剪輯", 2.3, 3.0)]),
    cue(3.2, 6.0, "呃 先開影片", [("呃", 3.2, 3.8), ("先", 3.9, 4.4), ("開", 4.5, 5.2), ("影片", 5.3, 6.0)]),
]
NO_WORDS = cue(6.2, 8.0, "這句是手動打的")
CFG = {"review": {"cut_filler_words": True}}


def filler_marks(plan):
    return [(m["start"], m["end"]) for m in plan["marks"] if any("口頭禪" in r for r in m["reasons"])]


def covers(spans, start, end):
    return any(s <= start + 0.02 and e >= end - 0.02 for s, e in spans)


# ----- 1 -----
mixed = WITH_WORDS + [NO_WORDS]
check("逐句退回：有逐字的照逐字、沒有的當一個字",
      [w["word"] for w in cutmarks.words_from_cues(mixed)]
      == ["嗯", "今天", "來講", "剪輯", "呃", "先", "開", "影片", "這句是手動打的"],
      str([w["word"] for w in cutmarks.words_from_cues(mixed)]))
check("順序照時間（沒有逐字的那句排在前面也一樣）",
      [w["start"] for w in cutmarks.words_from_cues([NO_WORDS] + WITH_WORDS)]
      == sorted(w["start"] for w in cutmarks.words_from_cues(mixed)))
shuffled = [cue(0.0, 2.0, "今天 嗯", [("嗯", 1.2, 2.0), ("今天", 0.0, 1.0)]), NO_WORDS]
check("一句裡的逐字順序亂掉也照時間排", [w["word"] for w in cutmarks.words_from_cues(shuffled)]
      == ["今天", "嗯", "這句是手動打的"])
check("missing_words：只算有字、沒有逐字的", cutmarks.missing_words(mixed + [cue(9, 9, "零長度")]) == 1)

# ----- 2 -----
talk = cutmarks.plan("talk", mixed, 8.0, CFG)
spans = filler_marks(talk)
check("剪口播：混一句沒有逐字的，「嗯」照樣剪", covers(spans, 0.0, 0.6), str(spans))
check("剪口播：混一句沒有逐字的，「呃」照樣剪", covers(spans, 3.2, 3.8), str(spans))
check("剪口播：說明寫有 1 句沒有逐字時間", cutmarks.NO_WORDS_SOME.format(n=1) in talk["note"], talk["note"])
full = cutmarks.plan("talk", WITH_WORDS, 6.0, CFG)
check("每句都有逐字：一樣剪得到、說明不多寫", covers(filler_marks(full), 0.0, 0.6)
      and "逐字時間" not in full["note"], full["note"])

# ----- 3 -----
bare = [cue(0.0, 3.0, "嗯 今天來講剪輯"), cue(3.2, 6.0, "呃 先開影片")]
none = cutmarks.plan("talk", bare, 6.0, CFG)
check("全部沒有逐字：說明叫人重新轉寫", cutmarks.NO_WORDS_ALL in none["note"], none["note"])
check("全部沒有逐字：不亂剪口頭禪", not filler_marks(none), str(filler_marks(none)))

# ----- 4 -----
review_on = cutmarks.plan("review", mixed, 8.0, CFG)
check("審片建議＋一併剪口頭禪：口頭禪剪得到", covers(filler_marks(review_on), 0.0, 0.6), str(filler_marks(review_on)))
check("審片建議＋一併剪口頭禪：說明寫有 1 句沒有逐字時間",
      cutmarks.NO_WORDS_SOME.format(n=1) in review_on["note"], review_on["note"])
review_off = cutmarks.plan("review", mixed, 8.0, {"review": {"cut_filler_words": False}})
check("審片建議沒開剪口頭禪：不寫這一句", "逐字時間" not in review_off["note"], review_off["note"])

# ----- 5 -----
line = cutmarks.combined_summary(cutmarks.with_manual(talk, []))
check("狀態列那一行看得到說明", cutmarks.NO_WORDS_SOME.format(n=1) in line, line)

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

# -*- coding: utf-8 -*-
"""
E-11c：剪口播一條龍（核心）。
1. cutmarks.TALK 排在 SOURCES 第一個、有標籤；專案存得了這種剪點。
2. 剪口播＝停頓跳剪＋重講＋口頭禪的聯集：每一處停頓、重講剪點都被蓋到；重疊的併成一處、原因都列出來。
3. 口頭禪：整句只有「嗯」的剪掉；句中逐字的口頭禪剪掉（兩端內縮）；太短（< 0.12 秒）的不剪。
   不看審片的「剪口頭禪」開關（剪口播就是要剪），也不照審片分數整段捨棄。
4. 停頓門檻（jumpcut.min_gap）照樣影響剪口播。
5. 沒字幕、沒東西可剪、剪太多：說明寫清楚。
6. review.filler_cuts／kept_ranges：抽出來之後粗剪結果不變；kept_only 只看保留的段落。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import cutmarks, jumpcut, project, review  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def spans(result):
    return [(m["start"], m["end"]) for m in result["marks"]]


def covered(span, outer):
    return any(s <= span[0] + 1e-6 and span[1] <= e + 1e-6 for s, e in outer)


# ----- 1. 來源 -----
check("TALK 排在 SOURCES 第一個", cutmarks.SOURCES[0] == cutmarks.TALK == "talk", str(cutmarks.SOURCES))
check("TALK 的名稱短（窄面板放得下）、說明寫出三種", cutmarks.SOURCE_LABELS[cutmarks.TALK] == "剪口播"
      and all(w in cutmarks.SOURCE_HINTS[cutmarks.TALK] for w in ("停頓", "重講", "口頭禪")))
check("原本三種照舊在", {cutmarks.JUMPCUT, cutmarks.RETAKES, cutmarks.REVIEW} <= set(cutmarks.SOURCES))
check("手動剪點照舊不在 SOURCES", cutmarks.MANUAL not in cutmarks.SOURCES)
try:
    project._cuts({"source": "talk"})
    ok = True
except project.ProjectError:
    ok = False
check("專案認得「talk」這種剪點", ok)
check("jumpcut.MIN_GAP_RANGE 公開、跟夾限一樣", jumpcut.MIN_GAP_RANGE == jumpcut._MIN_GAP_RANGE == (0.5, 5.0))

# ----- 2. 聯集 -----
CUES = [
    {"start": 0.0, "end": 2.0, "text": "大家好今天來講剪輯"},
    {"start": 2.2, "end": 2.8, "text": "嗯"},
    {"start": 5.0, "end": 7.0, "text": "第一步是打開軟體"},
    {"start": 7.2, "end": 9.0, "text": "第一步是打開這個軟體"},
    {"start": 9.1, "end": 11.0, "text": "然後匯入素材"},
    {"start": 14.0, "end": 16.0, "text": "最後輸出影片"},
]
talk = cutmarks.plan(cutmarks.TALK, CUES, 17.0)
jc = cutmarks.plan(cutmarks.JUMPCUT, CUES, 17.0)
rt = cutmarks.plan(cutmarks.RETAKES, CUES, 17.0)
check("停頓跳剪、重講各自有剪點（測資有效）", jc["marks"] and rt["marks"], f"{spans(jc)} {spans(rt)}")
check("每一處停頓剪點都被剪口播蓋到", all(covered(s, spans(talk)) for s in spans(jc)), f"{spans(jc)} {spans(talk)}")
check("每一處重講剪點都被剪口播蓋到", all(covered(s, spans(rt)) or covered(s, spans(talk)) for s in spans(rt))
      and all(covered(s, spans(talk)) for s in spans(rt)), f"{spans(rt)} {spans(talk)}")
check("剪點都標成 talk、key 照來源", all(m["source"] == "talk" and m["key"].startswith("talk:") for m in talk["marks"]))
ordered = spans(talk)
check("剪點依時間排序、互不重疊", all(a[1] < b[0] for a, b in zip(ordered, ordered[1:])), str(ordered))
merged = [m for m in talk["marks"] if m["start"] <= 4.0 <= m["end"] and m["start"] <= 6.0 <= m["end"]]
check("停頓（2.8～5.0）跟重講（較早那次 5.0～7.0）相接：併成一處", len(merged) == 1, str(ordered))
check("併起來的那處，兩種原因都列出來", merged and any("停頓" in r for r in merged[0]["reasons"])
      and any("相似" in r for r in merged[0]["reasons"]), str(merged and merged[0]["reasons"]))
check("剪掉的總秒數＝各處加總", abs(talk["removed_seconds"] - sum(e - s for s, e in ordered)) < 0.01)
check("摘要寫剪口播", cutmarks.summary(talk).startswith(cutmarks.SOURCE_LABELS[cutmarks.TALK]))

# ----- 3. 口頭禪 -----
filler = [m for m in talk["marks"] if 2.2 <= m["start"] and m["end"] <= 2.8]
check("整句只有「嗯」：剪掉、原因是口頭禪", len(filler) == 1 and filler[0]["reasons"] == ["口頭禪"], str(ordered))
check("口頭禪兩端內縮（不切到前後的字）", filler and filler[0]["start"] > 2.2 and filler[0]["end"] < 2.8)
check("停頓跳剪自己不剪這句「嗯」（證明是口頭禪那一份剪的）", not any(s < 2.5 < e for s, e in spans(jc)))

WORDS = [
    {"start": 0.0, "end": 3.0, "text": "我們先呃看一下", "words": [
        {"word": "我們", "start": 0.0, "end": 0.6}, {"word": "先", "start": 0.6, "end": 0.9},
        {"word": "呃", "start": 1.0, "end": 1.5}, {"word": "看", "start": 1.6, "end": 2.0},
        {"word": "一下", "start": 2.0, "end": 3.0}]},
    {"start": 3.2, "end": 5.0, "text": "嗯好的", "words": [
        {"word": "嗯", "start": 3.2, "end": 3.28}, {"word": "好的", "start": 3.3, "end": 5.0}]},
]
wt = cutmarks.plan(cutmarks.TALK, WORDS, 5.0)
check("句中逐字的「呃」剪掉（1.02～1.48）", [(m["start"], m["end"]) for m in wt["marks"]] == [(1.02, 1.48)],
      str(spans(wt)))
check("太短的「嗯」（0.08 秒）不剪", not any(s < 3.25 < e for s, e in spans(wt)))
cfg_off = {"review": {"cut_filler_words": False}}
check("不看審片的「剪口頭禪」開關：關著照樣剪", spans(cutmarks.plan(cutmarks.TALK, WORDS, 5.0, cfg_off)) == spans(wt))
kept = [c for c in CUES if c["text"] in ("大家好今天來講剪輯", "然後匯入素材", "最後輸出影片")]
check("正常的句子都沒被剪到（不照審片分數整段捨棄）", all(not any(s < (c["start"] + c["end"]) / 2 < e for s, e in spans(talk)) for c in kept))

# 審片當成「重複拍攝」（keep=False）、但重講門檻沒到的句子：口頭禪照剪（不是只看審片保留的段落）
TAKE_A = {"start": 0.0, "end": 3.0, "text": "我們先呃看一下這個功能", "words": [
    {"word": "我們", "start": 0.0, "end": 0.5}, {"word": "先", "start": 0.5, "end": 0.8},
    {"word": "呃", "start": 0.9, "end": 1.4}, {"word": "看一下", "start": 1.5, "end": 2.2},
    {"word": "這個功能", "start": 2.2, "end": 3.0}]}
TAKE_B = {"start": 4.5, "end": 7.0, "text": "我們來看一下那個按鈕", "words": [
    {"word": "我們", "start": 4.5, "end": 5.0}, {"word": "來", "start": 5.0, "end": 5.3},
    {"word": "看一下", "start": 5.3, "end": 6.0}, {"word": "那個按鈕", "start": 6.0, "end": 7.0}]}
loose_take = {"review": {"take_similarity": 0.5}}
take_items = review.analyze(cutmarks.words_from_cues([TAKE_A, TAKE_B]), media_duration=7.0,
                            settings=review.resolve_settings(loose_take))
check("（測資：審片把第一句當重複拍攝、重講沒抓到）", not take_items[0]["keep"]
      and not cutmarks.plan(cutmarks.RETAKES, [TAKE_A, TAKE_B], 7.0, loose_take)["marks"])
check("審片捨棄的句子裡的口頭禪照剪", (0.92, 1.38) in spans(cutmarks.plan(cutmarks.TALK, [TAKE_A, TAKE_B], 7.0, loose_take)))

# ----- 4. 停頓門檻 -----
loose = cutmarks.plan(cutmarks.TALK, CUES, 17.0, {"jumpcut": {"min_gap": 5.0}})
check("停頓門檻調到 5 秒：沒有停頓剪點了（只剩重講、口頭禪）",
      all(not any("停頓" in r for r in m["reasons"]) for m in loose["marks"]) and loose["marks"],
      str([m["reasons"] for m in loose["marks"]]))
check("門檻調高剪得比較少", loose["removed_seconds"] < talk["removed_seconds"])

# ----- 5. 說明 -----
check("沒字幕：說明是從字幕算的", "還沒有字幕" in cutmarks.plan(cutmarks.TALK, [], 10.0)["note"])
clean = cutmarks.plan(cutmarks.TALK, [{"start": 0.0, "end": 2.0, "text": "一句"},
                                      {"start": 2.1, "end": 4.0, "text": "另一句不一樣"}], 4.0)
check("沒東西可剪：說明三種都沒有", not clean["marks"] and "停頓、重講或口頭禪" in clean["note"], clean["note"])
dense = [{"start": i * 4.0, "end": i * 4.0 + 0.5, "text": f"第{i}句內容{'甲乙丙丁戊'[i]}"} for i in range(5)]
over = cutmarks.plan(cutmarks.TALK, dense, 20.0)
check("剪太多：照停頓跳剪的警告寫出來", "誤判" in over["note"], over["note"])
check("沒片長：照最後一句算（不報錯）", cutmarks.plan(cutmarks.TALK, CUES, 0)["marks"])

# ----- 6. filler_cuts／kept_ranges -----
items = [
    {"start": 0.0, "end": 2.0, "keep": True, "filler_spans": [(0.5, 0.9), (1.2, 1.25)]},
    {"start": 3.0, "end": 4.0, "keep": False, "filler_spans": [(3.2, 3.6)]},
]
check("filler_cuts：只取夠長的、兩端內縮", review.filler_cuts(items) == [(0.52, 0.88)], str(review.filler_cuts(items)))
check("filler_cuts(kept_only=False)：捨棄的段落也看",
      review.filler_cuts(items, kept_only=False) == [(0.52, 0.88), (3.22, 3.58)])
plain = review.kept_ranges(items)
check("kept_ranges 不剪口頭禪：照舊一段", len(plain) == 1 and plain[0][0] == 0.0, str(plain))
cut = review.kept_ranges(items, drop_filler_words=True)
check("kept_ranges 剪口頭禪：挖掉 0.52～0.88", [round(x, 2) for r in cut for x in r][:3] == [0.0, 0.52, 0.88], str(cut))

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

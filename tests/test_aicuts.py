# -*- coding: utf-8 -*-
"""
剪輯器 E-14c4a：AI 建議剪掉的段落的核心（subtitle/aicuts.py）。

1. 送出去的：只有文字（每句一行、沒有時間）、一批最多 MAX_BATCH 句、每句截斷、換行換成空白。
2. 讀回覆：句子編號換成時間（那幾句的開始到結束）；編號超出這一批、from > to、一段太長、全部加起來太多、
   跟前面的重疊都不收；種類不認得的當「其他」；原因截短；照時間排；讀不到 JSON 拋錯。
3. describe：一條的寫法。
4. with_cuts：加進手動剪點（重疊的併起來、夾在片長裡）。
5. 功能代號是「剪輯建議」。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import aiassist, aicuts  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def error_of(fn, *a, **k):
    try:
        fn(*a, **k)
    except Exception as exc:  # noqa: BLE001
        return exc
    return None


cues = [{"start": i * 2.0 + 0.25, "end": i * 2.0 + 1.75, "text": f"第{i}句"} for i in range(30)]
cues[1]["text"] = "第一行\n第二行"

# ----- 1 -----
b = aicuts.batches(cues)
check("一批、換行換成空白", len(b) == 1 and b[0][0] == 0 and b[0][1][1] == "第一行 第二行", str(b[0][1][:2]))
check("切批", [s for s, _t in aicuts.batches(cues, 12)] == [0, 12, 24])
check("每句截斷", len(aicuts.batches([{"text": "長" * 500}])[0][1][0]) == aicuts.MAX_CUE_CHARS)
system, user = aicuts.build_prompt(b[0][1])
check("送的是編號＋文字、沒有時間", user.splitlines()[0] == "1. 第0句" and "0.25" not in user and "1.75" not in user, user[:40])
check("系統提示要 JSON、只挑有把握的", "JSON" in system and "有把握" in system and "cuts" in system)
check("說明送什麼", "30 句字幕的文字" in aicuts.what_is_sent(30) and "不送時間" in aicuts.what_is_sent(30))

# ----- 2 -----
reply = """好的：
{"cuts": [{"from": 6, "to": 8, "kind": "repeat", "why": "跟後面講的一樣"},
          {"from": 3, "to": 3, "kind": "flub", "why": "%s"},
          {"from": 7, "to": 9, "kind": "offtopic", "why": "重疊"},
          {"from": 20, "to": 19, "kind": "offtopic"},
          {"from": 0, "to": 2},
          {"from": 25, "to": 31},
          {"from": 10, "to": 23, "kind": "offtopic", "why": "太長"},
          {"from": 12, "to": 13, "kind": "聊天", "why": "其他"}]}""" % ("很長的原因" * 10)
got = aicuts.parse_reply(reply, 0, cues, 30)
check("收三條、照時間排", [(s["first"], s["last"]) for s in got] == [(2, 2), (5, 7), (11, 12)], str(got))
check("時間換成那幾句的開始到結束", (got[1]["start"], got[1]["end"]) == (10.25, 15.75), str(got[1]))
check("種類換成中文、不認得的當其他", [s["label"] for s in got] == ["口誤重講", "重複", "其他"])
check("原因截短", len(got[0]["why"]) == aicuts.MAX_WHY_CHARS)
long_cues = cues + [{"start": 60.0 + i, "end": 60.5 + i, "text": "x"} for i in range(20)]
check("一段太長（超過 MAX_SPAN 句）不收", aicuts.parse_reply('{"cuts": [{"from": 1, "to": 13}]}', 0, long_cues, 50) == []
      and len(aicuts.parse_reply('{"cuts": [{"from": 1, "to": 12}]}', 0, long_cues, 50)) == 1)
many = '{"cuts": [%s]}' % ", ".join(f'{{"from": {i}, "to": {i}, "kind": "flub"}}' for i in range(1, 31))
check("全部加起來不超過四成", len(aicuts.parse_reply(many, 0, cues, 30)) == int(30 * aicuts.MAX_SHARE))
second = aicuts.parse_reply('{"cuts": [{"from": 2, "to": 3, "kind": "repeat"}]}', 12, cues, 12)
check("第二批：編號從這一批算", [(s["first"], s["last"]) for s in second] == [(13, 14)], str(second))
check("第二批：超出這一批不收", aicuts.parse_reply('{"cuts": [{"from": 12, "to": 13}]}', 12, cues, 12) == []
      and aicuts.parse_reply('{"cuts": [{"from": 13, "to": 13}]}', 12, cues, 12) == [])
check("AI 說都不用剪：空的", aicuts.parse_reply('{"cuts": []}', 0, cues, 30) == [])
check("讀不到 JSON：拋錯", isinstance(error_of(aicuts.parse_reply, "不知道", 0, cues), aicuts.CutReplyError))
check("沒有 cuts：拋錯", isinstance(error_of(aicuts.parse_reply, '{"x": []}', 0, cues), aicuts.CutReplyError))

# ----- 3 -----
check("describe：幾句、幾秒、種類、原因", aicuts.describe(got[1]) == "第 6～8 句（10.2～15.8 秒）重複：跟後面講的一樣",
      aicuts.describe(got[1]))
check("describe：一句", aicuts.describe(dict(got[1], last=got[1]["first"], why="")) == "第 6 句（10.2～15.8 秒）重複")

# ----- 4 -----
new = aicuts.with_cuts([(0.0, 1.0), (15.0, 17.0)], got[1:], 60.0)
check("加進手動剪點：重疊的併起來", new == [(0.0, 1.0), (10.25, 17.0), (22.25, 25.75)], str(new))
check("夾在片長裡", aicuts.with_cuts([], [dict(got[0], end=99.0)], 20.0) == [(4.25, 20.0)])

# ----- 5 -----
check("功能代號是剪輯建議", aiassist.FEATURE_NAMES[aicuts.FEATURE] == "剪輯建議")

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("AI 建議剪點（E-14c4a）核心測試全數通過。")

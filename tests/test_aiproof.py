# -*- coding: utf-8 -*-
"""
剪輯器 E-14c1：AI 字幕校對建議的核心（subtitle/aiproof.py）。

1. 送出去的：只有文字、雙行用「 / 」接、一批最多 MAX_BATCH 句、太長的截斷；不送時間。
2. 讀回覆：包 ```json、多講一句也讀得到；編號超出這一批、改完一樣、空的、改寫太多、截過的句子都不收；
   同一句留最後一個；「 / 」換回換行；原因截短；讀不到 JSON 拋錯、AI 說都對回空的。
3. diff：標出刪掉與加上的字。
4. rule_of：只改一處才能存成自動修正；一個字的前後各帶一個字；改好幾處、只加字的不行。
5. apply：只套接受的；中間被使用者改過的那句不套；原本的清單不動。
6. 跟 aiassist 接得上：功能代號是「字幕輔助」、隱私說明寫字幕文字。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import aiassist, aiproof  # noqa: E402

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


cues = [{"start": 0.0, "end": 1.0, "text": "我們今天再來講剪接"},
        {"start": 1.0, "end": 2.0, "text": "第一行\n第二行"},
        {"start": 2.0, "end": 3.0, "text": "這個功能叫做 Premeire"},
        {"start": 3.0, "end": 4.0, "text": "好"}]

# ----- 1 -----
b = aiproof.batches(cues)
check("一批：從 0 開始、四句", b == [(0, ["我們今天再來講剪接", "第一行 / 第二行", "這個功能叫做 Premeire", "好"])], str(b))
check("切批：每批最多 size 句", [s for s, _t in aiproof.batches(cues * 40, 60)] == [0, 60, 120])
system, user = aiproof.build_prompt(b[0][1])
check("送的是編號＋文字、沒有時間", user.splitlines() == ["1. 我們今天再來講剪接", "2. 第一行 / 第二行",
                                                    "3. 這個功能叫做 Premeire", "4. 好"] and "0.0" not in user, user)
check("系統提示要 JSON、不准潤飾", "JSON" in system and "不要潤飾" in system and "fixes" in system)
check("太長的截斷", len(aiproof.build_prompt(["字" * 500])[1]) == len("1. ") + aiproof.MAX_CUE_CHARS)
check("說明送什麼", "4 句字幕的文字" in aiproof.what_is_sent(4) and "不送時間" in aiproof.what_is_sent(4))

# ----- 2 -----
reply = """好的，以下是結果：
```json
{"fixes": [{"n": 1, "text": "我們今天再來講剪輯", "why": "錯字"},
           {"n": 1, "text": "我們今天來講剪接", "why": "同音字"},
           {"n": 2, "text": "第一行 / 第二航", "why": "錯字"},
           {"n": 3, "text": "這個功能叫做 Premiere", "why": "專有名詞（軟體名稱）拼錯了，應該是 Adobe 的產品"},
           {"n": 4, "text": "好", "why": "沒改"},
           {"n": 9, "text": "超出", "why": "x"},
           {"n": "x", "text": "壞的", "why": "x"},
           {"n": 2, "text": ""}]}
```"""
got = aiproof.parse_reply(reply, 0, cues, 4)
check("讀到三條（照句子順序）", [f["index"] for f in got] == [0, 1, 2], str(got))
check("同一句留最後一個", got[0]["new"] == "我們今天來講剪接" and got[0]["why"] == "同音字", str(got[0]))
check("「 / 」換回換行", got[1]["new"] == "第一行\n第二航" and got[1]["old"] == "第一行\n第二行", str(got[1]))
check("原因截短", len(got[2]["why"]) == aiproof.MAX_WHY_CHARS, got[2]["why"])
got = aiproof.parse_reply('{"fixes": [{"n": 1, "text": "完全不一樣的一大段很長很長很長很長很長很長很長的句子內容"}]}', 0, cues, 4)
check("改寫太多不收", got == [], str(got))
got = aiproof.parse_reply('{"fixes": [{"n": 2, "text": "好啊"}]}', 2, cues, 2)
check("第二批：編號從這一批算", [f["index"] for f in got] == [3], str(got))
check("第二批：超出這一批不收", aiproof.parse_reply('{"fixes": [{"n": 3, "text": "x"}]}', 2, cues, 2) == [])
check("第一批：編號超過這一批（下一批的句子）不收",
      aiproof.parse_reply('{"fixes": [{"n": 3, "text": "這個功能叫做 Premiere"}]}', 0, cues, 2) == [])
long_cues = [{"text": "長" * 300}]
check("截過的句子不收", aiproof.parse_reply('{"fixes": [{"n": 1, "text": "' + "常" * 300 + '"}]}', 0, long_cues, 1) == [])
check("斜線（不是換行）照留", aiproof.parse_reply('{"fixes": [{"n": 1, "text": "全年 24/7 都開"}]}', 0,
                                               [{"text": "全年 24/7 都關"}], 1)[0]["new"] == "全年 24/7 都開")
check("AI 說都對：空的", aiproof.parse_reply('{"fixes": []}', 0, cues, 4) == [])
check("讀不到 JSON：拋錯", isinstance(error_of(aiproof.parse_reply, "我看不懂", 0, cues, 4), aiproof.ProofReplyError))
check("沒有 fixes：拋錯", isinstance(error_of(aiproof.parse_reply, '{"x": 1}', 0, cues, 4), aiproof.ProofReplyError))

# ----- 3 -----
d = aiproof.diff("我們今天再來講剪接", "我們今天來講剪輯")
check("diff：刪「再」、「接」換「輯」", d == [("same", "我們今天"), ("del", "再"), ("same", "來講剪"), ("del", "接"), ("add", "輯")],
      str(d))

# ----- 4 -----
check("rule_of：一個字前後帶一個字", aiproof.rule_of("這個功能叫做剪接", "這個功能叫做剪輯") == ("剪接", "剪輯"),
      str(aiproof.rule_of("這個功能叫做剪接", "這個功能叫做剪輯")))
check("rule_of：中間一個字", aiproof.rule_of("我在來一次", "我再來一次") == ("我在來", "我再來"))
check("rule_of：英文拼錯（字母對調）擴到整個詞", aiproof.rule_of("這個叫 Premeire 啦", "這個叫 Premiere 啦") == ("Premeire", "Premiere"))
check("rule_of：改好幾處不行", aiproof.rule_of("我們今天再來講剪接", "我們今天來講剪輯") is None)
check("rule_of：只加字不行", aiproof.rule_of("我們來", "我們再來") is None)

# ----- 5 -----
fixes = aiproof.parse_reply(reply, 0, cues, 4)
new, changed = aiproof.apply(cues, [fixes[0], fixes[2]])
check("apply：只套接受的", changed == [0, 2] and new[0]["text"] == "我們今天來講剪接" and new[1]["text"] == "第一行\n第二行"
      and new[2]["text"] == "這個功能叫做 Premiere", str(new))
check("apply：時間照舊、原本的不動", new[0]["start"] == 0.0 and cues[0]["text"] == "我們今天再來講剪接")
edited = [dict(c) for c in cues]
edited[0]["text"] = "使用者自己改過了"
new, changed = aiproof.apply(edited, fixes)
check("apply：中間改過的那句不套", changed == [1, 2] and new[0]["text"] == "使用者自己改過了", str(changed))

# ----- 6 -----
check("功能代號是字幕輔助", aiproof.FEATURE == "subtitle" and aiassist.FEATURE_NAMES[aiproof.FEATURE] == "字幕輔助")
note = aiassist.privacy_note(aiproof.FEATURE, aiassist.normalize({"mode": "local"}))
check("隱私說明寫字幕文字、送到本機", "字幕文字" in note and "localhost" in note, note)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("AI 字幕校對建議（E-14c1）核心測試全數通過。")

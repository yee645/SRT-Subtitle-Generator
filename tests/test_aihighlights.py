# -*- coding: utf-8 -*-
"""
剪輯器 E-14c5：AI 精華片段建議的核心（subtitle/aihighlights.py）。

1. 送出去的：只有文字（每句一行、沒有時間），送法跟建議剪點一樣。
2. 讀回覆：句子編號換成時間；編號超出這一批、from > to、太短、太長、跟前面（含前幾批）重疊都不收；
   一批最多 MAX_PER_BATCH 段；標題與原因截短；照時間排；讀不到 JSON 拋錯。
3. describe／ranges：一條的寫法、切片籃要的 (開始, 結束, 名字)（沒標題用「精華N」）。
4. 功能代號是「剪輯建議」。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import aiassist, aihighlights  # noqa: E402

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


# 每句 4 秒：第 i 句 i*4+0.5 ～ i*4+3.5
cues = [{"start": i * 4.0 + 0.5, "end": i * 4.0 + 3.5, "text": f"第{i}句"} for i in range(60)]
cues[2]["text"] = "第一行\n第二行"

# ----- 1 -----
b = aihighlights.batches(cues)
check("一批、換行換成空白", len(b) == 1 and b[0][1][2] == "第一行 第二行")
check("切批", [s for s, _t in aihighlights.batches(cues, 25)] == [0, 25, 50])
old = aihighlights.MAX_BATCH
aihighlights.MAX_BATCH = 20
check("預設一批 MAX_BATCH 句", [s for s, _t in aihighlights.batches(cues)] == [0, 20, 40])
aihighlights.MAX_BATCH = old
system, user = aihighlights.build_prompt(b[0][1])
check("送的是編號＋文字、沒有時間", user.splitlines()[0] == "1. 第0句" and "0.5" not in user and "3.5" not in user, user[:40])
check("系統提示要 JSON、clips、最多 3 段", "JSON" in system and "clips" in system and "3 段" in system)
check("說明送什麼", "60 句字幕的文字" in aihighlights.what_is_sent(60) and "不送時間" in aihighlights.what_is_sent(60))

# ----- 2 -----
reply = """好：
{"clips": [{"from": 11, "to": 15, "title": "%s", "why": "%s"},
           {"from": 2, "to": 5, "title": "開場金句", "why": "有梗"},
           {"from": 4, "to": 6, "title": "重疊", "why": "跟開場重疊"},
           {"from": 30, "to": 30, "title": "太短"},
           {"from": 31, "to": 60, "title": "太長"},
           {"from": 9, "to": 8, "title": "反了"},
           {"from": 0, "to": 3, "title": "從零"},
           {"from": 58, "to": 61, "title": "超出"},
           "不是物件",
           {"from": "x", "to": 3},
           {"from": 40, "to": 42, "why": "沒有標題"},
           {"from": 50, "to": 52, "title": "第四段"}]}""" % ("很長的標題" * 10, "很長的原因" * 20)
got = aihighlights.parse_reply(reply, 0, cues, 60)
check("收三段、照時間排", [(c["first"], c["last"]) for c in got] == [(1, 4), (10, 14), (39, 41)], str(got))
check("時間是那幾句的開始到結束", (got[0]["start"], got[0]["end"]) == (4.5, 19.5), str(got[0]))
check("標題截短", got[1]["title"] == ("很長的標題" * 10)[:aihighlights.MAX_TITLE_CHARS])
check("原因截短", got[1]["why"] == ("很長的原因" * 20)[:aihighlights.MAX_WHY_CHARS])
check("沒有標題是空的", got[2]["title"] == "" and got[2]["why"] == "沒有標題")
check("一批最多 MAX_PER_BATCH 段", aihighlights.MAX_PER_BATCH == 3 and len(got) == 3)
# 太短／太長的邊界
one = '{"clips": [{"from": 1, "to": 1, "title": "一句"}]}'
check("一句 3 秒太短不收", aihighlights.parse_reply(one, 0, cues, 60) == [])
two = '{"clips": [{"from": 1, "to": 2, "title": "兩句"}]}'
check("兩句 7 秒收", len(aihighlights.parse_reply(two, 0, cues, 60)) == 1)
long_ok = '{"clips": [{"from": 1, "to": 23, "title": "剛好"}]}'  # 0.5～91.5 = 91 秒
check("91 秒太長不收", aihighlights.parse_reply(long_ok, 0, cues, 60) == [])
check("23 句 87 秒收", len(aihighlights.parse_reply('{"clips": [{"from": 2, "to": 23}]}', 0, cues, 60)) == 1)
# 前幾批已經收的
taken = [(4.5, 19.5)]
check("跟前幾批重疊不收", aihighlights.parse_reply('{"clips": [{"from": 3, "to": 6}]}', 0, cues, 60, taken) == [])
check("相接不算重疊", len(aihighlights.parse_reply('{"clips": [{"from": 6, "to": 8}]}', 0, cues, 60, taken)) == 1)
# 第二批：編號從這一批算
later = aihighlights.parse_reply('{"clips": [{"from": 1, "to": 3, "title": "後面"}]}', 25, cues, 25)
check("第二批的編號換成整份的第幾句", [(c["first"], c["last"]) for c in later] == [(25, 27)], str(later))
check("超出這一批不收", aihighlights.parse_reply('{"clips": [{"from": 24, "to": 26}]}', 25, cues, 25) == [])
check("最後一批不足也不超出", aihighlights.parse_reply('{"clips": [{"from": 9, "to": 11}]}', 50, cues, 25) == [])
check("讀不到 JSON 拋錯", isinstance(error_of(aihighlights.parse_reply, "沒有", 0, cues), aihighlights.HighlightReplyError))
check("沒有 clips 拋錯", isinstance(error_of(aihighlights.parse_reply, '{"cuts": []}', 0, cues),
                                   aihighlights.HighlightReplyError))
check("空清單：沒有建議", aihighlights.parse_reply('{"clips": []}', 0, cues) == [])

# ----- 3 -----
check("describe", aihighlights.describe(got[0]) == "開場金句（4.5～19.5 秒，15 秒）：有梗", aihighlights.describe(got[0]))
check("describe 沒標題沒原因", aihighlights.describe({"start": 1.0, "end": 11.0, "title": "", "why": ""})
      == "精華（1.0～11.0 秒，10 秒）")
check("ranges 給切片籃、沒標題用精華N", aihighlights.ranges(got) == [
    (4.5, 19.5, "開場金句"), (40.5, 59.5, got[1]["title"]), (156.5, 167.5, "精華3")], str(aihighlights.ranges(got)))

# ----- 4 -----
check("功能代號是剪輯建議", aihighlights.FEATURE == "edit" and "edit" in aiassist.FEATURE_NAMES)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("AI 精華片段建議核心（E-14c5）測試全數通過。")

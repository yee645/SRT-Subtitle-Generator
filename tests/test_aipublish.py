# -*- coding: utf-8 -*-
"""
剪輯器 E-14c3：AI 產生發佈資訊的核心（subtitle/aipublish.py）。

1. 送出去的：字幕併成段、每段一個編號、只有文字（沒有時間）；句子多時幾句併一段、最多 MAX_BLOCKS 段；每段截斷。
2. 讀回覆：標題最多 3 個、去重、不超過 100 字；說明整理過；章節照段換成那一段第一句的時間（秒取整）、首章 0:00、
   太短的併掉、不到 3 章就不給、編號超出範圍不收；標籤去重、拿掉 #、總長不超過 500；hashtag 最多 5 個、補 #、拿掉空白。
   讀不到 JSON、標題說明都沒有：拋錯。
3. 整段說明：說明＋章節＋hashtag；超過 5,000 位元組時只截說明、章節完整。
4. 發佈健檢接得上；章節換成審片標記。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import aiassist, aipublish, chaptercheck  # noqa: E402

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


cues = [{"start": i * 10.0 + 0.4, "end": i * 10.0 + 9.0, "text": f"第{i}句 內容"} for i in range(12)]
cues.insert(3, {"start": 30.2, "end": 30.3, "text": "  "})
cues[5]["start"] = 35.0  # 第 5 段離第 4 段只有 5 秒：當成一章會太短

# ----- 1 -----
parts = aipublish.blocks(cues)
check("一句一段（空的跳過）", len(parts) == 12 and parts[0] == {"start": 0.4, "text": "第0句 內容"}, str(parts[:2]))
system, user = aipublish.build_prompt(parts)
check("送的是編號＋文字、沒有時間", user.splitlines()[:2] == ["1. 第0句 內容", "2. 第1句 內容"] and "0.4" not in user
      and "10.4" not in user, user[:60])
check("系統提示要 JSON、不准編造", "JSON" in system and "不要編造" in system and "chapters" in system)
many = [{"start": float(i), "text": "字" * 10} for i in range(1000)]
big = aipublish.blocks(many)
check("句子多：幾句併一段、最多 MAX_BLOCKS 段", len(big) == aipublish.MAX_BLOCKS and big[1]["start"] == 5.0
      and len(big[0]["text"]) == min(5 * 10 + 4, aipublish.MAX_BLOCK_CHARS), str((len(big), big[1]["start"], len(big[0]["text"]))))
check("每段截斷", all(len(p["text"]) <= aipublish.MAX_BLOCK_CHARS for p in aipublish.blocks([{"start": 0, "text": "長" * 999}])))
check("說明送什麼", "12 句字幕的文字" in aipublish.what_is_sent(12) and "不送時間" in aipublish.what_is_sent(12))

# ----- 2 -----
reply = """```json
{"titles": ["標題一", "標題一", "標題二", "標題三", "標題四", "%s"],
 "description": "  這支影片講剪接。 \\n 適合新手。 ",
 "chapters": [{"n": 1, "title": "開場"}, {"n": 4, "title": "第二部分"}, {"n": 5, "title": "太近了"},
              {"n": 8, "title": "第三部分"}, {"n": 99, "title": "超出"}, {"n": 10, "title": ""}],
 "tags": ["剪輯", "#剪輯", "Premiere 教學", "%s"],
 "hashtags": ["剪輯", "#影片 教學", "#剪輯", "a", "b", "c", "d"]}
```""" % ("長" * 150, "超" * 40)
got = aipublish.parse_reply(reply, parts, 120.0)
check("標題：去重、最多 3 個", got["titles"] == ["標題一", "標題二", "標題三"], str(got["titles"]))
check("說明：整理過", got["description"] == "這支影片講剪接。\n適合新手。", repr(got["description"]))
ch = got["chapters"]
check("章節：換成那一段的時間、首章 0:00、太短的併掉、超出的不收",
      [(c["start"], c["title"]) for c in ch] == [(0.0, "開場"), (30.0, "第二部分"), (70.0, "第三部分")], str(ch))
check("章節過 YouTube 規則", chaptercheck.validate_chapters(ch, 120.0)["ok"])
check("標籤：去重、拿掉 #、太長的截斷", got["tags"][:2] == ["剪輯", "Premiere 教學"] and len(got["tags"][2]) == aipublish.MAX_TAG_CHARS,
      str(got["tags"]))
check("hashtag：補 #、拿掉空白、去重、最多 5 個", got["hashtags"] == ["#剪輯", "#影片教學", "#a", "#b", "#c"], str(got["hashtags"]))
two = aipublish.parse_reply('{"titles": ["t"], "chapters": [{"n": 1, "title": "a"}, {"n": 5, "title": "b"}]}', parts, 120.0)
check("章節不到 3 章：不給", two["chapters"] == [])
late = aipublish.parse_reply('{"titles": ["t"], "chapters": [{"n": 3, "title": "a"}, {"n": 7, "title": "b"}, {"n": 10, "title": "c"}]}',
                             parts, 120.0)["chapters"]
check("第一章不是從頭開始：改成 0:00", [c["start"] for c in late] == [0.0, 60.0, 90.0], str(late))
check("標題太長截斷", len(aipublish.parse_reply('{"titles": ["%s"]}' % ("長" * 150), parts)["titles"][0]) == 100)
budget = aipublish.parse_reply('{"titles": ["t"], "tags": [%s]}' % ", ".join(f'"標籤{i:02d}{"x" * 20}"' for i in range(40)), parts)
check("標籤總長不超過 500", 0 < sum(len(t) for t in budget["tags"]) + len(budget["tags"]) - 1 <= 500, str(len(budget["tags"])))
check("讀不到 JSON：拋錯", isinstance(error_of(aipublish.parse_reply, "沒有", parts), aipublish.PublishReplyError))
check("標題說明都沒有：拋錯", isinstance(error_of(aipublish.parse_reply, '{"tags": ["a"]}', parts), aipublish.PublishReplyError))

# ----- 3 -----
text = aipublish.full_description(got)
check("整段：說明、章節、hashtag", text == "這支影片講剪接。\n適合新手。\n\n0:00 開場\n0:30 第二部分\n1:10 第三部分\n\n#剪輯 #影片教學 #a #b #c",
      text)
long = dict(got, description="中" * 3000)
text = aipublish.full_description(long)
check("超過 5,000 位元組：只截說明、章節完整", len(text.encode("utf-8")) <= 5000 and "1:10 第三部分" in text
      and text.endswith("#c"), str(len(text.encode("utf-8"))))
check("沒有章節、hashtag：只有說明", aipublish.full_description({"description": "只有說明"}) == "只有說明")

# ----- 4 -----
check("發佈健檢：太長的標題會講", aipublish.check("長" * 120, "說明", ["a"]) and not aipublish.check("好標題", "說明", ["a"]),
      str(aipublish.check("長" * 120, "說明", ["a"])))
check("章節 → 審片標記", aipublish.chapter_markers(ch) == [{"t": 0.0, "note": "開場"}, {"t": 30.0, "note": "第二部分"},
                                                            {"t": 70.0, "note": "第三部分"}])
check("功能代號是字幕輔助", aipublish.FEATURE == "subtitle" and aipublish.FEATURE in aiassist.FEATURE_NAMES)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("AI 產生發佈資訊（E-14c3）核心測試全數通過。")

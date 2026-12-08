# -*- coding: utf-8 -*-
"""
剪輯器 E-14b1：AI 找素材的規則（subtitle/aifind.py）。

1. 送出去的只有那句話：不含標籤（自動標籤是從檔名、資料夾名稱拆的）、檔名、路徑、作者；太長的句子截斷。
2. 讀 AI 的回覆：包在 ```json 或多講一句也讀得到；壞掉的、沒有詞的拋 PlanError；詞去重、轉小寫、有上限；
   種類、長度不認得就當空的。
3. 排序：標籤完全相同 > 名稱裡有 > 標籤裡有一部分；種類、長度不合的排後面；一個都對不上的不列；
   同分照平常的順序（星號在前）。專案素材照檔名。
4. 沒開 AI：退回一般的拆詞。結果那一行講 AI 把那句話轉成什麼、找到幾個。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import aifind  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def item(i, name, kind, tags, seconds=None, category="", star=False, author="某作者", file=None):
    return {"id": f"id{i}", "file": file or f"秘密資料夾/{name}.mp3", "kind": kind, "category": category,
            "tags": list(tags), "name": name, "source": "", "author": author, "license": "", "url": "",
            "added": f"2026-12-0{i}", "seconds": seconds, "star": star, "used": ""}


items = [
    item(1, "Morning Piano", "audio", ["鋼琴", "輕快", "片頭"], 95, "music"),
    item(2, "glass_break_01", "audio", ["玻璃", "破碎"], 1.2, "sfx"),
    item(3, "城市空拍", "video", ["城市", "空拍"], 20, "video"),
    item(4, "piano sad", "audio", ["鋼琴", "悲傷"], 120, "music", star=True),
    item(5, "logo", "image", ["片頭"], None, "image"),
]

# ----- 1 -----
system, user = aifind.build_prompt("找  一段\n輕快的音樂")
check("送出的只有那句話（空白整理過）", user == "想找的素材：找 一段 輕快的音樂" and "JSON" in system, user)
check("不送標籤、檔名、路徑、作者（系統提示是固定的字、沒有素材資料）", system == aifind.SYSTEM
      and not any(s in user for s in ("鋼琴", "片頭", "Morning Piano", "秘密資料夾", ".mp3", "某作者", "glass_break")))
check("要中英文同義詞", "英文" in system)
check("太長的句子截斷", len(aifind.build_prompt("字" * 1000)[1]) <= aifind.MAX_QUERY_CHARS + 10)
check("送出前寫明送什麼（只有那句話）", "只有" in aifind.what_is_sent("找鋼琴") and "找鋼琴" in aifind.what_is_sent("找鋼琴"))

# ----- 2 -----
plan = aifind.parse_plan('好的：\n```json\n{"words": ["鋼琴", "Piano", "鋼琴", "輕快"], "kind": "audio", "length": "zzz"}\n```')
check("包起來也讀得到、去重、小寫", plan["words"] == ["鋼琴", "piano", "輕快"], str(plan))
check("種類認得、長度不認得當空的", plan["kind"] == "audio" and plan["length"] == "")
check("種類不認得當空的", aifind.parse_plan('{"words": ["a"], "kind": "music", "length": "long"}')["kind"] == ""
      and aifind.parse_plan('{"words": ["a"], "kind": "music", "length": "long"}')["length"] == "long")
for bad in ("沒有 JSON", '{"words": []}', '{"words": "鋼琴"}', '[1,2]', '{"words": [1, 2]}', "{壞掉"):
    try:
        aifind.parse_plan(bad)
        check(f"讀不懂拋錯：{bad}", False)
    except aifind.PlanError:
        check(f"讀不懂拋錯：{bad}", True)
check("詞數與長度有上限", len(aifind.parse_plan('{"words": [' + ",".join(f'"w{i}"' for i in range(40)) + "]}")["words"])
      == aifind.MAX_WORDS and len(aifind.parse_plan('{"words": ["' + "長" * 99 + '"]}')["words"][0])
      == aifind.MAX_WORD_CHARS)
check("前面有別的大括號也找得到", aifind.parse_plan('{壞 } 再來 {"words": ["a"]}')["words"] == ["a"])

# ----- 3 -----
ranked = aifind.rank(items, {"words": ["鋼琴", "輕快"], "kind": "audio", "length": ""})
names = [i["name"] for _s, i in ranked]
check("兩個詞都中的在前", names[0] == "Morning Piano", str(names))
check("一個都對不上的不列", "城市空拍" not in names and "glass_break_01" not in names)
check("回傳複本", ranked[0][1] is not items[0])
ranked = aifind.rank(items, {"words": ["片頭"], "kind": "audio", "length": ""})
check("種類不合的排後面（還是列）", [i["name"] for _s, i in ranked] == ["Morning Piano", "logo"])
ranked = aifind.rank(items, {"words": ["鋼琴"], "kind": "", "length": "long"})
check("長度不合的排後面", [i["name"] for _s, i in ranked] == ["piano sad", "Morning Piano"])
ranked = aifind.rank(items, {"words": ["鋼琴"], "kind": "", "length": ""})
check("同分照平常的順序（星號在前）", [i["name"] for _s, i in ranked] == ["piano sad", "Morning Piano"])
ranked = aifind.rank(items, {"words": ["piano"], "kind": "", "length": ""})
check("名稱裡有也算", {i["name"] for _s, i in ranked} == {"Morning Piano", "piano sad"})
s_exact = aifind.rank(items, {"words": ["玻璃"], "kind": "", "length": ""})[0][0]
s_part = aifind.rank(items, {"words": ["玻"], "kind": "", "length": ""})[0][0]
s_name = aifind.rank(items, {"words": ["glass"], "kind": "", "length": ""})[0][0]
check("標籤完全相同 > 名稱裡有 > 標籤裡有一部分", s_exact > s_name > s_part, f"{s_exact} {s_name} {s_part}")
paths = ["/a/piano_intro.mp3", "/a/city.mp4", "/a/glass-break.wav"]
kinds = {"/a/piano_intro.mp3": "audio", "/a/city.mp4": "video", "/a/glass-break.wav": "audio"}
rp = aifind.rank_paths(paths, {"words": ["glass", "break"], "kind": "", "length": ""}, kind_of=kinds.get)
check("專案素材照檔名", [p for _s, p in rp] == ["/a/glass-break.wav"])
rp = aifind.rank_paths(paths, {"words": ["piano", "city"], "kind": "video", "length": ""}, kind_of=kinds.get)
check("專案素材：種類合的在前", [p for _s, p in rp] == ["/a/city.mp4", "/a/piano_intro.mp3"])

# ----- 4 -----
check("沒開 AI：退回拆詞", aifind.fallback_plan("鋼琴 輕快")["words"] == ["鋼琴", "輕快"])
line = aifind.describe({"words": ["鋼琴", "輕快"], "kind": "audio", "length": "long"}, 3)
check("結果那一行", "鋼琴、輕快" in line and "聲音" in line and "3 個" in line, line)
check("沒找到也講", "沒有找到" in aifind.describe({"words": ["x"], "kind": "", "length": ""}, 0))

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("AI 找素材（E-14b1）規則測試全數通過。")

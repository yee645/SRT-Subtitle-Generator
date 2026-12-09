# -*- coding: utf-8 -*-
"""
剪輯器 E-14b2：AI 建議標籤的規則（subtitle/aitags.py）。

1. 送出去的只有名稱、種類、長度（取整數）：不送路徑、資料夾、作者、現有標籤；一次有上限；名稱太長截斷。
2. 讀回覆：包起來也讀得到；照編號對回去，沒給的是空的；標籤整理過（# 拿掉、去重、長度與個數上限、不是字串的跳過）；
   一個都沒有就拋錯。
3. 建議裡拿掉素材已經有的標籤（大小寫不同算同一個）；只加勾的那些。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import aitags  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


items = [
    {"id": "a", "file": "私人/morning piano.m4a", "kind": "audio", "category": "music", "tags": ["私人", "Piano"],
     "name": "morning piano", "author": "某作者", "seconds": 12.6},
    {"id": "b", "file": "x/logo.png", "kind": "image", "category": "image", "tags": [], "name": "logo",
     "author": "", "seconds": None},
]

# ----- 1 -----
entries = [aitags.entry_of(i) for i in items]
check("只有名稱、種類、長度", entries[0] == {"name": "morning piano", "kind": "audio", "seconds": 13}
      and entries[1]["seconds"] is None)
system, user = aitags.build_prompt(entries)
check("送出的內容", user.splitlines() == ["1. 名稱：morning piano｜種類：聲音｜長度：13 秒", "2. 名稱：logo｜種類：圖片"], user)
check("不送路徑、資料夾、作者、現有標籤", not any(s in user for s in ("私人", "Piano", "某作者", ".m4a", "x/")))
check("系統提示是固定的字", system == aitags.SYSTEM and "JSON" in system)
many = [aitags.entry_of({"name": f"n{i}", "kind": "audio"}) for i in range(50)]
check("一次有上限", len(aitags.build_prompt(many)[1].splitlines()) == aitags.MAX_BATCH)
check("名稱太長截斷", len(aitags.entry_of({"name": "長" * 300})["name"]) == aitags.MAX_NAME_CHARS)
check("送出前寫明送什麼", "2 個素材的名稱" in aitags.what_is_sent(2) and "長度" in aitags.what_is_sent(2))

# ----- 2 -----
reply = aitags.parse_reply('好的\n```json\n{"1": ["#鋼琴", "輕快", "輕快", "piano", "PIANO", 3, "很長很長很長很長很長很長很長"], '
                           '"9": ["多的"]}\n```', 2)
check("照編號對回去、沒給的是空的", len(reply) == 2 and reply[1] == [], str(reply))
check("整理過：# 拿掉、去重（大小寫）、不是字串的跳過、太長截斷", reply[0][:3] == ["鋼琴", "輕快", "piano"]
      and len(reply[0][3]) == aitags.MAX_TAG_CHARS and len(reply[0]) == 4, str(reply[0]))
check("個數上限", len(aitags.parse_reply('{"1": [' + ",".join(f'"t{i}"' for i in range(20)) + "]}", 1)[0])
      == aitags.MAX_TAGS)
for bad in ("沒有", '{"1": []}', '{"1": "鋼琴"}', '{"x": ["a"]}'):
    try:
        aitags.parse_reply(bad, 1)
        check(f"讀不懂拋錯：{bad}", False)
    except aitags.TagReplyError:
        check(f"讀不懂拋錯：{bad}", True)

# ----- 3 -----
sug = aitags.suggestions(items, reply)
check("拿掉已經有的（大小寫不同算同一個）", sug == [("a", ["鋼琴", "輕快", reply[0][3]]), ("b", [])], str(sug))
new, changed = aitags.apply(items, {"a": ["鋼琴"], "b": []})
check("只加勾的那些", changed and new[0]["tags"] == ["私人", "Piano", "鋼琴"] and new[1]["tags"] == [], str(new[0]["tags"]))
check("不改到傳進來的", items[0]["tags"] == ["私人", "Piano"])
check("什麼都沒勾：沒改", aitags.apply(items, {"a": []}) == (items, False) or not aitags.apply(items, {"a": []})[1])

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("AI 建議標籤（E-14b2）規則測試全數通過。")

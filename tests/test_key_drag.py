# -*- coding: utf-8 -*-
"""
剪輯器 E-13g5：時間軸拖關鍵影格的核心（assemble.key_times、assemble.move_track_key）。

1. key_times：每個值的時間合在一起、同一時間只算一次、照時間排；壞掉的關鍵影格當沒有。
2. move_track_key：那個時間的每一個值一起拖；夾在 0～長度；撞到別的時間蓋掉那一個；沒有那個時間原樣；不改原本的。
"""
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import assemble  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def k(t, v):
    return {"t": t, "v": v, "ease": "linear"}


ov = {"path": "a.png", "at": 1.0, "duration": 5.0, "rect": [0.1, 0.1, 0.3, 0.3],
      "keys": {"x": [k(1.0, 0.1), k(3.0, 0.5)], "opacity": [k(1.0, 0.5), k(4.0, 1.0)]}}
music = {"path": "a.m4a", "at": 0.0, "volume": 0.5, "keys": {"volume": [k(0.5, 0.2), k(1.5, 0.8)]}}

# ----- 1 -----
check("疊加：時間合在一起、只算一次、照時間排", assemble.key_times("overlays", ov) == [1.0, 3.0, 4.0],
      str(assemble.key_times("overlays", ov)))
check("音樂", assemble.key_times("music", music) == [0.5, 1.5])
check("沒有關鍵影格", assemble.key_times("overlays", {"path": "a.png"}) == [])
check("壞掉的當沒有", assemble.key_times("overlays", dict(ov, keys="壞")) == [])

# ----- 2 -----
before = copy.deepcopy(ov)
moved = assemble.move_track_key("overlays", ov, 1.0, 2.0, 5.0)
check("同一時間的每一個值一起拖", [x["t"] for x in moved["keys"]["x"]] == [2.0, 3.0]
      and [x["t"] for x in moved["keys"]["opacity"]] == [2.0, 4.0], str(moved["keys"]))
check("值不變", moved["keys"]["x"][0]["v"] == 0.1 and moved["keys"]["opacity"][0]["v"] == 0.5)
check("不改原本的", ov == before)
only = assemble.move_track_key("overlays", ov, 3.0, 3.5, 5.0)
check("只有那個值有的：只拖那個值", [x["t"] for x in only["keys"]["x"]] == [1.0, 3.5]
      and [x["t"] for x in only["keys"]["opacity"]] == [1.0, 4.0])
check("夾在長度裡", assemble.key_times("overlays", assemble.move_track_key("overlays", ov, 4.0, 99, 5.0))[-1] == 5.0)
check("夾在 0", assemble.key_times("overlays", assemble.move_track_key("overlays", ov, 1.0, -3, 5.0))[0] == 0.0)
hit = assemble.move_track_key("overlays", ov, 1.0, 3.0, 5.0)
check("撞到別的時間：蓋掉那一個", [(x["t"], x["v"]) for x in hit["keys"]["x"]] == [(3.0, 0.1)], str(hit["keys"]["x"]))
same = assemble.move_track_key("overlays", ov, 2.2, 2.5, 5.0)
check("沒有那個時間：原樣（複本）", same == ov and same is not ov)
check("音樂也能拖", assemble.key_times("music", assemble.move_track_key("music", music, 0.5, 1.0, 2.0)) == [1.0, 1.5])
check("其他欄位照抄", {k2: v for k2, v in moved.items() if k2 != "keys"} == {k2: v for k2, v in ov.items() if k2 != "keys"})

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("拖關鍵影格核心（E-13g5）測試全數通過。")

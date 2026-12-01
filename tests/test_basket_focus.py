# -*- coding: utf-8 -*-
"""
剪輯器 E-11j2：切片籃每一段自己的直式焦點（`subtitle/clipbasket.py` 的 focus_x）。

1. 整理：直式段落的 focus_x 留著（兩位小數）；橫式段落的 focus_x 不留；不是 0～1 的數字（文字、true、1.5、-0.1、NaN）丟錯。
   沒寫 focus_x 的段落照舊（E-11e1／E-11e2 的專案不變）。
2. set_focus：直式段落改自己的焦點、None 改回共用；橫式段落不改。set_vertical 改回橫式時焦點一起拿掉。
3. focus_of：有自己的用自己的，沒有用共用的；橫式段落一律共用。
4. 清單：有自己的焦點寫〔直式 0.30〕，沒有照舊〔直式〕。
5. 專案存讀：focus_x 跟著切片籃存、讀回來一樣。
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import clipbasket as cb  # noqa: E402
from subtitle import project as pj  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("PASS" if cond else f"FAIL {detail}"), name)
    if not cond:
        failures.append(name)


def raises(fn):
    try:
        fn()
    except cb.BasketError:
        return True
    return False


print("1. 整理")
v = cb.normalize([{"start": 0, "end": 2, "name": "a", "vertical": True, "focus_x": 0.3333}])
check("直式段落的焦點留著、兩位小數", v[0].get("focus_x") == 0.33, v)
h = cb.normalize([{"start": 0, "end": 2, "name": "a", "focus_x": 0.3}])
check("橫式段落的焦點不留", "focus_x" not in h[0], h)
check("整數 0、1 可以", cb.normalize([{"start": 0, "end": 2, "vertical": True, "focus_x": 1}])[0]["focus_x"] == 1.0)
for bad in ("左邊", True, 1.5, -0.1, math.nan, [0.5]):
    check(f"焦點 {bad!r} 不合理丟錯",
          raises(lambda b=bad: cb.normalize([{"start": 0, "end": 2, "vertical": True, "focus_x": b}])))
old = [{"start": 0, "end": 2, "name": "a"}, {"start": 3, "end": 5, "name": "b", "vertical": True}]
check("沒寫焦點的段落照舊", cb.normalize(old) == old)
check("focus_x 是 None 當沒寫", cb.normalize([{"start": 0, "end": 2, "vertical": True, "focus_x": None}])
      == [{"start": 0.0, "end": 2.0, "name": "", "vertical": True}])

print("2. set_focus／set_vertical")
items = cb.normalize(old)
got = cb.set_focus(items, 1, 0.256)
check("直式段落改自己的焦點", got[1].get("focus_x") == 0.26 and items[1].get("focus_x") is None, got)
check("None 改回共用", "focus_x" not in cb.set_focus(got, 1, None)[1])
check("橫式段落不改", cb.set_focus(items, 0, 0.2) == items)
check("超出範圍的序號不改", cb.set_focus(items, 9, 0.2) == items)
check("不合理的焦點丟錯", raises(lambda: cb.set_focus(items, 1, 3)))
check("改回橫式：焦點一起拿掉", cb.set_vertical(got, 1, False)[1] == {"start": 3.0, "end": 5.0, "name": "b"})
check("再勾直式：沒有舊的焦點", "focus_x" not in cb.set_vertical(cb.set_vertical(got, 1, False), 1, True)[1])

print("3. focus_of")
check("有自己的用自己的", cb.focus_of(got[1], 0.5) == 0.26)
check("沒有用共用的", cb.focus_of(items[1], 0.7) == 0.7)
check("橫式一律共用", cb.focus_of({"start": 0, "end": 1, "name": "", "focus_x": 0.1}, 0.7) == 0.7)

print("4. 清單")
check("有自己的焦點：〔直式 0.26〕", cb.label(got, 1, two_lines=True).startswith("02　〔直式 0.26〕b\n"),
      cb.label(got, 1, two_lines=True))
check("沒有：照舊〔直式〕", cb.label(items, 1, two_lines=True).startswith("02　〔直式〕b\n"))

print("5. 專案存讀")
import tempfile  # noqa: E402

tmpdir = tempfile.mkdtemp()
media = os.path.join(tmpdir, "主片.mp4")
open(media, "wb").close()
state = dict(pj.new_state(), media=media, basket=got)
path = pj.save(state, os.path.join(tmpdir, "切片.srtproj"))
loaded, _missing = pj.load(path)
doc_basket = loaded.get("basket")
check("存讀後焦點一樣", doc_basket == got, repr(doc_basket))

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

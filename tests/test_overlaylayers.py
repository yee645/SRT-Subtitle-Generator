# -*- coding: utf-8 -*-
"""剪輯器 E-21c：疊加畫面的上下層（`subtitle/overlaylayers.py`，純計算；每段的 (開始, 結束) 由呼叫端給）。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import overlaylayers as ol  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


spans = [(0.0, 4.0), (2.0, 6.0), (3.0, 4.0), (10.0, 12.0)]
check("第 1 段：下面 0、上面 2（第 2、3 段跟它重疊）", ol.layering(spans, 0) == (0, 2), str(ol.layering(spans, 0)))
check("第 2 段：下面 1、上面 1", ol.layering(spans, 1) == (1, 1), str(ol.layering(spans, 1)))
check("第 3 段：下面 2、上面 0", ol.layering(spans, 2) == (2, 0), str(ol.layering(spans, 2)))
check("第 4 段沒跟誰重疊", ol.layering(spans, 3) == (0, 0))
check("頭尾剛好接在一起不算", ol.layering([(0.0, 2.0), (2.0, 4.0)], 1) == (0, 0))
check("差一點點也算重疊", ol.layering([(0.0, 2.0), (1.99, 3.99)], 1) == (1, 0))
check("長度 0 的段不算跟誰重疊", ol.layering([(0.0, 4.0), (2.0, 2.0)], 1) == (0, 0))
check("index 超出範圍：(0, 0)", ol.layering(spans, 9) == (0, 0) and ol.layering(spans, -1) == (0, 0))
check("空清單", ol.layering([], 0) == (0, 0) and ol.describe([], 0) == "")

check("說明：兩邊都有", ol.describe(spans, 1) == "跟 2 段同時出現：蓋在 1 段上面、被 1 段蓋住（後加的在上面）",
      ol.describe(spans, 1))
check("說明：只有被蓋住", ol.describe(spans, 0) == "跟 2 段同時出現：被 2 段蓋住（後加的在上面）", ol.describe(spans, 0))
check("說明：只有蓋在上面", ol.describe(spans, 2) == "跟 2 段同時出現：蓋在 2 段上面（後加的在上面）",
      ol.describe(spans, 2))
check("說明：沒重疊是空字串", ol.describe(spans, 3) == "")
check("不改傳進來的清單", spans == [(0.0, 4.0), (2.0, 6.0), (3.0, 4.0), (10.0, 12.0)])

print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
sys.exit(1 if failures else 0)

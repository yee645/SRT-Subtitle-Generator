# -*- coding: utf-8 -*-
"""
剪輯器 E-12n：疊加塊上的縮圖（`subtitle/cliptiles.py`）。

1. 從塊的開頭鋪起、每格一樣寬、最後一格截在塊尾；格子接得剛好（沒有縫、沒有重疊）。
2. 影片：每格取格子中間對到素材的那一秒（照 at、in）；截短的最後一格取截短後的中間。
3. 圖片：每格都是 0 秒（同一張）。
4. 格數太多：放寬到剛好 MAX_TILES 格；塊是空的、格寬不合理：空清單。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import cliptiles  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def close(a, b):
    return len(a) == len(b) and all(all(abs(x - y) < 1e-9 for x, y in zip(p, q)) for p, q in zip(a, b))


# ----- 1、2 -----
clip = {"path": "b.mp4", "at": 2.0, "in": 1.0, "out": 4.5}
got = cliptiles.tiles(clip, 2.0, 5.5, 1.0)
want = [(2.0, 3.0, 1.5), (3.0, 4.0, 2.5), (4.0, 5.0, 3.5), (5.0, 5.5, 4.25)]
check("影片：從塊的開頭鋪起、最後一格截在塊尾、每格取中間對到的那一秒", close(got, want), got)
check("格子接得剛好", all(abs(got[i][1] - got[i + 1][0]) < 1e-12 for i in range(len(got) - 1))
      and got[0][0] == 2.0 and got[-1][1] == 5.5)
got = cliptiles.tiles({"path": "b.mp4", "at": 0.0}, 0.0, 2.0, 1.0)
check("沒給 in：從素材開頭算", close(got, [(0.0, 1.0, 0.5), (1.0, 2.0, 1.5)]), got)
got = cliptiles.tiles(clip, 2.0, 4.0, 2.0)
check("剛好整除：沒有多一格", close(got, [(2.0, 4.0, 2.0)]), got)

# ----- 3 -----
got = cliptiles.tiles({"path": "logo.PNG", "at": 8.0, "duration": 3.0}, 8.0, 11.0, 1.2)
check("圖片：每格都是 0 秒、照樣截在塊尾", [t[2] for t in got] == [0.0, 0.0, 0.0] and abs(got[-1][1] - 11.0) < 1e-9
      and abs(got[-1][0] - 10.4) < 1e-9, got)

# ----- 4 -----
got = cliptiles.tiles(clip, 0.0, 1000.0, 0.5)
check("格數太多：放寬到剛好 MAX_TILES 格、照樣蓋滿", len(got) == cliptiles.MAX_TILES and got[0][0] == 0.0
      and abs(got[-1][1] - 1000.0) < 1e-6, (len(got), got[-1]))
check("塊是空的、格寬不合理：空清單", cliptiles.tiles(clip, 3.0, 3.0, 1.0) == []
      and cliptiles.tiles(clip, 3.0, 2.0, 1.0) == [] and cliptiles.tiles(clip, 2.0, 5.0, 0.0) == []
      and cliptiles.tiles(clip, 2.0, 5.0, -1.0) == [])

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

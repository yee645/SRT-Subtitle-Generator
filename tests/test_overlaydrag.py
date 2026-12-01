# -*- coding: utf-8 -*-
"""
剪輯器 E-11k2：疊加畫面在預覽上拖的規則（`subtitle/overlaydrag.py`）。

1. hit：四個角的把手優先（框很小也拉得到角）、框裡面是搬、外面 None。
2. move：大小不變、不出畫布（拖過頭停在邊上）。
3. resize：對角不動；寬高至少 5%（拉過頭停住，不會翻過去）；不出畫布。
4. snap：離邊 1% 以內貼齊；遠的不動。
5. clean：結果 `assemble.normalize` 一定收得下（隨機拖一千次都收）；describe 寫百分比。
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import assemble  # noqa: E402
from subtitle import overlaydrag as od  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("PASS" if cond else f"FAIL {detail}"), name)
    if not cond:
        failures.append(name)


def near(a, b, tol=1e-4):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


r = [0.62, 0.04, 0.34, 0.34]
print("1. hit")
check("左上角", od.hit(r, 0.62, 0.04) == "tl")
check("右下角", od.hit(r, 0.96, 0.38) == "br")
check("右上角、左下角", od.hit(r, 0.955, 0.045) == "tr" and od.hit(r, 0.625, 0.375) == "bl")
check("框裡面：搬", od.hit(r, 0.8, 0.2) == "move")
check("外面：None", od.hit(r, 0.3, 0.5) is None)
tiny = [0.5, 0.5, 0.05, 0.05]
check("框很小：角的把手優先", od.hit(tiny, 0.51, 0.51, handle=0.03) == "tl")

print("2. move")
check("往左下搬", near(od.move(r, -0.2, 0.3), [0.42, 0.34, 0.34, 0.34]), od.move(r, -0.2, 0.3))
check("拖過頭停在右邊、上邊", near(od.move(r, 0.5, -0.5), [0.66, 0.0, 0.34, 0.34]), od.move(r, 0.5, -0.5))
check("大小不變", od.move(r, 0.1, 0.1)[2:] == [0.34, 0.34])

print("3. resize")
check("拉右下角放大、左上不動", near(od.resize(r, "br", 0.0, 0.2), [0.62, 0.04, 0.34, 0.54]))
check("拉左上角、右下不動", near(od.resize(r, "tl", -0.1, 0.0), [0.52, 0.04, 0.44, 0.34]))
check("拉過頭不出畫布", near(od.resize(r, "tr", 0.5, -0.5), [0.62, 0.0, 0.38, 0.38]), od.resize(r, "tr", 0.5, -0.5))
small = od.resize(r, "bl", 0.9, -0.9)
check("縮過頭停在 5%、不會翻過去", near(small, [0.91, 0.04, 0.05, 0.05]), small)
check("不認得的角：原樣", near(od.resize(r, "x", 0.2, 0.2), r))

print("4. snap")
check("離邊 1% 以內貼齊", near(od.snap([0.005, 0.992 - 0.3, 0.3, 0.3]), [0.0, 0.7, 0.3, 0.3]),
      od.snap([0.005, 0.692, 0.3, 0.3]))
check("遠的不動", near(od.snap([0.2, 0.3, 0.3, 0.3]), [0.2, 0.3, 0.3, 0.3]))

print("5. clean")
rng = random.Random(7)
bad = 0
rect = [0.0, 0.0, 1.0, 1.0]
for _ in range(1000):
    op = rng.choice(["move", "tl", "tr", "bl", "br", "snap"])
    dx, dy = rng.uniform(-1.5, 1.5), rng.uniform(-1.5, 1.5)
    rect = od.snap(rect) if op == "snap" else od.move(rect, dx, dy) if op == "move" else od.resize(rect, op, dx, dy)
    try:
        assemble.normalize({"main": [{"path": "x.mp4", "out": 10.0}],
                            "overlays": [{"path": "b.png", "at": 0.0, "duration": 2.0, "rect": rect}]})
    except assemble.AssembleError:
        bad += 1
    if rect[2] < od.MIN_SIZE - 1e-9 or rect[3] < od.MIN_SIZE - 1e-9:
        bad += 1
check("隨機拖一千次：assemble.normalize 都收、都不小於 5%", bad == 0, bad)
check("壞的 rect 當蓋滿", od.clean("x") == [0.0, 0.0, 1.0, 1.0])
check("describe 寫百分比", od.describe([0.25, 0.1, 0.5, 0.4]) == "自訂位置：左 25%、上 10%，大小 50% × 40%",
      od.describe([0.25, 0.1, 0.5, 0.4]))

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

# -*- coding: utf-8 -*-
"""
剪輯器 E-10d：剪後條的規則（`subtitle/cutmarks.py` 的 unmap_time、cut_view）。介面在 test_qt_cut_strip.py。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import cutmarks  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


keep = [(0.0, 2.0), (3.5, 8.0), (9.0, 10.0)]
u = cutmarks.unmap_time
check("第一段裡：原樣", u(1.2, keep) == 1.2)
check("剛好在接縫上：算後面那段的開頭", u(2.0, keep) == 3.5 and u(6.5, keep) == 9.0)
check("第二段裡：加上前面剪掉的", u(3.0, keep) == 4.5)
check("超過剪後片長：最後一段的結尾", u(99, keep) == 10.0)
check("負的當 0", u(-3, keep) == 0.0)
check("沒有保留片段：原樣", u(4.2, []) == 4.2)
ok = all(abs(cutmarks.remap_time(u(t / 10, keep), keep) - t / 10) < 0.0011 for t in range(0, 75))
check("剪後 → 原片 → 剪後 走一圈回到原處（0～7.5 秒每 0.1 秒）", ok)
inside = all(any(a <= u(t / 10, keep) <= b for a, b in keep) for t in range(0, 76))
check("換回的原片秒數一定在保留片段裡（不會跳進剪掉的地方）", inside)

v = cutmarks.cut_view(keep, 10)
check("剪後條：每段的剪後起訖接在一起、對到原片起訖",
      v["segments"] == [(0.0, 2.0, 0.0, 2.0), (2.0, 6.5, 3.5, 8.0), (6.5, 7.5, 9.0, 10.0)], str(v))
check("剪後總長、剪掉幾秒", v["length"] == 7.5 and v["removed"] == 2.5)
check("沒有剪點：整支一段", cutmarks.cut_view([], 5) == {"segments": [(0.0, 5.0, 0.0, 5.0)], "length": 5.0,
                                                    "removed": 0.0})
check("片長未知、沒有剪點：空的", cutmarks.cut_view([], 0) == {"segments": [], "length": 0.0, "removed": 0.0})

print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
sys.exit(1 if failures else 0)

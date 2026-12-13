# -*- coding: utf-8 -*-
"""
剪輯器 E-19g：使用者打的時間怎麼解讀（`subtitle/playhead.parse_timecode`）。

1. 認得：秒（可以有小數）、分:秒、時:分:秒（秒可以有小數）；時間碼標籤上的寫法（00:01:02.45）原樣打回去認得。
2. 全形數字、全形冒號與句點、前後空白都可以。
3. 不認得 → None：空的、字母、負的、科學記號、inf／nan、四段、空的一段、有更大單位時秒或分 ≥ 60、小數超過三位。
4. 跟 format_timecode 來回一致（百分之一秒）。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import playhead as ph  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
GOOD = {"83": 83000, "83.5": 83500, "12.": 12000, "0": 0, "1:23": 83000, "01:23.25": 83250,
        "1:02:03": 3723000, "00:00:01.23": 1230, "00:01:02.45": 62450, "100:00": 6000000}
for text, ms in GOOD.items():
    check(f"認得 {text!r}", ph.parse_timecode(text) == ms, ph.parse_timecode(text))

# ----- 2 -----
check("全形數字與冒號", ph.parse_timecode("１：２３") == 83000)
check("全形句點", ph.parse_timecode("１２．５") == 12500)
check("前後空白", ph.parse_timecode("  1:23  ") == 83000)

# ----- 3 -----
for bad in ("", None, "abc", "-1", "1e3", "inf", "nan", "1:2:3:4", "1::2", ":12", "1:60", "1:61:00", "1.5:00",
            "1:23.4567", "1 23"):
    check(f"不認得 {bad!r}", ph.parse_timecode(bad) is None, ph.parse_timecode(bad))

# ----- 4 -----
for ms in (0, 1230, 62450, 3723990, 35999990):
    check(f"來回一致 {ms}", ph.parse_timecode(ph.format_timecode(ms)) == ms // 10 * 10)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("時間輸入解讀（E-19g）測試全數通過。")

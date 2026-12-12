# -*- coding: utf-8 -*-
"""
剪輯器 E-17i：色碼的白話名字（`subtitle/colornames.py`）。

之前文字模板、字幕底條、文字軌的說明直接寫「#FFFFFF」，不懂網頁色碼的人看不出是什麼顏色。
1. 常見顏色叫得出名字（白、黑、灰、紅、橘、金、黃、綠、青、藍、紫、粉紅、棕），暗的加「深」、淡的加「淺」。
2. 寫法「白色（#FFFFFF）」：色碼留在括號裡、大寫、三碼展開成六碼。
3. 看不懂的原樣傳回，不猜（沒有 # 的、長度不對的、空的）。
4. 用到的地方：文字模板說明、字幕底條說明都寫名字，不再只有色碼。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import colornames as cn  # noqa: E402
from subtitle import subbox, texttemplates  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
CASES = {"#FFFFFF": "白色", "#000000": "黑色", "#808080": "灰色", "#E0E0E0": "淺灰色", "#333333": "深灰色",
         "#FF0000": "紅色", "#FFA500": "橘色", "#FFD700": "金色", "#FFFF00": "黃色", "#00FF00": "綠色",
         "#00FFFF": "青色", "#0000FF": "藍色", "#FF00FF": "紫色", "#FF69B4": "粉紅色", "#8B4513": "棕色",
         "#000080": "深藍色", "#800080": "深紫色", "#006400": "深綠色", "#0B0C0F": "黑色", "#FFE4B5": "淺橘色"}
for code, want in CASES.items():
    check(f"{code} 叫「{want}」", cn.name(code) == want, cn.name(code))
# ----- 2 -----
check("寫法：名字（色碼）", cn.label("#FFFFFF") == "白色（#FFFFFF）", cn.label("#FFFFFF"))
check("小寫色碼寫成大寫", cn.label("#ffd700") == "金色（#FFD700）", cn.label("#ffd700"))
check("三碼展開成六碼", cn.label("#fff") == "白色（#FFFFFF）" and cn.parse("#f80") == (255, 136, 0))
# ----- 3 -----
for bad in ("bad", "FFFFFF", "#12345", "#GGGGGG", "", None, "red"):
    check(f"看不懂的原樣傳回：{bad!r}", cn.label(bad) == str(bad or "") and cn.name(bad) == "" and cn.parse(bad) is None)
# ----- 4 -----
desc = "\n".join(texttemplates.describe(texttemplates.BUILTIN[0]))
check("文字模板說明寫顏色名字（標題卡是白字）", "顏色：白色（#FFFFFF）" in desc, desc)
check("文字模板說明不再只有色碼", not any(line.startswith("顏色：#") for line in desc.splitlines()), desc)
box = subbox.describe({"box_enabled": True, "box_color": "#000000", "box_opacity": 60, "box_padding": 10})
check("字幕底條說明寫顏色名字", box.startswith("底條 黑色（#000000）"), box)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("色碼的白話名字（E-17i）測試全數通過。")

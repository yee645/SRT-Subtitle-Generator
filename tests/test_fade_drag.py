# -*- coding: utf-8 -*-
"""
剪輯器 E-12e：在時間軸上拖淡入淡出把手的計算（`assemble.drag_fade`）。

1. 照拖到的秒數設、四捨五入到 0.1 秒；原本的 dict 不動。
2. 夾在 0～MAX_FADE、不超過這段的長度減掉另一邊（四捨五入進位超過時往下取）。
3. 拖到 0（或負的）拿掉這個鍵；其他屬性留著。
4. 不認得的鍵拋 ValueError；片尾剪掉的照剪完的長度算。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


item = {"path": "o.png", "at": 1.0, "duration": 4.0, "fade_out": 1.0, "opacity": 0.5}
before = dict(item)

# ----- 1 -----
out = assemble.drag_fade(item, "fade_in", 1.26, 10)
check("照拖到的秒數、四捨五入到 0.1", out.get("fade_in") == 1.3, out)
check("其他屬性留著", out.get("fade_out") == 1.0 and out.get("opacity") == 0.5 and out["duration"] == 4.0, out)
check("原本的 dict 不動", item == before)
check("淡出也一樣", assemble.drag_fade(item, "fade_out", 2.04, 10).get("fade_out") == 2.0)

# ----- 2 -----
check("不超過長度減另一邊（4 − 1 ＝ 3）", assemble.drag_fade(item, "fade_in", 3.5, 10).get("fade_in") == 3.0)
check("不超過 MAX_FADE", assemble.drag_fade({"path": "o.png", "at": 0, "duration": 30.0}, "fade_in", 99, 60)
      .get("fade_in") == assemble.MAX_FADE)
odd = {"path": "o.png", "at": 0.0, "duration": 2.96}
check("四捨五入進位超過長度時往下取（2.96 秒的圖 → 2.9）", assemble.drag_fade(odd, "fade_out", 9, 10).get("fade_out")
      == 2.9, assemble.drag_fade(odd, "fade_out", 9, 10))

# ----- 3 -----
gone = assemble.drag_fade(item, "fade_out", 0.04, 10)
check("拖到 0：拿掉這個鍵", "fade_out" not in gone and gone.get("opacity") == 0.5, gone)
check("拖到負的：也是拿掉", "fade_in" not in assemble.drag_fade(dict(item, fade_in=1.0), "fade_in", -3, 10))

# ----- 4 -----
try:
    assemble.drag_fade(item, "fade", 1, 10)
    raised = False
except ValueError:
    raised = True
check("不認得的鍵拋 ValueError", raised)
check("片尾剪掉的照剪完的長度（8 秒開始、10 秒片 → 只剩 2 秒）",
      assemble.drag_fade({"path": "o.png", "at": 8.0, "duration": 4.0}, "fade_in", 5, 10).get("fade_in") == 2.0)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

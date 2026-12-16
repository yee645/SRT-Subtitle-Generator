# -*- coding: utf-8 -*-
"""
E-25b：一小時以上的時間寫成「時:分:秒」（`subtitle/playhead.py` 的 `clock_text`）。

1. 一小時內照舊：0:05、1:15、0:01.2；pad 時分鐘補兩位（01:23.4）。
2. 一小時以上加上小時：4002 秒 → 1:06:42，不寫 66:42；帶小數 1:06:42.5。
3. 四捨五入進位到下一分、下一小時（59.96 → 1:00.0、3599.96 → 1:00:00.0）。
4. 負的、None 當 0。
5. 總體檢的廣告友善度段落、健檢的時間也用同一套寫法。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import healthcheck, preflight  # noqa: E402
from subtitle.playhead import clock_text  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def same(name, got, want):
    check(name, got == want, f"{got!r} != {want!r}")


same("一小時內：分:秒", clock_text(75), "1:15")
same("一小時內：零分", clock_text(5.2), "0:05")
same("一小時內帶小數", clock_text(1.2, 1), "0:01.2")
same("pad：分鐘補兩位", clock_text(83.46, 1, pad=True), "01:23.5")
same("pad 不帶小數", clock_text(83, pad=True), "01:23")
same("剛好一小時", clock_text(3600), "1:00:00")
same("一小時以上加上小時", clock_text(4002), "1:06:42")
same("一小時以上帶小數", clock_text(4002.5, 1), "1:06:42.5")
same("一小時以上 pad 不補小時", clock_text(4002.5, 1, pad=True), "1:06:42.5")
same("十小時以上", clock_text(36000 + 61), "10:01:01")
same("四捨五入進位到下一分", clock_text(59.96, 1), "1:00.0")
same("四捨五入進位到下一小時", clock_text(3599.96, 1), "1:00:00.0")
same("不帶小數也四捨五入", clock_text(3599.6), "1:00:00")
same("負的當 0", clock_text(-3), "0:00")
same("None 當 0", clock_text(None, 1, pad=True), "00:00.0")

rows = preflight.normalize_adfriendly({"clusters": [{"start": 30.7}, {"start": 4002.9}]}, "廣告友善度")
detail = rows[0]["detail"]
check("總體檢：一小時內照舊、一小時以上加上小時", "0:30" in detail and "1:06:42" in detail and "66:42" not in detail,
      detail)
same("健檢的時間：一小時以上加上小時（不進位）", healthcheck._fmt_ts(4002.9), "1:06:42")
same("健檢的時間：一小時內照舊", healthcheck._fmt_ts(75.9), "1:15")

print()
print("全部通過" if not failures else f"{len(failures)} 項失敗：{failures}")
sys.exit(1 if failures else 0)

# -*- coding: utf-8 -*-
"""
剪輯器 E-19a：匯出依用途預設（`subtitle/exportpurpose.py`）。

第三次群體試用評估票數最高：新手看不出「傳 LINE 給手機看」該設哪些欄位。
1. 選單有四種用途＋最後的「自訂」，代碼不重複，每一種都有白話說明。
2. apply：每種用途回傳合法的規格（outputspec.normalize 不改它）＋燒不燒＋要不要 SRT；「自訂」與不認得的回傳 None。
3. 具體對照：傳 LINE＝720p、檔案小、燒進畫面；留存＝原尺寸、高品質、不燒、另存 SRT；YouTube 與社群差在燒不燒。
4. match：每種用途套用後的設定反查回同一個用途；改掉任何一欄（規格四欄、燒、SRT）都變成「自訂」。
5. 預設的輸出設定（照原片、不燒、SRT）對不上任何用途 → 自訂（不會假裝使用者選過用途）。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import exportpurpose as ep  # noqa: E402
from subtitle import outputspec  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
keys = [k for k, _label in ep.choices()]
check("選單四種用途＋自訂", len(keys) == 5 and keys[-1] == ep.CUSTOM, keys)
check("代碼不重複", len(set(keys)) == len(keys), keys)
check("每一種都有白話說明", all(ep.note(k) for k in keys))
check("自訂的說明講怎麼變成自訂", ep.note(ep.CUSTOM) == ep.CUSTOM_NOTE and "自訂" in ep.CUSTOM_NOTE)
check("不認得的代碼說明當自訂", ep.note("nope") == ep.CUSTOM_NOTE)

# ----- 2 -----
for key in keys[:-1]:
    s = ep.apply(key)
    check(f"{key}：回傳規格、燒、SRT", s is not None and set(s) == {"spec", "burn", "srt"}, s)
    check(f"{key}：規格是合法的", s["spec"] == outputspec.normalize(s["spec"]), s)
    check(f"{key}：至少輸出一種字幕（燒進畫面或另存 SRT）", s["burn"] or s["srt"], s)
check("自訂不改任何設定", ep.apply(ep.CUSTOM) is None)
check("不認得的代碼不改任何設定", ep.apply("nope") is None and ep.apply(None) is None)

# ----- 3 -----
line = ep.apply("phone")
check("傳 LINE：720p、檔案小、燒進畫面",
      line["spec"]["resolution"] == "720p" and line["spec"]["quality"] == "small" and line["burn"], line)
arch = ep.apply("archive")
check("留存：原尺寸、高品質、不燒、另存 SRT",
      arch["spec"]["resolution"] == "source" and arch["spec"]["quality"] == "high" and not arch["burn"] and arch["srt"],
      arch)
yt, social = ep.apply("youtube"), ep.apply("social")
check("YouTube：不燒、另存 SRT", not yt["burn"] and yt["srt"], yt)
check("社群：燒進畫面", social["burn"], social)
check("YouTube 與社群規格相同、只差燒不燒", yt["spec"] == social["spec"] and yt["burn"] != social["burn"])

# ----- 4 -----
for key in keys[:-1]:
    s = ep.apply(key)
    check(f"{key}：套用後反查回同一個", ep.match(s["spec"], s["burn"], s["srt"]) == key)
    for field, choices in outputspec.FIELDS.items():
        other = next(k for k, _l, _v in choices if k != s["spec"][field])
        spec = dict(s["spec"], **{field: other})
        check(f"{key}：改了{field}變自訂", ep.match(spec, s["burn"], s["srt"]) == ep.CUSTOM)
    check(f"{key}：改了燒不燒變自訂", ep.match(s["spec"], not s["burn"], s["srt"]) == ep.CUSTOM)
    check(f"{key}：改了 SRT 變自訂", ep.match(s["spec"], s["burn"], not s["srt"]) == ep.CUSTOM)

# ----- 5 -----
check("預設設定對不上任何用途", ep.match(outputspec.DEFAULT, False, True) == ep.CUSTOM)
check("壞掉的規格照預設看待", ep.match(None, False, True) == ep.CUSTOM)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("匯出依用途預設（E-19a）測試全數通過。")

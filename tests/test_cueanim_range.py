# -*- coding: utf-8 -*-
"""
剪輯器 E-13d3b：一次改好幾句的動畫（subtitle/cueanim.with_range）。介面在 test_qt_cue_anim_range.py。

1. 第 first～last 句（含頭尾）的入場、出場一起改；KEEP 那一邊不改；None 拿掉那句自己的；"none" 照記。
2. 只回傳真的有變的句子；改之前、改之後是整句；原本的 cues 不動；其他欄位照留。
3. 範圍不對、編號不是整數、種類不認得拋 ValueError。
"""
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import cueanim  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def raises(fn):
    try:
        fn()
    except ValueError:
        return True
    return False


cues = [{"start": 0.0, "end": 1.0, "text": "一"},
        {"start": 1.0, "end": 2.0, "text": "二", "anim_in": "pop"},
        {"start": 2.0, "end": 3.0, "text": "三", "anim_out": "sink", "speaker": "A"},
        {"start": 3.0, "end": 4.0, "text": "四", "anim_in": "fade", "anim_out": "fade"}]
original = copy.deepcopy(cues)

# ----- 1 -----
idx, before, after = cueanim.with_range(cues, 1, 2, "rise", cueanim.KEEP)
check("入場一起改、出場不改", idx == [1, 2] and after[0]["anim_in"] == "rise" and after[1]["anim_in"] == "rise"
      and "anim_out" not in after[0] and after[1]["anim_out"] == "sink", str(after))
idx, before, after = cueanim.with_range(cues, 0, 3, cueanim.KEEP, "slide")
check("出場一起改（含頭尾）", idx == [0, 1, 2, 3] and all(c["anim_out"] == "slide" for c in after)
      and after[1]["anim_in"] == "pop" and after[3]["anim_in"] == "fade", str(after))
idx, before, after = cueanim.with_range(cues, 0, 3, None, None)
check("None 拿掉那句自己的（跟著整份）", idx == [1, 2, 3]
      and all("anim_in" not in c and "anim_out" not in c for c in after), str(idx))
idx, before, after = cueanim.with_range(cues, 2, 3, "none", "none")
check("\"none\" 照記（這幾句不要）", idx == [2, 3] and all(c["anim_in"] == "none" and c["anim_out"] == "none"
                                                     for c in after))
check("只改一句也可以", cueanim.with_range(cues, 0, 0, "type", cueanim.KEEP)[0] == [0])

# ----- 2 -----
idx, before, after = cueanim.with_range(cues, 0, 3, "fade", cueanim.KEEP)
check("只回傳真的有變的", idx == [0, 1, 2], str(idx))
check("改之前是原本的整句", before == [cues[0], cues[1], cues[2]])
check("其他欄位照留", after[2]["speaker"] == "A" and after[2]["text"] == "三" and after[2]["start"] == 2.0)
check("兩邊都 KEEP：什麼都沒變", cueanim.with_range(cues, 0, 3) == ([], [], []))
check("原本的 cues 不動", cues == original)
after[0]["text"] = "改"
check("回傳的是新的 dict", cues[0]["text"] == "一")

# ----- 3 -----
check("範圍不對拋錯", raises(lambda: cueanim.with_range(cues, -1, 2, "fade"))
      and raises(lambda: cueanim.with_range(cues, 2, 1, "fade"))
      and raises(lambda: cueanim.with_range(cues, 0, 4, "fade"))
      and raises(lambda: cueanim.with_range([], 0, 0, "fade")))
check("編號不是整數拋錯", raises(lambda: cueanim.with_range(cues, 0.0, 1, "fade"))
      and raises(lambda: cueanim.with_range(cues, 0, True, "fade")))
check("種類不認得拋錯", raises(lambda: cueanim.with_range(cues, 0, 1, "sink"))
      and raises(lambda: cueanim.with_range(cues, 0, 1, cueanim.KEEP, "rise"))
      and raises(lambda: cueanim.with_range(cues, 0, 1, "zoom")))

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("一次改好幾句的動畫（E-13d3b）規則測試全數通過。")

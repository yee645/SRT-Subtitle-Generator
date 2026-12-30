# -*- coding: utf-8 -*-
"""
E-33j1：主片切點當接縫（`cutmarks.export_plan` 的 seam_splits）。

接片（E-11d1）時交界各加一個主片切點；原本切點只有重排過才當接縫，交界放不了轉場。
1. seam_splits 關（預設）：跟原本一樣（照剪點、不照切點切開；只有切點沒有剪點照舊說沒東西可剪）。
2. seam_splits 開：保留片段照切點切開；只有切點也能輸出；字幕照原本的時間（切開的片段相接，時間不變）。
3. 切點落在剪掉的地方：不多切；重排過：照重排（seam_splits 不影響）。
4. 接縫轉場照切開後的片段算：切點那個接縫照整支設定放轉場、個別改成硬切的照硬切（assemble.seam_plan／seam_durations）。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import assemble, cutmarks as cm  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


cues = [{"start": 1.0, "end": 4.0, "text": "跨過切點"}, {"start": 6.0, "end": 7.0, "text": "後面"}]
marks = [{"start": 2.0, "end": 3.0}]

# ----- 1 -----
plan = cm.export_plan(marks, 10, cues, splits=[5.0])
check("預設：照剪點、不照切點切開", plan["keep"] == [(0.0, 2.0), (3.0, 10.0)], str(plan["keep"]))
try:
    cm.export_plan([], 10, cues, splits=[5.0])
    check("預設：只有切點照舊說沒東西可剪", False)
except ValueError as exc:
    check("預設：只有切點照舊說沒東西可剪", "沒有啟用" in str(exc))

# ----- 2 -----
plan = cm.export_plan(marks, 10, cues, splits=[5.0], seam_splits=True)
check("開：保留片段照切點切開", plan["keep"] == [(0.0, 2.0), (3.0, 5.0), (5.0, 10.0)], str(plan["keep"]))
check("開：剪幾處、留多久照原本", plan["cut_count"] == 1 and plan["kept_seconds"] == 9.0 and not plan["reordered"])
plan = cm.export_plan([], 10, cues, splits=[5.0], seam_splits=True)
check("開：只有切點也能輸出", plan["keep"] == [(0.0, 5.0), (5.0, 10.0)] and plan["cut_count"] == 0, str(plan))
check("開：字幕時間不變（切開的片段相接）", plan["cues"] == cues and plan["dropped"] == 0, str(plan["cues"]))
try:
    cm.export_plan([], 10, cues, seam_splits=True)
    check("開但沒有切點也沒有剪點：照舊說沒東西可剪", False)
except ValueError as exc:
    check("開但沒有切點也沒有剪點：照舊說沒東西可剪", "沒有啟用" in str(exc))

# ----- 3 -----
try:
    cm.export_plan([{"start": 4.0, "end": 6.0}], 10, cues, splits=[5.0], seam_splits=True)
    inside = cm.export_plan([{"start": 4.0, "end": 6.0}], 10, cues, splits=[5.0], seam_splits=True)["keep"]
except ValueError as exc:
    inside = str(exc)
check("切點在剪掉的地方：不多切", inside == [(0.0, 4.0), (6.0, 10.0)], str(inside))
plan = cm.export_plan([], 10, cues, order=[5.0, 0.0], splits=[5.0], seam_splits=True)
check("重排過：照重排", plan["keep"] == [(5.0, 10.0), (0.0, 5.0)] and plan["reordered"], str(plan["keep"]))

# ----- 4 -----
keep = cm.export_plan([], 10, cues, splits=[5.0], seam_splits=True)["keep"]
main = {"main": [{"path": "a.mp4", "in": 0.0, "out": 10.0}]}
plan = assemble.seam_plan(keep, {"type": "dissolve", "duration": 1.0})
check("切點那個接縫照整支設定放轉場", plan[0] is None and plan[1] and plan[1]["type"] == "dissolve", str(plan))
seams = assemble.seam_durations(main, keep, {"type": "dissolve", "duration": 1.0})
check("切點那個接縫吃掉 1 秒", seams == [0.0, 1.0], str(seams))
hard = assemble.seam_plan(keep, {"type": "dissolve", "duration": 1.0, "seams": [{"at": 5.0, "type": ""}]})
check("個別改成硬切：照硬切", hard == [None, None], str(hard))

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

# -*- coding: utf-8 -*-
"""
剪輯器 E-10e：片段排序的規則（`subtitle/cutmarks.py` 的 split_keep、ordered_keep、move_segment、remap_ordered、
ordered_jump、remap_cues_ordered、export_plan 的 order）。介面在 test_qt_segment_order.py。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import cutmarks as cm  # noqa: E402
from subtitle import project  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


keep = [(0.0, 2.0), (3.5, 8.0), (9.0, 10.0)]

# ----- 1. 排序單位 -----
check("切點把保留片段再切開", cm.split_keep(keep, [5.0]) == [(0.0, 2.0), (3.5, 5.0), (5.0, 8.0), (9.0, 10.0)])
check("切點落在剪掉的地方或邊上：不算", cm.split_keep(keep, [2.5, 3.5, 10.0]) == keep)
check("整理排序：只留數字、去重複、三位小數", cm.normalize_order([9, "x", 3.50001, 9.0, True, -1]) == [9.0, 3.5])

# ----- 2. 重排 -----
check("沒有排序：原樣", cm.ordered_keep(keep, []) == keep and not cm.is_reordered(keep, []))
o = cm.move_segment(keep, [], 2, 0)
check("把第 3 段搬到最前面：存成開頭秒數的順序", o == [9.0, 0.0, 3.5], str(o))
check("照排序重排", cm.ordered_keep(keep, o) == [(9.0, 10.0), (0.0, 2.0), (3.5, 8.0)] and cm.is_reordered(keep, o))
check("搬回原位：排序清空（照時間排不存）", cm.move_segment(keep, o, 0, 2) == [])
check("搬超出範圍的段：排序不變", cm.move_segment(keep, o, 7, 0) == o)
check("目標超出範圍：放最後", cm.move_segment(keep, [], 0, 99) == [3.5, 9.0, 0.0])
check("目標是負的：當作最前面（第 1 段搬到最前面＝不變）", cm.move_segment(keep, [], 0, -1) == [])
more = cm.split_keep(keep, [5.0])
check("剪點改了：對得上的照舊、新切出來的接在原片裡前一段的後面",
      cm.ordered_keep(more, o) == [(9.0, 10.0), (0.0, 2.0), (3.5, 5.0), (5.0, 8.0)], str(cm.ordered_keep(more, o)))
check("新段在最前面（前面沒有段）：放最前面",
      cm.ordered_keep([(0.0, 1.0), (1.5, 2.0), (3.5, 8.0)], [3.5, 1.5]) == [(0.0, 1.0), (3.5, 8.0), (1.5, 2.0)])
check("一段都對不上：照時間排", cm.ordered_keep(keep, [4.4, 7.7]) == keep)

# ----- 3. 時間換算 -----
r = cm.ordered_keep(keep, o)  # (9,10) (0,2) (3.5,8)
check("照時間排時跟 remap_time 一樣", all(cm.remap_ordered(t / 4, keep) == cm.remap_time(t / 4, keep) for t in range(0, 44)))
check("重排後：第 3 段變成剪後 0～1 秒", cm.remap_ordered(9.5, r) == 0.5)
check("重排後：第 1 段接在後面", cm.remap_ordered(1.0, r) == 2.0 and cm.remap_ordered(4.0, r) == 3.5)
check("剪掉的地方：對到原片裡下一段的開頭", cm.remap_ordered(3.0, r) == 3.0 and cm.remap_ordered(8.5, r) == 0.0)
check("剪後 → 原片 → 剪後 走一圈回原處", all(abs(cm.remap_ordered(cm.unmap_time(t / 10, r), r) - t / 10) < 0.0011
                                     for t in range(0, 75)))
check("兩段相接（切點）的地方算後面那段", cm.ordered_index_at([(3.5, 5.0), (5.0, 8.0)], 5.0) == 1)

# ----- 4. 預覽播放 -----
j = cm.ordered_jump
check("照時間排時跟 preview_jump 一樣（一路播下去）",
      [j(t, keep, i)[:2] for t, i in ((1.0, 0), (1.99, 0), (2.5, -1), (7.99, 1), (9.98, 2))]
      == [("play", None), ("jump", 3.5), ("jump", 3.5), ("jump", 9.0), ("stop", 10.0)])
check("重排後：第 1 段播完跳到第 2 段（原片 0 秒）", j(9.98, r, 0) == ("jump", 0.0, 1))
check("第 2 段播完跳到第 3 段", j(1.98, r, 1) == ("jump", 3.5, 2))
check("最後一段播完：停", j(7.98, r, 2) == ("stop", 8.0, 2))
check("在段裡：照播、記得是第幾段", j(4.0, r, 2) == ("play", None, 2))
check("自己跳到別段（不在 current 裡）：從那段接著播", j(1.0, r, 0) == ("play", None, 1))
check("自己跳進剪掉的地方：跳到原片裡下一段", j(2.7, r, -1) == ("jump", 3.5, 2))
check("剪到最後之後：停在重排的最後一段", j(9.99, r, -1)[0] in ("jump", "stop"))

# ----- 5. 字幕 -----
cues = [{"start": 0.5, "end": 1.5, "text": "一"}, {"start": 1.5, "end": 4.5, "text": "跨剪點",
                                                     "words": [{"start": 1.5, "end": 1.9, "w": "跨"},
                                                               {"start": 3.6, "end": 4.5, "w": "剪點"}]},
        {"start": 9.2, "end": 9.8, "text": "三"}, {"start": 2.2, "end": 3.2, "text": "全剪掉"}]
out, dropped = cm.remap_cues_ordered(cues, r)
check("字幕照新順序排、時間換過來", [(c["text"], c["start"], c["end"]) for c in out]
      == [("三", 0.2, 0.8), ("一", 1.5, 2.5), ("跨剪點", 3.0, 4.0)], str(out))
check("跨兩段：只留重疊最多那段裡的部分、逐字只留那段裡的字",
      out[2]["words"] == [{"start": 3.1, "end": 4.0, "w": "剪點"}], str(out[2].get("words")))
check("整句在剪掉的地方：拿掉", dropped == 1)

# ----- 6. 輸出 -----
marks = [{"start": 2.0, "end": 3.5}, {"start": 8.0, "end": 9.0}]
plan = cm.export_plan(marks, 10, cues, order=o)
check("照排序輸出：keep 照新順序、標成重排", plan["keep"] == r and plan["reordered"] and plan["cut_count"] == 2)
check("剪後總長不變", plan["kept_seconds"] == 7.5 and plan["removed_seconds"] == 2.5)
plan = cm.export_plan(marks, 10, cues)
check("沒排序：跟原本一樣（照時間）", plan["keep"] == keep and not plan["reordered"])
plan = cm.export_plan([], 10, cues, order=[5.0, 0.0], splits=[5.0])
check("沒剪點、只有切開重排：照樣能輸出", plan["keep"] == [(5.0, 10.0), (0.0, 5.0)] and plan["cut_count"] == 0)
try:
    cm.export_plan([], 10, cues, order=[0.0, 5.0], splits=[5.0])
    check("沒剪點、排序跟時間一樣：照舊說沒東西可剪", False)
except ValueError as exc:
    check("沒剪點、排序跟時間一樣：照舊說沒東西可剪", "沒有啟用" in str(exc))

# ----- 7. 專案檔 -----
base = {"media": "/x/a.mp4", "cuts": {"source": "", "overrides": {}}}
st = project.normalize_state(dict(base, cuts=dict(base["cuts"], order=[9, 0, 3.5])))
check("排序存進 cuts.order", st["cuts"].get("order") == [9.0, 0.0, 3.5], str(st["cuts"]))
check("沒有排序：不寫這一項", "order" not in project.normalize_state(base)["cuts"])
try:
    project.normalize_state(dict(base, cuts=dict(base["cuts"], order="x")))
    check("亂寫的排序拒收", False)
except project.ProjectError as exc:
    check("亂寫的排序拒收", "排序" in str(exc), str(exc))

print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
sys.exit(1 if failures else 0)

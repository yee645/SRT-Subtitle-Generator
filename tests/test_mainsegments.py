# -*- coding: utf-8 -*-
"""
剪輯器 E-10b：主片在畫面軌切成片段的規則（`subtitle/cutmarks.py`、專案檔、復原紀錄）。
介面的接線在 test_qt_main_segments.py。

片段＝手動剪點以外的部分再照切點切開；刪一段＝加成手動剪點、修頭尾＝多剪或恢復，所以播放、輸出、復原都照手動剪點走。
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import cueedit, cutmarks, project  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1. 切點整理 -----
ns = cutmarks.normalize_splits
check("排序、三位小數", ns([5, 2.12345]) == [2.123, 5.0], str(ns([5, 2.12345])))
check("相距不到 MIN_CUT 的算同一個", ns([2.0, 2.01, 4.0]) == [2.0, 4.0])
check("太靠近片頭片尾的不算", ns([0.01, 9.99, 5], 10) == [5.0])
check("片尾之後的不算", ns([12], 10) == [])

# ----- 2. 片段 -----
ms = cutmarks.main_segments
check("片長未知：沒有片段", ms(0) == [])
check("沒切沒剪：整支一段", ms(10) == [(0.0, 10.0)])
check("切兩刀：三段，頭尾相接", ms(10, (), [3, 7]) == [(0.0, 3.0), (3.0, 7.0), (7.0, 10.0)])
check("手動剪點的地方不是片段", ms(10, [(4, 5)]) == [(0.0, 4.0), (5.0, 10.0)])
check("切點落在剪掉的地方：不算", ms(10, [(4, 6)], [5]) == [(0.0, 4.0), (6.0, 10.0)])
check("切點貼著剪點的邊：不切出太短的碎片", ms(10, [(4, 6)], [6.01]) == [(0.0, 4.0), (6.0, 10.0)])
segs = ms(10, [(4, 5)], [2])
check("第幾段：頭算這段、剪掉的地方 -1、片尾算最後一段",
      cutmarks.segment_index_at(segs, 0) == 0 and cutmarks.segment_index_at(segs, 2.0) == 1
      and cutmarks.segment_index_at(segs, 4.5) == -1 and cutmarks.segment_index_at(segs, 10) == 2, str(segs))

# ----- 3. 切一刀 -----
check("在中間切", cutmarks.add_split([], 3, 10) == [3.0])
for args, word in (((3, 10, [(2, 4)]), "剪掉的地方"), ((0.02, 10, ()), "頭或尾"), ((9.99, 10, ()), "頭或尾")):
    try:
        cutmarks.add_split([], args[0], args[1], args[2])
        check(f"切不了：{word}", False)
    except ValueError as exc:
        check(f"切不了：{word}（講原因）", word in str(exc), str(exc))
try:
    cutmarks.add_split([3.0], 3.0, 10)
    check("同一個地方切兩次 → ValueError", False)
except ValueError as exc:
    check("同一個地方切兩次 → ValueError", "切過" in str(exc) or "頭或尾" in str(exc), str(exc))

# ----- 4. 刪一段、修頭尾 -----
manual = cutmarks.delete_segment([], (3, 7), 10)
check("刪一段＝加成手動剪點", manual == [(3.0, 7.0)] and ms(10, manual, [3, 7]) == [(0.0, 3.0), (7.0, 10.0)])
check("刪一段跟旁邊的剪點相接：併成一段剪點", cutmarks.delete_segment([(7, 8)], (3, 7), 10) == [(3.0, 8.0)])
ts = cutmarks.trim_segment
check("頭往裡縮：多剪一截", ts([], (0, 10), "start", 2, 10) == [(0.0, 2.0)])
check("尾往裡縮：多剪一截", ts([], (0, 10), "end", 8, 10) == [(8.0, 10.0)])
check("頭往外拉：把剪掉的恢復", ts([(2, 4)], (4, 10), "start", 3, 10, (2, None)) == [(2.0, 3.0)])
check("尾往外拉：把剪掉的恢復", ts([(5, 8)], (0, 5), "end", 6.5, 10, (None, 8)) == [(6.5, 8.0)])
check("不能拖過前一段（停在它的結尾）", ts([(2, 4)], (4, 10), "start", 1, 10, (2, None)) == [])
check("不能拖過後一段（停在它的開頭）", ts([(5, 8)], (0, 5), "end", 9, 10, (None, 8)) == [])
check("往外拉很遠：只恢復到前一段為止，更前面的剪點不被一起恢復",
      ts([(1, 2), (4, 5)], (5, 10), "start", 0.5, 10, (4, None)) == [(1.0, 2.0)]
      and ts([(5, 6), (8, 9)], (0, 5), "end", 9.5, 10, (None, 6)) == [(8.0, 9.0)])
check("相鄰片段頭尾相接時往外拉：不動", ts([], (3, 7), "start", 2, 10, (3, None)) == [])
check("往裡縮至少留 MIN_CUT 秒", ts([], (0, 10), "start", 12, 10) == [(0.0, round(10 - cutmarks.MIN_CUT, 3))])
check("不出片頭片尾", ts([(0, 2)], (2, 10), "start", -3, 10) == [] and ts([(8, 10)], (0, 8), "end", 20, 10) == [])
check("沒動：原樣", ts([(5, 6)], (0, 5), "end", 5, 10, (None, 6)) == [(5.0, 6.0)])
try:
    ts([], (0, 10), "body", 3, 10)
    check("edge 亂寫 → ValueError", False)
except ValueError:
    check("edge 亂寫 → ValueError", True)

# ----- 5. 專案檔 -----
base = {"media": "/x/a.mp4", "cues": [], "tracks": {"overlays": [], "music": []},
        "cuts": {"source": "", "overrides": {}}}
check("沒有切點：不寫這一項（舊格式逐字不變）",
      project.normalize_state(base)["cuts"] == {"source": "", "overrides": {}})
state = project.normalize_state(dict(base, cuts={"source": "", "overrides": {}, "splits": [7, 3, 3.01]}))
check("有切點：整理過存進 splits", state["cuts"].get("splits") == [3.0, 7.0], str(state["cuts"]))
for bad, word in (("3", "要是清單"), ([-1], "不能是負的"), (["a"], "主片切點")):
    try:
        project.normalize_state(dict(base, cuts={"source": "", "overrides": {}, "splits": bad}))
        check(f"亂寫的切點拒收：{bad!r}", False)
    except project.ProjectError as exc:
        check(f"亂寫的切點拒收：{bad!r}（{word}）", word in str(exc), str(exc))
tmp = tempfile.mkdtemp()
path = os.path.join(tmp, "a.srtproj")
project.save(dict(base, media=os.path.join(tmp, "a.mp4"),
                  cuts={"source": "", "overrides": {}, "manual": [[1, 2]], "splits": [5]}), path)
loaded = project.load(path)[0]["cuts"]
check("存了讀得回來（手動剪點與切點）", loaded.get("splits") == [5.0] and loaded.get("manual") == [[1.0, 2.0]], str(loaded))

# ----- 6. 復原紀錄：手動剪點與切點一起記 -----
h = cueedit.EditHistory()
h.record_cuts({"manual": [], "splits": []}, {"manual": [], "splits": [3.0]})
h.record_cuts({"manual": [], "splits": [3.0]}, {"manual": [(3.0, 7.0)], "splits": [3.0]})
check("退一步：剪點回去、切點留著", h.step_cuts() == {"manual": [], "splits": [3.0]})
check("再退一步：切點也回去", h.step_cuts() == {"manual": [], "splits": []})
check("重做拿回切點", h.step_cuts(redo=True) == {"manual": [], "splits": [3.0]})
h.record_cuts({"manual": [], "splits": [3.0]}, {"manual": [], "splits": [3.0]})
check("沒變的不記", len(h._done) == 1)
check("只記清單的舊用法照樣能用", (lambda x: (x.record_cuts([], [(1, 2)]), x.step_cuts())[1] == [])(cueedit.EditHistory()))

print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
sys.exit(1 if failures else 0)

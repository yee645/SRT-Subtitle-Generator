# -*- coding: utf-8 -*-
"""
剪輯器 E-10a：人工剪掉一段的規則（`subtitle/cutmarks.py` 的手動剪點、`subtitle/project.py` 存檔、
`subtitle/cueedit.py` 的復原紀錄）。介面的接線在 test_qt_manual_cut.py。

1. 整理：起訖對調、夾在 0～片長、重疊或相接的併段、太短的丟掉。
2. 加一段、恢復一段（扣掉中間＝拆成兩段）、某一秒落在哪一段。
3. 跟自動剪點合在一起：保留片段、摘要分開寫、key 的格式。
4. 專案檔：存得下、讀得回、亂寫的拒收；沒有手動剪點就不寫這一項（舊格式逐字不變）。
5. 復原紀錄：跟字幕、素材軌同一條順序；字幕的 undo() 不會吃掉剪點那一筆。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import cueedit, cutmarks, project  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1. 整理 -----
n = cutmarks.normalize_manual
check("起訖顛倒的對調", n([(5, 2)]) == [(2.0, 5.0)], str(n([(5, 2)])))
check("重疊的併成一段", n([(1, 3), (2, 4)]) == [(1.0, 4.0)], str(n([(1, 3), (2, 4)])))
check("相接的併成一段（接縫上沒有一格保留）", n([(1, 2), (2, 3)]) == [(1.0, 3.0)])
check("分開的照時間排序", n([(5, 6), (1, 2)]) == [(1.0, 2.0), (5.0, 6.0)])
check("夾在 0～片長", n([(-1, 1), (9, 12)], 10) == [(0.0, 1.0), (9.0, 10.0)], str(n([(-1, 1), (9, 12)], 10)))
check("太短的（不到 MIN_CUT）丟掉", n([(1, 1.01), (3, 4)]) == [(3.0, 4.0)])
check("整段在片尾之後的丟掉", n([(11, 12)], 10) == [])
check("不改傳進來的清單", (lambda src: (n(src), src)[1] == [(5, 2)])([(5, 2)]))
check("三位小數", n([(1.23456, 2.34567)]) == [(1.235, 2.346)])

# ----- 2. 加一段、恢復一段 -----
cuts = cutmarks.add_manual_cut([], 4, 2, 10)
check("加一段（入出點順序不拘）", cuts == [(2.0, 4.0)])
cuts = cutmarks.add_manual_cut(cuts, 3, 5, 10)
check("跟舊的一段重疊 → 併起來", cuts == [(2.0, 5.0)], str(cuts))
cuts = cutmarks.add_manual_cut(cuts, 8, 9, 10)
check("另外一段", cuts == [(2.0, 5.0), (8.0, 9.0)])
try:
    cutmarks.add_manual_cut(cuts, 3, 3.01, 10)
    check("太短的範圍 → ValueError", False)
except ValueError as exc:
    check("太短的範圍 → ValueError（說要先用 I、O 標範圍）", "I、O" in str(exc), str(exc))
try:
    cutmarks.add_manual_cut([], 11, 12, 10)
    check("整段在片尾之後 → ValueError", False)
except ValueError:
    check("整段在片尾之後 → ValueError", True)
r = cutmarks.restore_manual_range(cuts, 3, 4)
check("恢復中間一段 → 拆成兩段", r == [(2.0, 3.0), (4.0, 5.0), (8.0, 9.0)], str(r))
check("恢復蓋住整段 → 那段整個不見", cutmarks.restore_manual_range(cuts, 7, 10) == [(2.0, 5.0)])
check("恢復只蓋到頭 → 剩尾巴", cutmarks.restore_manual_range(cuts, 1, 3) == [(3.0, 5.0), (8.0, 9.0)])
check("恢復的範圍沒有剪點 → 不變", cutmarks.restore_manual_range(cuts, 5.5, 7.5) == cuts)
check("恢復後剩下太短的碎片丟掉", cutmarks.restore_manual_range([(2, 5)], 2.02, 5) == [])
check("某一秒落在哪一段", cutmarks.manual_at(cuts, 3) == (2.0, 5.0) and cutmarks.manual_at(cuts, 6) is None
      and cutmarks.manual_at(cuts, 9.0) == (8.0, 9.0))

# ----- 3. 跟自動剪點合在一起 -----
marks = cutmarks.manual_marks([(2, 5)])
check("手動剪點的格式跟自動的一樣（source、key、enabled、原因）",
      marks == [{"source": "manual", "start": 2.0, "end": 5.0, "reasons": ["手動剪掉"],
                 "key": "manual:2.000-5.000", "enabled": True}], str(marks))
check("manual 不在 SOURCES 裡（選單只列自動算的）", cutmarks.MANUAL not in cutmarks.SOURCES)
only = cutmarks.with_manual(None, [(2, 5)])
check("沒選自動剪點：source 是 manual、剪掉 3 秒", only["source"] == "manual" and only["removed_seconds"] == 3.0
      and len(only["marks"]) == 1, str(only))
check("沒有手動剪點、沒選自動剪點：沒有剪點", cutmarks.with_manual(None, [])["marks"] == [])
cues = [{"start": 0.5, "end": 2.5, "text": "一"}, {"start": 6.0, "end": 8.0, "text": "二"}]
auto = cutmarks.plan(cutmarks.JUMPCUT, cues, 10)
both = cutmarks.with_manual(auto, [(8.5, 9.0)])
check("合在一起：自動的 source 不變、剪點依時間排序、兩種都在",
      both["source"] == cutmarks.JUMPCUT and [m["start"] for m in both["marks"]] == sorted(m["start"] for m in both["marks"])
      and {m["source"] for m in both["marks"]} == {cutmarks.JUMPCUT, cutmarks.MANUAL}, str(both["marks"]))
check("不改傳進來的自動剪點", len(auto["marks"]) == len(both["marks"]) - 1)
keep = cutmarks.kept_segments(both["marks"], 10)
check("保留片段把手動那段也扣掉", all(not (s < 8.75 < e) for s, e in keep) and keep, str(keep))
text = cutmarks.combined_summary(both)
check("摘要：自動的照舊寫、手動的另寫一段", text.startswith("停頓跳剪：") and "；手動剪點：1 處，共剪掉 0.5 秒" in text, text)
check("只有手動的摘要", cutmarks.combined_summary(only) == "手動剪點：1 處，共剪掉 3.0 秒", cutmarks.combined_summary(only))
off = dict(only, marks=cutmarks.apply_overrides(only["marks"], {"manual:2.000-5.000": {"enabled": False}}))
check("手動剪點也能停用（照 key 的微調），摘要寫停用幾處",
      cutmarks.combined_summary(off) == "手動剪點：0 處，共剪掉 0.0 秒（停用 1 處）"
      and cutmarks.kept_segments(off["marks"], 10) == [(0.0, 10.0)], cutmarks.combined_summary(off))
check("自動剪點的 summary() 本身沒變（只收自動的那一種）",
      cutmarks.summary(auto) == cutmarks.combined_summary(auto))

# ----- 4. 專案檔 -----
base = {"media": "/x/a.mp4", "cues": [], "tracks": {"overlays": [], "music": []},
        "cuts": {"source": "", "overrides": {}}}
state = project.normalize_state(base)
check("沒有手動剪點：cuts 照舊只有 source、overrides（舊格式逐字不變）",
      state["cuts"] == {"source": "", "overrides": {}}, str(state["cuts"]))
with_m = project.normalize_state(dict(base, cuts={"source": "", "overrides": {}, "manual": [[5, 6], [1, 2.5], [2, 3]]}))
check("有手動剪點：整理過（排序、併段）存進 manual", with_m["cuts"].get("manual") == [[1.0, 3.0], [5.0, 6.0]],
      str(with_m["cuts"]))
bad = (({"manual": "1-2"}, "要是清單"), ({"manual": [[1]]}, "[開始, 結束]"), ({"manual": [[3, 1]]}, "範圍不合理"),
       ({"manual": [[-1, 1]]}, "範圍不合理"), ({"manual": [["a", 1]]}, "手動剪點的開始"))
for change, word in bad:
    try:
        project.normalize_state(dict(base, cuts=dict({"source": "", "overrides": {}}, **change)))
        check(f"亂寫的手動剪點拒收：{change}", False)
    except project.ProjectError as exc:
        check(f"亂寫的手動剪點拒收：{change}（{word}）", word in str(exc), str(exc))
import tempfile  # noqa: E402

tmp = tempfile.mkdtemp()
path = os.path.join(tmp, "a.srtproj")
project.save(dict(base, media=os.path.join(tmp, "a.mp4"),
                  cuts={"source": "jumpcut", "overrides": {}, "manual": [[1, 2]]}), path)
loaded = project.load(path)[0]
check("存了讀得回來", loaded["cuts"].get("manual") == [[1.0, 2.0]] and loaded["cuts"]["source"] == "jumpcut",
      str(loaded["cuts"]))

# ----- 5. 復原紀錄 -----
h = cueedit.EditHistory()
c = [{"start": 0.0, "end": 1.0, "text": "a"}]
h.record(0, (0.0, 1.0), (0.0, 1.5))
h.record_cuts([], [(2.0, 3.0)])
check("下一步復原是剪點", h.next_kind() == "cuts")
try:
    h.undo(c)
    check("字幕的 undo() 不會吃掉剪點那一筆", False)
except ValueError:
    check("字幕的 undo() 不會吃掉剪點那一筆（ValueError）", h.next_kind() == "cuts")
check("step_cuts 退回之前的剪點", h.step_cuts() == [] and h.next_kind() == "times")
check("重做拿回之後的剪點", h.next_kind(redo=True) == "cuts" and h.step_cuts(redo=True) == [(2.0, 3.0)])
try:
    h.step_cuts(redo=True)
    check("下一步不是剪點 → ValueError", False)
except ValueError:
    check("下一步不是剪點 → ValueError", True)
h.record_cuts([(2.0, 3.0)], [(2.0, 3.0)])
check("沒變的不記", h.next_kind() == "cuts" and len(h._done) == 2)
h.forget("cuts")
check("forget('cuts') 只拿掉剪點的紀錄", h.next_kind() == "times" and len(h._done) == 1)
h2 = cueedit.EditHistory()
h2.record_cuts([], [(1.0, 2.0)])
h2.step_cuts()
try:
    h2.redo(c)
    check("字幕的 redo() 不會吃掉剪點那一筆", False)
except ValueError:
    check("字幕的 redo() 不會吃掉剪點那一筆（ValueError）", h2.next_kind(redo=True) == "cuts")

print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
sys.exit(1 if failures else 0)

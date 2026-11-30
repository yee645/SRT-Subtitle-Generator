# -*- coding: utf-8 -*-
"""
剪輯器 E-10g：剪後檢視要畫的東西（`subtitle/assemble.py` 的 cut_preview：跟輸出同一套 apply_cuts、cut_cues）。
介面在 test_qt_ripple_view.py。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble as am  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


tl = {"main": [{"path": "/m.mp4", "in": 0.0, "out": 10.0}],
      "overlays": [{"path": "/x/b.png", "at": 4.0, "duration": 2.0}],
      "music": [{"path": "/x/song.m4a", "at": 0.0, "in": 0.0, "out": 10.0}]}
cues = [{"start": 4.0, "end": 5.0, "text": "這句"}, {"start": 2.5, "end": 3.0, "text": "剪掉的"}]
keep = [(0.0, 2.0), (3.5, 8.0), (9.0, 10.0)]
m = am.cut_preview(tl, keep, None, cues)
check("剪後總長", m["length"] == 7.5)
check("畫面：每段的剪後起訖與原片起訖", m["main"] == [(0.0, 2.0, 0.0, 2.0), (2.0, 6.5, 3.5, 8.0), (6.5, 7.5, 9.0, 10.0)])
check("接點在剪後的秒數", m["seams"] == [2.0, 6.5])
check("疊加跟著剪後位移（跟輸出一樣）", m["overlays"] == [(2.5, 4.5, "b.png")], str(m["overlays"]))
check("音樂從頭、長度縮成剪後", m["music"] == [(0.0, 7.5, "song.m4a")], str(m["music"]))
check("字幕跟著位移、整句在剪掉的地方拿掉", m["cues"] == [(2.5, 3.5, "這句")], str(m["cues"]))
check("跟輸出同一套：apply_cuts 的疊加位置一樣",
      am.apply_cuts(tl, keep)["overlays"][0]["at"] == m["overlays"][0][0])

m = am.cut_preview(tl, keep, {"type": "dissolve", "duration": 0.5}, cues)
check("接縫轉場：每段往前挪、總長少掉轉場（最後一段只有 1 秒：最多吃 0.475 秒）",
      m["length"] == 6.525 and [a for a, *_ in m["main"]] == [0.0, 1.5, 5.525],
      str(m["main"]))
m = am.cut_preview(tl, [(9.0, 10.0), (0.0, 2.0), (3.5, 8.0)], None, cues)
check("重排過：照新順序", [x[2] for x in m["main"]] == [9.0, 0.0, 3.5] and m["cues"] == [(3.5, 4.5, "這句")], str(m))
# E-10g2：每一塊對回原本清單的第幾個（剪後檢視點了選取、拖了改時間要用）
m = am.cut_preview(tl, keep, None, cues)
check("字幕對回原本第幾句（剪掉的那句不在）", m["cue_index"] == [0], str(m["cue_index"]))
m2 = am.cut_preview(tl, keep, None, list(reversed(cues)))
check("前面那句被剪掉：留下的那句還是對回原本的第 1 句（不是重新編號）", m2["cue_index"] == [1], str(m2["cue_index"]))
check("疊加、音樂對回第幾段", m["overlays_index"] == [0] and m["music_index"] == [0])
tl2 = dict(tl, overlays=[{"path": "/x/a.png", "at": 1.0, "duration": 3.0}, {"path": "/x/b.png", "at": 4.5, "duration": 1.0}])
m = am.cut_preview(tl2, [(3.5, 8.0), (9.0, 10.0), (0.0, 2.0)], None,
                   [{"start": 6.0, "end": 7.0, "text": "後"}, {"start": 0.5, "end": 1.0, "text": "前"}])
check("重排把一段疊加拆成兩截：兩塊同一個號碼、各自在剪後的位置", m["overlays_index"] == [0, 0, 1]
      and [o[:2] for o in m["overlays"]] == [(0.0, 0.5), (6.5, 7.5), (1.0, 2.0)], f"{m['overlays']} {m['overlays_index']}")
check("字幕照剪後時間排、號碼跟著走", m["cue_index"] == [0, 1] and [c[2] for c in m["cues"]] == ["後", "前"],
      f"{m['cues']} {m['cue_index']}")
check("每一列的號碼跟塊一樣多", all(len(m[k]) == len(m[i]) for k, i in
                               (("cues", "cue_index"), ("overlays", "overlays_index"), ("music", "music_index"))))
check("號碼不會漏進輸出用的時間軸（呼叫的人的清單沒被改）", "_i" not in tl2["overlays"][0])
try:
    am.cut_preview(tl, [], None, cues)
    check("剪完什麼都不剩：拋錯", False)
except am.AssembleError:
    check("剪完什麼都不剩：拋錯", True)

print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
sys.exit(1 if failures else 0)

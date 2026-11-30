# -*- coding: utf-8 -*-
"""
剪輯器 E-10e2：多軌輸出照片段排序（`subtitle/assemble.py` 的 cut_time、apply_cuts、cut_cues 收重排過的保留片段）。
照時間排的情況跟原本一模一樣（test_assemble.py 照舊）；這裡只看重排過的。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble as am  # noqa: E402
from subtitle import cutmarks as cm  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


sorted_keep = [(0.0, 2.0), (3.5, 8.0), (9.0, 10.0)]
keep = [(9.0, 10.0), (0.0, 2.0), (3.5, 8.0)]  # 第 3 段搬到最前面
check("照時間排：is_time_ordered", am.is_time_ordered(sorted_keep) and not am.is_time_ordered(keep))
check("照時間排的 cut_time 跟原本一樣（＝remap_time）",
      all(am.cut_time(t / 4, sorted_keep) == cm.remap_time(t / 4, sorted_keep) for t in range(44)))
check("重排：cut_time 跟 remap_ordered 一樣（硬切）",
      all(am.cut_time(t / 4, keep) == cm.remap_ordered(t / 4, keep) for t in range(44)))
seams = [0.0, 0.5, 0.5]
check("重排＋轉場：每段往前挪轉場吃掉的秒數", am.cut_time(9.5, keep, seams) == 0.5
      and am.cut_time(1.0, keep, seams) == 1.5 and am.cut_time(4.0, keep, seams) == 2.5)

timeline = {"main": [{"path": "/x/main.mp4", "in": 0.0, "out": 10.0}],
            "overlays": [{"path": "/x/b.mp4", "at": 1.0, "in": 0.0, "out": 4.0},  # 蓋 1～5：跨第 1、2 段（原片）
                         {"path": "/x/logo.png", "at": 9.2, "duration": 0.5}],
            "music": [{"path": "/x/m.m4a", "at": 0.0, "in": 0.0, "out": 10.0, "volume": 1.0}]}
out = am.apply_cuts(timeline, keep)
check("主軌照新順序接", [(c["in"], c["out"]) for c in out["main"]] == [(9.0, 10.0), (0.0, 2.0), (3.5, 8.0)],
      str(out["main"]))
ov = [(o["path"][-5:], o["at"], o.get("in"), o.get("out"), o.get("duration")) for o in out["overlays"]]
check("疊加跟著它蓋到的那段走（影片切成兩截、各自對到素材的秒數）",
      ov == [("b.mp4", 2.0, 0.0, 1.0, None), ("b.mp4", 3.0, 2.5, 4.0, None), ("o.png", 0.2, None, None, 0.5)], str(ov))
mu = out["music"][0]
check("音樂從開頭對到的位置起播、長度＝蓋到的保留秒數", (mu["at"], mu["in"], mu["out"]) == (1.0, 0.0, 6.5), str(mu))
check("不改原本的時間軸", timeline["overlays"][0]["at"] == 1.0)

out = am.apply_cuts(timeline, keep, {"type": "dissolve", "duration": 0.5})
check("重排＋溶接：主軌第 2、3 段帶轉場（第 1 段只有 1 秒：最多吃 (1−0.05)/2＝0.475 秒）",
      [c.get("transition", {}).get("duration") for c in out["main"]] == [None, 0.475, 0.5], str(out["main"]))
check("重排＋溶接：疊加照轉場後的位置、前一截跟下一截重疊的尾巴裁掉",
      [(o["at"], o.get("in"), o.get("out")) for o in out["overlays"]]
      == [(1.525, 0.0, 0.5), (2.025, 2.5, 4.0), (0.2, None, None)], str(out["overlays"]))

cues = [{"start": 0.5, "end": 1.5, "text": "一"}, {"start": 9.2, "end": 9.8, "text": "三"},
        {"start": 4.0, "end": 5.0, "text": "二"}]
new, dropped = am.cut_cues(cues, keep)
check("字幕照新順序排", [(c["text"], c["start"], c["end"]) for c in new]
      == [("三", 0.2, 0.8), ("一", 1.5, 2.5), ("二", 3.5, 4.5)] and dropped == 0, str(new))
new, _ = am.cut_cues(cues, keep, seams)
check("字幕＋轉場：跟主軌同一套時間", [c["start"] for c in new] == [0.2, 1.0, 2.5], str(new))

print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
sys.exit(1 if failures else 0)

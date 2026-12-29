# -*- coding: utf-8 -*-
"""
E-33h1：預覽時放音樂軌的規則（`subtitle/musicpreview.py`）。

1. source_offset：一般、有 out、循環 in～out、循環整個檔案、放完了。
2. 音量：固定音量、淡入淡出（直線淡、加起來太長照比例縮）、音量關鍵影格、預覽上限 1 倍。
3. music_at：哪幾段聽得到（at 之前、片尾之後、靜音、壞掉的段落）、順序與欄位。
4. needs_resync：差超過 0.3 秒才重新跳。
5. 跟輸出一致：music_at 的位置與 assemble.item_span 一樣（同一段 at／片尾剪掉）。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import assemble, musicpreview as mp  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def near(a, b, tol=1e-3):
    return a is not None and b is not None and abs(a - b) < tol


# ----- 1 -----
check("一般：in＋經過的秒數", near(mp.source_offset({"in": 2.0}, 3.5), 5.5))
check("有 out：放到 out 為止", near(mp.source_offset({"in": 2.0, "out": 6.0}, 3.9), 5.9)
      and mp.source_offset({"in": 2.0, "out": 6.0}, 4.0) is None)
check("循環 in～out：繞回 in", near(mp.source_offset({"in": 2.0, "out": 6.0, "loop": True}, 9.0), 3.0))
check("循環整個檔案（知道多長）：繞回 in", near(mp.source_offset({"in": 1.0, "loop": True}, 10.5, 5.0), 3.5))
check("循環整個檔案（不知道多長）：照不循環算", near(mp.source_offset({"in": 1.0, "loop": True}, 10.5), 11.5))
check("不循環、檔案放完了：None", mp.source_offset({"in": 1.0}, 4.5, 5.0) is None
      and near(mp.source_offset({"in": 1.0}, 3.5, 5.0), 4.5))
check("壞掉的 in 當 0", near(mp.source_offset({"in": "x"}, 1.0), 1.0))

# ----- 2 -----
check("固定音量", mp.preview_volume({"volume": 0.4}, 1.0, 10.0) == 0.4)
fade = {"volume": 0.8, "fade_in": 2.0, "fade_out": 4.0}
check("淡入一半：音量一半", near(mp.preview_volume(fade, 1.0, 10.0), 0.4))
check("淡出剩 1 秒（4 秒淡出）：四分之一", near(mp.preview_volume(fade, 9.0, 10.0), 0.2))
check("中間：原本音量", near(mp.preview_volume(fade, 5.0, 10.0), 0.8))
check("淡入淡出加起來比這段長：照比例縮（3 秒段：淡入 1 秒）", near(mp.fade_factor(fade, 0.5, 3.0), 0.5))
keyed = {"volume": 0.5, "keys": {"volume": [{"t": 0.0, "v": 0.0}, {"t": 4.0, "v": 0.8}]}}
check("音量關鍵影格：照補間", near(mp.preview_volume(keyed, 2.0, 10.0), assemble.music_volume_at(keyed, 2.0))
      and mp.preview_volume(keyed, 2.0, 10.0) != 0.5, str(mp.preview_volume(keyed, 2.0, 10.0)))
check("預覽最大 1 倍", mp.preview_volume({"volume": 1.8}, 1.0, 10.0) == mp.PREVIEW_MAX_VOLUME)

# ----- 3 -----
items = [{"path": "a.mp3", "at": 2.0, "in": 0.0, "out": 5.0, "volume": 0.5},
         {"path": "b.mp3", "at": 0.0, "in": 1.0, "loop": True, "volume": 0.3},
         {"path": "c.mp3", "at": "壞"},
         {"path": "d.mp3", "at": 8.0, "in": 0.0, "out": 20.0, "volume": 0.6}]
lengths = {"b.mp3": 4.0}
now = mp.music_at(items, 3.0, 10.0, lengths)
check("第 3 秒：a、b 聽得到，照軌道順序", [x["index"] for x in now] == [0, 1], str(now))
check("a 的位置與欄位", now and now[0] == {"index": 0, "path": "a.mp3", "offset": 1.0, "volume": 0.5, "loop": False},
      str(now[:1]))
check("b 循環整個檔案：第 3 秒 → 檔案第 1＋(3 mod 3)＝1 秒", len(now) > 1 and near(now[1]["offset"], 1.0)
      and now[1]["loop"] is True, str(now))
check("at 之前不放", [x["index"] for x in mp.music_at(items, 1.0, 10.0, lengths)] == [1])
check("a 結束（at＋5）就不放", 0 not in [x["index"] for x in mp.music_at(items, 7.0, 10.0, lengths)])
check("片尾以後不放", mp.music_at(items, 10.0, 10.0, lengths) == [])
check("d 超出片尾的部分剪掉：第 9.9 秒還在", 3 in [x["index"] for x in mp.music_at(items, 9.9, 10.0, lengths)])
check("音樂軌靜音：全都不放", mp.music_at(items, 3.0, 10.0, lengths, muted=True) == [])
check("沒有主片（總長 0）：不放", mp.music_at(items, 0.0, 0.0) == [])
check("壞掉的段落跳過、不出錯", all(x["index"] != 2 for t in (0.5, 3.0, 8.5) for x in mp.music_at(items, t, 10.0)))

# ----- 4 -----
check("差 0.2 秒：不跳", not mp.needs_resync(10.0, 10.2))
check("差 0.5 秒：重新跳", mp.needs_resync(10.0, 10.5) and mp.needs_resync(10.5, 10.0))

# ----- 5 -----
for n, item in enumerate(items):
    if n == 2:
        continue
    start, end = assemble.item_span("music", item, 10.0)
    inside = [t / 10 for t in range(0, 100) if any(x["index"] == n for x in mp.music_at(items, t / 10, 10.0, lengths))]
    check(f"第 {n + 1} 段：聽得到的範圍跟輸出一樣（{start}～{end}）",
          inside and near(inside[0], start, 0.11) and inside[-1] < end and end - inside[-1] <= 0.11, f"{inside[:1]} {inside[-1:]}")

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

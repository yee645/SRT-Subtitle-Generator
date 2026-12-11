# -*- coding: utf-8 -*-
"""剪輯器 E-16d1：切片籃套用片段內的剪點（subtitle/clipbasket.clip_keep／inner_cuts／cut_clip）。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import clipbasket as cb  # noqa: E402
from subtitle import cutmarks  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


item = {"start": 10.0, "end": 20.0, "name": "精華"}
marks = [{"start": 12.0, "end": 13.0}, {"start": 15.5, "end": 18.0}, {"start": 25.0, "end": 26.0},
         {"start": 5.0, "end": 6.0, "enabled": False}]
keep_all = cutmarks.kept_segments(marks, 30.0)

# ----- clip_keep -----
check("沒有剪點：整段", cb.clip_keep(item, None) == [(10.0, 20.0)])
check("段內兩處剪點：切成三片、照時間", cb.clip_keep(item, keep_all) == [(10.0, 12.0), (13.0, 15.5), (18.0, 20.0)],
      str(cb.clip_keep(item, keep_all)))
check("段外的剪點不影響", cb.clip_keep({"start": 0.0, "end": 4.0}, keep_all) == [(0.0, 4.0)])
check("停用的剪點不算", cb.clip_keep({"start": 4.0, "end": 7.0}, keep_all) == [(4.0, 7.0)])
check("頭落在剪掉的地方：從剪點後開始", cb.clip_keep({"start": 12.5, "end": 15.0}, keep_all) == [(13.0, 15.0)])
check("太短的碎片不要", cb.clip_keep({"start": 11.95, "end": 15.0}, keep_all) == [(13.0, 15.0)],
      str(cb.clip_keep({"start": 11.95, "end": 15.0}, keep_all)))
check("不照傳進來的順序（重排是整支的事，切片照原片時間）",
      cb.clip_keep(item, list(reversed(keep_all))) == cb.clip_keep(item, keep_all))
check("整段在剪掉的地方：空的", cb.clip_keep({"start": 16.0, "end": 17.5}, keep_all) == [])

# ----- inner_cuts -----
check("段內剪掉 2 處", cb.inner_cuts(item, keep_all) == 2)
check("頭尾落在剪掉的地方不算", cb.inner_cuts({"start": 12.5, "end": 15.0}, keep_all) == 0)
check("沒有剪點：0", cb.inner_cuts(item, None) == 0 and cb.inner_cuts({"start": 16.0, "end": 17.5}, keep_all) == 0)

# ----- cut_clip -----
timeline = {"main": [{"path": "/v.mp4", "in": 0.0, "out": 30.0, "volume": 0.5}],
            "overlays": [{"path": "/logo.png", "at": 13.5, "duration": 1.0},
                         {"path": "/out.png", "at": 2.0, "duration": 1.0}],
            "music": [{"path": "/bgm.mp3", "at": 9.0, "in": 0.0, "out": 60.0}],
            "texts": [{"text": "標題", "at": 18.5, "duration": 1.0}]}
cues = [{"start": 10.5, "end": 11.5, "text": "大家好"}, {"start": 12.2, "end": 12.8, "text": "嗯那個"},
        {"start": 13.2, "end": 14.0, "text": "今天"}, {"start": 18.5, "end": 19.0, "text": "結尾"},
        {"start": 1.0, "end": 2.0, "text": "段外"}, {"start": 19.5, "end": 19.9, "text": "  "}]
r = cb.cut_clip(timeline, cues, item, keep_all)
main = r["timeline"]["main"]
check("主軌：三片接起來、從這一段的開頭算", [(c["in"], c["out"]) for c in main] == [(10.0, 12.0), (13.0, 15.5), (18.0, 20.0)],
      str(main))
check("主軌的音量等屬性照帶", all(c.get("volume") == 0.5 for c in main))
check("段內剪掉 2 處", r["cut_count"] == 2)
check("字幕照剪後時間：大家好 0.5、今天 2.2、結尾 5.0",
      [(c["text"], c["start"]) for c in r["cues"]] == [("大家好", 0.5), ("今天", 2.2), ("結尾", 5.0)], str(r["cues"]))
check("被剪掉的那句（嗯那個）算整句拿掉、段外的與空白的不算", r["dropped"] == 1, str(r["dropped"]))
ov = r["timeline"]["overlays"]
check("段內的疊加跟著移到剪後的位置（13.5 → 2.5）、段外的拿掉", len(ov) == 1 and abs(ov[0]["at"] - 2.5) < 1e-6, str(ov))
tx = r["timeline"]["texts"]
check("文字軌也跟著剪（18.5 → 5.0）", len(tx) == 1 and abs(tx[0]["at"] - 5.0) < 1e-6, str(tx))
mu = r["timeline"]["music"]
check("音樂從這一段開頭放、長度縮成剪後的長度（6.5 秒）", len(mu) == 1 and mu[0]["at"] == 0
      and abs((mu[0]["out"] - mu[0]["in"]) - 6.5) < 0.05, str(mu))
check("不改傳進來的時間軸", timeline["main"][0]["out"] == 30.0 and len(timeline["overlays"]) == 2)

r2 = cb.cut_clip({"main": [{"path": "/v.mp4", "in": 0.0, "out": 30.0}]}, cues, {"start": 0.0, "end": 4.0}, keep_all)
check("沒有段內剪點：一片、0 處", r2["cut_count"] == 0 and len(r2["timeline"]["main"]) == 1
      and (r2["timeline"]["main"][0]["in"], r2["timeline"]["main"][0]["out"]) == (0.0, 4.0))
check("只有主軌也行（其他軌補空的）", r2["timeline"].get("overlays") == [] and r2["timeline"].get("music") == [])
from subtitle import assemble  # noqa: E402
try:
    cb.cut_clip({"main": [{"path": "/v.mp4", "in": 0.0, "out": 30.0, "volume": 9.0}]}, cues, item, keep_all)
    check("時間軸不合理（音量 900%）：輸出前就擋下", False)
except assemble.AssembleError as exc:
    check("時間軸不合理（音量 900%）：輸出前就擋下、講哪裡", "音量" in str(exc), str(exc))
try:
    cb.cut_clip(timeline, cues, {"start": 16.0, "end": 17.5, "name": "空的"}, keep_all)
    check("整段都剪光：丟 BasketError", False)
except cb.BasketError as exc:
    check("整段都剪光：丟 BasketError、講哪一段", "空的" in str(exc), str(exc))

print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
sys.exit(1 if failures else 0)

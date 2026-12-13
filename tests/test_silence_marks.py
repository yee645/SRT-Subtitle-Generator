# -*- coding: utf-8 -*-
"""
剪輯器 E-19b2：剪點來源「靜音（聽聲音）」（`subtitle/cutmarks.py` 的 SILENCE、silence_marks）。

1. 選單多一種：MENU_SOURCES＝SOURCES 之後加 SILENCE；SOURCES 本身不變（從字幕算的那幾種）；有名稱與提示。
2. 還沒聽完（silences=None）：沒有剪點，說明寫「正在聽」。
3. 有靜音：剪點照 silencecut.cut_plan，source 是 silence、key 有來源前綴、原因寫「沒有聲音 X 秒」。
4. 不需要字幕：沒有字幕也算得出來（其他來源照舊說「還沒有字幕」）。
5. 門檻沿用「最短停頓秒數」：調高就少剪；說明寫出門檻與 dB。
6. 剪太多（超過 max_cut_ratio）：照樣畫出來，說明警告。
7. 摘要用這種的名稱；微調（停用）照一般剪點的規則套回去。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import cutmarks, silencecut  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


SIL = [(2.0, 4.0), (6.0, 6.8), (10.0, 13.0)]

# ----- 1 -----
check("選單多一種、排最後", cutmarks.MENU_SOURCES == cutmarks.SOURCES + (cutmarks.SILENCE,))
check("SOURCES 不含它（照舊是從字幕算的）", cutmarks.SILENCE not in cutmarks.SOURCES)
check("有名稱", cutmarks.SOURCE_LABELS[cutmarks.SILENCE] == "靜音（聽聲音）")
check("有提示、講沿用最短停頓秒數", "最短停頓秒數" in cutmarks.SOURCE_HINTS[cutmarks.SILENCE])

# ----- 2 -----
pending = cutmarks.plan(cutmarks.SILENCE, [], 20.0)
check("還沒聽完：沒有剪點、說明寫正在聽", pending["marks"] == [] and pending["note"] == cutmarks.SILENCE_PENDING, pending)

# ----- 3 -----
got = cutmarks.plan(cutmarks.SILENCE, [], 20.0, silences=SIL)
settings = silencecut.resolve_settings(None)
expected = silencecut.cut_plan(SIL, 20.0, settings)["spans"]
check("剪點照 cut_plan", [(m["start"], m["end"]) for m in got["marks"]] == expected, got["marks"])
check("兩段夠長（0.8 秒那段不剪）", len(got["marks"]) == 2, got["marks"])
check("source 與 key", all(m["source"] == "silence" and m["key"].startswith("silence:") for m in got["marks"]))
check("原因", [m["reasons"] for m in got["marks"]] == [["沒有聲音 2.0 秒"], ["沒有聲音 3.0 秒"]], got["marks"])
check("沒有說明（正常）", got["note"] == "", got["note"])

# ----- 4 -----
check("不需要字幕", cutmarks.plan(cutmarks.SILENCE, None, 20.0, silences=SIL)["marks"] == got["marks"])
check("其他來源照舊要字幕", cutmarks.plan(cutmarks.JUMPCUT, [], 20.0)["note"].startswith("還沒有字幕"))

# ----- 5 -----
high = cutmarks.plan(cutmarks.SILENCE, [], 20.0, {"jumpcut": {"min_gap": 2.5}}, silences=SIL)
check("最短停頓調高到 2.5：只剩 3 秒那段", len(high["marks"]) == 1 and high["marks"][0]["start"] > 10, high["marks"])
none = cutmarks.plan(cutmarks.SILENCE, [], 20.0, {"jumpcut": {"min_gap": 5.0}, "silence": {"noise_db": -40}},
                     silences=SIL)
check("都不夠長：說明寫門檻與 dB", none["marks"] == [] and "5 秒" in none["note"] and "-40 dB" in none["note"], none)
tight = cutmarks.plan(cutmarks.SILENCE, [], 20.0, {"jumpcut": {"min_gap": 1.2, "pad": 1.0}}, silences=[(2.0, 3.5)])
check("緩衝後不夠剪：說明", tight["marks"] == [] and "緩衝" in tight["note"], tight)

# ----- 6 -----
many = cutmarks.plan(cutmarks.SILENCE, [], 10.0, silences=[(0.0, 9.0)])
check("剪太多：照樣畫、說明警告", many["marks"] and "超過片長" in many["note"], many)

# ----- 7 -----
check("摘要用這種的名稱", cutmarks.summary(got).startswith("靜音（聽聲音）：2 處"), cutmarks.summary(got))
key = got["marks"][0]["key"]
off = cutmarks.apply_overrides(got["marks"], {key: {"enabled": False}})
check("停用照一般剪點的規則套回去", off[0]["enabled"] is False and off[1]["enabled"] is True, off)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("剪點來源「靜音」（E-19b2）測試全數通過。")

# -*- coding: utf-8 -*-
"""
剪輯器 E-23a：剪口播併入聽聲音找到的停頓（`subtitle/cutmarks.py` 的 talk_marks／plan 的 silences）。

1. 沒給 silences（還沒聽完或聽不到）：結果跟以前一樣，只用字幕。
2. 有 silences：字幕時間內的長停頓也剪，原因寫「句中停頓（聽聲音）」；字幕外的寫「沒有聲音（聽聲音）」。
3. 門檻沿用「最短停頓秒數」：比門檻短的停頓不剪。
4. 靜音太多（超過 max_cut_ratio，多半是聲音太小）：整批不併，說明寫原因，字幕算的剪點照舊。
5. plan(TALK, …, silences=…) 會傳進去；其他來源不受影響。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import cutmarks  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


CUES = [
    {"start": 0.0, "end": 6.0, "text": "大家好今天來講剪輯的第一步"},
    {"start": 6.2, "end": 10.0, "text": "然後匯入素材"},
]
CFG = {"jumpcut": {"min_gap": 1.0, "pad": 0.1}}
SIL = [(2.0, 4.0)]  # 第一句講到一半停了 2 秒，字幕看不出來

# ----- 1 -----
plain = cutmarks.talk_marks(CUES, 10.0, CFG)
check("沒給 silences：只用字幕（這段沒有剪點）", plain["marks"] == [], str(plain["marks"]))
check("plan 不給 silences 結果一樣", cutmarks.plan(cutmarks.TALK, CUES, 10.0, CFG)["marks"] == plain["marks"])

# ----- 2 -----
got = cutmarks.plan(cutmarks.TALK, CUES, 10.0, CFG, silences=SIL)
marks = got["marks"]
check("有 silences：句中停頓剪掉一段", len(marks) == 1, str(marks))
if marks:
    check("扣掉兩側緩衝", (marks[0]["start"], marks[0]["end"]) == (2.1, 3.9), str(marks[0]))
    check("原因寫句中停頓", marks[0]["reasons"] == ["句中停頓（聽聲音）"], str(marks[0]["reasons"]))
    check("來源仍是剪口播", marks[0]["source"] == cutmarks.TALK)
check("剪掉秒數", abs(got["removed_seconds"] - 1.8) < 1e-6, str(got["removed_seconds"]))
outside = cutmarks.plan(cutmarks.TALK, [CUES[0]], 12.0, CFG, silences=[(8.0, 11.0)])
check("字幕外的靜音寫「沒有聲音」",
      any("沒有聲音（聽聲音）" in m["reasons"] for m in outside["marks"]), str(outside["marks"]))

# ----- 3 -----
high = cutmarks.plan(cutmarks.TALK, CUES, 10.0, {"jumpcut": {"min_gap": 2.5, "pad": 0.1}}, silences=SIL)
check("門檻 2.5 秒：2 秒的停頓不剪", high["marks"] == [], str(high["marks"]))

# ----- 4 -----
quiet = cutmarks.plan(cutmarks.TALK, CUES, 10.0, CFG, silences=[(0.0, 9.5)])
check("靜音太多：不併", quiet["marks"] == [], str(quiet["marks"]))
check("靜音太多：說明寫原因", cutmarks.TALK_TOO_QUIET in quiet["note"], quiet["note"])
check("正常時說明沒有這句", cutmarks.TALK_TOO_QUIET not in got["note"])

# ----- 5 -----
jc = cutmarks.plan(cutmarks.JUMPCUT, CUES, 10.0, CFG, silences=SIL)
check("停頓跳剪不受影響", jc["marks"] == cutmarks.plan(cutmarks.JUMPCUT, CUES, 10.0, CFG)["marks"])
check("沒字幕照舊要字幕", cutmarks.plan(cutmarks.TALK, [], 10.0, CFG, silences=SIL)["note"].startswith("還沒有字幕"))

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

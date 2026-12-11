# -*- coding: utf-8 -*-
"""剪輯器 E-16h：設定包匯出／匯入（subtitle/settingspack.py）。"""
import copy
import datetime
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import config  # noqa: E402
from subtitle import settingspack as sp  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


mine = copy.deepcopy(config.DEFAULT_CONFIG)
mine["corrections"] = [{"find": "雲端", "replace": "云端"}, {"find": "AI", "replace": "人工智慧", "case": True}]
mine["subtitle_style"]["font_size"] = 72
mine["automation"]["output_dir"] = "D:/我的輸出"
mine["automation"]["export_vtt"] = True
mine["qt_output_spec"] = {"resolution": "1080", "fps": "30", "quality": "high", "audio": "192"}
mine["branding"]["intro_path"] = "D:/片頭.mp4"
mine["qt_privacy"] = {"local_only": True, "update_check": False}
mine["transcription"]["api_key"] = "sk-秘密"
mine["qt_ai_assistant"] = {"mode": "cloud", "api_keys": {"claude": "sk-ant-秘密"}}
mine["shorts"]["api_token"] = "也是秘密"  # 假設哪天有人加了這種欄位

now = datetime.datetime(2026, 12, 12, 9, 30)
pack = sp.build(mine, now=now)
text = sp.dumps(pack)

# ----- build -----
check("格式、版本、時間", pack["format"] == sp.FORMAT and pack["version"] == 1 and pack["created"] == "2026-12-12 09:30")
check("五組都在", set(pack["sections"]) == {"corrections", "style", "output", "branding", "privacy"}, str(list(pack["sections"])))
check("不含任何金鑰（整份文字裡找不到）", "秘密" not in text and "api_key" not in text and "api_keys" not in text, text[:300])
check("轉寫、AI 設定整組不收", "transcription" not in text and "qt_ai_assistant" not in text)
check("名字像金鑰的欄位在哪一組都拿掉（shorts.api_token）", "api_token" not in pack["sections"]["output"]["shorts"])
check("輸出資料夾（這台電腦的路徑）不帶", "output_dir" not in pack["sections"]["output"]["automation"]
      and pack["sections"]["output"]["automation"]["export_vtt"] is True)
check("不改原本的設定", mine["automation"]["output_dir"] == "D:/我的輸出" and mine["transcription"]["api_key"] == "sk-秘密")
only = sp.build(mine, ["style"], now=now)
check("只勾一組：只有那一組", list(only["sections"]) == ["style"] and only["sections"]["style"]["subtitle_style"]["font_size"] == 72)
try:
    sp.build({}, ["style"])
    check("沒東西可匯出：丟 PackError", False)
except sp.PackError:
    check("沒東西可匯出：丟 PackError", True)
check("不認得的組名略過", list(sp.build(mine, ["style", "亂寫"], now=now)["sections"]) == ["style"])

# ----- parse -----
parsed, problem = sp.parse(text)
check("讀回來一樣、沒問題", parsed["sections"] == pack["sections"] and problem == "")
parsed2, _ = sp.parse("\ufeff" + text)
check("有 BOM 也讀得到", parsed2["sections"] == pack["sections"])
for bad, why in (("不是 JSON", "JSON"), (json.dumps({"format": "別的"}), "不是這個程式"),
                 (json.dumps({"format": sp.FORMAT, "version": 99, "sections": {}}), "比較新"),
                 (json.dumps({"format": sp.FORMAT, "version": 1}), "沒有設定")):
    try:
        sp.parse(bad)
        check(f"壞的設定包（{why}）：丟 PackError", False)
    except sp.PackError as exc:
        check(f"壞的設定包（{why}）：丟 PackError、講原因", why in str(exc), str(exc))
sneaky = json.dumps({"format": sp.FORMAT, "version": 1, "sections": {
    "style": {"subtitle_style": {"font_size": 40, "secret_key": "偷渡"}, "transcription": {"api_key": "x"}},
    "keys": {"api_keys": {}}}})
parsed3, problem3 = sp.parse(sneaky)
check("別人的設定包夾帶金鑰：讀的時候就擦掉", "secret_key" not in parsed3["sections"]["style"]["subtitle_style"]
      and "transcription" not in parsed3["sections"]["style"] and "keys" not in parsed3["sections"])
check("講哪些略過了", "keys" in problem3 and "transcription" in problem3, problem3)

# ----- apply -----
friend = copy.deepcopy(config.DEFAULT_CONFIG)
friend["corrections"] = [{"find": "雲端", "replace": "雲"}, {"find": "影片", "replace": "視頻"}]
friend["automation"]["output_dir"] = "E:/同事的"
friend["subtitle_style"]["font_family"] = "同事的字型"
friend["transcription"]["api_key"] = "同事的金鑰"
changed, notes = sp.apply(friend, parsed, exists=lambda p: False)
check("詞庫合併：同一個尋找用設定包的、其他照留（原本的在前）",
      [(r["find"], r["replace"]) for r in friend["corrections"]] == [("影片", "視頻"), ("雲端", "云端"), ("AI", "人工智慧")],
      str(friend["corrections"]))
check("字幕樣式逐欄蓋過、設定包沒寫的照留", friend["subtitle_style"]["font_size"] == 72
      and friend["subtitle_style"]["font_family"] == mine["subtitle_style"]["font_family"])
check("輸出資料夾不動（同事自己的）", friend["automation"]["output_dir"] == "E:/同事的" and friend["automation"]["export_vtt"] is True)
check("新的設定（輸出規格、隱私）整個放進來", friend["qt_output_spec"]["quality"] == "high"
      and friend["qt_privacy"] == {"local_only": True, "update_check": False})
check("同事的金鑰不動", friend["transcription"]["api_key"] == "同事的金鑰")
check("回傳改了哪些", {"corrections", "subtitle_style", "automation", "qt_output_spec", "qt_privacy", "branding"} <= set(changed),
      str(changed))
check("品牌套版的檔找不到：講哪個、去哪重選", any("片頭.mp4" in n and "品牌套版" in n for n in notes), str(notes))
again = copy.deepcopy(friend)
changed2, _ = sp.apply(again, parsed, exists=lambda p: True)
check("再匯入一次：沒有東西要改", changed2 == [] and again == friend, str(changed2))
part = copy.deepcopy(config.DEFAULT_CONFIG)
changed3, _ = sp.apply(part, parsed, ["corrections"])
check("只勾詞庫：只改詞庫", changed3 == ["corrections"] and part["subtitle_style"] == config.DEFAULT_CONFIG["subtitle_style"])
wrong = {"sections": {"style": {"subtitle_style": "不是 dict", "active_preset": "預設"}}}
odd = copy.deepcopy(config.DEFAULT_CONFIG)
changed4, notes4 = sp.apply(odd, wrong)
hand = {"sections": {"output": {"automation": {"output_dir": "Z:/別人的", "export_txt": True}}}}
mine2 = copy.deepcopy(config.DEFAULT_CONFIG)
mine2["automation"]["output_dir"] = "D:/我的"
sp.apply(mine2, hand)
check("手寫的設定包帶了輸出資料夾：照樣不動這台的", mine2["automation"]["output_dir"] == "D:/我的"
      and mine2["automation"]["export_txt"] is True)
check("型別不合的略過並講、其他照套", "subtitle_style" not in changed4 and any("subtitle_style" in n for n in notes4)
      and odd["subtitle_style"] == config.DEFAULT_CONFIG["subtitle_style"], f"{changed4} {notes4}")
check("布林跟數字不混（True 不能蓋掉數字）", not sp._same_type(5, True) and sp._same_type(5, 7.5) and sp._same_type(None, 1))

# ----- describe -----
d = sp.describe(parsed)
check("匯入前那幾行：時間、每一組、詞庫條數、不含金鑰", all(w in d for w in ("2026-12-12 09:30", "自動修正詞庫（2 條）",
                                                             "字幕樣式與習慣", "輸出規格", "品牌套版", "隱私設定", "不含任何金鑰")), d)

print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
sys.exit(1 if failures else 0)

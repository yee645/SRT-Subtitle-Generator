# -*- coding: utf-8 -*-
"""
E-23d：設定包帶翻譯術語表（`subtitle/settingspack.py` 的 glossary 組、`gui_qt/settings_pack.py`）。

1. 多一組「翻譯術語表」；術語表空白時這一組沒東西可匯出（available 不含、單勾它會說沒有可以匯出的）。
2. 匯出只帶 translate.glossary：翻譯服務、網址、模型、目標語言、金鑰一律不帶。
3. 讀檔：設定包裡夾帶的其他翻譯欄位（網址、金鑰）略過，只留術語表。
4. 匯入：合併——同一個原文用設定包的譯法，原本的其他行（含註解）照留；翻譯的其他設定不動。
5. describe 寫幾組；匯出視窗的說明講翻譯只帶術語表；匯入後的結果寫「翻譯術語表」。
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import glossary, settingspack as sp  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


TRANSLATE = {"target_language": "ja", "service": "openai", "base_url": "https://example.invalid/v1",
             "model": "x", "api_key": "sk-秘密", "glossary": "鴻海=Foxconn\n台積電=TSMC"}

# ----- 1 -----
check("多一組翻譯術語表", sp.GROUP_NAMES.get("glossary") == "翻譯術語表")
check("術語表空白：沒東西可匯出", "glossary" not in sp.available({"translate": {"target_language": "en"}}))
check("有術語表：可以匯出", "glossary" in sp.available({"translate": TRANSLATE}))
try:
    sp.build({"translate": {"target_language": "en", "glossary": ""}}, ["glossary"])
    check("單勾空白的術語表：說沒有可以匯出的", False)
except sp.PackError:
    check("單勾空白的術語表：說沒有可以匯出的", True)

# ----- 2 -----
pack = sp.build({"translate": TRANSLATE, "corrections": []}, ["glossary"])
part = pack["sections"].get("glossary", {})
check("匯出只帶術語表", part == {"translate": {"glossary": TRANSLATE["glossary"]}}, str(part))
text = sp.dumps(pack)
check("檔裡沒有網址、金鑰、服務", all(w not in text for w in ("example.invalid", "sk-", "openai", "target_language")))
full = sp.build({"translate": TRANSLATE, "corrections": [{"find": "a", "replace": "b"}]})
check("全部匯出時也只帶術語表", full["sections"]["glossary"] == part)

# ----- 3 -----
sneaky = json.loads(text)
sneaky["sections"]["glossary"]["translate"].update({"base_url": "https://evil.invalid", "api_key": "sk-x"})
parsed, _problem = sp.parse(json.dumps(sneaky, ensure_ascii=False))
check("讀檔：夾帶的網址、金鑰略過", parsed["sections"]["glossary"] == part, str(parsed["sections"]))

# ----- 4 -----
mine = {"translate": {"target_language": "en", "service": "local",
                      "glossary": "# 公司\n鴻海=Hon Hai\n聯發科=MediaTek"}}
changed, notes = sp.apply(mine, sneaky)
got = mine["translate"]
entries = dict(glossary.parse(got["glossary"]))
check("改了 translate", changed == ["translate"], str(changed))
check("同一個原文用設定包的譯法", entries.get("鴻海") == "Foxconn", got["glossary"])
check("原本的其他行照留（含註解）", entries.get("聯發科") == "MediaTek" and "# 公司" in got["glossary"])
check("設定包的新詞加進來", entries.get("台積電") == "TSMC")
check("鴻海只剩一組", got["glossary"].count("鴻海") == 1, got["glossary"])
check("翻譯的其他設定不動、沒寫進網址金鑰",
      got["target_language"] == "en" and got["service"] == "local" and set(got) == {"target_language", "service", "glossary"},
      str(got))
again = sp.apply(mine, sneaky)[0]
check("再匯入一次：沒有要改的", again == [], str(again))
empty = {}
sp.apply(empty, pack)
check("原本沒有翻譯設定：只寫術語表", empty == {"translate": {"glossary": TRANSLATE["glossary"]}}, str(empty))

# ----- 5 -----
check("describe 寫幾組", "翻譯術語表（2 組）" in sp.describe(pack), sp.describe(pack))
try:
    import PySide6  # noqa: F401
except ImportError:
    PySide6 = None
if PySide6 is not None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication  # noqa: E402

    from gui_qt import settings_pack as spd  # noqa: E402

    app = QApplication.instance() or QApplication([])
    dlg = spd.SettingsPackDialog({"translate": {"target_language": "en"}, "corrections": []}, "export")
    check("匯出視窗：說明講翻譯只帶術語表", "術語表" in dlg.intro_label.text(), dlg.intro_label.text())
    check("匯出視窗：術語表空白那一組灰掉", not dlg.boxes["glossary"].isEnabled())
    dlg.close()
    cfg = {"translate": {"target_language": "en"}}
    dlg = spd.SettingsPackDialog(cfg, "import", pack=parsed)
    check("匯入視窗：術語表那一組勾著", dlg.boxes["glossary"].isChecked() and dlg.boxes["glossary"].isEnabled())
    result = dlg.run()
    check("匯入後寫「翻譯術語表」", "翻譯術語表" in result, result)
    check("匯入後設定有術語表", "鴻海=Foxconn" in cfg["translate"].get("glossary", ""))
    dlg.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

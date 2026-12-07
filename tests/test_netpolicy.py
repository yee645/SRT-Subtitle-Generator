# -*- coding: utf-8 -*-
"""
剪輯器 E-11h1：連外總開關（`subtitle/netpolicy.py`）。
1. normalize：不是 dict、沒給、型別不對都用預設（只限本機關、查新版開）。
2. blocked_reason：預設全部可以；只限本機開著全部擋、原因講功能名稱與去哪裡關；查新版關掉只擋查新版；
   不認得的功能一律擋（寧可不送）。
3. status_text、提示講到每一個功能與 Whisper 模型下載、一般版不看。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import netpolicy as np_  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


KEYS = [k for k, _l, _s in np_.FEATURES]
# ----- 1 -----
check("預設", np_.normalize(None) == {"local_only": False, "update_check": True})
check("型別不對用預設、數字當真假", np_.normalize({"local_only": "yes", "update_check": 0})
      == {"local_only": False, "update_check": False})
check("settings_of：讀 qt_privacy", np_.settings_of({"qt_privacy": {"local_only": True}})["local_only"]
      and not np_.settings_of(None)["local_only"] and np_.settings_of("壞掉")["update_check"])

# ----- 2 -----
# E-13a3 加了線上免費素材：原本五個一個不少、順序不變，第六個是 freeassets
check("六個連外功能（E-13a3 加線上免費素材）",
      KEYS == ["update", "translate", "lookup", "transcribe_api", "download", "freeassets"])
check("預設：全部可以", all(np_.blocked_reason(k, {}) == "" for k in KEYS))
local = {"qt_privacy": {"local_only": True}}
reasons = {k: np_.blocked_reason(k, local) for k in KEYS}
check("只限本機：全部擋", all(reasons.values()), str(reasons))
check("只限本機：原因講功能名稱、去哪裡關", all(label in reasons[k] and "檔案 → 隱私與連線" in reasons[k]
                                         for k, label, _s in np_.FEATURES))
no_update = {"qt_privacy": {"update_check": False}}
check("查新版關掉：只擋查新版", np_.blocked_reason("update", no_update)
      and all(np_.blocked_reason(k, no_update) == "" for k in KEYS if k != "update"))
check("不認得的功能：一律擋", np_.blocked_reason("upload", {}) != "")
check("local_only()", np_.local_only(local) and not np_.local_only({}))

# ----- 3 -----
check("status_text", "停用" in np_.status_text(local) and "查新版開" in np_.status_text({})
      and "查新版關" in np_.status_text(no_update))
check("提示講到每一個功能", all(label in np_.LOCAL_ONLY_TIP for _k, label, _s in np_.FEATURES))
check("提示照實講 Whisper 模型會下載、一般版不看", "Whisper 模型" in np_.LOCAL_ONLY_TIP and "一般版" in np_.LOCAL_ONLY_TIP)

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

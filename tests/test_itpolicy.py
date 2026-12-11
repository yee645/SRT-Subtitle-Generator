# -*- coding: utf-8 -*-
"""剪輯器 E-16g：IT 放在程式旁的 policy.json（subtitle/itpolicy.py），套在 netpolicy 與 aiassist。"""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import aiassist, itpolicy, netpolicy  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


tmp = tempfile.mkdtemp()


def write(text, name="policy.json"):
    path = os.path.join(tmp, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


# ----- policy_path -----
check("安裝版：.exe 旁邊", itpolicy.policy_path(True, os.path.join(tmp, "app", "SRT.exe"), "/x/main.py")
      == os.path.join(tmp, "app", "policy.json"))
check("原始碼版：main.py 旁邊", itpolicy.policy_path(False, "/usr/bin/python3", os.path.join(tmp, "src", "main.py"))
      == os.path.join(tmp, "src", "policy.json"))

# ----- load／normalize -----
check("沒有政策檔：空的、沒問題（預設行為不變）", itpolicy.load(os.path.join(tmp, "沒有.json")) == ({}, "")
      and itpolicy.load("") == ({}, ""))
pol, problem = itpolicy.load(write(json.dumps({"local_only": True, "update_check": False, "block": ["translate", "lookup"],
                                                "ai_block": ["cloud"]})))
check("讀得到：四個鍵照寫", pol == {"local_only": True, "update_check": False, "block": ["lookup", "translate"],
                                  "ai_block": ["cloud"]} and problem == "", f"{pol} {problem}")
pol, problem = itpolicy.load(write("﻿" + json.dumps({"local_only": False})))
check("有 BOM 也讀得到（記事本存的）", pol == {"local_only": False} and problem == "", f"{pol} {problem}")
pol, problem = itpolicy.load(write("{ 這不是 JSON"))
check("壞掉的檔：照最嚴的辦（只限本機、雲端 AI 停用）、講問題", pol["local_only"] is True and pol["ai_block"] == ["cloud"]
      and "讀不了" in problem and "最嚴" in problem, f"{pol} {problem}")
pol, problem = itpolicy.load(write("[1, 2]"))
check("不是物件：照最嚴的辦", pol["local_only"] is True and "JSON 物件" in problem, problem)
pol, problem = itpolicy.load(write(json.dumps({"local_only": "yes", "update_check": 1, "block": "translate",
                                                "ai_block": [3], "extra": 1})))
check("local_only 寫錯：照最嚴（True）", pol.get("local_only") is True, str(pol))
check("update_check 型別不對：略過（照使用者）", "update_check" not in pol, str(pol))
check("block 不是清單：略過", "block" not in pol, str(pol))
check("ai_block 寫錯：照最嚴（雲端停用）", pol.get("ai_block") == ["cloud"], str(pol))
check("每個問題都講、不認得的鍵也講", all(w in problem for w in ("local_only", "update_check", "block", "ai_block", "extra")),
      problem)

# ----- describe -----
check("沒有政策：空字串", itpolicy.describe({}) == "")
d = itpolicy.describe({"local_only": True, "update_check": False, "block": ["lookup"], "ai_block": ["cloud", "gemini"]})
check("那一句：由管理員設定＋鎖了什麼", d.startswith("由管理員設定：") and all(
    w in d for w in ("只限本機", "啟動時查新版關", "停用 lookup", "所有雲端服務", "gemini")), d)

# ----- netpolicy -----
user = {"qt_privacy": {"local_only": False, "update_check": True}}
netpolicy.set_policy({})
check("沒有政策：照使用者的設定、沒鎖", netpolicy.settings_of(user) == {"local_only": False, "update_check": True}
      and not netpolicy.locked("local_only") and netpolicy.policy_note() == "")
netpolicy.set_policy({"local_only": True}, "")
check("鎖只限本機：使用者沒勾也是只限本機", netpolicy.local_only(user) and netpolicy.locked("local_only")
      and not netpolicy.locked("update_check"))
reason = netpolicy.blocked_reason("translate", user)
check("擋下的原因寫由管理員設定、policy.json（不叫人去取消勾選）", "由管理員設定" in reason and "policy.json" in reason
      and "取消勾選" not in reason, reason)
check("狀態那一句也寫", "由管理員設定" in netpolicy.status_text(user))
check("不改使用者自己的那一份", user["qt_privacy"]["local_only"] is False)
netpolicy.set_policy({"local_only": False, "block": ["freeassets"]}, "「extra」略過")
check("強制可以連外：使用者勾了只限本機也照政策", netpolicy.local_only({"qt_privacy": {"local_only": True}}) is False)
check("block 的功能：照樣擋、寫由管理員設定", "由管理員設定" in netpolicy.blocked_reason("freeassets", user)
      and netpolicy.blocked_reason("translate", user) == "")
check("政策檔有問題：狀態列那一句接上問題", netpolicy.policy_note().endswith("政策檔：「extra」略過"), netpolicy.policy_note())
netpolicy.set_policy({"update_check": False})
check("鎖查新版關：寫由管理員設定", "由管理員設定" in netpolicy.blocked_reason("update", user)
      and netpolicy.locked("update_check"))
netpolicy.set_policy({"block": ["lookup"], "ai_block": ["cloud"]})
check("鍵名以外的不算鎖（block、ai_block 不是開關）", not netpolicy.locked("block") and not netpolicy.locked("ai_block"))

# ----- aiassist -----
cloud = {"qt_ai_assistant": {"mode": "cloud", "provider": "gemini", "cloud_model": "x", "api_keys": {"gemini": "k"}}}
local = {"qt_ai_assistant": {"mode": "local", "local_url": "http://localhost:11434/v1", "local_model": "qwen2.5"}}
netpolicy.set_policy({})
check("沒有政策：雲端 AI 照常", aiassist.blocked_reason("search", cloud) == "", aiassist.blocked_reason("search", cloud))
netpolicy.set_policy({"ai_block": ["cloud"]})
r = aiassist.blocked_reason("search", cloud)
check("ai_block cloud：雲端擋下、寫由管理員設定與服務名稱", "由管理員設定" in r and "Gemini" in r, r)
check("ai_block cloud：本機模型照常", aiassist.blocked_reason("search", local) == "", aiassist.blocked_reason("search", local))
netpolicy.set_policy({"ai_block": ["gemini"]})
check("ai_block 指定服務商：那一家擋下", "Gemini" in aiassist.blocked_reason("search", cloud))
claude = {"qt_ai_assistant": {"mode": "cloud", "provider": "claude", "cloud_model": "x", "api_keys": {"claude": "k"}}}
check("ai_block 指定服務商：別家照常", aiassist.blocked_reason("search", claude) == "")
netpolicy.set_policy({})

print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
sys.exit(1 if failures else 0)

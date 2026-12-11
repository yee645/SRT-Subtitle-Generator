# -*- coding: utf-8 -*-
"""
剪輯器 E-16g：「只限本機」可以由 IT 鎖住（第二次群體試用評估：Joyce 的公司要能強制，不能靠同事自己記得勾）。

程式旁邊（安裝版是 .exe 那個資料夾，原始碼版是 main.py 那個資料夾）放一個 `policy.json` 就強制套用：

    {
      "local_only": true,                 // 強制只限本機（false＝強制可以連外；不寫＝照使用者的設定）
      "update_check": false,              // 強制開／關啟動時查新版
      "block": ["translate", "lookup"],   // 另外停用這幾個連外功能（代號見 netpolicy.FEATURES）
      "ai_block": ["cloud"]               // 停用的 AI 服務：服務商代號（claude、gemini、openai、custom），
                                          // 或 "cloud"＝所有雲端服務（本機的 Ollama、LM Studio 照常）
    }

* `policy_path(frozen, executable, main_file)`：政策檔在哪。
* `load(path)`：讀政策檔 → (政策, 問題)。沒有檔回傳 ({}, "")（預設行為完全不變）。檔案壞了、格式不對：
  **照最嚴的辦**（只限本機），問題寫出來——IT 放了檔就是要鎖，寫錯不能變成全開（寧可不送）。
* `normalize(data)`：整理成 {"local_only": bool|None, "update_check": bool|None, "block": [...], "ai_block": [...]}；
  不認得的鍵、型別不對的值丟掉並記在問題裡。
* `describe(policy)`：介面上那一句「由管理員設定：…」。

零 GUI 依賴、不 import config；套用在 `netpolicy`（連外）與 `aiassist`（AI 服務）。
"""
from __future__ import annotations

import json
import os

FILE_NAME = "policy.json"
KEYS = ("local_only", "update_check", "block", "ai_block")
LOCKED_NOTE = "由管理員設定"
STRICT = {"local_only": True, "update_check": False, "block": [], "ai_block": ["cloud"]}


def policy_path(frozen, executable, main_file):
    """政策檔的位置：安裝版在 .exe 旁邊，原始碼版在 main.py 旁邊。"""
    base = os.path.dirname(os.path.abspath(executable if frozen else main_file))
    return os.path.join(base, FILE_NAME)


def normalize(data):
    """整理政策：回傳 (政策, 問題清單)。空的政策是 {}。"""
    problems = []
    if not isinstance(data, dict):
        return dict(STRICT), ["政策檔的內容要是一個 JSON 物件（{ … }）：先照最嚴的辦（只限本機）"]
    out = {}
    for key, value in data.items():
        if key not in KEYS:
            problems.append(f"不認得的設定「{key}」，略過")
            continue
        if key in ("local_only", "update_check"):
            if isinstance(value, bool):
                out[key] = value
            else:
                problems.append(f"「{key}」要是 true 或 false，略過")
                if key == "local_only":
                    out[key] = True  # 寫錯照最嚴的辦
        else:
            if isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value):
                out[key] = sorted({v.strip() for v in value})
            else:
                problems.append(f"「{key}」要是文字清單（例如 [\"translate\"]），略過")
                if key == "ai_block":
                    out[key] = ["cloud"]
    return out, problems


def load(path):
    """讀政策檔：回傳 (政策, 一句問題)。沒有檔＝({}, "")；讀不了或格式壞了＝照最嚴的辦。"""
    if not path or not os.path.isfile(path):
        return {}, ""
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        return dict(STRICT), f"政策檔 {os.path.basename(path)} 讀不了（{exc}）：先照最嚴的辦（只限本機）"
    policy, problems = normalize(data)
    return policy, "；".join(problems)


def describe(policy):
    """介面上那一句：管理員鎖了哪些。沒有政策是空字串。"""
    if not policy:
        return ""
    parts = []
    if policy.get("local_only") is True:
        parts.append("只限本機")
    elif policy.get("local_only") is False:
        parts.append("可以連外")
    if "update_check" in policy:
        parts.append("啟動時查新版" + ("開" if policy["update_check"] else "關"))
    if policy.get("block"):
        parts.append("停用 " + "、".join(policy["block"]))
    if policy.get("ai_block"):
        parts.append("AI 不能用 " + "、".join("所有雲端服務" if v == "cloud" else v for v in policy["ai_block"]))
    return f"{LOCKED_NOTE}：" + ("，".join(parts) if parts else "（沒有限制）")

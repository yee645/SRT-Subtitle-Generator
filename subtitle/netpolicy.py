# -*- coding: utf-8 -*-
"""
剪輯器 E-11h1：連外的總開關——「只限本機」與「啟動時查新版」。

Joyce：公司內部影片不能上雲，現在翻譯只能送 OpenAI、查新版關不掉。這裡放規則：

- 設定存在 "qt_privacy"：{"local_only": bool（預設關）, "update_check": bool（預設開）}。只有 Qt 版看它
  （一般版 Tk 不管，所以名字帶 qt_，說明也照實寫）。
- 會連外的功能（FEATURES）：查新版、翻譯字幕、即時查譯、OpenAI 轉寫、下載安裝 ffmpeg／OCR 語言包、
  線上免費素材（E-13a3）。
- `blocked_reason(feature, config)`：不能用就回傳一句白話原因（寫在那個視窗上），能用回傳空字串。
  只限本機開著時全部擋；查新版另外看自己的開關。不認得的功能名稱一律擋（寧可漏翻、不可誤送）。

只放資料與純判斷（零 GUI 依賴、不 import config）；勾選在 `gui_qt/editor.py` 的檔案選單，各視窗自己呼叫。
"""

from subtitle import itpolicy

CONFIG_KEY = "qt_privacy"
_POLICY = {}  # E-16g：IT 放在程式旁邊的 policy.json（啟動時由 app 讀進來；整理過的，見 itpolicy）
DEFAULT = {"local_only": False, "update_check": True}

# (代號, 名稱, 會送什麼出去)
FEATURES = (
    ("update", "查新版", "向 GitHub 查最新版本（只送版本查詢，不送任何檔案）"),
    ("translate", "翻譯字幕", "字幕文字送到 OpenAI"),
    ("lookup", "即時查譯", "選取的文字送到 OpenAI"),
    ("transcribe_api", "OpenAI 轉寫", "影片的聲音送到 OpenAI"),
    ("download", "下載安裝", "從網路下載 ffmpeg 或 OCR 語言包"),
    ("freeassets", "線上免費素材", "搜尋的關鍵字送到 Openverse 等素材網站，下載選的素材"),  # E-13a3
)
_LABEL = {key: label for key, label, _s in FEATURES}

MENU_TITLE = "隱私與連線"
LOCAL_ONLY_LABEL = "只限本機（不連外）"
UPDATE_LABEL = "啟動時查新版"
LOCAL_ONLY_TIP = ("<p>開著時，所有會連到網路的功能都停用：" + "、".join(label for _k, label, _s in FEATURES)
                  + "。在這台電腦上做的（Whisper 轉寫、剪輯、輸出）照常。</p>"
                  "<p>注意：Whisper 模型第一次用要下載模型檔（只下載、不送你的影片或聲音）；"
                  "一般版（四頁籤以外的舊版 Tk 介面）不看這個設定。</p>")
UPDATE_TIP = "<p>開程式後到 GitHub 查有沒有新版（只送版本查詢，不送任何檔案）。關掉就不查。</p>"


def normalize(section):
    """整理設定：不是 dict、沒給的用預設；值一律轉成 bool。"""
    section = section if isinstance(section, dict) else {}
    out = dict(DEFAULT)
    for key in DEFAULT:
        if key in section:
            out[key] = bool(section[key]) if isinstance(section[key], (bool, int)) else DEFAULT[key]
    return out


_PROBLEM = ""


def set_policy(policy, problem=""):
    """E-16g：套用 IT 的政策（itpolicy.load 的結果；空的＝沒有政策，跟以前一樣）。problem：政策檔哪裡寫錯。"""
    global _POLICY, _PROBLEM
    _POLICY = dict(policy or {})
    _PROBLEM = str(problem or "")


def policy():
    return dict(_POLICY)


def policy_note():
    """狀態列那一句：管理員鎖了什麼（＋政策檔哪裡寫錯）；沒有政策是空字串。"""
    note = itpolicy.describe(_POLICY)
    return note + (f"。政策檔：{_PROBLEM}" if note and _PROBLEM else "")


def locked(key):
    """這個開關（local_only／update_check）是不是管理員鎖住的（介面要灰掉、寫「由管理員設定」）。"""
    return key in _POLICY and key in DEFAULT


def settings_of(config):
    """從整份設定讀出 qt_privacy（整理過）；管理員鎖住的開關照政策（E-16g）。"""
    out = normalize((config or {}).get(CONFIG_KEY) if isinstance(config, dict) else None)
    for key in DEFAULT:
        if key in _POLICY:
            out[key] = bool(_POLICY[key])
    return out


def local_only(config):
    return settings_of(config)["local_only"]


def blocked_reason(feature, config):
    """這個功能現在能不能連外：不能就回傳原因（一句白話），能就回傳空字串。"""
    s = settings_of(config)
    label = _LABEL.get(feature)
    if label is None:
        return "這個功能不在已知的連外清單裡，先停用（寧可不送）。"
    if feature in (_POLICY.get("block") or ()):
        return f"{itpolicy.LOCKED_NOTE}：「{label}」停用了（程式旁的 {itpolicy.FILE_NAME}）。"
    if s["local_only"]:
        if locked("local_only"):
            return f"{itpolicy.LOCKED_NOTE}只限本機：{label}會連到網路，已停用（程式旁的 {itpolicy.FILE_NAME}）。"
        return (f"「只限本機」開著：{label}會連到網路，已停用。"
                f"要用的話到「檔案 → {MENU_TITLE}」把「{LOCAL_ONLY_LABEL}」取消勾選。")
    if feature == "update" and not s["update_check"]:
        return f"「{UPDATE_LABEL}」已關掉" + (f"（{itpolicy.LOCKED_NOTE}）。" if locked("update_check") else "。")
    return ""


def status_text(config):
    """狀態列與選單用的一句話：現在的連外狀態。"""
    s = settings_of(config)
    if s["local_only"]:
        return "只限本機：會連網路的功能都停用了。" + (f"（{itpolicy.LOCKED_NOTE}）" if locked("local_only") else "")
    return "可以連網路（查新版" + ("開" if s["update_check"] else "關") + "）。"

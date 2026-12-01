# -*- coding: utf-8 -*-
"""
剪輯器 E-11h2：翻譯改用自訂端點（OpenAI 相容的本機或公司內部服務）。

Joyce：內部影片不能上雲，翻譯只能送 OpenAI。這裡放規則：

- 設定存在 "qt_translate_endpoint"：{"enabled": bool, "base_url": "http://localhost:11434/v1",
  "model": "qwen2.5", "api_key": ""}。翻譯字幕、多語字幕包、即時查譯共用。
- `validate`：網址要 http(s)、有主機、不帶帳密；模型名不能空。不合格就不用（照 OpenAI 也不行——
  使用者選了自訂就是不要送 OpenAI，寧可不送）。
- `request_args`：給 translator／quicktranslate 的 endpoint 參數 {"base_url", "model", "api_key"}。
  **自訂服務沒填金鑰就用佔位字串，絕不把 OpenAI 的金鑰送給別的主機。**
- `is_local`：localhost、127.x、::1、0.0.0.0——「只限本機」開著時只放行這些。
- `blocked_reason(feature, config)`：翻譯／即時查譯照自訂端點判斷；其他照 netpolicy。
- `destination`：送出前寫給使用者看的「送去哪」（OpenAI 或「自訂服務 主機名」）。

只放資料與純判斷（零 GUI 依賴、不 import config）；介面在 `gui_qt/translate_dialog.py`。
"""
import ipaddress
from urllib.parse import urlsplit

from subtitle import netpolicy

CONFIG_KEY = "qt_translate_endpoint"
DEFAULT = {"enabled": False, "base_url": "", "model": "", "api_key": ""}
PLACEHOLDER_KEY = "no-key"  # 自訂服務沒填金鑰時送這個（OpenAI SDK 一定要有字串）
FEATURES = ("translate", "lookup")
EXAMPLE_URL = "http://localhost:11434/v1"


def normalize(section):
    section = section if isinstance(section, dict) else {}
    out = dict(DEFAULT)
    out["enabled"] = bool(section.get("enabled")) if isinstance(section.get("enabled"), (bool, int)) else False
    for key in ("base_url", "model", "api_key"):
        value = section.get(key)
        out[key] = value.strip() if isinstance(value, str) else ""
    return out


def settings_of(config):
    return normalize((config or {}).get(CONFIG_KEY) if isinstance(config, dict) else None)


def host_of(base_url):
    try:
        return (urlsplit(str(base_url or "").strip()).hostname or "").lower()
    except ValueError:
        return ""


def validate(section):
    """自訂端點的設定有沒有問題：有就回傳一句白話，沒有回傳空字串。"""
    s = normalize(section)
    url = s["base_url"]
    if not url:
        return f"還沒填服務網址（例如 {EXAMPLE_URL}）。"
    try:
        parts = urlsplit(url)
        port_ok = parts.port is None or 0 < parts.port < 65536
    except ValueError:
        return "服務網址看不懂，請照 http://主機:埠/v1 的樣子填。"
    if parts.scheme not in ("http", "https") or not parts.hostname or not port_ok:
        return "服務網址要用 http:// 或 https:// 開頭，例如 " + EXAMPLE_URL + "。"
    if parts.username or parts.password:
        return "服務網址裡不要放帳號密碼（金鑰另外填）。"
    if not s["model"]:
        return "還沒填模型名稱（照那個服務的說明，例如 qwen2.5）。"
    return ""


def is_local(base_url):
    """是不是這台電腦自己（localhost、127.x、::1、0.0.0.0）。"""
    host = host_of(base_url)
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_unspecified


def in_use(config):
    """有沒有勾「改用自訂服務」（勾了就一律走它，設定不對就不送）。"""
    return settings_of(config)["enabled"]


def request_args(config):
    """給翻譯函式的 endpoint 參數；沒勾自訂回傳 None（照舊送 OpenAI）。設定不對也回傳 None——呼叫端先看 blocked_reason。"""
    s = settings_of(config)
    if not s["enabled"] or validate(s):
        return None
    return {"base_url": s["base_url"], "model": s["model"], "api_key": s["api_key"] or PLACEHOLDER_KEY}


def destination(config):
    """送出前寫給使用者看的去處。"""
    s = settings_of(config)
    if not s["enabled"]:
        return "OpenAI"
    return f"自訂服務 {host_of(s['base_url']) or '（還沒填網址）'}" + ("（這台電腦）" if is_local(s["base_url"]) else "")


def needs_openai_key(config):
    """要不要 OpenAI 金鑰（用自訂服務就不用）。"""
    return not settings_of(config)["enabled"]


def blocked_reason(feature, config):
    """翻譯／即時查譯能不能送：自訂服務設定不對、或只限本機但服務不在這台電腦，就回傳原因。其他功能照 netpolicy。"""
    if feature not in FEATURES or not in_use(config):
        return netpolicy.blocked_reason(feature, config)
    problem = validate(settings_of(config))
    if problem:
        return "自訂翻譯服務的設定還不完整：" + problem
    if netpolicy.local_only(config) and not is_local(settings_of(config)["base_url"]):
        return (f"「只限本機」開著：自訂翻譯服務 {host_of(settings_of(config)['base_url'])} 不在這台電腦上，已停用。"
                "只有 localhost／127.0.0.1 的服務可以用。")
    return ""

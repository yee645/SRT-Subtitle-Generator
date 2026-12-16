# -*- coding: utf-8 -*-
"""
AI 助手設定（剪輯器 E-14a）：全程式共用、使用者自己決定要不要用、用哪一種。

三種模式：
- **不使用**（預設）：所有 AI 功能藏起來，程式照常能用。
- **本機開源模型**：Ollama、LM Studio、llama.cpp 這類 OpenAI 相容的本機服務；資料不離開電腦。
- **雲端服務**（使用者自己的金鑰）：Claude（Anthropic 官方 Python SDK 的原生 Messages API，不走 OpenAI 相容轉接）、
  Gemini（Google 官方的 OpenAI 相容端點）、OpenAI、其他 OpenAI 相容服務（填網址）。

設定存在 "qt_ai_assistant"（下面的 DEFAULT）。每個 AI 功能各自可以關；「只限本機」（netpolicy）開著時只能用本機模型。
送出前寫明會送什麼、送去哪（`destination`）。〔測試連線〕送 TEST_PROMPT 這句固定的話，不送任何使用者資料。

這裡放設定格式、驗證、各功能能不能送、兩種請求的組法與回覆的讀法；真的連線用 `make_client`（用到才載入 SDK），
測試換成假的。零 GUI 依賴、不 import config。
"""
import copy
from urllib.parse import urlsplit

from subtitle import endpoint, netpolicy

CONFIG_KEY = "qt_ai_assistant"
MODES = (("off", "不使用"), ("local", "本機開源模型"), ("cloud", "雲端服務"))
MODE_NAMES = dict(MODES)
# 雲端服務商：(代號, 名稱, 請求種類, 預設網址〔一律寫明：不讓 SDK 照環境變數改送別處〕, 建議模型〔其他家的模型名稱變得快，用〔列出模型〕查〕)
PROVIDERS = (
    ("claude", "Claude（Anthropic）", "anthropic", "https://api.anthropic.com", ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5")),
    ("gemini", "Gemini（Google）", "openai", "https://generativelanguage.googleapis.com/v1beta/openai/", ()),
    ("openai", "OpenAI", "openai", "https://api.openai.com/v1", ()),
    ("custom", "其他 OpenAI 相容服務（填網址）", "openai", "", ()),
)
PROVIDER = {code: {"name": name, "kind": kind, "url": url, "models": models}
            for code, name, kind, url, models in PROVIDERS}
# 本機服務（都是 OpenAI 相容）：(代號, 名稱, 預設網址)
LOCAL_PRESETS = (("ollama", "Ollama", "http://localhost:11434/v1"), ("lmstudio", "LM Studio", "http://localhost:1234/v1"),
                 ("llamacpp", "llama.cpp", "http://localhost:8080/v1"))
LOCAL_SUGGESTIONS = ("qwen2.5", "llama3.1", "gemma2")
# AI 功能（每個各自可以關）：(代號, 名稱, 會送出什麼)
FEATURES = (
    ("search", "AI 找素材", "你打的那句話、素材的名稱與標籤"),
    ("tags", "自動標籤建議", "素材的檔名、資料夾名稱、長度"),
    ("subtitle", "字幕輔助", "字幕文字"),
    ("edit", "剪輯建議", "字幕文字與時間"),
)
FEATURE_NAMES = {code: name for code, name, _s in FEATURES}
DEFAULT = {"mode": "off", "local_preset": "ollama", "local_url": LOCAL_PRESETS[0][2], "local_model": "",
           "provider": "claude", "cloud_url": "", "cloud_model": "", "api_keys": {},
           "features": {code: True for code, _n, _s in FEATURES}}
TEST_PROMPT = "請只回答「好」這一個字。"
TEST_SYSTEM = "這是連線測試。"
MAX_TOKENS = 1024
PLACEHOLDER_KEY = endpoint.PLACEHOLDER_KEY  # 本機服務不需要金鑰，SDK 一定要有字串


class AIError(Exception):
    """連不上、金鑰不對、回覆讀不出來；訊息是給使用者看的白話。"""


# ---- 設定 -----------------------------------------------------------------------------------------

def _text(value):
    return value.strip() if isinstance(value, str) else ""


def normalize(section):
    """補齊欄位、型別不對的換成預設（讀進來的設定可能是舊的或手改過）。"""
    section = section if isinstance(section, dict) else {}
    out = copy.deepcopy(DEFAULT)
    mode = section.get("mode")
    out["mode"] = mode if mode in MODE_NAMES else "off"
    preset = section.get("local_preset")
    out["local_preset"] = preset if preset in {c for c, _n, _u in LOCAL_PRESETS} or preset == "custom" else "ollama"
    provider = section.get("provider")
    out["provider"] = provider if provider in PROVIDER else "claude"
    for key in ("local_url", "local_model", "cloud_url", "cloud_model"):
        if key in section:
            out[key] = _text(section.get(key))
    if not out["local_url"]:
        out["local_url"] = DEFAULT["local_url"]
    keys = section.get("api_keys")
    if isinstance(keys, dict):
        out["api_keys"] = {code: _text(v) for code, v in keys.items() if code in PROVIDER and _text(v)}
    features = section.get("features")
    if isinstance(features, dict):
        for code in out["features"]:
            if isinstance(features.get(code), bool):
                out["features"][code] = features[code]
    return out


def settings_of(config):
    return normalize((config or {}).get(CONFIG_KEY))


def base_url(section):
    """這個設定實際要連的網址：本機用 local_url；雲端官方服務一律用官方網址（設定檔被改過也一樣），只有自訂服務用 cloud_url。"""
    if section["mode"] == "local":
        return section["local_url"]
    if section["mode"] == "cloud":
        info = PROVIDER[section["provider"]]
        return info["url"] or section["cloud_url"]
    return ""


def _url_problem(url, what):
    try:
        parts = urlsplit(url)
    except ValueError:
        return f"{what}的網址不對"
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return f"{what}的網址要是 http:// 或 https:// 開頭"
    if parts.username or parts.password:
        return f"{what}的網址不要帶帳號密碼"
    return ""


def validate(section):
    """回傳不合格的原因（給使用者看）；合格回傳 ""。不使用＝合格。"""
    mode = section["mode"]
    if mode == "off":
        return ""
    if mode == "local":
        problem = _url_problem(section["local_url"], "本機服務")
        if problem:
            return problem
        if not endpoint.is_local(section["local_url"]):
            return "本機服務的網址要是這台電腦（localhost、127.0.0.1）"
        if not section["local_model"]:
            return "還沒選本機模型：按〔偵測本機服務〕列出已經裝好的模型"
        return ""
    info = PROVIDER[section["provider"]]
    url = base_url(section)
    if url:
        problem = _url_problem(url, info["name"])
        if problem:
            return problem
        if urlsplit(url).scheme != "https" and not endpoint.is_local(url):
            return f"{info['name']}的網址要用 https（金鑰不能明碼送出去）"
    else:
        return "其他 OpenAI 相容服務要填網址"
    if not section["api_keys"].get(section["provider"]):
        return f"還沒填 {info['name']} 的金鑰"
    if not section["cloud_model"]:
        return "還沒選模型：按〔列出模型〕向服務商查，或直接打模型名稱"
    return ""


def connection(section):
    """
    要怎麼連：{"kind": "anthropic"|"openai", "base_url", "model", "api_key", "local": bool, "provider"}；
    不使用或不合格回傳 None。**金鑰只給它自己的服務商**（換服務商不會把別家的金鑰送出去）。
    """
    if section["mode"] == "off" or validate(section):
        return None
    if section["mode"] == "local":
        return {"kind": "openai", "base_url": section["local_url"], "model": section["local_model"],
                "api_key": PLACEHOLDER_KEY, "local": True, "provider": "local"}
    code = section["provider"]
    url = base_url(section)
    return {"kind": PROVIDER[code]["kind"], "base_url": url, "model": section["cloud_model"],
            "api_key": section["api_keys"][code], "local": bool(url) and endpoint.is_local(url), "provider": code}


def destination(section):
    """送出前給使用者看的「送去哪」。"""
    if section["mode"] == "local":
        return f"本機服務 {endpoint.host_of(section['local_url'])}（資料不離開這台電腦）"
    if section["mode"] == "cloud":
        info = PROVIDER[section["provider"]]
        url = base_url(section)
        return f"{info['name']} 的伺服器 {endpoint.host_of(url)}"
    return ""


def status_text(section):
    """存好設定後狀態列那一句。"""
    if section["mode"] == "off":
        return "AI 助手：不使用"
    problem = validate(section)
    model = section["local_model"] if section["mode"] == "local" else section["cloud_model"]
    where = destination(section)
    if problem:
        return f"AI 助手：{MODE_NAMES[section['mode']]}，還不能用——{problem}"
    return f"AI 助手：{where}，模型 {model}"


def enabled(config):
    """有開 AI 助手而且設定合格（介面據此決定 AI 功能要不要出現）。"""
    return connection(settings_of(config)) is not None


def blocked_reason(feature, config):
    """這個 AI 功能現在能不能送；能送回傳 ""，不能回傳原因。"""
    section = settings_of(config)
    if section["mode"] == "off":
        return "AI 助手沒開（檔案 → AI 助手設定）"
    if feature in section["features"] and not section["features"][feature]:
        return f"「{FEATURE_NAMES[feature]}」在 AI 助手設定裡關掉了"
    problem = validate(section)
    if problem:
        return problem
    conn = connection(section)
    if netpolicy.local_only(config) and not conn["local"]:
        return "「只限本機」開著：只能用本機模型（檔案 → 隱私與連線）"
    block = netpolicy.policy().get("ai_block") or ()  # E-16g：管理員停用的 AI 服務
    if ("cloud" in block and not conn["local"]) or conn["provider"] in block:
        name = PROVIDER.get(conn["provider"], {}).get("name", conn["provider"])
        return f"由管理員設定：不能用「{name}」（程式旁的 policy.json）；本機模型照常"
    return ""


def fixable_in_settings(feature, config):
    """
    E-24a：現在不能送的原因是不是 AI 助手設定改得了的（沒開、那項功能關掉、設定不完整）。
    「只限本機」、管理員停用、或其實可以送：False。
    """
    section = settings_of(config)
    if section["mode"] == "off":
        return True
    if feature in section["features"] and not section["features"][feature]:
        return True
    return bool(validate(section))


def privacy_note(feature, section):
    """送出前寫明：會送什麼、送去哪。"""
    what = {code: sent for code, _n, sent in FEATURES}.get(feature, "文字")
    return f"會把{what}送到{destination(section)}；不送影音檔本身。"


# ---- 請求與回覆 -----------------------------------------------------------------------------------

def build_request(conn, system, user, max_tokens=MAX_TOKENS):
    """
    組一次請求的參數（給 SDK 的 create）。Claude 走原生 Messages API：system 是頂層欄位、messages 只有使用者那句；
    OpenAI 相容的服務：system 放在 messages 第一筆。回傳 dict（不含連線用的金鑰與網址）。
    """
    if conn["kind"] == "anthropic":
        return {"model": conn["model"], "max_tokens": int(max_tokens), "system": system,
                "messages": [{"role": "user", "content": user}]}
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]
    return {"model": conn["model"], "max_tokens": int(max_tokens), "messages": messages}


def _get(obj, name, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def read_reply(conn, response):
    """回覆 → 文字。Claude：串起 text 區塊（拒答講一聲）；OpenAI 相容：第一個選項的內容。讀不出來拋 AIError。"""
    if conn["kind"] == "anthropic":
        if _get(response, "stop_reason") == "refusal":
            raise AIError("Claude 沒有回答這個請求（拒答）")
        texts = [_get(block, "text", "") for block in _get(response, "content", None) or ()
                 if _get(block, "type") == "text"]
        text = "".join(t for t in texts if isinstance(t, str))
    else:
        choices = _get(response, "choices", None) or []
        message = _get(choices[0], "message", None) if choices else None
        text = _get(message, "content", "") if message is not None else ""
        text = text if isinstance(text, str) else ""
    if not text.strip():
        raise AIError("服務有回應，但沒有文字內容")
    return text.strip()


def read_models(page):
    """列出模型的回應 → 模型代號清單（照原本順序、去重）。兩種 SDK 的 list 都是一頁一頁的物件，裡面有 data 或可以迭代。"""
    items = _get(page, "data", None)
    if items is None:
        try:
            items = list(page)
        except TypeError:
            items = []
    out = []
    for item in items:
        model_id = _get(item, "id", "")
        if isinstance(model_id, str) and model_id and model_id not in out:
            out.append(model_id)
    return out


def make_client(conn, timeout=60.0):
    """真的連線用的 SDK 物件（用到才載入）。Claude：anthropic.Anthropic；其他：openai.OpenAI。"""
    try:
        if conn["kind"] == "anthropic":
            import anthropic  # noqa: PLC0415
            # 網址一律明寫：環境變數 ANTHROPIC_BASE_URL 不能把資料改送到別處（送出前寫給使用者看的是這個網址）
            return anthropic.Anthropic(api_key=conn["api_key"], base_url=conn["base_url"], timeout=timeout,
                                       max_retries=1)
        from openai import OpenAI  # noqa: PLC0415
        return OpenAI(api_key=conn["api_key"], base_url=conn["base_url"], timeout=timeout, max_retries=1)
    except ImportError as exc:
        package = "anthropic" if conn["kind"] == "anthropic" else "openai"
        raise AIError(f"缺少 {package} 套件（{exc}）") from None


def explain(exc):
    """SDK 拋的錯 → 白話（照類別名稱判斷，不用 import SDK）。"""
    if isinstance(exc, AIError):
        return str(exc)
    names = {cls.__name__ for cls in type(exc).__mro__}
    status = getattr(exc, "status_code", None)
    if "AuthenticationError" in names or status == 401:
        return "金鑰不對或沒有權限（401）"
    if "PermissionDeniedError" in names or status == 403:
        return "這把金鑰沒有權限用這個服務或模型（403）"
    if "NotFoundError" in names or status == 404:
        return "找不到這個模型或網址（404）：檢查模型名稱與網址"
    if "RateLimitError" in names or status == 429:
        return "用量超過限制（429），等一下再試"
    if "APITimeoutError" in names:
        return "等太久沒有回應（逾時）"
    if "APIConnectionError" in names:
        return "連不上服務：本機服務有沒有開、網址對不對、網路通不通"
    if isinstance(status, int) and status >= 500:
        return f"服務那邊出錯（{status}），等一下再試"
    return f"{type(exc).__name__}：{exc}"


def ask(conn, system, user, max_tokens=MAX_TOKENS, client_factory=make_client):
    """送一次、拿回文字。錯誤一律換成 AIError（白話）。"""
    try:
        client = client_factory(conn)
        if conn["kind"] == "anthropic":
            response = client.messages.create(**build_request(conn, system, user, max_tokens))
        else:
            response = client.chat.completions.create(**build_request(conn, system, user, max_tokens))
        return read_reply(conn, response)
    except Exception as exc:  # noqa: BLE001 — SDK 的錯誤種類很多，一律講白話
        raise AIError(explain(exc)) from None


def list_models(conn, client_factory=make_client):
    """向服務查可用的模型（不用先選模型）。回傳代號清單。"""
    try:
        return read_models(client_factory(conn).models.list())
    except Exception as exc:  # noqa: BLE001
        raise AIError(explain(exc)) from None


def test_connection(conn, client_factory=make_client):
    """〔測試連線〕：送 TEST_PROMPT（固定的一句，不含使用者資料）。回傳服務的回覆。"""
    return ask(conn, TEST_SYSTEM, TEST_PROMPT, max_tokens=64, client_factory=client_factory)


def lister_connection(section):
    """〔列出模型〕〔偵測本機服務〕用的連線：還沒選模型也可以查（其他欄位要合格）。不能查回傳 (None, 原因)。"""
    probe = copy.deepcopy(section)
    if probe["mode"] == "local":
        probe["local_model"] = probe["local_model"] or "?"
    elif probe["mode"] == "cloud":
        probe["cloud_model"] = probe["cloud_model"] or "?"
    else:
        return None, "先選本機或雲端"
    problem = validate(probe)
    if problem:
        return None, problem
    return connection(probe), ""

# -*- coding: utf-8 -*-
"""
剪輯器 E-11h2：翻譯改用自訂端點（`subtitle/endpoint.py`）＋翻譯函式帶 endpoint。
1. validate：空網址、不是 http(s)、沒主機、帶帳密、埠號錯、沒模型都講原因；合格回傳空字串。
2. is_local：localhost、127.x、::1、0.0.0.0 是；公司內部主機、看起來像 localhost 的別的網域不是。
3. request_args：沒勾回傳 None；設定不對 None；沒填金鑰用佔位字串（**不帶 OpenAI 金鑰**）。
4. blocked_reason：沒勾照 netpolicy；勾了設定不對擋；只限本機＋遠端擋、＋本機放行；其他功能照 netpolicy。
5. 翻譯函式（假的 openai 模組）：沒給 endpoint 照舊 OpenAI＋gpt-4o-mini、用 OpenAI 金鑰；給了送那個網址、
   用它的模型與金鑰、不用 OpenAI 金鑰；沒有 OpenAI 金鑰也能翻；translate_cues、多語字幕包都帶過去；即時查譯（OpenAI）照舊。
6. errors：自訂服務失敗有自己的白話說明；OpenAI 的照舊。
"""
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

calls = []


class _Resp:
    def __init__(self, content):
        self.choices = [types.SimpleNamespace(message=types.SimpleNamespace(content=content))]


class FakeOpenAI:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        outer = self

        class _Completions:
            def create(self, model, messages):
                calls.append({"client": dict(outer.kwargs), "model": model})
                user = messages[-1]["content"]
                if user.startswith("["):
                    import json
                    return _Resp(json.dumps([f"T:{t}" for t in json.loads(user)], ensure_ascii=False))
                return _Resp('{"translation": "譯文", "terms": []}')

        self.chat = types.SimpleNamespace(completions=_Completions())


sys.modules["openai"] = types.SimpleNamespace(OpenAI=FakeOpenAI)

from subtitle import endpoint as ep  # noqa: E402
from subtitle import errors, multilang, quicktranslate, translator  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def cfg(**kw):
    section = {"enabled": True, "base_url": "http://localhost:11434/v1", "model": "qwen2.5", "api_key": ""}
    section.update(kw)
    return {ep.CONFIG_KEY: section}


# ----- 1 -----
good = cfg()[ep.CONFIG_KEY]
check("合格：空字串", ep.validate(good) == "")
bad = {"空網址": {"base_url": ""}, "ftp": {"base_url": "ftp://x/v1"}, "沒主機": {"base_url": "http:///v1"},
       "帶帳密": {"base_url": "http://u:p@host/v1"}, "埠號錯": {"base_url": "http://host:99999/v1"},
       "沒模型": {"model": " "}}
for name, change in bad.items():
    check(f"不合格：{name}", ep.validate(dict(good, **change)) != "", ep.validate(dict(good, **change)))
check("normalize：型別不對用預設、去空白", ep.normalize({"enabled": "yes", "base_url": " http://a/v1 ", "model": 3})
      == {"enabled": False, "base_url": "http://a/v1", "model": "", "api_key": ""})

# ----- 2 -----
for url in ("http://localhost:1234/v1", "http://127.0.0.1:8000/v1", "http://[::1]:8080/v1", "http://0.0.0.0/v1",
            "http://api.localhost/v1"):
    check(f"本機：{url}", ep.is_local(url))
for url in ("http://llm.corp.local/v1", "http://192.168.1.5/v1", "https://api.openai.com/v1",
            "http://localhost.evil.com/v1", "http://127.0.0.1.evil.com/v1"):
    check(f"不是本機：{url}", not ep.is_local(url))

# ----- 3 -----
check("沒勾：None", ep.request_args({}) is None and ep.request_args(cfg(enabled=False)) is None)
check("設定不對：None", ep.request_args(cfg(model="")) is None)
args = ep.request_args(cfg())
check("沒填金鑰：佔位字串", args == {"base_url": "http://localhost:11434/v1", "model": "qwen2.5",
                              "api_key": ep.PLACEHOLDER_KEY}, str(args))
check("有填金鑰：用它的", ep.request_args(cfg(api_key="corp-key"))["api_key"] == "corp-key")
full = dict(cfg(), transcription={"api_key": "sk-openai-secret"})
check("不帶 OpenAI 金鑰", "sk-openai-secret" not in str(ep.request_args(full)))
check("destination", ep.destination({}) == "OpenAI" and "localhost" in ep.destination(cfg())
      and "這台電腦" in ep.destination(cfg()) and "llm.corp" in ep.destination(cfg(base_url="http://llm.corp/v1")))
check("needs_openai_key", ep.needs_openai_key({}) and not ep.needs_openai_key(cfg()))

# ----- 4 -----
local_only = {"qt_privacy": {"local_only": True}}
check("沒勾：照 netpolicy（預設可以、只限本機擋）", ep.blocked_reason("translate", {}) == ""
      and "只限本機" in ep.blocked_reason("translate", local_only))
check("勾了設定不對：擋、講哪裡不完整", "模型" in ep.blocked_reason("translate", cfg(model="")))
check("只限本機＋遠端服務：擋", "不在這台電腦" in ep.blocked_reason("lookup", dict(cfg(base_url="http://llm.corp/v1"),
                                                                       **local_only)))
check("只限本機＋本機服務：放行（翻譯、即時查譯）", ep.blocked_reason("translate", dict(cfg(), **local_only)) == ""
      and ep.blocked_reason("lookup", dict(cfg(), **local_only)) == "")
check("只限本機＋本機服務：其他功能照樣擋", ep.blocked_reason("update", dict(cfg(), **local_only)) != ""
      and ep.blocked_reason("transcribe_api", dict(cfg(), **local_only)) != "")

# ----- 5 -----
calls.clear()
out = translator.translate_texts(["一", "二"], "en", "sk-openai")
check("沒給 endpoint：照舊 OpenAI、gpt-4o-mini、OpenAI 金鑰", out == ["T:一", "T:二"]
      and calls[-1] == {"client": {"api_key": "sk-openai"}, "model": "gpt-4o-mini"}, str(calls))
calls.clear()
out = translator.translate_texts(["一"], "en", "sk-openai", endpoint=ep.request_args(cfg()))
check("給了：送那個網址、它的模型、不用 OpenAI 金鑰", out == ["T:一"] and calls[-1] == {
    "client": {"api_key": ep.PLACEHOLDER_KEY, "base_url": "http://localhost:11434/v1"}, "model": "qwen2.5"},
    str(calls))
calls.clear()
check("沒有 OpenAI 金鑰也能翻", translator.translate_texts(["一"], "en", "", endpoint=ep.request_args(cfg()))
      == ["T:一"])
try:
    translator.translate_texts(["一"], "en", "")
    no_key = False
except RuntimeError as exc:
    no_key = "金鑰" in str(exc)
check("沒給 endpoint、沒金鑰：照舊報錯", no_key)
calls.clear()
new = translator.translate_cues([{"start": 0, "end": 1, "text": "你好"}],
                                {"target_language": "en", "mode": "bilingual", "batch_size": 30}, "",
                                endpoint=ep.request_args(cfg()))
check("translate_cues 帶過去", new[0]["text"] == "你好\nT:你好" and calls[-1]["model"] == "qwen2.5")
calls.clear()
tmp = tempfile.mkdtemp()
res = multilang.write_language_pack([{"start": 0, "end": 1, "text": "你好"}], ["en", "ja"], "",
                                    os.path.join(tmp, "v.mp4"), tmp, endpoint=ep.request_args(cfg()))
check("多語字幕包帶過去（每個語言）", sorted(res["paths"]) == ["en", "ja"] and len(calls) == 2
      and all(c["client"].get("base_url") == "http://localhost:11434/v1" for c in calls), str(res) + str(calls))
calls.clear()
snip = quicktranslate.translate_snippet("Hello there friend", "sk-openai")
check("即時查譯（OpenAI）照舊：沒有 base_url、gpt-4o-mini", snip["translation"] == "譯文"
      and calls[-1] == {"client": {"api_key": "sk-openai"}, "model": "gpt-4o-mini"}, str(calls))

# ----- 6 -----
e1 = errors.describe_exception(RuntimeError("呼叫 自訂翻譯服務 API 失敗：connection refused"))
e2 = errors.describe_exception(RuntimeError("呼叫 OpenAI API 失敗：401"))
check("errors：自訂服務有自己的說明", "自訂翻譯服務" in str(e1) and "OpenAI" not in getattr(e1, "title", str(e1)), str(e1))
check("errors：OpenAI 的照舊", "OpenAI API 呼叫失敗" in str(e2), str(e2))

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

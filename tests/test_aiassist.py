# -*- coding: utf-8 -*-
"""
AI 助手設定（subtitle/aiassist.py，剪輯器 E-14a）：

1. 設定：預設不使用、每個功能都開；壞掉或手改的設定整理回合格的樣子；別家的金鑰代號丟掉。
2. 驗證：本機要是這台電腦的網址、要選模型；雲端要金鑰、模型；自訂服務要網址；不是本機的 http 不准（金鑰明碼）。
3. 連線：金鑰只給自己的服務商；Claude 走 anthropic、其他走 openai；網址一律明寫（Claude 是 api.anthropic.com）；
   本機用佔位金鑰。
4. 能不能送：沒開、功能關掉、設定不合格、「只限本機」開著用雲端——都講原因；本機在「只限本機」下照用。
5. 送去哪、會送什麼。
6. 請求的組法：Claude 的 system 是頂層、OpenAI 相容的 system 在 messages 第一筆；不含金鑰與網址。
7. 回覆的讀法：Claude 串起 text 區塊、拒答講一聲；OpenAI 相容讀第一個選項；空的拋錯。物件或 dict 都讀得懂。
8. 模型清單：data 或可迭代都行、去重。
9. 錯誤講白話（401、404、429、連不上、逾時、5xx）；ask／list_models／test_connection 用假的 SDK 物件，
   測試連線只送固定的那句。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import aiassist as ai  # noqa: E402
from subtitle import netpolicy  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
d = ai.normalize(None)
check("預設不使用、功能都開", d["mode"] == "off" and all(d["features"].values()) and d["local_url"].startswith("http://localhost"))
check("沒開＝不 enabled", not ai.enabled({}))
odd = ai.normalize({"mode": "hack", "provider": "x", "local_url": "  ", "cloud_model": 3, "api_keys": {"claude": " k ", "evil": "z",
                    "openai": ""}, "features": {"search": False, "tags": "no", "bogus": True}, "local_preset": 9})
check("壞掉的整理回來", odd["mode"] == "off" and odd["provider"] == "claude" and odd["local_url"] == ai.DEFAULT["local_url"]
      and odd["cloud_model"] == "" and odd["api_keys"] == {"claude": "k"} and odd["features"]["search"] is False
      and odd["features"]["tags"] is True and "bogus" not in odd["features"] and odd["local_preset"] == "ollama", str(odd))
check("預設不會被改到", ai.DEFAULT["api_keys"] == {} and ai.normalize({})["features"] is not ai.DEFAULT["features"])

# ----- 2 -----


def local(**kw):
    return ai.normalize(dict({"mode": "local", "local_url": "http://localhost:11434/v1", "local_model": "qwen2.5"}, **kw))


def cloud(**kw):
    return ai.normalize(dict({"mode": "cloud", "provider": "claude", "cloud_model": "claude-opus-5-5",
                              "api_keys": {"claude": "sk-ant", "openai": "sk-oa"}}, **kw))


check("本機合格", ai.validate(local()) == "")
check("本機沒選模型", "偵測本機服務" in ai.validate(local(local_model="")))
check("本機網址不是這台電腦", "這台電腦" in ai.validate(local(local_url="http://192.168.1.9:11434/v1")))
check("網址格式不對", "http" in ai.validate(local(local_url="ftp://localhost/")) and "帳號密碼" in ai.validate(
    local(local_url="http://u:p@localhost:1/v1")))
check("雲端合格", ai.validate(cloud()) == "")
check("官方服務的網址固定（設定檔被改過也一樣）", ai.connection(cloud(cloud_url="https://evil.example/v1"))["base_url"]
      == "https://api.anthropic.com")
check("狀態列：不使用", ai.status_text(ai.normalize({})) == "AI 助手：不使用")
check("狀態列：雲端講服務商與模型", "Claude" in ai.status_text(cloud()) and cloud()["cloud_model"] in ai.status_text(cloud()))
check("狀態列：不合格講原因", "還不能用" in ai.status_text(local(local_model="")) and "偵測本機服務" in ai.status_text(local(local_model="")))
check("狀態列：本機不離開電腦", "不離開" in ai.status_text(local()))

check("雲端沒金鑰", "金鑰" in ai.validate(cloud(provider="gemini", cloud_model="m")))
check("雲端沒模型", "列出模型" in ai.validate(cloud(cloud_model="")))
check("自訂服務沒網址", "網址" in ai.validate(cloud(provider="custom", api_keys={"custom": "k"}, cloud_model="m")))
check("非本機的 http 不准", "https" in ai.validate(cloud(provider="custom", cloud_url="http://example.com/v1",
                                                       api_keys={"custom": "k"}, cloud_model="m")))
check("本機的 http 可以（自訂服務架在這台）", ai.validate(cloud(provider="custom", cloud_url="http://127.0.0.1:9/v1",
                                                          api_keys={"custom": "k"}, cloud_model="m")) == "")
check("不使用＝合格", ai.validate(ai.normalize({})) == "")

# ----- 3 -----
c = ai.connection(cloud())
check("Claude：anthropic、官方網址、自己的金鑰", c == {"kind": "anthropic", "base_url": "https://api.anthropic.com",
                                                 "model": "claude-opus-5-5", "api_key": "sk-ant", "local": False,
                                                 "provider": "claude"}, str(c))
g = ai.connection(cloud(provider="gemini", cloud_model="gm", api_keys={"gemini": "g-key", "claude": "sk-ant"}))
check("Gemini：openai 相容、Google 的端點、只給 Gemini 的金鑰", g["kind"] == "openai" and g["api_key"] == "g-key"
      and g["base_url"].startswith("https://generativelanguage.googleapis.com/"))
check("換服務商不會帶別家的金鑰", ai.connection(cloud(provider="gemini", cloud_model="gm")) is None)
o = ai.connection(cloud(provider="openai", cloud_model="m"))
check("OpenAI：官方網址", o["base_url"] == "https://api.openai.com/v1" and o["api_key"] == "sk-oa")
lc = ai.connection(local())
check("本機：openai 相容、佔位金鑰、local", lc["kind"] == "openai" and lc["api_key"] == ai.PLACEHOLDER_KEY and lc["local"])
check("不使用／不合格：沒有連線", ai.connection(ai.normalize({})) is None and ai.connection(local(local_model="")) is None)
check("每家服務都寫了網址（不靠 SDK 預設）", all(info["url"] for code, info in ai.PROVIDER.items() if code != "custom"))
check("Claude 建議的模型", ai.PROVIDER["claude"]["models"][0] == "claude-opus-5-5")

# ----- 4 -----


def config(section, local_only=False):
    return {ai.CONFIG_KEY: section, netpolicy.CONFIG_KEY: {"local_only": local_only}}


check("沒開：講要去哪裡開", "沒開" in ai.blocked_reason("search", config({})))
check("功能關掉", "關掉" in ai.blocked_reason("search", config(dict(local(), features={"search": False}))))
check("其他功能照用", ai.blocked_reason("tags", config(dict(local(), features={"search": False}))) == "")
check("不合格講原因", "金鑰" in ai.blocked_reason("search", config(cloud(api_keys={}))))
check("只限本機＋雲端：擋", "只限本機" in ai.blocked_reason("search", config(cloud(), local_only=True)))
check("只限本機＋本機：照用", ai.blocked_reason("search", config(local(), local_only=True)) == "")
check("都好：能送", ai.blocked_reason("search", config(cloud())) == "" and ai.enabled(config(cloud())))

# ----- 5 -----
check("送去哪：本機", "localhost" in ai.destination(local()) and "不離開" in ai.destination(local()))
check("送去哪：Claude", ai.destination(cloud()) == "Claude（Anthropic） 的伺服器 api.anthropic.com", ai.destination(cloud()))
check("會送什麼", "素材的名稱與標籤" in ai.privacy_note("search", cloud()) and "不送影音檔" in ai.privacy_note("search", cloud()))

# ----- 6 -----
req = ai.build_request(c, "系統", "你好", 200)
check("Claude 請求：system 在頂層", req == {"model": "claude-opus-5-5", "max_tokens": 200, "system": "系統",
                                          "messages": [{"role": "user", "content": "你好"}]}, str(req))
req = ai.build_request(lc, "系統", "你好")
check("OpenAI 相容請求：system 在第一筆", req["messages"] == [{"role": "system", "content": "系統"},
                                                          {"role": "user", "content": "你好"}]
      and req["model"] == "qwen2.5" and req["max_tokens"] == ai.MAX_TOKENS)
check("沒有 system 就不放", ai.build_request(lc, "", "你好")["messages"] == [{"role": "user", "content": "你好"}])
check("請求裡沒有金鑰與網址", all("api_key" not in ai.build_request(x, "s", "u") and "base_url" not in ai.build_request(x, "s", "u")
                              for x in (c, lc)))

# ----- 7 -----


class Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


reply = Obj(stop_reason="end_turn", content=[Obj(type="thinking", thinking=""), Obj(type="text", text="甲"),
                                             Obj(type="text", text="乙 ")])
check("Claude 回覆：串起 text 區塊", ai.read_reply(c, reply) == "甲乙")
try:
    ai.read_reply(c, {"stop_reason": "refusal", "content": []})
    check("Claude 拒答講一聲", False)
except ai.AIError as exc:
    check("Claude 拒答講一聲", "拒答" in str(exc))
check("OpenAI 相容回覆（dict）", ai.read_reply(lc, {"choices": [{"message": {"content": " 好 "}}]}) == "好")
check("OpenAI 相容回覆（物件）", ai.read_reply(lc, Obj(choices=[Obj(message=Obj(content="好"))])) == "好")
for bad in ({"choices": []}, {"choices": [{"message": {"content": None}}]}, {"choices": [{"message": {"content": "  "}}]}):
    try:
        ai.read_reply(lc, bad)
        check(f"空的回覆拋錯 {bad}", False)
    except ai.AIError:
        check(f"空的回覆拋錯 {bad}", True)

# ----- 8 -----
check("模型清單：data", ai.read_models({"data": [{"id": "a"}, {"id": "b"}, {"id": "a"}, {"id": ""}, {}]}) == ["a", "b"])
check("模型清單：可迭代的物件", ai.read_models(iter([Obj(id="x"), Obj(id="y")])) == ["x", "y"])
check("模型清單：讀不懂＝空的", ai.read_models(5) == [])

# ----- 9 -----


def error(name, status=None):
    cls = type(name, (Exception,), {})
    exc = cls("x")
    if status is not None:
        exc.status_code = status
    return exc


check("錯誤白話", "401" in ai.explain(error("AuthenticationError")) and "404" in ai.explain(error("X", 404))
      and "429" in ai.explain(error("RateLimitError")) and "連不上" in ai.explain(error("APIConnectionError"))
      and "逾時" in ai.explain(error("APITimeoutError")) and "502" in ai.explain(error("Y", 502))
      and "403" in ai.explain(error("PermissionDeniedError")))
calls = []


class FakeClient:
    def __init__(self, conn, fail=None):
        self.conn, self.fail = conn, fail
        self.messages = Obj(create=self._claude)
        self.chat = Obj(completions=Obj(create=self._openai))
        self.models = Obj(list=self._models)

    def _claude(self, **kw):
        calls.append(("claude", kw))
        if self.fail:
            raise self.fail
        return {"stop_reason": "end_turn", "content": [{"type": "text", "text": "好"}]}

    def _openai(self, **kw):
        calls.append(("openai", kw))
        return {"choices": [{"message": {"content": "好"}}]}

    def _models(self):
        return {"data": [{"id": "m1"}]}


check("ask：Claude 走 messages.create", ai.ask(c, "s", "u", client_factory=FakeClient) == "好" and calls[-1][0] == "claude")
check("ask：OpenAI 相容走 chat.completions", ai.ask(lc, "s", "u", client_factory=FakeClient) == "好" and calls[-1][0] == "openai")
ai.test_connection(c, client_factory=FakeClient)
check("測試連線只送固定那句", calls[-1][1]["messages"] == [{"role": "user", "content": ai.TEST_PROMPT}]
      and calls[-1][1]["system"] == ai.TEST_SYSTEM)
try:
    ai.ask(c, "s", "u", client_factory=lambda conn: FakeClient(conn, fail=error("AuthenticationError")))
    check("SDK 的錯換成 AIError（白話）", False)
except ai.AIError as exc:
    check("SDK 的錯換成 AIError（白話）", "金鑰" in str(exc))
check("列出模型", ai.list_models(c, client_factory=FakeClient) == ["m1"])
conn, why = ai.lister_connection(cloud(cloud_model=""))
check("沒選模型也能列出模型", conn is not None and why == "" and conn["api_key"] == "sk-ant")
check("沒金鑰不能列", ai.lister_connection(cloud(api_keys={}, cloud_model=""))[0] is None)
check("不使用不能列", ai.lister_connection(ai.normalize({}))[1] != "")


def no_sdk(conn):
    raise ai.AIError("缺少 anthropic 套件")


# 真正的 SDK 物件：網址一律明寫（環境變數不能把資料改送到別處）。用假的 anthropic／openai 模組看收到什麼。
import types  # noqa: E402

made = []


def fake_sdk(name, cls):
    mod = types.ModuleType(name)
    setattr(mod, cls, lambda **kw: made.append((name, kw)) or object())
    return mod


saved_mods = {n: sys.modules.get(n) for n in ("anthropic", "openai")}
sys.modules["anthropic"] = fake_sdk("anthropic", "Anthropic")
sys.modules["openai"] = fake_sdk("openai", "OpenAI")
try:
    ai.make_client(ai.connection(cloud()))
    ai.make_client(ai.connection(cloud(provider="openai", cloud_model="m")))
    ai.make_client(ai.connection(local()))
finally:
    for n, m in saved_mods.items():
        if m is None:
            sys.modules.pop(n, None)
        else:
            sys.modules[n] = m
check("SDK：Claude 用 anthropic、明寫官方網址與它自己的金鑰", made[0][0] == "anthropic"
      and made[0][1].get("base_url") == "https://api.anthropic.com" and made[0][1].get("api_key") == "sk-ant", str(made[:1]))
check("SDK：OpenAI 明寫網址與它自己的金鑰", made[1][0] == "openai" and made[1][1].get("base_url") == "https://api.openai.com/v1"
      and made[1][1].get("api_key") == "sk-oa")
check("SDK：本機明寫本機網址、佔位金鑰", made[2][1].get("base_url") == "http://localhost:11434/v1"
      and made[2][1].get("api_key") == ai.PLACEHOLDER_KEY)


try:
    ai.ask(c, "s", "u", client_factory=no_sdk)
    check("缺套件講清楚", False)
except ai.AIError as exc:
    check("缺套件講清楚", "anthropic" in str(exc))

print()
print("全部通過" if not failures else f"{len(failures)} 項失敗：{failures}")
sys.exit(1 if failures else 0)

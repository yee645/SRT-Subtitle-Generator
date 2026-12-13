# -*- coding: utf-8 -*-
"""
剪輯器 E-19c：翻譯術語表（`subtitle/glossary.py`＋`translator.translate_texts(glossary=)`）。

1. parse：「原文=譯文」與全形＝都認；空行、# 註解、缺一邊的略過；同一個原文（不分大小寫）只留第一組；
   每組最多 MAX_LEN 字、最多 MAX_ENTRIES 組；譯文裡的 = 照留。
2. from_config：讀 translate.glossary；沒有或壞掉回傳空的。
3. relevant：只留字幕裡出現的（英文不分大小寫），照術語表順序。
4. instruction：沒有詞條是空字串；有就逐行列出。describe：沒有術語表說怎麼填，有就寫幾組、用到幾組。
5. 翻譯（替身 openai）：每一批只附那一批出現的詞條；沒用到的批次系統提示跟沒給術語表時一模一樣；
   translate_cues 也帶得過去；沒給術語表照舊。
"""
import json
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import glossary as gl  # noqa: E402
from subtitle import translator  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
TEXT = """鴻海=Foxconn
# 這行是註解
台積電＝TSMC

=沒有原文
沒有譯文=
沒有等號
鴻海=重複的不算
  Copilot = Microsoft Copilot
公式=a=b"""
entries = gl.parse(TEXT)
check("認半形與全形等號、去掉空白", entries[:3] == [("鴻海", "Foxconn"), ("台積電", "TSMC"), ("Copilot", "Microsoft Copilot")],
      entries)
check("譯文裡的 = 照留", entries[-1] == ("公式", "a=b"), entries)
check("略過註解、空行、缺一邊、沒等號", len(entries) == 4, entries)
check("同一個原文只留第一組（不分大小寫）", gl.parse("ABC=1\nabc=2") == [("ABC", "1")])
check("每組最多 MAX_LEN 字", len(gl.parse("長" * 200 + "=x")[0][0]) == gl.MAX_LEN)
many = "\n".join(f"詞{i}=w{i}" for i in range(gl.MAX_ENTRIES + 50))
check("最多 MAX_ENTRIES 組", len(gl.parse(many)) == gl.MAX_ENTRIES)
check("空的", gl.parse("") == [] and gl.parse(None) == [])

# ----- 2 -----
check("from_config", gl.from_config({"translate": {"glossary": "鴻海=Foxconn"}}) == [("鴻海", "Foxconn")])
check("from_config：沒有或壞掉", gl.from_config(None) == [] and gl.from_config({"translate": "x"}) == []
      and gl.from_config({}) == [])

# ----- 3 -----
check("只留出現的", gl.relevant(entries, ["今天去鴻海", "沒有"]) == [("鴻海", "Foxconn")])
check("英文不分大小寫、照術語表順序", gl.relevant(entries, ["COPILOT 跟台積電"]) == [("台積電", "TSMC"),
                                                                       ("Copilot", "Microsoft Copilot")])
check("都沒出現", gl.relevant(entries, ["你好"]) == [] and gl.relevant([], ["鴻海"]) == [])

# ----- 4 -----
check("沒有詞條：空字串", gl.instruction([]) == "")
ins = gl.instruction([("鴻海", "Foxconn")])
check("有詞條：逐行列出", "- 鴻海 => Foxconn" in ins and ins.startswith("Always translate"), ins)
check("describe：沒有術語表說怎麼填", "原文=譯文" in gl.describe([], ["x"]))
check("describe：幾組、用到幾組", gl.describe(entries, ["鴻海"]) == "術語表 4 組；這份字幕用到 1 組，翻譯時只附上用到的那幾組。",
      gl.describe(entries, ["鴻海"]))

# ----- 5 -----
calls = []


class _Completions:
    def create(self, model=None, messages=None):
        batch = json.loads(messages[-1]["content"])
        calls.append({"batch": batch, "system": messages[0]["content"]})
        content = json.dumps(["T:" + t for t in batch], ensure_ascii=False)
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=content))])


class _OpenAI:
    def __init__(self, api_key=None, **_kw):
        self.chat = types.SimpleNamespace(completions=_Completions())


fake = types.ModuleType("openai")
fake.OpenAI = _OpenAI
saved = sys.modules.get("openai")
sys.modules["openai"] = fake
try:
    texts = ["鴻海今天", "沒有術語", "台積電與鴻海", "還是沒有"]
    translator.translate_texts(texts, "en", "sk", batch_size=2)
    plain = [c["system"] for c in calls]
    calls.clear()
    out = translator.translate_texts(texts, "en", "sk", batch_size=2, glossary=entries)
    check("譯文照常回來", out == ["T:" + t for t in texts], out)
    check("第一批只附鴻海", "鴻海 => Foxconn" in calls[0]["system"] and "TSMC" not in calls[0]["system"],
          calls[0]["system"])
    check("第二批附台積電與鴻海", "TSMC" in calls[1]["system"] and "Foxconn" in calls[1]["system"])
    check("系統提示是原本的加上術語", calls[0]["system"].startswith(plain[0]))
    calls.clear()
    translator.translate_texts(["沒有術語", "還是沒有"], "en", "sk", batch_size=2, glossary=entries)
    check("這一批沒用到：系統提示跟沒給術語表一模一樣", calls[0]["system"] == plain[0], calls[0]["system"])
    calls.clear()
    settings = translator.resolve_translate_settings(None)
    cues = [{"start": 0, "end": 1, "text": "鴻海"}]
    translator.translate_cues(cues, settings, "sk", glossary=entries)
    check("translate_cues 帶得過去", "Foxconn" in calls[0]["system"])
    calls.clear()
    translator.translate_cues(cues, settings, "sk")
    check("沒給術語表照舊", "Foxconn" not in calls[0]["system"] and "Always translate" not in calls[0]["system"])
finally:
    if saved is None:
        sys.modules.pop("openai", None)
    else:
        sys.modules["openai"] = saved

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("翻譯術語表（E-19c）測試全數通過。")

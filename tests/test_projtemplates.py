# -*- coding: utf-8 -*-
"""
剪輯器 E-13h1：專案模板的規則（subtitle/projtemplates.py）。

1. 內建模板齊全（直式短片、口播、教學、Vlog）、代號名稱不重複、每組有說明、都整理得過（不會被夾掉）、
   用到的樣式模板／轉場／特效都是現有的。
2. 套用：字幕外觀、底條、動畫、整支轉場、主片特效換成模板的；字型、重點字詞、水平位置、不認得的欄位照留；
   個別接縫照留；模板沒有底條／動畫＝關掉（不沿用套用前的）；不改傳進來的東西。
3. 比對：套完正好是那一個；微調任何一項（字級、底條、動畫、轉場長度、特效強度）就不算。
4. 自己的模板：存目前的樣子（不帶個別接縫、不帶字型與字詞）、同名覆蓋、內建名稱不能用、空名不行、
   最多 MAX_USER 個、刪除；設定檔裡壞掉的、用內建代號的、重複的略過。
5. 說明：每一項一行（字幕、底條、動畫、轉場、特效）。
"""
import copy
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble, exporter, styletemplates, vfx  # noqa: E402
from subtitle import projtemplates as pt  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
codes = [t["code"] for t in pt.BUILTIN]
names = [t["name"] for t in pt.BUILTIN]
check("至少四組（直式短片、口播、教學、Vlog）", {"直式短片", "口播", "教學", "Vlog"} <= set(names), names)
check("代號、名稱不重複", len(set(codes)) == len(codes) and len(set(names)) == len(names))
check("內建代號不是自己的開頭", not any(c.startswith(pt.USER_PREFIX) for c in codes))
check("每組都有說明", all(t["tip"] for t in pt.BUILTIN))
for t in pt.BUILTIN:
    n = pt.normalize(t)
    cleaned = exporter.clean_style(dict(t["look"]))
    check(f"{t['name']}：字幕值都在範圍內", all(cleaned[k] == v for k, v in t["look"].items()),
          str({k: (v, cleaned.get(k)) for k, v in t["look"].items() if cleaned.get(k) != v}))
    check(f"{t['name']}：不碰使用者的內容", not set(t["look"]) & set(styletemplates.KEEP))
    check(f"{t['name']}：轉場是現有的", t["seam"]["type"] in ("",) + tuple(assemble.TRANSITIONS))
    check(f"{t['name']}：特效整理得過、不變", vfx.changes(t["effects"]) == n["effects"] == t["effects"])
check("直式短片：字比口播大", pt.normalize(pt.BUILTIN[0])["look"]["font_size"]
      > pt.normalize(pt.BUILTIN[1])["look"]["font_size"])
talk = next(t for t in pt.BUILTIN if t["name"] == "口播")
vlog = next(t for t in pt.BUILTIN if t["name"] == "Vlog")
check("口播：有底條", talk["look"].get("box_enabled") is True)
check("Vlog：暖色、溶接、字幕淡入淡出", any(e["kind"] == "warm" for e in vlog["effects"])
      and vlog["seam"]["type"] == "dissolve" and vlog["look"]["anim_in"] == "fade" and vlog["look"]["anim_out"] == "fade")

# ----- 2 -----
mine = {"font_family": "標楷體", "emphasis_words": "折扣, 限時", "position_x": 0.3, "font_size": 50,
        "box_enabled": True, "box_opacity": 90, "anim_in": "type", "anim_out": "slide", "custom_key": 7}
seam = {"type": "fadewhite", "duration": 2.0, "seams": [{"at": 3.0, "type": ""}]}
effects = [{"kind": "mono", "amount": 100}, {"kind": "blur", "amount": 20}]
before = (copy.deepcopy(mine), copy.deepcopy(seam), copy.deepcopy(effects))
out = pt.apply(vlog, mine, seam, effects)
st = out["style"]
want = pt.normalize(vlog)
check("不改傳進來的東西", (mine, seam, effects) == before)
check("字型、重點字詞、水平位置照留", st["font_family"] == "標楷體" and st["emphasis_words"] == "折扣, 限時"
      and st["position_x"] == 0.3)
check("不認得的欄位照留", st.get("custom_key") == 7)
check("外觀換成模板的", st["font_size"] == want["look"]["font_size"] and st["text_color"] == want["look"]["text_color"])
check("模板沒有底條：關掉", "box_enabled" not in st and "box_opacity" not in st, st)
check("動畫換成模板的", st["anim_in"] == "fade" and st["anim_out"] == "fade"
      and st["anim_seconds"] == want["look"]["anim_seconds"])
check("整支轉場換成模板的、個別接縫照留", out["seam"] == {"type": "dissolve", "duration": 0.8,
                                                  "seams": [{"at": 3.0, "type": ""}]}, out["seam"])
check("特效整份換成模板的", out["effects"] == want["effects"])
out2 = pt.apply(talk, mine, {"type": "", "duration": 0.5}, effects)
check("口播：底條開、照模板的不透明度", out2["style"]["box_enabled"] is True and out2["style"]["box_opacity"] == 55)
check("口播：沒有特效＝拿掉", out2["effects"] == [])
check("沒個別接縫：不多寫", "seams" not in out2["seam"])
plain = pt.apply(talk)
check("什麼都沒給也能套", plain["style"]["font_size"] == 30 and plain["seam"]["type"] == "")
no_anim = {"code": "x", "name": "沒有動畫", "look": {"font_size": 30}, "seam": {}, "effects": []}
check("模板沒有動畫：關掉", "anim_in" not in pt.apply(no_anim, mine)["style"])

# ----- 3 -----
templates = pt.all_templates()
check("套完正好是那一個", pt.current(templates, **pt.apply(vlog, mine, seam, effects)) == vlog["code"])
for t in pt.BUILTIN:
    check(f"{t['name']}：套完認得", pt.current(templates, **pt.apply(t, mine)) == t["code"])
base = pt.apply(talk, mine)


def tweak(what, value):
    o = copy.deepcopy(base)
    what(o, value)
    return pt.current(templates, **o)


check("字級改了就不算", tweak(lambda o, v: o["style"].update(font_size=v), 31) == "")
check("底條改了就不算", tweak(lambda o, v: o["style"].update(box_opacity=v), 56) == "")
check("動畫改了就不算", tweak(lambda o, v: o["style"].update(anim_in=v), "pop") == "")
check("轉場長度改了就不算", tweak(lambda o, v: o["seam"].update(duration=v), 0.6) == "")
check("轉場種類改了就不算", tweak(lambda o, v: o["seam"].update(type=v), "dissolve") == "")
check("加特效就不算", tweak(lambda o, v: o.__setitem__("effects", v), [{"kind": "mono"}]) == "")
check("字型、字詞不同照樣認得", tweak(lambda o, v: o["style"].update(font_family=v, emphasis_words=""), "Arial")
      == talk["code"])
check("個別接縫不影響認得", tweak(lambda o, v: o["seam"].update(seams=v), [{"at": 1.0, "type": "dissolve"}])
      == talk["code"])
check("不合理的轉場：不算任何一個（不拋錯）", pt.current(templates, base["style"], {"type": "nope"}, []) == "")

# ----- 4 -----
r = pt.capture(" 我的口播 ", [], **base)
check("存成自己的：代號 user:1、名稱去頭尾空白", r["template"]["code"] == "user:1" and r["template"]["name"] == "我的口播")
check("存的不帶個別接縫", "seams" not in r["template"]["seam"])
check("存的不帶字型與字詞", not set(r["template"]["look"]) & set(styletemplates.KEEP))
check("存好的也認得（內建先）", pt.current(pt.all_templates(r["items"]), **base) == talk["code"])
mine_look = copy.deepcopy(base)
mine_look["style"]["font_size"] = 40
r2 = pt.capture("第二個", r["items"], **mine_look)
check("第二個：user:2、認得自己的", r2["template"]["code"] == "user:2"
      and pt.current(pt.all_templates(r2["items"]), **mine_look) == "user:2")
r3 = pt.capture("我的口播", r2["items"], **mine_look)
check("同名：覆蓋那一個（代號不變、個數不變）", r3["template"]["code"] == "user:1" and len(r3["items"]) == 2
      and r3["items"][0]["look"]["font_size"] == 40)
for bad, why in (("", "空名"), ("   ", "只有空白"), ("口播", "內建名稱"), (None, "不是字")):
    try:
        pt.capture(bad, [], **base)
        check(f"不能存：{why}", False)
    except pt.TemplateError:
        check(f"不能存：{why}", True)
full = []
for n in range(pt.MAX_USER):
    full = pt.capture(f"t{n}", full, **base)["items"]
try:
    pt.capture("再一個", full, **base)
    check(f"最多 {pt.MAX_USER} 個", False)
except pt.TemplateError as exc:
    check(f"最多 {pt.MAX_USER} 個", str(pt.MAX_USER) in str(exc))
check("滿了也能覆蓋同名的", len(pt.capture("t0", full, **mine_look)["items"]) == pt.MAX_USER)
check("名稱太長截短", len(pt.capture("字" * 50, [], **base)["template"]["name"]) == pt.MAX_NAME)
check("刪除自己的", [t["code"] for t in pt.remove("user:1", r2["items"])] == ["user:2"])
check("刪內建的：沒作用", len(pt.remove("talk", r2["items"])) == 2)
messy = [r2["items"][0], "壞掉", {"code": "talk", "name": "冒充", "look": {}, "seam": {}, "effects": []},
         dict(r2["items"][0]), {"code": "user:9", "name": "壞特效", "look": {}, "seam": {}, "effects": [{"kind": "x"}]},
         {"code": "user:8", "name": "壞轉場", "look": {}, "seam": {"type": "nope"}, "effects": []},
         {"code": "user:7", "name": "好的", "look": {"font_size": 33}, "seam": {"type": "dissolve", "duration": 0.3}}]
cleaned = pt.normalize_user(messy)
check("設定檔：壞的、冒充內建的、重複的略過", [t["code"] for t in cleaned] == ["user:1", "user:7"],
      [t["code"] for t in cleaned])
check("設定檔不是清單：當沒有", pt.normalize_user({"a": 1}) == [] and pt.normalize_user(None) == [])
check("全部＝內建＋自己的", [t["code"] for t in pt.all_templates(messy)] == list(pt.BUILTIN_CODES) + ["user:1", "user:7"])

# ----- 5 -----
lines = pt.describe(talk)
check("說明六行（E-13h2a 加文字）", len(lines) == 6 and lines[5] == "文字：片頭「下方字條」", lines)
check("說明：口播有底條、硬切、沒有特效", "55%" in lines[1] and lines[3] == "轉場：硬切" and lines[4] == "畫面特效：沒有", lines)
vl = pt.describe(vlog)
check("說明：Vlog 寫出溶接與特效", "溶接 0.8 秒" in vl[3] and "暖色 40%" in vl[4], vl)

# ----- 6：片頭片尾的文字（E-13h2a）-----
from subtitle import texttemplates as tt  # noqa: E402
cinema = next(t for t in pt.BUILTIN if t["code"] == "cinema")
tutorial = next(t for t in pt.BUILTIN if t["code"] == "tutorial")
mine = {"text": "我自己加的", "at": 10.0, "duration": 2.0}
r = pt.apply(cinema, texts=[mine], total=60.0)
marks = [i.get(pt.TEXT_MARK) for i in r["texts"]]
check("電影感：自己的照留、放片頭標題卡與片尾感謝", r["texts"][0] == mine and marks[1:] == ["start:title", "end:thanks"], marks)
check("片頭從 0 秒、片尾結束在片尾、樣子照文字模板", r["texts"][1]["at"] == 0.0 and r["texts"][2]["at"] == 56.0
      and r["texts"][2]["duration"] == 4.0 and tt.matches(tt.find("thanks"), r["texts"][2]) and r["texts"][1]["text"] == "標題")
check("不改傳進來的清單", mine == {"text": "我自己加的", "at": 10.0, "duration": 2.0})
r["texts"][2]["text"] = "謝謝大家"
r2 = pt.apply(tutorial, texts=r["texts"], total=60.0)
check("換模板：沒改字的拿掉、改過字的照留（拿掉記號）、放新的",
      [i["text"] for i in r2["texts"]] == ["我自己加的", "謝謝大家", "第一章"]
      and pt.TEXT_MARK not in r2["texts"][1] and r2["texts"][2][pt.TEXT_MARK] == "start:chapter",
      str(r2["texts"]))
check("再套同一個：不會重複放", len(pt.apply(tutorial, texts=r2["texts"], total=60.0)["texts"]) == 3)
check("沒有片長：文字原樣", pt.apply(cinema, texts=[mine], total=0)["texts"] == [mine]
      and pt.apply(cinema, texts=None)["texts"] == [])
look = {k: r2[k] for k in ("style", "seam", "effects", "texts", "total")}
check("目前：教學（文字也對得上）", pt.current(pt.all_templates(), **look) == "tutorial")
check("模板的文字被刪掉：不算目前", pt.current(pt.all_templates(), **dict(look, texts=r2["texts"][:2])) == "")
check("沒片長時不比文字", pt.current(pt.all_templates(), **dict(look, texts=[], total=0)) == "tutorial")
short = pt.apply(cinema, texts=[], total=2.0)["texts"]
check("片子比文字短：片尾從 0 秒、放到片尾", short[1]["at"] == 0.0 and short[1]["duration"] == 2.0, str(short))
saved = pt.capture("有字的", [], **look)["template"]
check("存成自己的：記下模板放的文字（自己加的、改過字的不算）", saved["texts"] == [{"where": "start", "template": "chapter"}])
check("存成自己的：可以照樣套", [i.get(pt.TEXT_MARK) for i in pt.apply(saved, texts=[], total=30)["texts"]] == ["start:chapter"])
for bad in ([{"where": "middle", "template": "title"}], [{"where": "start", "template": "user:1"}], "title",
            [{"where": "start", "template": c} for c in tt.BUILTIN_CODES]):
    try:
        pt.normalize(dict(cinema, texts=bad))
        ok = False
    except pt.TemplateError:
        ok = True
    check(f"不合理的文字擋掉：{str(bad)[:30]}", ok)
check("重複的只算一次", pt.normalize(dict(cinema, texts=[{"where": "end", "template": "thanks"}] * 2))["texts"]
      == [{"where": "end", "template": "thanks"}])
check("舊的自己的模板（沒有文字）照樣讀得到", pt.normalize_user([{"code": "user:1", "name": "舊", "look": {},
                                                    "seam": {}, "effects": []}])[0]["texts"] == [])
check("內建每組都有片頭或片尾文字", all(pt.normalize(t)["texts"] for t in pt.BUILTIN))

# ----- E-13h2b3：畫面比例 -----
shorts = next(t for t in pt.BUILTIN if t["code"] == "shorts")
check("內建：直式短片 9:16、其他照原片", pt.normalize(shorts)["aspect"] == "9:16"
      and all(pt.normalize(t)["aspect"] == "source" for t in pt.BUILTIN if t["code"] != "shorts"))
check("舊的自己的模板（沒記比例）：照原片", pt.normalize_user([{"code": "user:1", "name": "舊", "look": {}, "seam": {},
                                                    "effects": []}])[0]["aspect"] == "source")
check("不認得的比例：照原片", pt.normalize(dict(shorts, aspect="21:9"))["aspect"] == "source")
check("套用：換成模板的比例", pt.apply(shorts, aspect="source")["aspect"] == "9:16"
      and pt.apply(cinema, aspect="9:16")["aspect"] == "source")
done = pt.apply(shorts)
check("比對：比例不一樣不算", pt.matches(shorts, done["style"], done["seam"], done["effects"], aspect="9:16")
      and not pt.matches(shorts, done["style"], done["seam"], done["effects"], aspect="1:1"))
check("比對：沒給現在的比例就不比", pt.matches(shorts, done["style"], done["seam"], done["effects"]))
check("目前是哪一個：照比例分", pt.current([pt.normalize(t) for t in pt.BUILTIN], done["style"], done["seam"],
                                     done["effects"], aspect="9:16") == "shorts"
      and pt.current([pt.normalize(t) for t in pt.BUILTIN], done["style"], done["seam"], done["effects"],
                     aspect="source") == "")
saved = pt.capture("我的方形", [], done["style"], done["seam"], done["effects"], aspect="1:1")
check("說明：直式短片多一行畫面比例、照原片的不寫", pt.describe(shorts)[-1] == "畫面比例：9:16 直式"
      and len(pt.describe(shorts)) == 7 and not any("畫面比例" in x for x in pt.describe(cinema)))
check("存成自己的：記下比例", saved["template"]["aspect"] == "1:1"
      and pt.capture("沒給", [], done["style"])["template"]["aspect"] == "source")

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("專案模板（E-13h1）規則測試全數通過。")

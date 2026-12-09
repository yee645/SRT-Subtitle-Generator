# -*- coding: utf-8 -*-
"""
剪輯器 E-13f2：文字模板的規則（subtitle/texttemplates.py）與拖曳資料（effectdrop 的 "text"）。

1. 內建六個：代號不重複、名稱與說明都有、每一個都過得了格式檢查；樣式記完整的。
2. item_for：照模板的字、長度、樣式放一段（跟預設一樣的不記）；片尾不夠就放到片尾；過得了 texttrack 的檢查。
3. apply：字、時間、不認得的欄位照留；樣式換成模板的（模板沒有的欄位＝回到預設）；拖過的位置在模板換位置時拿掉、
   同位置照留。
4. matches／current：剛放上去的就是那個模板；改了任何一項、拖過位置就不是。
5. 自己的：capture 存樣式、字、長度（夾在 0.5～30 秒）；同名覆蓋沿用代號；內建名稱、空名稱、超過上限拋錯；
   remove 只刪自己的；normalize_user 略過壞的、內建代號、重複的。
6. 格式檢查：不是 dict、沒代號、沒名稱、長度出界、樣式壞掉都拋 TemplateError。
7. 拖曳資料：內建與 user:N 來回；不認得的、user 後面不是數字的不收；text_target 只收文字列、夾在片內。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import effectdrop, texttrack  # noqa: E402
from subtitle import texttemplates as tt  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def raises(fn, *args):
    try:
        fn(*args)
    except tt.TemplateError as exc:
        return str(exc)
    return None


# ----- 1 -----
templates = tt.all_templates()
codes = [t["code"] for t in templates]
check("內建六個、代號不重複", codes == ["title", "lower_third", "chapter", "callout", "thanks", "caption"]
      and len(set(codes)) == 6, codes)
check("名稱與說明都有", all(t["name"] and t["tip"] for t in templates))
check("樣式記完整的", all(set(t["style"]) == set(texttrack.STYLE_KEYS) for t in templates))
check("下方字條：左下、兩行、底板", templates[1]["style"]["place"] == "lower_left" and "\n" in templates[1]["text"]
      and templates[1]["style"]["box"] is True)
check("說明一行一項", tt.describe(templates[1])[0].startswith("位置：左下字條")
      and "底板：半透明 70%" in tt.describe(templates[1]) and tt.describe(templates[1])[-1] == "預設放 4 秒",
      tt.describe(templates[1]))

# ----- 2 -----
item = tt.item_for(templates[1], 2.0, 10.0)
check("放一段：字、時間、樣式", item["text"] == "名字\n職稱" and item["at"] == 2.0 and item["duration"] == 4.0
      and item["place"] == "lower_left" and item["box"] is True and item["anim_in"] == "slide", item)
check("跟預設一樣的不記", "color" not in item and "bold" not in item and "font" not in item, item)
check("過得了 texttrack 的檢查", texttrack.normalize_item(item, 10.0) == item)
short = tt.item_for(templates[1], 8.5, 10.0)
check("片尾不夠：放到片尾", short["at"] == 8.5 and short["duration"] == 1.5, short)
check("at 夾在片內", tt.item_for(templates[0], 20, 10.0)["at"] == round(10 - texttrack.MIN_SECONDS, 3))

# ----- 3 -----
mine = dict(item, text="王小明\n工程師", note="x", pos=[0.1, 0.7], color="#00FF00")
new = tt.apply(templates[0], mine)
check("套用：字、時間、不認得的照留", new["text"] == "王小明\n工程師" and new["at"] == 2.0 and new["duration"] == 4.0
      and new["note"] == "x", new)
check("套用：樣式換成模板的（沒有的回到預設）", "color" not in new and "box" not in new and new["size"] == 10.0
      and new["anim_in"] == "pop" and "place" not in new, new)
check("套用：換位置就拿掉拖過的 pos", "pos" not in new)
same_place = tt.apply(templates[1], mine)
check("套用：同位置照留 pos", same_place["pos"] == [0.1, 0.7], same_place)
check("套用：不改原本的", mine["color"] == "#00FF00")
check("套用的結果過得了檢查", texttrack.normalize_item(new, 10.0) == new)

# ----- 4 -----
check("剛放上去的就是那個模板", tt.current(templates, item) == "lower_third"
      and tt.matches(templates[1], item) and not tt.matches(templates[0], item))
check("每個內建放上去都認得出來", all(tt.current(templates, tt.item_for(t, 0, 10)) == t["code"] for t in templates))
check("改了一項就不是", tt.current(templates, dict(item, size=6.0)) == "")
check("拖過位置就不是", tt.current(templates, dict(item, pos=[0.06, 0.8])) == "")
check("沒有選文字", tt.current(templates, None) == "" and not tt.matches(templates[0], None))
check("壞掉的文字不算", tt.current(templates, dict(item, color="red")) == "")

# ----- 5 -----
result = tt.capture("我的字條", None, dict(item, color="#00FF00", duration=60))
t = result["template"]
check("存成自己的：代號 user:1、樣式、字", t["code"] == "user:1" and t["style"]["color"] == "#00FF00"
      and t["text"] == "名字\n職稱" and result["items"] == [t], t)
check("存成自己的：長度夾到 30 秒", t["duration"] == 30.0)
again = tt.capture("我的字條", result["items"], dict(item, color="#0000FF"))
check("同名覆蓋、沿用代號", len(again["items"]) == 1 and again["template"]["code"] == "user:1"
      and again["items"][0]["style"]["color"] == "#0000FF")
two = tt.capture("第二個", again["items"], item)
check("新的拿下一個代號", [x["code"] for x in two["items"]] == ["user:1", "user:2"])
check("認得出自己的", tt.current(tt.all_templates(two["items"]), dict(item, color="#0000FF")) == "user:1")
check("內建名稱不能用", "內建" in (raises(tt.capture, "標題卡", None, item) or ""))
check("空名稱不能存", raises(tt.capture, "  ", None, item) is not None)
full = [{"code": f"user:{n}", "name": f"n{n}", "text": "x", "duration": 3, "style": {}} for n in range(1, tt.MAX_USER + 1)]
check("超過上限不能存", "最多" in (raises(tt.capture, "再一個", full, item) or ""))
check("滿了還能覆蓋同名", tt.capture("n3", full, item)["template"]["code"] == "user:3")
check("刪自己的", [x["code"] for x in tt.remove("user:1", two["items"])] == ["user:2"])
check("刪內建：不變", len(tt.remove("title", two["items"])) == 2)
messy = [{"code": "title", "name": "假的", "style": {}}, "壞掉", {"code": "user:9", "name": "好", "style": {}},
         {"code": "user:9", "name": "重複", "style": {}}, {"code": "user:5", "name": "壞樣式", "style": {"size": 99}}]
check("設定檔裡壞的、內建代號、重複的略過", [x["name"] for x in tt.normalize_user(messy)] == ["好"])
check("find：內建與自己的", tt.find("chapter")["name"] == "章節標題" and tt.find("user:2", two["items"])["name"] == "第二個"
      and tt.find("nope") is None)

# ----- 6 -----
for name, bad in {"不是 dict": "x", "沒代號": {"name": "a"}, "沒名稱": {"code": "user:1", "name": " "},
                  "長度太短": {"code": "user:1", "name": "a", "duration": 0.1},
                  "長度不是數字": {"code": "user:1", "name": "a", "duration": "x"},
                  "樣式壞掉": {"code": "user:1", "name": "a", "style": {"place": "nowhere"}},
                  "樣式不是 dict": {"code": "user:1", "name": "a", "style": "x"}}.items():
    check(f"格式檢查：{name}", raises(tt.normalize, bad) is not None)

# ----- 7 -----
for code in tt.BUILTIN_CODES + ("user:1", "user:30"):
    check(f"拖曳資料來回：{code}", effectdrop.decode(effectdrop.encode("text", code)) == ("text", code))
check("不認得的不收", effectdrop.decode("text:nope") is None and effectdrop.decode("text:user:x") is None
      and effectdrop.decode("text:user:") is None and effectdrop.decode("text:user:1234") is None)
check("種類有 text", "text" in effectdrop.KINDS)
check("文字列：夾在片內", effectdrop.text_target("texts", 3.2, 10) == 3.2
      and effectdrop.text_target("texts", 20, 10) == round(10 - texttrack.MIN_SECONDS, 3)
      and effectdrop.text_target("texts", -1, 10) == 0.0)
check("其他列、壞的秒數、沒有片長不收", effectdrop.text_target("overlays", 3, 10) is None
      and effectdrop.text_target("texts", "x", 10) is None and effectdrop.text_target("texts", 3, 0) is None)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("文字模板（E-13f2）規則測試全數通過。")

# -*- coding: utf-8 -*-
"""
文字模板（剪輯器 E-13f2；剪映的「文字模板」、Premiere 的「基本圖形」範本）：一鍵放一段排好的文字——
標題卡、下方字條（人名＋職稱）、章節標題、重點標註、片尾感謝、字卡；放上去照樣能改字、改樣式。

一個模板是 {"code", "name", "tip", "text"（放上去時的預設字）, "duration"（預設放幾秒）, "style"（文字軌的樣式欄位，
`texttrack.STYLE_KEYS`）}。

- `item_for(template, at, total)`：照模板在 at 秒放一段（`texttrack.normalize_item` 整理過）。
- `apply(template, item)`：選取的那段文字換成模板的樣式；字、時間、自己拖過的位置照留
  （模板的位置跟自己拖的不一樣時拿掉 pos，照模板的位置放）。
- `matches(template, item)`／`current(templates, item)`：這段文字正好是哪個模板的樣子（清單上標「目前」）。
- `capture(name, user_items, item)`：把選取那段文字的樣子存成自己的模板（設定檔 `qt_text_templates`，
  同名覆蓋、內建名稱不能用、最多 MAX_USER 個）；`remove`：刪自己的。

模板裡的顏色是文字本身的顏色（素材內容），不是介面顏色，所以不走 designtokens。
零 GUI 依賴、不 import config。介面在 gui_qt/text_templates.py。
"""
from __future__ import annotations

from typing import Mapping

from subtitle import colornames, cueanim, texttrack

CONFIG_KEY = "qt_text_templates"
MAX_USER = 30
MAX_NAME = 20
USER_PREFIX = "user:"
_FAKE_TOTAL = 10.0 ** 6  # 檢查樣式時用的假片長（樣式跟時間無關）

BUILTIN = (
    {"code": "title", "name": "標題卡", "tip": "畫面正中間的大標題，彈出、淡出：片頭、段落開場",
     "text": "標題", "duration": 3.0,
     "style": {"place": "center", "size": 10.0, "stroke": 4, "anim_in": "pop", "anim_out": "fade"}},
    {"code": "lower_third", "name": "下方字條", "tip": "左下角兩行字（第一行名字、第二行職稱）墊半透明底板，從左滑入：訪談、介紹人物",
     "text": "名字\n職稱", "duration": 4.0,
     "style": {"place": "lower_left", "size": 5.0, "box": True, "box_opacity": 70, "box_padding": 14,
               "anim_in": "slide", "anim_out": "fade"}},
    {"code": "chapter", "name": "章節標題", "tip": "上方置中的章節名稱，往上浮出：教學分段、長片章節",
     "text": "第一章", "duration": 3.0,
     "style": {"place": "top", "size": 7.0, "anim_in": "rise", "anim_out": "fade"}},
    {"code": "callout", "name": "重點標註", "tip": "右上角的黃字，放大彈出：提醒、重點、梗",
     "text": "重點！", "duration": 2.0,
     "style": {"place": "upper_right", "size": 6.0, "color": "#FFD700", "stroke": 4, "anim_in": "pop",
               "anim_out": "fade"}},
    {"code": "thanks", "name": "片尾感謝", "tip": "正中間的感謝字，慢慢淡入淡出：片尾",
     "text": "感謝收看", "duration": 4.0,
     "style": {"place": "center", "size": 8.0, "bold": False, "anim_in": "fade", "anim_out": "fade",
               "anim_seconds": 0.8}},
    {"code": "caption", "name": "字卡", "tip": "下方白字墊深色底板，淡入淡出：補充說明、旁白字卡",
     "text": "字卡", "duration": 3.0,
     "style": {"place": "bottom", "size": 6.0, "bold": False, "box": True, "box_opacity": 85,
               "anim_in": "fade", "anim_out": "fade"}},
)
BUILTIN_CODES = tuple(t["code"] for t in BUILTIN)


class TemplateError(ValueError):
    pass


def style_of(item: Mapping | None) -> dict:
    """一段文字（或模板的樣式）完整的樣式欄位（缺的補預設，跟 texttrack 一樣檢查）；不合理拋 TemplateError。"""
    fields = {k: v for k, v in dict(item or {}).items() if k in texttrack.STYLE_KEYS}
    try:
        clean = texttrack.normalize_item(dict(fields, text="x", at=0.0, duration=1.0), _FAKE_TOTAL)
    except texttrack.TextError as exc:
        raise TemplateError(str(exc).replace("文字的", "")) from None
    return texttrack.style_of(clean)


def normalize(template) -> dict:
    """檢查並整理一個模板（內建或自己的），回傳新的 dict；不合理拋 TemplateError。樣式記完整的（比對才準）。"""
    if not isinstance(template, Mapping):
        raise TemplateError("模板要是 dict")
    code = template.get("code")
    if not isinstance(code, str) or not code:
        raise TemplateError("模板沒有代號")
    name = template.get("name")
    if not isinstance(name, str) or not name.strip():
        raise TemplateError("模板沒有名稱")
    name = name.strip()[:MAX_NAME]
    text = texttrack.clean_text(template.get("text")) or "文字"
    try:
        duration = float(template.get("duration", texttrack.DEFAULT_SECONDS))
    except (TypeError, ValueError):
        raise TemplateError(f"「{name}」的長度不是數字") from None
    if not 0.5 <= duration <= 30:
        raise TemplateError(f"「{name}」的長度要在 0.5～30 秒之間")
    if not isinstance(template.get("style", {}), Mapping):
        raise TemplateError(f"「{name}」的樣式要是 dict")
    tip = template.get("tip") if isinstance(template.get("tip"), str) else ""
    return {"code": code, "name": name, "tip": tip, "text": text[:texttrack.MAX_CHARS],
            "duration": round(duration, 3), "style": style_of(template.get("style") or {})}


def normalize_user(items) -> list:
    """設定檔裡自己的模板：整理好的清單（壞掉的、不是自己代號的、重複代號的略過；最多 MAX_USER 個）。"""
    out, seen = [], set()
    for item in items if isinstance(items, list) else []:
        try:
            t = normalize(item)
        except TemplateError:
            continue
        if not t["code"].startswith(USER_PREFIX) or t["code"] in seen:
            continue
        seen.add(t["code"])
        out.append(t)
        if len(out) >= MAX_USER:
            break
    return out


def all_templates(user_items=None) -> list:
    """內建＋自己的（整理過）。"""
    return [normalize(t) for t in BUILTIN] + normalize_user(user_items)


def find(code, user_items=None):
    """照代號找模板（找不到回傳 None）。"""
    return next((t for t in all_templates(user_items) if t["code"] == code), None)


def _compact(item: dict) -> dict:
    """跟預設一樣的樣式欄位不記（同 texttrack.normalize_item）。"""
    return {k: v for k, v in item.items() if k not in texttrack.DEFAULTS or v != texttrack.DEFAULTS[k]}


def item_for(template, at: float, total: float) -> dict:
    """照模板在 at 秒放一段文字（預設字、預設長度；片尾不夠就放到片尾）。"""
    t = normalize(template)
    base = texttrack.new_text(at, total, t["text"])
    base["duration"] = round(max(min(t["duration"], float(total) - base["at"]), texttrack.MIN_SECONDS), 3)
    return texttrack.normalize_item(_compact(dict(base, **t["style"])), total)


def apply(template, item: Mapping) -> dict:
    """
    選取那段文字換成模板的樣式，回傳新的 dict（不改原本的）：字、時間、不認得的欄位照留；
    自己拖過的位置（pos）在模板換了位置時拿掉（照模板的位置放），位置一樣就照留。
    """
    t = normalize(template)
    out = {k: v for k, v in dict(item).items() if k not in texttrack.STYLE_KEYS}
    if item.get("pos") is not None and style_of(item)["place"] != t["style"]["place"]:
        out.pop("pos", None)
    return _compact(dict(out, **t["style"]))


def matches(template, item: Mapping | None) -> bool:
    """這段文字是不是正好是這個模板的樣子（字、時間不算；拖過位置就不算）。"""
    if not item or item.get("pos") is not None:
        return False
    try:
        return style_of(item) == normalize(template)["style"]
    except TemplateError:
        return False


def current(templates, item: Mapping | None) -> str:
    """選取那段文字正好是哪一個模板的代號；都不是回傳 ""。"""
    return next((t["code"] for t in templates if matches(t, item)), "")


def capture(name, user_items, item: Mapping) -> dict:
    """
    把選取那段文字的樣子（樣式、字、長度）存成自己的模板。name 跟自己的同名就覆蓋那一個（沿用代號）；
    回傳 {"items"（設定檔要存的整份）, "template"}。內建名稱、超過 MAX_USER 個拋 TemplateError。
    """
    name = (name or "").strip()[:MAX_NAME] if isinstance(name, str) else ""
    if not name:
        raise TemplateError("模板要有名稱")
    if name in {t["name"] for t in BUILTIN}:
        raise TemplateError(f"「{name}」是內建模板的名稱，換一個名字")
    items = normalize_user(user_items)
    same = next((t for t in items if t["name"] == name), None)
    if same is None and len(items) >= MAX_USER:
        raise TemplateError(f"自己的文字模板最多 {MAX_USER} 個，先刪掉用不到的")
    used = {t["code"] for t in items}
    code = same["code"] if same else next(f"{USER_PREFIX}{n}" for n in range(1, MAX_USER + 2)
                                          if f"{USER_PREFIX}{n}" not in used)
    duration = min(max(float(item.get("duration", texttrack.DEFAULT_SECONDS)), 0.5), 30.0)
    template = normalize({"code": code, "name": name, "tip": "", "text": item.get("text"),
                          "duration": duration, "style": style_of(item)})
    items = [template if t["code"] == code else t for t in items] if same else items + [template]
    return {"items": items, "template": template}


def remove(code, user_items=None) -> list:
    """刪掉自己的模板 code，回傳新的清單（內建的刪不掉：清單不變）。"""
    return [t for t in normalize_user(user_items) if t["code"] != code]


def describe(template) -> list:
    """模板內容一行一項（清單旁邊的說明）：位置與字級、顏色、底板、動畫、長度。"""
    t = normalize(template)
    s = t["style"]
    lines = [f"位置：{texttrack.PLACE_NAMES[s['place']]}，字級 {s['size']:g}%" + ("、粗體" if s["bold"] else "")]
    lines.append(f"顏色：{colornames.label(s['color'])}" + ("" if s["box"] else f"，邊框 {s['stroke']}"))
    lines.append(f"底板：{'半透明 ' + str(s['box_opacity']) + '%' if s['box'] else '沒有'}")
    if s["anim_in"] == "none" and s["anim_out"] == "none":
        lines.append("動畫：沒有")
    else:
        lines.append(f"動畫：{cueanim.IN_KINDS[s['anim_in']]}／{cueanim.OUT_KINDS[s['anim_out']]}"
                     f"（{s['anim_seconds']:g} 秒）")
    lines.append(f"預設放 {t['duration']:g} 秒")
    return lines

# -*- coding: utf-8 -*-
"""
專案模板（剪輯器 E-13h1，像剪映的「剪同款」、Premiere 的範本專案）：一鍵把一整套「看起來的樣子」套到專案上，
套完照樣能自己微調；也可以把目前的專案存成自己的模板。

一個模板管四件事（都是 E-13b～e 已經有的設定）：

- 字幕外觀：字級、顏色、邊框、上下位置、重點字顏色、動態字幕（E-13b1 樣式模板）、
  底條（E-13b2，`box_*`）、整份的入場出場動畫（E-13d1，`anim_*`）。
- 整支的轉場：種類與長度（E-13c1；個別接縫自己改過的〔E-13c2〕照留，那是使用者對某一刀的決定）。
- 主片的畫面特效（E-13e1／e3）：整份換成模板的（模板沒有特效＝拿掉）。

**不動使用者自己的內容**：字幕文字、剪點、素材軌、字型、重點字詞清單、水平位置
（同 `styletemplates.KEEP`）。

E-13h2a 加第五件：**文字**——片頭／片尾放哪幾個文字模板（E-13f2，例如教學＝片頭「章節標題」、
直式短片＝片尾「片尾感謝」）。模板放的那幾段帶 `TEXT_MARK`（"<片頭或片尾>:<文字模板代號>"）；
換模板時拿掉上一個模板放的、**字沒改過的**那幾段，字改過的當成使用者自己的內容照留（拿掉記號），
使用者自己加的文字一律不動。還沒開影片（沒有片長）不放文字。

E-13h2b3 加第六件：**畫面比例**（`canvasaspect` 的代號）。直式短片＝9:16，其他內建的照原片；舊的自己的模板
沒記比例＝照原片。比對時沒給現在的比例（aspect=None）就不比這一項。

自己的模板存在設定檔 `qt_project_templates`（清單，存讀由介面做）；這裡只管格式檢查與整理，
壞掉的那一筆略過、不讓整份設定打不開。

模板裡的顏色是字幕本身的顏色（素材內容），不是介面顏色，所以不走 designtokens。
零 GUI 依賴、不 import config。介面在 gui_qt/project_templates.py。
"""
from __future__ import annotations

import copy
from typing import Mapping

from subtitle import assemble, canvasaspect, cueanim, exporter, styletemplates, subbox, texttemplates, texttrack, vfx

CONFIG_KEY = "qt_project_templates"
MAX_USER = 30          # 自己的模板最多幾個
MAX_NAME = 20          # 名稱最多幾個字
USER_PREFIX = "user:"  # 自己的模板代號開頭（跟內建的分開）
TEXT_MARK = "project_text"   # 專案模板放的文字段帶這個欄位："start:chapter"
WHERE = (("start", "片頭"), ("end", "片尾"))
WHERE_NAMES = dict(WHERE)
MAX_TEXTS = 4          # 一個模板最多放幾段文字

# 模板會換掉的字幕欄位：底條與動畫（沒寫＝關掉，不沿用套用前的）
BOX_KEYS = ("box_enabled", "box_color", "box_opacity", "box_padding")
ANIM_KEYS = ("anim_in", "anim_out", "anim_seconds")
# 字幕外觀：樣式的基本欄位扣掉使用者自己的內容（不認得的欄位不算外觀，照留不比）
_BASE_KEYS = tuple(k for k in exporter.clean_style({}) if k not in styletemplates.KEEP)


def _look(code, box=None, anim=None):
    """內建模板的字幕外觀：樣式模板 code ＋ 底條 ＋ 動畫。"""
    look = dict(styletemplates.TEMPLATE[code]["style"])
    if box:
        look.update(subbox.style_fields(dict(box, enabled=True)))
    if anim:
        look.update({"anim_in": anim[0], "anim_out": anim[1], "anim_seconds": anim[2]})
    return look


BUILTIN = (
    {"code": "shorts", "name": "直式短片", "tip": "9:16 直式畫布、大字粗邊放高一點、字幕彈出、硬切、畫面高對比一點：抖音、Reels、Shorts",
     "look": _look("vertical", anim=("pop", "fade", 0.2)),
     "seam": {"type": "", "duration": 0.5}, "effects": [{"kind": "punch", "amount": 30}],
     "texts": [{"where": "end", "template": "thanks"}], "aspect": "9:16"},
    {"code": "talk", "name": "口播", "tip": "白字重點色、半透明底條、字幕淡入淡出、硬切：講解、開箱、知識型影片",
     "look": _look("talk", box={"color": "#000000", "opacity": 55, "padding": 12}, anim=("fade", "fade", 0.2)),
     "seam": {"type": "", "duration": 0.5}, "effects": [],
     "texts": [{"where": "start", "template": "lower_third"}]},
    {"code": "tutorial", "name": "教學", "tip": "白字黑邊、字幕從下面浮出、段落之間溶接、畫面銳利一點：教學與操作示範",
     "look": _look("classic", anim=("rise", "fade", 0.3)),
     "seam": {"type": "dissolve", "duration": 0.4}, "effects": [{"kind": "sharpen", "amount": 30}],
     "texts": [{"where": "start", "template": "chapter"}]},
    {"code": "vlog", "name": "Vlog", "tip": "暖色加一點暈影、細白字、段落之間溶接、字幕淡入淡出：生活記錄、旅行",
     "look": _look("cinema", anim=("fade", "fade", 0.4)),
     "seam": {"type": "dissolve", "duration": 0.8},
     "effects": [{"kind": "warm", "amount": 40}, {"kind": "vignette", "amount": 30}],
     "texts": [{"where": "start", "template": "title"}]},
    {"code": "cinema", "name": "電影感", "tip": "細字壓低、段落之間黑場、暈影：短片、作品集",
     "look": _look("cinema", anim=("fade", "fade", 0.5)),
     "seam": {"type": "fadeblack", "duration": 1.0}, "effects": [{"kind": "vignette", "amount": 50}],
     "texts": [{"where": "start", "template": "title"}, {"where": "end", "template": "thanks"}]},
)
BUILTIN_CODES = tuple(t["code"] for t in BUILTIN)


class TemplateError(ValueError):
    pass


# ----- 格式 -------------------------------------------------------------------------

def look_of(style: Mapping | None) -> dict:
    """樣式裡「模板管的」那些欄位（整理過）：外觀、底條、動畫；使用者自己的內容（KEEP）不算。"""
    style = exporter.clean_style(dict(style or {}))
    look = {k: style[k] for k in _BASE_KEYS}
    look.update(subbox.style_fields({k[4:]: style[k] for k in BOX_KEYS if k in style}))
    anim = cueanim.settings(style)
    if anim["in"] != "none" or anim["out"] != "none":
        look.update({"anim_in": anim["in"], "anim_out": anim["out"], "anim_seconds": anim["seconds"]})
    return look


def _seam(seam) -> dict:
    if not isinstance(seam, Mapping):
        raise TemplateError("轉場要是 dict")
    kind = seam.get("type") or ""
    if kind and kind not in assemble.TRANSITIONS:
        raise TemplateError(f"不認得的轉場：{kind!r}")
    try:
        duration = round(float(seam.get("duration", 0.5)), 3)
    except (TypeError, ValueError):
        raise TemplateError("轉場長度不是數字") from None
    if not assemble.MIN_TRANSITION <= duration <= assemble.MAX_TRANSITION:
        raise TemplateError(f"轉場長度要在 {assemble.MIN_TRANSITION:g}～{assemble.MAX_TRANSITION:g} 秒之間")
    return {"type": kind, "duration": duration}


def _texts(texts) -> list:
    """模板的文字：[{"where": "start"|"end", "template": 內建文字模板代號}]（同一個位置同一個模板只算一次）。"""
    if texts is None:
        return []
    if not isinstance(texts, list):
        raise TemplateError("文字要是清單")
    out = []
    for entry in texts:
        if not isinstance(entry, Mapping) or entry.get("where") not in WHERE_NAMES \
                or entry.get("template") not in texttemplates.BUILTIN_CODES:
            raise TemplateError(f"不認得的文字：{entry!r}（位置要是片頭／片尾、文字模板要是內建的）")
        clean = {"where": entry["where"], "template": entry["template"]}
        if clean not in out:
            out.append(clean)
    if len(out) > MAX_TEXTS:
        raise TemplateError(f"文字最多 {MAX_TEXTS} 段")
    return out


def mark_of(entry) -> str:
    return f"{entry['where']}:{entry['template']}"


def text_item(entry, total: float) -> dict:
    """模板的一段文字在這支片子上放成什麼（片頭＝0 秒起；片尾＝結束在片尾），帶 TEXT_MARK。"""
    tpl = texttemplates.find(entry["template"])
    total = float(total)
    at = 0.0 if entry["where"] == "start" else max(0.0, total - tpl["duration"])
    item = texttemplates.item_for(tpl, at, total)
    item[TEXT_MARK] = mark_of(entry)
    return item


def _untouched(item, total) -> bool:
    """專案模板放的這段字沒改過（字還是文字模板的預設字）：換模板時可以拿掉。"""
    mark = item.get(TEXT_MARK)
    if not isinstance(mark, str) or ":" not in mark:
        return False
    tpl = texttemplates.find(mark.split(":", 1)[1])
    return tpl is not None and texttrack.clean_text(item.get("text")) == tpl["text"]


def _marks(texts) -> list:
    return sorted(i[TEXT_MARK] for i in texts or [] if isinstance(i, Mapping) and isinstance(i.get(TEXT_MARK), str))


def normalize(template) -> dict:
    """檢查並整理一個模板（內建或自己的），回傳新的 dict；不合理拋 TemplateError。"""
    if not isinstance(template, Mapping):
        raise TemplateError("模板要是 dict")
    code = template.get("code")
    if not isinstance(code, str) or not code:
        raise TemplateError("模板沒有代號")
    name = template.get("name")
    if not isinstance(name, str) or not name.strip():
        raise TemplateError("模板沒有名稱")
    name = name.strip()[:MAX_NAME]
    look = template.get("look")
    if not isinstance(look, Mapping):
        raise TemplateError(f"「{name}」沒有字幕外觀")
    try:
        effects = vfx.changes(template.get("effects") or [])
    except vfx.VfxError as exc:
        raise TemplateError(f"「{name}」的畫面特效不對：{exc}") from None
    tip = template.get("tip") if isinstance(template.get("tip"), str) else ""
    return {"code": code, "name": name, "tip": tip, "look": look_of(look),
            "seam": _seam(template.get("seam") or {}), "effects": effects, "texts": _texts(template.get("texts")),
            "aspect": canvasaspect.normalize(template.get("aspect"))}


def normalize_user(items) -> list:
    """設定檔裡自己的模板：整理好的清單（壞掉的、內建代號的、重複代號的略過；最多 MAX_USER 個）。"""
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


# ----- 套用、比對 -------------------------------------------------------------------

def apply(template, style=None, seam=None, effects=None, texts=None, total=None, aspect=None) -> dict:
    """
    把模板套上去。回傳 {"style", "seam", "effects"}：
    - style：使用者自己的內容（字型、重點字詞、水平位置）與不認得的欄位照留；外觀、底條、動畫換成模板的
      （模板沒有底條／動畫＝關掉）。
    - seam：整支的種類與長度換成模板的；個別接縫（"seams"）照留。
    - effects：整份換成模板的。
    - texts（E-13h2a）：有片長（total）才換——上一個模板放的、字沒改過的拿掉；字改過的留著（拿掉記號，
      從此是使用者自己的）；使用者自己加的不動；再放這個模板的片頭／片尾文字。沒片長：texts 原樣。
    - aspect（E-13h2b3）：換成模板的畫面比例。
    """
    t = normalize(template)
    current = exporter.clean_style(dict(style or {}))
    merged = {k: v for k, v in current.items() if k not in BOX_KEYS + ANIM_KEYS}
    merged.update(t["look"])  # look 本來就不含使用者自己的內容（KEEP），那幾項照留
    new_seam = dict(t["seam"])
    if isinstance(seam, Mapping) and seam.get("seams"):
        new_seam["seams"] = copy.deepcopy(list(seam["seams"]))
    new_texts = [dict(i) for i in texts or []]
    if total and float(total) > 0:
        kept = []
        for item in new_texts:
            if TEXT_MARK in item:
                if _untouched(item, total):
                    continue
                item.pop(TEXT_MARK)
            kept.append(item)
        new_texts = kept + [text_item(e, total) for e in t["texts"]]
    return {"style": exporter.clean_style(merged), "seam": new_seam, "effects": list(t["effects"]),
            "texts": new_texts, "total": total, "aspect": t["aspect"]}


def matches(template, style=None, seam=None, effects=None, texts=None, total=None, aspect=None) -> bool:
    """現在的樣子是不是正好是這個模板（微調過任何一項就不算；有片長時模板放的文字也要對得上）。"""
    t = normalize(template)
    try:
        now_seam = _seam(seam or {})
        now_effects = vfx.changes(effects or [])
    except (TemplateError, vfx.VfxError):
        return False
    if total and float(total) > 0 and _marks(texts) != sorted(mark_of(e) for e in t["texts"]):
        return False
    if aspect is not None and canvasaspect.normalize(aspect) != t["aspect"]:  # E-13h2b3
        return False
    return look_of(style) == t["look"] and now_seam == t["seam"] and now_effects == t["effects"]


def current(templates, style=None, seam=None, effects=None, texts=None, total=None, aspect=None) -> str:
    """現在正好是哪一個模板的代號；都不是回傳 ""。"""
    return next((t["code"] for t in templates if matches(t, style, seam, effects, texts, total, aspect)), "")


# ----- 自己的模板 -------------------------------------------------------------------

def capture(name, user_items=None, style=None, seam=None, effects=None, texts=None, total=None, aspect=None) -> dict:
    """
    把目前的樣子存成自己的模板。name 跟已有的（自己的）同名就覆蓋那一個（沿用代號）；
    回傳新的整份清單（設定檔要存的）與這一個：{"items", "template"}。超過 MAX_USER 個拋 TemplateError。
    文字：記下目前片子上「專案模板放的」那幾段是哪個位置、哪個文字模板（自己加的文字是內容，不算樣子）。
    """
    name = (name or "").strip()[:MAX_NAME] if isinstance(name, str) else ""
    if not name:
        raise TemplateError("模板要有名稱")
    if name in {t["name"] for t in BUILTIN}:
        raise TemplateError(f"「{name}」是內建模板的名稱，換一個名字")
    items = normalize_user(user_items)
    same = next((t for t in items if t["name"] == name), None)
    if same is None and len(items) >= MAX_USER:
        raise TemplateError(f"自己的模板最多 {MAX_USER} 個，先刪掉用不到的")
    used = {t["code"] for t in items}
    code = same["code"] if same else next(f"{USER_PREFIX}{n}" for n in range(1, MAX_USER + 2)
                                          if f"{USER_PREFIX}{n}" not in used)
    seam = _seam({k: v for k, v in (seam or {}).items() if k != "seams"} if isinstance(seam, Mapping) else {})
    template = normalize({"code": code, "name": name, "tip": "", "look": look_of(style),
                          "seam": seam, "effects": effects or [], "texts": _captured_texts(texts),
                          "aspect": canvasaspect.normalize(aspect)})
    if same:
        items = [template if t["code"] == code else t for t in items]
    else:
        items.append(template)
    return {"items": items, "template": template}


def _captured_texts(texts) -> list:
    out = []
    for mark in _marks(texts):
        where, _sep, code = mark.partition(":")
        entry = {"where": where, "template": code}
        if where in WHERE_NAMES and code in texttemplates.BUILTIN_CODES and entry not in out:
            out.append(entry)
    return out[:MAX_TEXTS]


def remove(code, user_items=None) -> list:
    """刪掉自己的模板 code，回傳新的清單（內建的刪不掉：清單不變）。"""
    return [t for t in normalize_user(user_items) if t["code"] != code]


# ----- 說明 -------------------------------------------------------------------------

def describe(template) -> list:
    """模板內容一行一項（給清單旁邊的說明看）：字幕、底條、動畫、轉場、特效。"""
    t = normalize(template)
    look = exporter.clean_style(dict(t["look"]))
    lines = [f"字幕：{look['font_size']} 級、{'上方' if look['position_y'] < 0.34 else '下方'}"
             + ("、重點字上色" if look["emphasis_enabled"] else "")
             + ("、逐字上色" if look["dynamic_mode"] == "karaoke" else "")]
    box = subbox.settings(look)
    lines.append(f"底條：{'半透明 ' + str(box['opacity']) + '%' if box['enabled'] else '沒有'}")
    anim = cueanim.settings(look)
    if anim["in"] == "none" and anim["out"] == "none":
        lines.append("字幕動畫：沒有")
    else:
        lines.append(f"字幕動畫：{cueanim.IN_KINDS[anim['in']]}／{cueanim.OUT_KINDS[anim['out']]}（{anim['seconds']:g} 秒）")
    kind = t["seam"]["type"]
    lines.append("轉場：硬切" if not kind
                 else f"轉場：{assemble.TRANSITIONS[kind][0]} {t['seam']['duration']:g} 秒")
    lines.append(f"畫面特效：{vfx.describe(t['effects']) or '沒有'}")
    names = [f"{WHERE_NAMES[e['where']]}「{texttemplates.find(e['template'])['name']}」" for e in t["texts"]]
    lines.append(f"文字：{'、'.join(names) if names else '沒有'}")
    if t["aspect"] != canvasaspect.DEFAULT:  # E-13h2b3：照原片不寫（不換比例的模板說明照舊）
        lines.append(f"畫面比例：{canvasaspect.label(t['aspect'])}")
    return lines

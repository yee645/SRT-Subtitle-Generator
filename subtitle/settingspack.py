# -*- coding: utf-8 -*-
"""
剪輯器 E-16h：設定包匯出／匯入（第二次群體試用評估：小組要大家的字幕樣式、詞庫、輸出規格一樣，現在只能一個一個設）。

一個設定包＝一個 JSON 檔（副檔名 `.srtpack`），分幾組，匯出、匯入都可以只勾幾組：

* corrections 自動修正詞庫：`corrections`。匯入是**合併**（同一個「尋找」用設定包的，其他照留）。
* style 字幕樣式與習慣：`subtitle_style`、`segmentation`、`punctstyle`、`presets`、`active_preset`。
* output 輸出規格：`automation`（不含輸出資料夾：那是這台電腦的路徑）、`qt_output_spec`、`qt_burn_cuts`、`shorts`。
* branding 品牌套版：`branding`（片頭、片尾、浮水印的路徑是匯出那台電腦上的位置：匯入後找不到的會講）。
* privacy 隱私設定：`qt_privacy`。
* glossary 翻譯術語表（E-23d）：`translate` 裡**只帶** `glossary`（服務、網址、模型、金鑰都不帶）。匯入是**合併**
  （同一個原文用設定包的譯法，其他原本的行照留）。

**不含金鑰**：轉寫、AI 的設定整組不收，翻譯只收術語表；而且不管哪一組，名字裡有 key、token、secret、password 的欄位一律拿掉
（寧可漏帶、不可外洩）。匯入時也再擦一次，別人做的設定包夾帶金鑰也不會寫進來。

* `build(config, groups)` → 設定包（dict）。`dumps(pack)` → 文字。
* `parse(text)` → (設定包, 問題)；不是設定包丟 PackError。
* `apply(config, pack, groups, exists)` → (改了哪些設定, 提醒)：直接改 config（呼叫端給的是這次開啟的那一份）；
  型別跟目前設定不合的略過並講。
* `describe(pack)`：匯入前給人看的那幾行。

零 GUI 依賴、不 import config。
"""
from __future__ import annotations

import copy
import datetime
import json
import os
import re

from . import glossary
from .textedit import normalize_correction_rules

FORMAT = "srt-subtitle-generator-settings-pack"
VERSION = 1
EXTENSION = ".srtpack"
GROUPS = (
    ("corrections", "自動修正詞庫", ("corrections",)),
    ("style", "字幕樣式與習慣", ("subtitle_style", "segmentation", "punctstyle", "presets", "active_preset")),
    ("output", "輸出規格", ("automation", "qt_output_spec", "qt_burn_cuts", "shorts")),
    ("branding", "品牌套版", ("branding",)),
    ("privacy", "隱私設定", ("qt_privacy",)),
    ("glossary", "翻譯術語表", ("translate",)),  # E-23d：只帶術語表（ONLY_FIELDS），不帶翻譯服務、網址、金鑰
)
GROUP_NAMES = {code: name for code, name, _keys in GROUPS}
GROUP_KEYS = {code: keys for code, _name, keys in GROUPS}
LOCAL_ONLY_FIELDS = {"automation": ("output_dir",)}  # 這台電腦才有意義的路徑：不帶
ONLY_FIELDS = {"translate": ("glossary",)}  # 這些設定只帶列出來的欄位（其他欄位不匯出、匯入時也略過）
BRANDING_PATHS = ("intro_path", "outro_path", "watermark_path")
_SECRET = re.compile(r"key|token|secret|password|passwd", re.IGNORECASE)


class PackError(ValueError):
    pass


def scrub(value):
    """拿掉名字像金鑰的欄位（遞迴）；回傳新的值。"""
    if isinstance(value, dict):
        return {k: scrub(v) for k, v in value.items() if not _SECRET.search(str(k))}
    if isinstance(value, list):
        return [scrub(v) for v in value]
    return copy.deepcopy(value)


def _only_fields(key, value):
    """ONLY_FIELDS 列到的設定只留那幾個欄位（沒有就回傳 None：這一項不帶）；其他設定原樣回傳。"""
    if key not in ONLY_FIELDS:
        return value
    if not isinstance(value, dict):
        return None
    kept = {f: value[f] for f in ONLY_FIELDS[key] if value.get(f)}
    return kept or None


def _merge_glossary(current, incoming):
    """術語表合併：同一個原文用設定包的譯法，其他原本的行照留（含註解），設定包的行接在後面。"""
    incoming = str(incoming or "").strip()
    sources = {src.casefold() for src, _dst in glossary.parse(incoming)}
    kept = [line for line in str(current or "").splitlines()
            if line.strip() and not (glossary.parse(line) and glossary.parse(line)[0][0].casefold() in sources)]
    return "\n".join(kept + incoming.splitlines())


def available(config):
    """目前的設定裡有東西可以匯出的組（術語表空白的不算）。"""
    return {code for code, _name, keys in GROUPS
            if any(key in (config or {}) and _only_fields(key, config[key]) is not None for key in keys)}


def build(config, groups=None, now=None):
    """從目前的設定做一個設定包（groups 省略＝全部）。沒有的設定就不放。"""
    groups = [g for g in (groups or GROUP_KEYS) if g in GROUP_KEYS]
    sections = {}
    for group in groups:
        part = {}
        for key in GROUP_KEYS[group]:
            if key not in (config or {}):
                continue
            value = _only_fields(key, scrub(config[key]))
            if value is None:
                continue
            if isinstance(value, dict):
                for field in LOCAL_ONLY_FIELDS.get(key, ()):
                    value.pop(field, None)
            part[key] = value
        if part:
            sections[group] = part
    if not sections:
        raise PackError("沒有可以匯出的設定：至少勾一組")
    stamp = (now or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M")
    return {"format": FORMAT, "version": VERSION, "created": stamp, "sections": sections}


def dumps(pack):
    return json.dumps(pack, ensure_ascii=False, indent=2)


def parse(text):
    """讀設定包文字：回傳 (設定包, 問題)。不是設定包、版本太新丟 PackError。"""
    try:
        data = json.loads(text.lstrip("\ufeff") if isinstance(text, str) else text)
    except ValueError as exc:
        raise PackError(f"這個檔不是設定包（讀不出 JSON：{exc}）") from exc
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise PackError("這個檔不是這個程式匯出的設定包")
    if not isinstance(data.get("version"), int) or data["version"] > VERSION:
        raise PackError("設定包是比較新的版本做的：請先更新程式再匯入")
    sections = data.get("sections")
    if not isinstance(sections, dict):
        raise PackError("設定包裡沒有設定")
    problems, clean = [], {}
    for group, part in sections.items():
        if group not in GROUP_KEYS or not isinstance(part, dict):
            problems.append(f"不認得的一組「{group}」，略過")
            continue
        keep = {k: _only_fields(k, v) for k, v in part.items() if k in GROUP_KEYS[group]}
        keep = {k: v for k, v in keep.items() if v is not None}
        problems += [f"「{GROUP_NAMES[group]}」裡不認得的「{k}」，略過" for k in part if k not in GROUP_KEYS[group]]
        if keep:
            clean[group] = scrub(keep)
    return dict(data, sections=clean), "；".join(problems)


def _same_type(current, new):
    if current is None:
        return True
    if isinstance(current, bool) or isinstance(new, bool):
        return isinstance(current, bool) and isinstance(new, bool)
    if isinstance(current, (int, float)):
        return isinstance(new, (int, float))
    return isinstance(new, type(current))


def _merge_corrections(current, incoming):
    """詞庫合併：同一個「尋找」用設定包的，其他照留（順序：原本的在前，新的接在後面）。"""
    incoming = normalize_correction_rules(incoming)
    finds = {(r.get("find"), bool(r.get("case"))) for r in incoming}
    kept = [r for r in normalize_correction_rules(current) if (r.get("find"), bool(r.get("case"))) not in finds]
    return normalize_correction_rules(kept + incoming)


def apply(config, pack, groups=None, exists=os.path.exists):
    """
    把設定包套進 config（直接改）：回傳 (改了哪些設定的清單, 提醒清單)。dict 的設定逐欄蓋過（設定包沒寫的欄位照留），
    詞庫合併，其他整個換掉。型別跟目前設定不合的略過。
    """
    sections = (pack or {}).get("sections") or {}
    groups = [g for g in (groups or sections) if g in sections]
    changed, notes = [], []
    for group in groups:
        for key, value in sections[group].items():
            value = _only_fields(key, scrub(value))
            if value is None:
                continue
            current = config.get(key)
            if not _same_type(current, value):
                notes.append(f"「{key}」的格式跟這台的設定不合，略過")
                continue
            if key == "corrections":
                new = _merge_corrections(current, value)
            elif key == "translate":  # E-23d：只動術語表，翻譯服務等其他欄位照留
                new = dict(current or {})
                new["glossary"] = _merge_glossary(new.get("glossary"), value.get("glossary"))
            elif isinstance(current, dict) and isinstance(value, dict):
                new = dict(current)
                for field in LOCAL_ONLY_FIELDS.get(key, ()):
                    value.pop(field, None)
                new.update(value)
            else:
                new = value
            if new != current:
                config[key] = new
                changed.append(key)
            if key == "branding":
                missing = [os.path.basename(new[f]) for f in BRANDING_PATHS if new.get(f) and not exists(new[f])]
                if missing:
                    notes.append("品牌套版的檔在這台電腦找不到：" + "、".join(missing) + "（到〔品牌套版〕重選）")
    return changed, notes


def describe(pack):
    """匯入前給人看：哪時候做的、有哪幾組、詞庫幾條。"""
    sections = (pack or {}).get("sections") or {}
    lines = [f"設定包（{pack.get('created', '時間不明')} 匯出）："]
    for code, name, _keys in GROUPS:
        if code in sections:
            extra = ""
            if code == "corrections":
                extra = f"（{len(normalize_correction_rules(sections[code].get('corrections')))} 條）"
            elif code == "glossary":
                extra = f"（{len(glossary.parse((sections[code].get('translate') or {}).get('glossary')))} 組）"
            lines.append(f"・{name}{extra}")
    lines.append("不含任何金鑰。")
    return "\n".join(lines)

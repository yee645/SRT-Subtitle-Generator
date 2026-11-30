# -*- coding: utf-8 -*-
"""
剪輯器 E-11e1：切片籃——從一支長片標多段，一次輸出多支。

阿凱、阿哲（切片師）：現在每切一支要剪頭尾、輸出、清剪點重來。切片籃照 Premiere 的「子片段／匯出佇列」：
標入點、出點 → 加進切片籃（可以取名字），一段一段累積，最後一次輸出成多支檔（每支旁邊附對齊好的字幕）。

一段＝{"start": 秒, "end": 秒, "name": 名字（可以空白，輸出時用「片段01」）}，時間是主片的秒數。
存在專案的 "basket"（選填，沒有就不寫，舊專案與舊程式照舊）。插入（E-10f2）時照 `insertclip.shift_time` 推。

只放資料與純計算（零 GUI 依賴、不 import config）；介面在 `gui_qt/basket_list.py`，輸出在 `gui_qt/player.py`。
"""
import math
import os
import re

MIN_CLIP = 0.1  # 一段至少多長（秒）
_BAD_NAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


class BasketError(ValueError):
    pass


def _seconds(value, what):
    try:
        t = float(value)
    except (TypeError, ValueError):
        raise BasketError(f"{what}要是秒數") from None
    if not math.isfinite(t):
        raise BasketError(f"{what}要是秒數")
    return t


def normalize_item(item, duration=None, what="這一段"):
    """檢查一段、整理成 {"start", "end", "name"}（時間到毫秒、夾在片長內）；不合理丟 BasketError。"""
    if not isinstance(item, dict) or "start" not in item or "end" not in item or set(item) - {"start", "end", "name"}:
        raise BasketError(f"{what}要是 {{\"start\", \"end\", \"name\"}}")
    start = max(_seconds(item["start"], f"{what}的開始"), 0.0)
    end = _seconds(item["end"], f"{what}的結束")
    if duration:
        end = min(end, float(duration))
    if end - start < MIN_CLIP - 1e-9:
        raise BasketError(f"{what}太短（至少 {MIN_CLIP:g} 秒）")
    name = item.get("name", "")
    if not isinstance(name, str):
        raise BasketError(f"{what}的名字要是文字")
    return {"start": round(start, 3), "end": round(end, 3), "name": " ".join(name.split())}


def normalize(items, duration=None):
    """整份切片籃：順序照加進來的（使用者自己排），一段一段檢查。"""
    if not isinstance(items, (list, tuple)):
        raise BasketError("切片籃要是清單")
    return [normalize_item(item, duration, f"切片籃第 {n} 段") for n, item in enumerate(items, 1)]


def add(items, start, end, name="", duration=None):
    """加一段在最後：回傳 (新清單, 第幾個)。入點出點反了自動對調；太短丟 BasketError。"""
    start, end = sorted((_seconds(start, "入點"), _seconds(end, "出點")))
    item = normalize_item({"start": start, "end": end, "name": name}, duration)
    out = [dict(x) for x in items] + [item]
    return out, len(out) - 1


def remove(items, index):
    out = [dict(x) for x in items]
    if 0 <= index < len(out):
        del out[index]
    return out


def rename(items, index, name):
    out = [dict(x) for x in items]
    if 0 <= index < len(out):
        out[index]["name"] = " ".join(str(name or "").split())
    return out


def move(items, index, target):
    """第 index 段搬到第 target 個位置（夾在範圍內）。"""
    out = [dict(x) for x in items]
    if not 0 <= index < len(out):
        return out
    target = max(0, min(int(target), len(out) - 1))
    out.insert(target, out.pop(index))
    return out


def default_name(index):
    return f"片段{index + 1:02d}"


def display_name(items, index):
    return items[index].get("name") or default_name(index)


def _clock(seconds):
    tenths = int(round(max(float(seconds), 0.0) * 10))
    minutes, rest = divmod(tenths, 600)
    hours, minutes = divmod(minutes, 60)
    head = f"{hours}:{minutes:02d}" if hours else f"{minutes:02d}"
    return f"{head}:{rest // 10:02d}.{rest % 10}"


def label(items, index, two_lines=False):
    """
    清單上的一行：「01　開場　00:12.3–00:20.0（7.7 秒）」。two_lines：名字一行、時間一行（窄的面板用，
    長名字截掉也看得到長度）。
    """
    item = items[index]
    length = item["end"] - item["start"]
    span = f"{_clock(item['start'])}–{_clock(item['end'])}（{length:.1f} 秒）"
    head = f"{index + 1:02d}　{display_name(items, index)}"
    return f"{head}\n　　{span}" if two_lines else f"{head}　{span}"


def total_seconds(items):
    return round(sum(x["end"] - x["start"] for x in items), 3)


def safe_name(name):
    """檔名用：拿掉 Windows 不收的字元、頭尾的點與空白；整個不剩就是空字串。"""
    return _BAD_NAME.sub("_", str(name)).strip(" .")


def output_paths(items, folder, base, exists=os.path.exists):
    """
    每一段的輸出檔：「<資料夾>/<片名>_<名字>.mp4」（沒取名用「片段01」）。同一份清單裡同名的、資料夾裡已經
    有的，加「_2」「_3」…（不蓋掉任何檔案）。
    """
    taken = set()
    out = []
    for index in range(len(items)):
        stem = f"{base}_{safe_name(display_name(items, index)) or default_name(index)}"
        path = os.path.join(folder, stem + ".mp4")
        n = 2
        while path in taken or exists(path):
            path = os.path.join(folder, f"{stem}_{n}.mp4")
            n += 1
        taken.add(path)
        out.append(path)
    return out


def clip_timeline(media_path, item, adjust=None):
    """一段的多軌時間軸（給 `assemble.render`）：主片那一段，帶上主片的畫面調整。"""
    clip = {"path": media_path, "in": float(item["start"]), "out": float(item["end"])}
    if adjust:
        clip["adjust"] = dict(adjust)
    return {"main": [clip], "overlays": [], "music": []}


def clip_cues(cues, item):
    """這一段的字幕：時間改成從 0 開始；跨過頭尾的切掉外面那一截，整句在外面的不要。"""
    start, end = float(item["start"]), float(item["end"])
    out = []
    for cue in cues or ():
        a, b = max(float(cue["start"]), start), min(float(cue["end"]), end)
        if b - a < 0.05 or not str(cue.get("text", "")).strip():
            continue
        new = {k: v for k, v in cue.items() if k != "words"}
        new["start"], new["end"] = round(a - start, 3), round(b - start, 3)
        out.append(new)
    return out


def shift(items, at, length, shift_time):
    """插入（E-10f2）之後：每一段的頭尾照 shift_time 推（跨過插入點的那段會變長，把插進來的包進去）。"""
    return [dict(x, start=shift_time(x["start"], at, length), end=shift_time(x["end"], at, length)) for x in items]

# -*- coding: utf-8 -*-
"""
剪輯器 E-11e1：切片籃——從一支長片標多段，一次輸出多支。

阿凱、阿哲（切片師）：現在每切一支要剪頭尾、輸出、清剪點重來。切片籃照 Premiere 的「子片段／匯出佇列」：
標入點、出點 → 加進切片籃（可以取名字），一段一段累積，最後一次輸出成多支檔（每支旁邊附對齊好的字幕）。

一段＝{"start": 秒, "end": 秒, "name": 名字（可以空白，輸出時用「片段01」）}，時間是主片的秒數；
E-11e2 加選填的 "vertical": True（這一段輸出成 9:16 直式，照智慧剪輯「直式短片」的設定），橫式的不寫。
E-11j2 加選填的 "focus_x"：這一段自己的直式焦點（0～1、兩位小數；只有直式的段落才留，沒寫就用智慧剪輯的焦點）。
存在專案的 "basket"（選填，沒有就不寫，舊專案與舊程式照舊）。插入（E-10f2）時照 `insertclip.shift_time` 推。

只放資料與純計算（零 GUI 依賴、不 import config）；介面在 `gui_qt/basket_list.py`，輸出在 `gui_qt/player.py`。
"""
import math
import os
import re

MIN_CLIP = 0.1  # 一段至少多長（秒）
KEYS = {"start", "end", "name", "vertical", "focus_x"}
VERTICAL_TAG = "直式"  # 直式那幾支的檔名後面加「_直式」，跟同一段的橫式分得開
# E-33d：〔全部輸出…〕上面那一行，講字幕會不會燒進畫面（第 5 次群體試用：沒勾燒錄，做完才發現片上沒字幕）
BURN_ON = "字幕：燒進畫面（也附 .srt）"
BURN_OFF = "字幕：不燒進畫面，只附 .srt"
BURN_HOW = "要不要把字幕燒進畫面，看〔匯出〕「剪好的影片」那一格「字幕燒進畫面」（照字幕樣式燒）；每支旁邊都附一份對齊好的 .srt"


def burn_note(burn):
    """切片籃輸出時字幕燒不燒進畫面的那一行。"""
    return BURN_ON if burn else BURN_OFF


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
    if not isinstance(item, dict) or "start" not in item or "end" not in item or set(item) - KEYS:
        raise BasketError(f"{what}要是 {{\"start\", \"end\", \"name\"}}（可以加 \"vertical\"、\"focus_x\"）")
    start = max(_seconds(item["start"], f"{what}的開始"), 0.0)
    end = _seconds(item["end"], f"{what}的結束")
    if duration:
        end = min(end, float(duration))
    if end - start < MIN_CLIP - 1e-9:
        raise BasketError(f"{what}太短（至少 {MIN_CLIP:g} 秒）")
    name = item.get("name", "")
    if not isinstance(name, str):
        raise BasketError(f"{what}的名字要是文字")
    vertical = item.get("vertical", False)
    if not isinstance(vertical, bool):
        raise BasketError(f"{what}的直式要是 true／false")
    out = {"start": round(start, 3), "end": round(end, 3), "name": " ".join(name.split())}
    if vertical:  # 選填（E-11e2）：橫式的不寫，E-11e1 的專案照舊
        out["vertical"] = True
        if item.get("focus_x") is not None:  # 選填（E-11j2）：這段自己的焦點；橫式的段落用不到，不留
            out["focus_x"] = _focus(item["focus_x"], what)
    return out


def _focus(value, what="這一段"):
    if isinstance(value, bool):
        raise BasketError(f"{what}的焦點要是 0～1 的數字")
    try:
        focus = float(value)
    except (TypeError, ValueError):
        raise BasketError(f"{what}的焦點要是 0～1 的數字") from None
    if not 0.0 <= focus <= 1.0:  # NaN 也擋在這裡
        raise BasketError(f"{what}的焦點要是 0～1 的數字")
    return round(focus, 2)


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


def set_vertical(items, index, on):
    """第 index 段改成直式（on）或橫式（改回橫式時自己的焦點一起拿掉）。"""
    out = [dict(x) for x in items]
    if 0 <= index < len(out):
        out[index].pop("vertical", None)
        if on:
            out[index]["vertical"] = True
        else:
            out[index].pop("focus_x", None)
    return out


def set_focus(items, index, focus):
    """第 index 段（直式的）自己的焦點；focus 是 None 改回用智慧剪輯的焦點。橫式的段落不改。"""
    out = [dict(x) for x in items]
    if 0 <= index < len(out) and out[index].get("vertical"):
        out[index].pop("focus_x", None)
        if focus is not None:
            out[index]["focus_x"] = _focus(focus)
    return out


def focus_of(item, default):
    """這段輸出直式用的焦點：有自己的用自己的，沒有用 default（智慧剪輯的焦點）。"""
    return item["focus_x"] if item.get("vertical") and item.get("focus_x") is not None else default


def add_many(items, ranges, duration=None):
    """
    一次加好幾段（E-11e2：從標記、從審片選取的段落）：ranges＝[(開始, 結束, 名字), …]。太短的、跟切片籃
    裡已經有的一模一樣（起訖相同）的跳過。回傳 (新清單, 加了幾段, 跳過幾段)。
    """
    out = [dict(x) for x in items]
    seen = {(x["start"], x["end"]) for x in out}
    added = skipped = 0
    for start, end, name in ranges:
        try:
            a, b = sorted((_seconds(start, "開始"), _seconds(end, "結束")))
            item = normalize_item({"start": a, "end": b, "name": name or ""}, duration)
        except BasketError:
            skipped += 1
            continue
        if (item["start"], item["end"]) in seen:
            skipped += 1
            continue
        seen.add((item["start"], item["end"]))
        out.append(item)
        added += 1
    return out, added, skipped


def marker_ranges(markers, duration):
    """
    審片標記（M）→ 段落：每個標記到下一個標記（最後一個到片尾），名字用標記的備註。第一個標記之前的不算
    （標記是「從這裡開始」）。回傳 [(開始, 結束, 名字), …]。
    """
    times = sorted((float(m["t"]), str(m.get("note") or "")) for m in markers or ())
    out = []
    for n, (t, note) in enumerate(times):
        end = times[n + 1][0] if n + 1 < len(times) else float(duration or 0)
        if end - t >= MIN_CLIP - 1e-9:
            out.append((t, end, note))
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
    # 〔直式〕放在名字前面：長名字在窄的面板被截成「…」時照樣看得到
    tag = ""
    if item.get("vertical"):  # 有自己的焦點寫出來（E-11j2）
        tag = f"〔直式 {item['focus_x']:.2f}〕" if item.get("focus_x") is not None else "〔直式〕"
    head = f"{index + 1:02d}　{tag}{display_name(items, index)}"
    return f"{head}\n　　{span}" if two_lines else f"{head}　{span}"


def total_seconds(items):
    return round(sum(x["end"] - x["start"] for x in items), 3)


def safe_name(name):
    """檔名用：拿掉 Windows 不收的字元、頭尾的點與空白；整個不剩就是空字串。"""
    return _BAD_NAME.sub("_", str(name)).strip(" .")


def output_paths(items, folder, base, exists=os.path.exists, ext=".mp4"):
    """
    每一段的輸出檔：「<資料夾>/<片名>_<名字>.mp4」（沒取名用「片段01」）。同一份清單裡同名的、資料夾裡已經
    有的，加「_2」「_3」…（不蓋掉任何檔案）。ext（E-22a）：橫式照匯出設定的檔案類型；直式照舊 .mp4
    （直式短片另外照智慧剪輯的版式輸出，不看匯出設定）。
    """
    taken = set()
    out = []
    for index in range(len(items)):
        stem = f"{base}_{safe_name(display_name(items, index)) or default_name(index)}"
        if items[index].get("vertical"):
            stem += f"_{VERTICAL_TAG}"
        suffix = ".mp4" if items[index].get("vertical") else ext
        path = os.path.join(folder, stem + suffix)
        n = 2
        while path in taken or exists(path):
            path = os.path.join(folder, f"{stem}_{n}{suffix}")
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


# ---- E-16d1：切片籃套用片段內的剪點（第二次群體試用評估：贅字、停頓剪掉了，切片一輸出又回來） ----

def clip_keep(item, keep_all):
    """
    這一段裡要留的片段：整支的保留片段（`cutmarks.kept_segments` 的結果，照時間排）跟這一段的
    [start, end] 取交集；太短（不到 MIN_CLIP）的不要。keep_all 是 None＝沒有剪點，整段都留。
    """
    start, end = float(item["start"]), float(item["end"])
    if keep_all is None:
        return [(round(start, 3), round(end, 3))]
    out = []
    for a, b in sorted((float(a), float(b)) for a, b in keep_all):
        a, b = max(a, start), min(b, end)
        if b - a >= MIN_CLIP - 1e-9:
            out.append((round(a, 3), round(b, 3)))
    return out


def inner_cuts(item, keep_all):
    """這一段裡面剪掉幾處（頭尾剛好落在剪掉的地方不算：那只是這一段實際從哪裡開始）。"""
    return max(len(clip_keep(item, keep_all)) - 1, 0)


def cut_clip(timeline, cues, item, keep_all):
    """
    一段照時間軸輸出：timeline 是整支的多軌時間軸（主軌是整支原檔，可以帶疊加、音樂、文字；
    `assemble` 的格式），cues 是整支的字幕。回傳 {"timeline": 剪好的時間軸（從這一段的開頭算 0）,
    "cues": 對齊好的字幕, "dropped": 整句被剪掉幾句, "cut_count": 段內剪掉幾處}。
    素材照 `assemble.apply_cuts` 的規則跟著剪（段外的拿掉、音樂從進點起播）。整段都剪光時丟 BasketError。
    """
    from . import assemble
    keep = assemble.usable_keep(clip_keep(item, keep_all))
    if not keep:
        raise BasketError(f"「{item.get('name') or '這一段'}」整段都在剪掉的地方：沒有東西可以輸出")
    out = assemble.apply_cuts(timeline, keep)
    assemble.normalize(out)
    start, end = float(item["start"]), float(item["end"])
    inside = [c for c in cues or () if str(c.get("text", "")).strip()
              and min(float(c["end"]), end) - max(float(c["start"]), start) > 0]  # 段外的不算「被剪掉」
    new_cues, dropped = assemble.cut_cues(inside, keep)
    return {"timeline": out, "cues": new_cues, "dropped": dropped, "cut_count": len(keep) - 1}

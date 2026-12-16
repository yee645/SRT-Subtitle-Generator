# -*- coding: utf-8 -*-
"""
播放頭的規則（剪輯器版面 E-6a）：時間碼的寫法、逐格的步距、J／K／L 的速度。

只放純計算（零 GUI 依賴、不 import config）；按鍵與按鈕在 `gui_qt/editor.py`。
"""
import re

DEFAULT_FPS = 30.0
MIN_FPS, MAX_FPS = 1.0, 240.0
JKL_RATES = (1.0, 2.0, 4.0)   # L 每按一次快一級，到 4 倍為止
J_STEP_MS = 1000              # J：倒退 1 秒（按住會連續倒退）


def clean_fps(fps):
    """量到的影格率不合理（None、0、負的、超過 240、不是數字）就用 30。"""
    try:
        fps = float(fps)
    except (TypeError, ValueError):
        return DEFAULT_FPS
    if fps != fps or not MIN_FPS <= fps <= MAX_FPS:
        return DEFAULT_FPS
    return fps


def clock_text(seconds, decimals=0, pad=False):
    """
    E-25b：秒 → 「分:秒」，一小時以上「時:分:秒」（66 分 42 秒寫成 1:06:42，不寫 66:42）。
    decimals 是 1 時帶十分之一秒（四捨五入）；pad 時一小時內的分鐘補成兩位（播放器時間 01:23.4）。
    負的、None 當 0。
    """
    unit = 10 if decimals else 1
    total = int(round(max(float(seconds or 0.0), 0.0) * unit))
    whole, frac = divmod(total, unit)
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)
    tail = f"{secs:02d}" + (f".{frac}" if decimals else "")
    if hours:
        return f"{hours}:{minutes:02d}:{tail}"
    return f"{minutes:02d}:{tail}" if pad else f"{minutes}:{tail}"


def format_timecode(ms):
    """毫秒 → 「時:分:秒.百分之一秒」（00:01:02.45）；負的當 0。百分之一秒無條件捨去，不會進位成下一秒。"""
    ms = max(0, int(ms))
    hours, rest = divmod(ms, 3600000)
    minutes, rest = divmod(rest, 60000)
    seconds, rest = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{rest // 10:02d}"


def parse_timecode(text):
    """
    E-19g：使用者打的時間 → 毫秒；看不懂回傳 None。認得：
    「時:分:秒.小數」「分:秒」「秒」（可以有小數）；全形冒號、全形句點、全形數字、前後空白都可以。
    分、秒（有更大的單位時）要小於 60；負的、空的、科學記號回傳 None。
    """
    raw = str(text or "").strip().translate(_FULLWIDTH)
    match = _TIMECODE_INPUT.match(raw)
    if not match:
        return None
    hours, minutes, seconds = match.group("h"), match.group("m"), float(match.group("s"))
    if minutes is not None and seconds >= 60:
        return None
    if hours is not None and int(minutes) >= 60:
        return None
    total = seconds + int(minutes or 0) * 60 + int(hours or 0) * 3600
    return int(round(total * 1000))


_TIMECODE_INPUT = re.compile(r"^(?:(?:(?P<h>\d{1,3}):)?(?P<m>\d{1,4}):)?(?P<s>\d{1,6}(?:\.\d{0,3})?)$")
_FULLWIDTH = str.maketrans("０１２３４５６７８９：．", "0123456789:.")


def frame_index(ms, fps):
    """第幾格（從 0 起）：落在那一格裡面都算那一格。"""
    fps = clean_fps(fps)
    return int(max(0, int(ms)) * fps / 1000.0 + 1e-6)


def frame_start_ms(index, fps):
    """第 index 格從幾毫秒開始（往上取整：保證落在那一格裡面，不會因為捨去掉回前一格）。"""
    fps = clean_fps(fps)
    exact = max(0, int(index)) * 1000.0 / fps
    ms = int(exact)
    return ms if ms >= exact - 1e-6 else ms + 1


def step_frames(ms, frames, fps, duration_ms=None):
    """
    從 ms 往前（負）或往後（正）走幾格，回傳新的毫秒（對齊到那一格的開頭）。夾在 0～片尾；
    片尾那一格以後不再走。
    """
    target = frame_index(ms, fps) + int(frames)
    out = frame_start_ms(max(0, target), fps)
    if duration_ms is not None and duration_ms > 0:
        last = frame_start_ms(frame_index(max(0, int(duration_ms) - 1), fps), fps)
        out = min(out, last)
    return max(0, out)


def next_rate(rate, playing):
    """L：沒在播就用 1 倍速播；在播就快一級（1→2→4，到頂不變）。"""
    if not playing:
        return JKL_RATES[0]
    faster = [r for r in JKL_RATES if r > float(rate) + 1e-9]
    return faster[0] if faster else JKL_RATES[-1]


def rewind(ms, step_ms=J_STEP_MS):
    """J：倒退 step_ms，不出片頭。"""
    return max(0, int(ms) - int(step_ms))


# ===== 剪輯器 E-10c：審片標記（M 加標記、上一個／下一個、備註） =====
#
# 標記是 {"t": 秒, "note": 備註}，依時間排序。審片時看到要處理的地方按 M 記下來，之後一個一個跳過去改。

MARKER_GAP = 0.05      # 兩個標記相距不到這麼多秒算同一個（同一個地方按兩次 M 不會疊兩個）
MARKER_NOTE_MAX = 200  # 備註最多幾個字（一行話；太長的截掉）


def clean_note(note):
    """備註整理成一行：換行與連續空白併成一個空白、去頭尾空白、最多 MARKER_NOTE_MAX 個字。"""
    return " ".join(str(note or "").split())[:MARKER_NOTE_MAX]


def normalize_markers(markers, duration=None):
    """
    標記整理好：依時間排序、時間夾在 0～片長（duration 省略或 0＝不夾片尾）、三位小數、備註整理成一行；
    相距不到 MARKER_GAP 秒的併成一個（留有備註的那個）。回傳新清單。
    """
    items = []
    for m in markers or ():
        t = max(float(m["t"]), 0.0)
        if duration:
            t = min(t, float(duration))
        items.append({"t": round(t, 3), "note": clean_note(m.get("note", ""))})
    items.sort(key=lambda m: m["t"])
    out = []
    for m in items:
        if out and m["t"] - out[-1]["t"] < MARKER_GAP:
            if m["note"] and not out[-1]["note"]:
                out[-1]["note"] = m["note"]
            continue
        out.append(m)
    return out


def marker_index_near(markers, seconds, gap=MARKER_GAP):
    """第 seconds 秒附近（不到 gap 秒）的標記是第幾個；沒有回傳 -1。"""
    t = float(seconds)
    for i, m in enumerate(markers or ()):
        if abs(m["t"] - t) < gap:
            return i
    return -1


def add_marker(markers, seconds, note="", duration=None):
    """
    在 seconds 加一個標記，回傳 (新清單, 它是第幾個)。那裡已經有標記就不重複加（給了備註才換上新的）。
    """
    markers = normalize_markers(markers, duration)
    at = marker_index_near(markers, seconds)
    if at >= 0:
        if clean_note(note):
            markers[at]["note"] = clean_note(note)
        return markers, at
    t = max(float(seconds), 0.0)
    if duration:
        t = min(t, float(duration))
    new = normalize_markers(markers + [{"t": t, "note": note}], duration)
    return new, marker_index_near(new, round(t, 3))


def remove_marker(markers, index):
    """拿掉第 index 個標記，回傳新清單（index 超出範圍就原樣）。"""
    return [dict(m) for i, m in enumerate(markers or ()) if i != index]


def set_marker_note(markers, index, note):
    """改第 index 個標記的備註，回傳新清單。"""
    return [dict(m, note=clean_note(note)) if i == index else dict(m) for i, m in enumerate(markers or ())]


def next_marker(markers, seconds, gap=MARKER_GAP):
    """seconds 之後（超過 gap 秒）的第一個標記是第幾個；沒有回傳 -1。"""
    for i, m in enumerate(markers or ()):
        if m["t"] > float(seconds) + gap:
            return i
    return -1


def prev_marker(markers, seconds, gap=MARKER_GAP):
    """seconds 之前（早於 gap 秒以上）的最後一個標記是第幾個；沒有回傳 -1。"""
    found = -1
    for i, m in enumerate(markers or ()):
        if m["t"] < float(seconds) - gap:
            found = i
    return found

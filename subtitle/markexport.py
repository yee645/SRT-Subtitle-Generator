# -*- coding: utf-8 -*-
"""
剪輯器 E-11e3：切片籃匯出 EDL、審片標記匯出 EDL 標記與 YouTube 章節。

阿凱、阿哲：切好的段落想拿到 Premiere／Resolve 細修，審片標記想直接變成影片說明欄的章節。

- `basket_edl`：切片籃 → CMX3600 EDL（Premiere、Resolve 都讀得進去）。每一段一個事件，照切片籃的順序
  一段接一段排在時間軸上；來源時間碼是主片的那一段，`* FROM CLIP NAME` 是主片檔名、`* COMMENT` 是段名。
- `marker_edl`：審片標記 → DaVinci Resolve「從 EDL 匯入時間軸標記」的格式（每個標記一格長的事件，下一行
  `|C:顏色 |M:備註 |D:1`）。Resolve 的時間軸預設從 01:00:00:00 開始，所以記錄時間碼加一小時（可以改）。
- `marker_chapters`：審片標記 → YouTube 章節文字（`0:00 開頭`…），並用 `chaptercheck` 照 YouTube 的規則檢查
  （首章 0:00、至少 3 章、每章至少 10 秒）：不合規則照樣給文字，另外講哪裡不行（章節不會憑空捏造）。

只放純計算（零 GUI 依賴、不 import config）；寫檔與介面在 `gui_qt/player.py`、`gui_qt/basket_list.py`、
`gui_qt/marker_list.py`。
"""
import math
import os

from . import chaptercheck, clipbasket

EDL_FPS_RANGE = (1, 120)
RESOLVE_START = 3600.0  # Resolve 時間軸預設從 01:00:00:00 開始
MARKER_COLOR = "ResolveColorBlue"
FIRST_CHAPTER = "開頭"
CHAPTER_TITLE_CHARS = 40


def edl_fps(fps):
    """EDL 的影格率要整數（非丟格）：29.97 → 30、23.976 → 24；讀不到用 30。"""
    try:
        value = int(round(float(fps)))
    except (TypeError, ValueError):
        return 30
    return max(EDL_FPS_RANGE[0], min(value, EDL_FPS_RANGE[1]))


def frames(seconds, fps):
    """秒 → 第幾格（四捨五入，.5 一律進位；Python 的 round 是逢五取偶，同樣的 .5 有時進有時捨）。"""
    return int(math.floor(max(float(seconds), 0.0) * edl_fps(fps) + 0.5))


def frame_timecode(total, fps):
    """第幾格 → HH:MM:SS:FF（非丟格）。"""
    fps = edl_fps(fps)
    total = max(int(total), 0)
    frame = total % fps
    secs = total // fps
    hours, rest = divmod(secs, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}:{frame:02d}"


def timecode(seconds, fps):
    """秒 → HH:MM:SS:FF（非丟格）。"""
    return frame_timecode(frames(seconds, fps), fps)


def _clean(text):
    """EDL 一行一筆：備註裡的換行、`|`（Resolve 用來分欄）換掉。"""
    return " ".join(str(text or "").replace("|", "／").split())


def basket_edl(items, clip_name, fps=30, title="BASKET"):
    """切片籃 → CMX3600 EDL 文字。空的丟 ValueError。"""
    if not items:
        raise ValueError("切片籃是空的：先加幾段再匯出 EDL")
    lines = [f"TITLE: {_clean(title) or 'BASKET'}", "FCM: NON-DROP FRAME", ""]
    record = 0  # 用整格算：一段一段接下去不會累積誤差（記錄長度＝來源長度，格數完全一樣）
    for n, item in enumerate(items, 1):
        a, b = frames(item["start"], fps), frames(item["end"], fps)
        lines.append(f"{n:03d}  AX       V     C        {frame_timecode(a, fps)} {frame_timecode(b, fps)} "
                     f"{frame_timecode(record, fps)} {frame_timecode(record + b - a, fps)}")
        lines.append(f"* FROM CLIP NAME: {_clean(os.path.basename(clip_name))}")
        lines.append(f"* COMMENT: {_clean(clipbasket.display_name(items, n - 1))}")
        lines.append("")
        record += b - a
    return "\n".join(lines)


def marker_edl(markers, fps=30, title="MARKERS", start=RESOLVE_START):
    """審片標記 → Resolve 的標記 EDL 文字。沒有標記丟 ValueError。"""
    if not markers:
        raise ValueError("還沒有審片標記：播放時在要記的地方按 M")
    fps_i = edl_fps(fps)
    one = 1.0 / fps_i
    lines = [f"TITLE: {_clean(title) or 'MARKERS'}", "FCM: NON-DROP FRAME", ""]
    for n, m in enumerate(sorted(markers, key=lambda x: float(x["t"])), 1):
        t = float(m["t"])
        lines.append(f"{n:03d}  001      V     C        {timecode(t, fps_i)} {timecode(t + one, fps_i)} "
                     f"{timecode(t + start, fps_i)} {timecode(t + start + one, fps_i)}  ")
        lines.append(f" |C:{MARKER_COLOR} |M:{_clean(m.get('note')) or f'標記{n}'} |D:1")
        lines.append("")
    return "\n".join(lines)


def marker_chapters(markers, duration=None):
    """
    審片標記 → YouTube 章節。回傳 (文字, 章節清單, 檢查結果 {"findings", "ok"})。
    YouTube 首章要 0:00、每章至少 10 秒：第一個標記在 10 秒內就當成 0:00（補一章「開頭」會太短），
    在 10 秒以後才補一章「開頭」。標題用備註（沒有就「標記N」）。
    同一秒的標記只留第一個（YouTube 的時間戳只到秒）。
    """
    chapters = []
    seen = set()
    for n, m in enumerate(sorted(markers or (), key=lambda x: float(x["t"])), 1):
        second = int(float(m["t"]))
        if second in seen:
            continue
        seen.add(second)
        title = _clean(m.get("note"))[:CHAPTER_TITLE_CHARS] or f"標記{n}"
        chapters.append({"start": float(second), "title": title})
    if chapters and chapters[0]["start"] < chaptercheck.DEFAULT_CHAPTERCHECK["min_chapter_seconds"]:
        chapters[0]["start"] = 0.0
    elif chapters:
        chapters.insert(0, {"start": 0.0, "title": FIRST_CHAPTER})
    result = chaptercheck.validate_chapters(chapters, duration)
    return chaptercheck.format_chapters_text(chapters), chapters, result


def chapter_problems(result):
    """章節檢查裡不合 YouTube 規則的那幾條（✘），一條一句。"""
    return [f"{f['title']}：{f['detail']}" for f in result.get("findings", ())
            if f.get("level") == chaptercheck.LEVEL_BAD]

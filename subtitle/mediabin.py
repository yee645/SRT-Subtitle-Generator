# -*- coding: utf-8 -*-
"""
素材庫（剪輯器版面 E-4）的規則：哪些檔收、算哪一種、去重、拖到時間軸的哪一列該放進哪一軌、時間標籤。

只放資料與純計算（零 GUI 依賴、不 import config）；介面在 `gui_qt/media_bin.py`，拖放的落點在
`gui_qt/timeline.py`，真正放上素材軌的是 `PlayerPanel.drop_files`（照舊走 `add_track` 的檢查）。
"""
import os

from .assemble import IMAGE_EXTS

VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v")
AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus")
KINDS = ("video", "image", "audio")
KIND_NAMES = {"video": "影片", "image": "圖片", "audio": "聲音"}

# 拖到哪一列 → 這一種放哪一軌（None＝這一列不收這一種）。其他列（畫面、聲音、字幕、剪點）照種類放：
# 影片與圖片疊在畫面上、聲音當音樂。
ROW_TRACKS = {
    "overlays": {"video": "overlays", "image": "overlays", "audio": None},
    "music": {"video": "music", "image": None, "audio": "music"},
    # E-11d2：影片拖到畫面列＝接在主片後面（"main"，`PlayerPanel.append_clips`）；圖片、聲音照種類放
    "thumbs": {"video": "main", "image": "overlays", "audio": "music"},
}
DEFAULT_TRACK = {"video": "overlays", "image": "overlays", "audio": "music"}


def kind_of(path):
    """副檔名 → "video"／"image"／"audio"；不認得是 None（不看檔案內容，真的讀不讀得出來交給 add_track）。"""
    ext = os.path.splitext(str(path))[1].lower()
    if ext in VIDEO_EXTS:
        return "video"
    if ext in IMAGE_EXTS:
        return "image"
    if ext in AUDIO_EXTS:
        return "audio"
    return None


def _key(path):
    return os.path.normcase(os.path.abspath(path))


def add_paths(entries, paths):
    """
    把 paths 加進素材庫 entries（[{"path", "kind"}]，不改原本的清單）。回傳 (新的清單, 加了哪些, 略過哪些)；
    略過的是 [(路徑, 原因)]：不認得的種類、找不到檔案、已經在裡面（同一次匯入重複的也算）。
    """
    out = [dict(e) for e in entries]
    seen = {_key(e["path"]) for e in out}
    added, skipped = [], []
    for raw in paths:
        path = os.path.abspath(str(raw))
        kind = kind_of(path)
        if kind is None:
            skipped.append((path, "不是影片、圖片或聲音"))
        elif not os.path.isfile(path):
            skipped.append((path, "找不到檔案"))
        elif _key(path) in seen:
            skipped.append((path, "已經在素材庫裡"))
        else:
            seen.add(_key(path))
            entry = {"path": path, "kind": kind}
            out.append(entry)
            added.append(entry)
    return out, added, skipped


def remove_paths(entries, paths):
    """從素材庫拿掉 paths（不改原本的清單；不在裡面的不管）。"""
    gone = {_key(p) for p in paths}
    return [dict(e) for e in entries if _key(e["path"]) not in gone]


def track_for(row, kind):
    """拖到第 row 列（"overlays"／"music"／"thumbs"／其他）的這一種要放哪一軌（"main"＝接在主片後面）；不收是 None。"""
    if kind not in KINDS:
        return None
    if row in ROW_TRACKS:
        return ROW_TRACKS[row][kind]
    return DEFAULT_TRACK[kind]


ROW_NAMES = {"overlays": "疊加列", "music": "音樂列", "thumbs": "畫面列"}
TRACK_NAMES = {"overlays": "疊加", "music": "音樂", "main": "主片"}
ROW_RULE = "疊加列放影片或圖片、音樂列放聲音或影片"


def drop_plan(paths, row):
    """
    拖到第 row 列會怎麼放（剪輯器版面 E-8c 的落點預覽，跟真的放 `PlayerPanel.drop_files` 同一套規則）：
    {"main": [路徑], "overlays": [路徑], "music": [路徑], "refused": [路徑]}，順序照拖進來的。
    "main"＝接在主片後面（E-11d2：影片拖到畫面列）。
    """
    plan = {"main": [], "overlays": [], "music": [], "refused": []}
    for path in paths:
        track = track_for(row, kind_of(path))
        plan[track if track else "refused"].append(path)
    return plan


def refused_note(row, paths):
    """這一列不收哪些檔：「疊加列放不了：a.mp3、b.wav（疊加列放影片或圖片、音樂列放聲音或影片）」。"""
    where = ROW_NAMES.get(row, "這一列")
    names = "、".join(os.path.basename(p) for p in paths)
    return f"{where}放不了：{names}（{ROW_RULE}）"


def drop_hint(plan, row):
    """預覽框旁邊的一句話：放到哪幾軌各幾個；有放不了的接在後面。都放不了就只講放不了。"""
    parts = [f"{TRACK_NAMES[t]} {len(plan[t])} 個" for t in ("overlays", "music") if plan.get(t)]
    text = "放到" + "、".join(parts) if parts else ""
    if plan.get("main"):
        text = f"{len(plan['main'])} 支影片接到主片後面" + ("；" + text if text else "")
    if plan.get("refused"):
        text = (text + "；" if text else "") + refused_note(row, plan["refused"])
    return text


def duration_label(seconds):
    """5.2 → "0:05"、3725 → "1:02:05"；量不到（None、負的）是空字串。"""
    if seconds is None or seconds < 0:
        return ""
    total = int(round(float(seconds)))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


ELLIPSIS = "…"


def _cut_middle(text, measure, width):
    """把 text 中間換成「…」直到寬度放得下（頭尾各留一半，副檔名與開頭都看得到）。"""
    if measure(text) <= width:
        return text
    head, tail = len(text) // 2, len(text) - len(text) // 2
    while head + tail > 0:
        if tail >= head and tail > 0:
            tail -= 1
        else:
            head -= 1
        shown = text[:head] + ELLIPSIS + (text[len(text) - tail:] if tail else "")
        if measure(shown) <= width:
            return shown
    return ELLIPSIS


def wrap_name(label, measure, width, max_lines=2):
    """
    E-29b：素材格子上的名字照寬度一個字一個字斷行，最多 max_lines 行；放不下時最後一行把中間換成「…」
    （開頭與副檔名照樣看得到）。measure＝量字寬的函式（畫面上是 fontMetrics().horizontalAdvance）。
    回傳每一行的字串。
    """
    lines, current = [], ""
    for char in label:
        if current and measure(current + char) > width:
            lines.append(current)
            current = char
        else:
            current += char
    if current:
        lines.append(current)
    if len(lines) <= max_lines:
        return lines
    keep = lines[:max_lines - 1]
    return keep + [_cut_middle("".join(lines[max_lines - 1:]), measure, width)]


def file_filter():
    """檔案對話框的篩選字串：三種一起、各自一種、所有檔案。"""
    def globs(exts):
        return " ".join("*" + e for e in exts)
    every = VIDEO_EXTS + IMAGE_EXTS + AUDIO_EXTS
    return (f"影片、圖片、聲音 ({globs(every)});;影片 ({globs(VIDEO_EXTS)});;圖片 ({globs(IMAGE_EXTS)});;"
            f"聲音 ({globs(AUDIO_EXTS)});;所有檔案 (*)")


# ---- 來源監看（E-10f）：在素材本身上標入出點，放到時間軸的播放頭 ---------------------------------

MIN_SOURCE = 0.1  # 入出點之間至少這麼長（秒）


def source_range(mark_in, mark_out, length):
    """
    來源監看的入出點 → 要用素材的 (開始, 結束)。沒標入點＝0、沒標出點＝素材結尾；夾在 0～length。
    出點不在入點之後 MIN_SOURCE 秒以上（或長度不明）：None。
    """
    length = float(length or 0.0)  # 長度不明（0）：下面的出點－入點一定不到 MIN_SOURCE，回傳 None
    start = 0.0 if mark_in is None else min(max(float(mark_in), 0.0), length)
    end = length if mark_out is None else min(max(float(mark_out), 0.0), length)
    if end - start < MIN_SOURCE - 1e-9:
        return None
    return round(start, 3), round(end, 3)


def trim_item(item, span):
    """
    素材軌的一段（`assemble.new_overlay`／`new_music` 的結果）只用素材的 span＝(開始, 結束)。
    圖片（沒有 in／out）或 span 是 None：原樣（複本）。
    """
    out = dict(item)
    if span is not None and "in" in out:
        out["in"], out["out"] = round(float(span[0]), 3), round(float(span[1]), 3)
    return out


def range_label(mark_in, mark_out, length):
    """來源監看下面那一行：「入點 0:01.2　出點 0:04.0　用 2.8 秒」；沒標的寫「頭」「尾」。"""
    span = source_range(mark_in, mark_out, length)
    left = "頭" if mark_in is None else _clock(mark_in)
    right = "尾" if mark_out is None else _clock(mark_out)
    used = f"用 {span[1] - span[0]:.1f} 秒" if span else "出點要在入點之後"
    return f"入點 {left}　出點 {right}　{used}"


def _clock(seconds):
    tenths = int(round(max(float(seconds), 0.0) * 10))
    minutes, rest = divmod(tenths, 600)
    return f"{minutes}:{rest // 10:02d}.{rest % 10}"

# -*- coding: utf-8 -*-
"""
E-33h1：預覽時放音樂軌的規則（純計算，零 GUI 依賴）。

剪輯器原本預覽只放主片的聲音，音樂軌輸出才聽得到。這裡算播放頭第 t 秒（輸出時間）：
每段聽得到的音樂該從它的檔案第幾秒放、音量多少——跟輸出（`assemble.build_command`）同一套規則：

* 從 `at` 開始放，`in` 是檔案裡的起點；`out` 有給就放到那裡為止；片尾以後剪掉（`assemble.item_span`）。
* `loop`：有 `out` 就重複 in～out 那一段；沒有 `out` 就整個檔案（從 in 開始）重複，要知道檔案多長才算得出位置。
* 音量：`volume` 或音量關鍵影格（`assemble.music_volume_at`）× 淡入淡出（直線淡，跟輸出一樣）。
  預覽的播放器最大只到 1 倍（PREVIEW_MAX_VOLUME），超過的照 1 倍放。
* 講話時自動壓低音樂（`duck`，輸出用 sidechaincompress）預覽不模擬。

播放器跟主片的時間會慢慢跑掉：差超過 RESYNC_SEC 秒再重新跳一次（`needs_resync`），不要每一刻都跳（會斷音）。
"""
from __future__ import annotations

import math
from typing import Optional

from . import assemble

PREVIEW_MAX_VOLUME = 1.0
RESYNC_SEC = 0.3


def _seconds(value, default=0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def source_offset(item: dict, local: float, file_seconds: Optional[float] = None) -> Optional[float]:
    """
    這段音樂的第 local 秒（從這段的開頭算）對到檔案的第幾秒。
    已經放完（不循環、檔案比這段短）回傳 None；循環但不知道檔案多長時照不循環算。
    """
    start = max(_seconds(item.get("in", 0.0)), 0.0)
    end = item.get("out")
    local = max(float(local), 0.0)
    length = None
    if end is not None:
        length = _seconds(end, start) - start
    elif file_seconds is not None:
        length = _seconds(file_seconds) - start
    if item.get("loop") and length and length > 0:
        return round(start + math.fmod(local, length), 3)
    if length is not None and local >= length:
        return None
    return round(start + local, 3)


def fade_factor(item: dict, local: float, length: float) -> float:
    """淡入淡出的倍數（0～1）：跟輸出一樣是直線淡，兩個加起來比這段長時照比例縮（`assemble.overlay_fades`）。"""
    fades = assemble.overlay_fades(item, length)
    factor = 1.0
    if fades.get("fade_in"):
        factor = min(factor, local / fades["fade_in"])
    if fades.get("fade_out"):
        factor = min(factor, (length - local) / fades["fade_out"])
    return min(max(factor, 0.0), 1.0)


def preview_volume(item: dict, local: float, length: float) -> float:
    """這段音樂第 local 秒在預覽裡的音量（音量或關鍵影格 × 淡入淡出，夾在 0～PREVIEW_MAX_VOLUME）。"""
    volume = assemble.music_volume_at(item, local) * fade_factor(item, local, length)
    return round(min(max(volume, 0.0), PREVIEW_MAX_VOLUME), 4)


def music_at(items, t: float, total: float, file_seconds: Optional[dict] = None, muted: bool = False) -> list:
    """
    輸出的第 t 秒聽得到哪幾段音樂：[{"index", "path", "offset", "volume", "loop"}, ...]（照音樂軌的順序）。
    muted（音樂軌靜音）回傳空的；壞掉的段落跳過（輸出時 `assemble.normalize` 會講原因）。
    file_seconds：{檔案路徑: 秒數}，循環整個檔案時用來算位置。
    """
    if muted or total <= 0:
        return []
    lengths = file_seconds or {}
    out = []
    for index, item in enumerate(items or []):
        try:
            start, end = assemble.item_span("music", item, total)
        except (KeyError, TypeError, ValueError):
            continue
        if not start <= float(t) < end:
            continue
        local = float(t) - start
        offset = source_offset(item, local, lengths.get(item.get("path")))
        if offset is None:
            continue
        out.append({"index": index, "path": str(item.get("path", "")), "offset": offset,
                    "volume": preview_volume(item, local, end - start), "loop": bool(item.get("loop"))})
    return out


def needs_resync(player_seconds: float, wanted_seconds: float) -> bool:
    """音樂播放器的位置跟該在的位置差超過 RESYNC_SEC 秒：要重新跳過去。"""
    return abs(float(player_seconds) - float(wanted_seconds)) > RESYNC_SEC

# -*- coding: utf-8 -*-
"""
時間軸上音樂塊的波形（剪輯器 E-12k，照剪映、Premiere 的音訊塊）。

音樂塊佔輸出時間軸的 [開始, 結束)；塊上的每一欄對應音樂檔的哪一段，照 `assemble` 的規則：

* 第 t 秒放的是音樂檔的 `in + (t - at)` 秒；
* 循環（`loop`）的音樂在 `in`～`out`（沒給 `out` 就到檔尾）之間一直重複；
* 不循環的放到 `out`（沒給就到檔尾）為止，之後沒有聲音；
* 波形照這段的音量（`volume`）放大縮小，超過的夾在最大值（看得出「太大聲」）。

純計算、零 GUI 依賴、不 import config；峰值表從 `subtitle.waveform` 來。
"""
import math

from subtitle import waveform

FULL = 32767  # 波形的最大值（16 位元樣本）


def _length(item: dict, peaks) -> float:
    """音樂檔裡用到的那一段有多長（in～out；沒給 out 就到檔尾）。"""
    start = max(float(item.get("in", 0.0) or 0.0), 0.0)
    end = item.get("out")
    end = peaks.duration if end is None else min(float(end), peaks.duration)
    return max(end - start, 0.0)


def source_time(item: dict, peaks, t: float):
    """
    輸出時間軸的第 t 秒放的是音樂檔的第幾秒；那時沒有聲音（還沒開始、放完了）回傳 None。
    """
    offset = float(t) - float(item.get("at", 0.0) or 0.0)
    length = _length(item, peaks)
    if offset < 0 or length <= 0:
        return None
    if item.get("loop"):
        offset = math.fmod(offset, length)
    elif offset >= length:
        return None
    return max(float(item.get("in", 0.0) or 0.0), 0.0) + offset


def clip_columns(peaks, item: dict, start: float, end: float, columns: int) -> list:
    """
    把輸出時間軸 [start, end) 秒併成 columns 欄，回傳每一欄的 (最小, 最大)（-32767～32767）。

    每一欄取那一欄開頭對到的音樂檔位置、寬一欄的範圍（循環接縫那一欄從頭再取）；
    沒有聲音的欄是 (0, 0)。乘上這段的音量後夾在 ±FULL。
    """
    columns = int(columns)
    if columns <= 0 or end <= start or len(peaks) == 0:
        return []
    volume = max(float(item.get("volume", 1.0) if item.get("volume") is not None else 1.0), 0.0)
    width = (float(end) - float(start)) / columns
    out = []
    for col in range(columns):
        src = source_time(item, peaks, float(start) + col * width)
        if src is None:
            out.append((0, 0))
            continue
        lo, hi = waveform.resample(peaks, src, src + width, 1)[0]
        out.append((max(-FULL, int(round(lo * volume))), min(FULL, int(round(hi * volume)))))
    return out

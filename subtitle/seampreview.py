# -*- coding: utf-8 -*-
"""
剪輯器 E-13c3b2b：〔預覽這個轉場〕——只產生一個接縫前後那一小段（不用整支輸出）。

做法：前一段保留片段的最後 (2×長度＋PAD) 秒、下一段的最前 (2×長度＋PAD) 秒，當成兩段剪點
接起來，接縫用那個接縫自己的轉場（`assemble.seam_plan`，種類與長度照個別設定）。轉場長度
照 `assemble.seam_durations` 縮到放得下（跟真的輸出一樣），所以預覽出來的就是輸出時那個接縫的樣子。
不碰介面、不讀設定；產生影片交給 `assemble.render`。
"""
from __future__ import annotations

from subtitle import assemble

PAD = 1.0  # 轉場前後各多看幾秒


class SeamPreviewError(ValueError):
    pass


def preview_keep(keep, k: int, seconds: float, pad: float = PAD) -> list:
    """
    第 k 個接縫（keep[k] 進場的那一個）預覽要用的兩段：[(前一段的尾巴), (下一段的開頭)]，
    各 2×seconds＋pad 秒（轉場吃掉 seconds 之後前後各還有 seconds＋pad 可以看，也不會被
    `seam_durations` 再縮短），不超出原本那段。keep 要先過 `assemble.usable_keep`。
    """
    if not isinstance(k, int) or isinstance(k, bool) or not 1 <= k < len(keep):
        raise SeamPreviewError("這個接縫不存在（播放頭要在第二段以後）")
    span = 2 * float(seconds) + float(pad)
    (s0, e0), (s1, e1) = keep[k - 1], keep[k]
    return [(round(max(s0, e0 - span), 3), e0), (s1, round(min(e1, s1 + span), 3))]


def preview_plan(timeline: dict, keep, transition, k: int, pad: float = PAD) -> dict:
    """
    產生預覽要的東西：{"timeline": 剪好的兩段（已 normalize）, "type": 轉場種類, "seconds": 實際長度,
    "length": 預覽片長, "at": 轉場在預覽裡從第幾秒開始}。
    這個接縫是硬切、或前後太短放不下轉場時拋 SeamPreviewError。
    """
    plan = assemble.seam_plan(keep, transition)
    if not isinstance(k, int) or isinstance(k, bool) or not 1 <= k < len(keep):
        raise SeamPreviewError("這個接縫不存在（播放頭要在第二段以後）")
    if not plan[k]:
        raise SeamPreviewError("這個接縫是硬切，沒有轉場可以預覽")
    seconds = assemble.seam_durations(timeline, keep, transition)[k]
    if not seconds:
        raise SeamPreviewError("前後兩段太短，放不下轉場（輸出時這裡會改硬切）")
    pair = preview_keep(keep, k, seconds, pad)
    one = {"type": plan[k]["type"], "duration": seconds}
    cut = assemble.apply_cuts(timeline, pair, one)
    assemble.normalize(cut)
    used = assemble.seam_durations(timeline, pair, one)[1]
    first = pair[0][1] - pair[0][0]
    return {"timeline": cut, "type": plan[k]["type"], "seconds": used,
            "length": round(first + (pair[1][1] - pair[1][0]) - used, 3), "at": round(first - used, 3)}

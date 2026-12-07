# -*- coding: utf-8 -*-
"""
時間軸上疊加塊的縮圖（剪輯器 E-12n，照剪映的畫中畫塊）。

疊加塊佔輸出時間軸的 [開始, 結束)；塊上從開頭起一格一格鋪縮圖，每格寬 `tile` 秒（照縮圖的長寬比與列高換算），
最後一格截在塊尾。每格放的是素材的哪一秒，照 `assemble` 的規則：

* 影片：輸出的第 t 秒放的是素材的 `in + (t - at)` 秒；取格子中間那一秒（截短的最後一格取截短後的中間）。
* 圖片：每一格都是同一張（回傳 0.0）。

純計算、零 GUI 依賴、不 import config。
"""
from subtitle import assemble

MAX_TILES = 200  # 一塊最多鋪幾格（拉很近時格子變寬，拖曳時重畫不卡）


def tiles(item: dict, start: float, end: float, tile: float) -> list:
    """
    回傳 [(格子開始, 格子結束, 素材的第幾秒), ...]（秒，輸出時間軸上）。
    塊是空的或格寬不合理回傳空清單；格數超過 MAX_TILES 時把格子放寬到剛好 MAX_TILES 格。
    """
    start, end, tile = float(start), float(end), float(tile)
    if end <= start or tile <= 0:
        return []
    if (end - start) / tile > MAX_TILES:
        tile = (end - start) / MAX_TILES
    image = assemble.is_image(item.get("path", ""))
    at = float(item.get("at", start) or 0.0)
    source_in = max(float(item.get("in", 0.0) or 0.0), 0.0)
    out = []
    left = start
    while left < end - 1e-9 and len(out) < MAX_TILES:
        right = min(left + tile, end)
        middle = (left + right) / 2
        out.append((left, right, 0.0 if image else source_in + max(middle - at, 0.0)))
        left = right
    return out

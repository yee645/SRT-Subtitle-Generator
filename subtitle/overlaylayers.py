# -*- coding: utf-8 -*-
"""
剪輯器 E-21c：疊加畫面的上下層。

疊加軌同一列可以有好幾段在同一段時間出現；預覽與輸出都照清單順序疊，後加的（清單後面的）蓋在上面
（`assemble` 的疊加迴圈、時間軸的 `setZValue`）。畫面上看不出誰蓋住誰，這裡算出來寫在屬性裡。

每一段的 (開始, 結束) 由呼叫端用 `assemble.item_span` 算好傳進來（跟時間軸、輸出同一套長度規則）。

- `layering(spans, index)`：跟第 index 段同時出現的段裡，有幾段在它下面、幾段在它上面。
- `describe(spans, index)`：屬性欄寫的一句話；沒有跟別段同時出現時回傳空字串。

只放純計算（零 GUI 依賴、不 import config）。
"""
EPSILON = 1e-6  # 頭尾剛好接在一起不算同時出現


def _overlap(a, b):
    return min(a[1], b[1]) - max(a[0], b[0]) > EPSILON


def layering(spans, index):
    """(下面幾段, 上面幾段)：只算時間上跟第 index 段重疊的；index 超出範圍回傳 (0, 0)。"""
    if not 0 <= index < len(spans):
        return 0, 0
    mine = spans[index]
    below = sum(1 for j in range(index) if _overlap(mine, spans[j]))
    above = sum(1 for j in range(index + 1, len(spans)) if _overlap(mine, spans[j]))
    return below, above


def describe(spans, index):
    """例：「跟 2 段同時出現：蓋在 1 段上面、被 1 段蓋住（後加的在上面）」；沒有重疊回傳 ""。"""
    below, above = layering(spans, index)
    if not below and not above:
        return ""
    parts = []
    if below:
        parts.append(f"蓋在 {below} 段上面")
    if above:
        parts.append(f"被 {above} 段蓋住")
    return f"跟 {below + above} 段同時出現：{'、'.join(parts)}（後加的在上面）"

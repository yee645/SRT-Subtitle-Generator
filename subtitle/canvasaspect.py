# -*- coding: utf-8 -*-
"""
專案畫面比例（剪輯器 E-13h2b1）：整支專案的畫布是 16:9、9:16、1:1、4:5，或照原片。

剪映、Premiere 開新專案先選比例：橫的片子要剪成直式短片，畫布換成 9:16，主片照比例縮進去、上下補黑邊
（再用主片縮放 E-13g4b 放大到填滿），疊加素材、文字、字幕都照新的畫布擺。這裡只放資料與純計算：

- `ASPECTS`：(代號, 名稱, (寬, 高) 或 None＝照原片)。
- `normalize(key)`：不認得的、沒給的都是 "source"（舊專案照舊）。
- `canvas_size(src_w, src_h, key)`：畫布 (寬, 高)。**短邊跟原片的短邊一樣**（1920×1080 換 9:16 是 1080×1920、
  換 1:1 是 1080×1080），寬高取偶數；照原片回傳 None（不指定，輸出照舊）。
- `video_rect(src_w, src_h, canvas_w, canvas_h)`：主片縮進畫布後占的位置 (x, y, 寬, 高)（0～1 的比例，置中、不裁切），
  預覽畫黑邊用；跟輸出的 `scale=…:force_original_aspect_ratio=decrease,pad=…` 同一套算法。
- `with_canvas(timeline, src_w, src_h, key)`：給 assemble 的時間軸加上 width／height（照原片就不動）。
- `label(key)`：介面上寫的名字。

零 GUI 依賴、不 import config。
"""

ASPECTS = (("source", "照原片", None), ("16:9", "16:9 橫式", (16, 9)), ("9:16", "9:16 直式", (9, 16)),
           ("1:1", "1:1 方形", (1, 1)), ("4:5", "4:5 直式貼文", (4, 5)))
DEFAULT = "source"
RATIOS = {key: ratio for key, _name, ratio in ASPECTS}
NAMES = {key: name for key, name, _ratio in ASPECTS}


def normalize(key):
    """代號：不認得的、沒給的都是 "source"。"""
    return key if isinstance(key, str) and key in RATIOS else DEFAULT


def label(key):
    return NAMES[normalize(key)]


def _even(value):
    value = int(round(value))
    return max(2, value - value % 2)


def canvas_size(src_w, src_h, key):
    """畫布 (寬, 高)：短邊跟原片一樣、寬高取偶數；照原片或量不到原片尺寸回傳 None。"""
    ratio = RATIOS[normalize(key)]
    try:
        src_w, src_h = float(src_w), float(src_h)
    except (TypeError, ValueError):
        return None
    if ratio is None or src_w <= 0 or src_h <= 0:
        return None
    short = min(src_w, src_h)
    rw, rh = ratio
    if rw >= rh:  # 橫的或方的：高是短邊
        return _even(short * rw / rh), _even(short)
    return _even(short), _even(short * rh / rw)


def video_rect(src_w, src_h, canvas_w, canvas_h):
    """主片縮進畫布（不裁切、置中）後的位置 (x, y, 寬, 高)，0～1 的比例。量不到尺寸回傳整個畫布。"""
    try:
        src_w, src_h, canvas_w, canvas_h = (float(v) for v in (src_w, src_h, canvas_w, canvas_h))
    except (TypeError, ValueError):
        return 0.0, 0.0, 1.0, 1.0
    if min(src_w, src_h, canvas_w, canvas_h) <= 0:
        return 0.0, 0.0, 1.0, 1.0
    scale = min(canvas_w / src_w, canvas_h / src_h)
    w, h = src_w * scale / canvas_w, src_h * scale / canvas_h
    w, h = min(w, 1.0), min(h, 1.0)
    return round((1 - w) / 2, 6), round((1 - h) / 2, 6), round(w, 6), round(h, 6)


def with_canvas(timeline, src_w, src_h, key):
    """時間軸（assemble 的格式）加上畫布的 width／height；照原片、量不到尺寸就原樣回傳（不動原本的）。"""
    size = canvas_size(src_w, src_h, key)
    if size is None:
        return timeline
    return dict(timeline, width=size[0], height=size[1])

# -*- coding: utf-8 -*-
"""
剪輯器 E-11k2：疊加畫面在預覽上拖位置、拉角改大小。

疊加素材的位置本來就是畫布上 0～1 的比例 `rect = [x, y, w, h]`（`assemble.overlay_box`，輸出與預覽同一個），
但只能從五個預設位置挑。這裡算拖的結果（都是畫布的比例，拖的距離也換成比例）：

- `hit(rect, x, y, handle)`：按在哪裡——四個角（"tl"／"tr"／"bl"／"br"，角的把手是 handle 大小的方塊）、
  框裡面（"move"）、外面（None）。
- `move(rect, dx, dy)`：整個框搬動，大小不變、不出畫布。
- `resize(rect, corner, dx, dy)`：拉一個角，對角不動；寬高至少 MIN_SIZE、不出畫布。
- `snap(rect)`：靠近畫布邊（SNAP 以內）就貼齊（拖到角落常常差一點點）。
- `clean(rect)`：四位小數、夾在畫布裡——`assemble.normalize` 收得下。
- `describe(rect)`：屬性欄寫的一句話（位置與大小的百分比）。

只放純計算（零 GUI 依賴、不 import config）；框在 `gui_qt/overlay_handles.py`。
"""
MIN_SIZE = 0.05  # 框至少畫布寬高的 5%（再小就只剩幾個像素）
SNAP = 0.01      # 離畫布邊 1% 以內貼齊
CORNERS = ("tl", "tr", "bl", "br")


def _rect(rect):
    try:
        x, y, w, h = (float(v) for v in (rect or (0.0, 0.0, 1.0, 1.0)))
    except (TypeError, ValueError):
        return 0.0, 0.0, 1.0, 1.0
    return x, y, w, h


def clean(rect):
    """夾在畫布裡、四位小數（assemble.normalize 要 x+w、y+h 不超過 1）。"""
    x, y, w, h = _rect(rect)
    w = min(max(w, MIN_SIZE), 1.0)
    h = min(max(h, MIN_SIZE), 1.0)
    x = min(max(x, 0.0), 1.0 - w)
    y = min(max(y, 0.0), 1.0 - h)
    out = [round(x, 4), round(y, 4), round(w, 4), round(h, 4)]
    # 四捨五入後還是可能多出一點點：從寬高扣回來
    if out[0] + out[2] > 1.0:
        out[2] = round(1.0 - out[0], 4)
    if out[1] + out[3] > 1.0:
        out[3] = round(1.0 - out[1], 4)
    return out


def hit(rect, x, y, handle=0.03):
    """(x, y)（畫布比例）按在框的哪裡：四個角、"move"、或 None。角的把手優先（框很小時也拉得到）。"""
    rx, ry, rw, rh = _rect(rect)
    corners = {"tl": (rx, ry), "tr": (rx + rw, ry), "bl": (rx, ry + rh), "br": (rx + rw, ry + rh)}
    for key in CORNERS:
        cx, cy = corners[key]
        if abs(x - cx) <= handle and abs(y - cy) <= handle:
            return key
    if rx <= x <= rx + rw and ry <= y <= ry + rh:
        return "move"
    return None


def move(rect, dx, dy):
    """整個框往右 dx、往下 dy（畫布比例）；大小不變、不出畫布。"""
    x, y, w, h = _rect(rect)
    return clean([x + float(dx), y + float(dy), w, h])


def resize(rect, corner, dx, dy):
    """拉 corner 那個角 (dx, dy)；對角不動、寬高至少 MIN_SIZE、不出畫布。"""
    if corner not in CORNERS:
        return clean(rect)
    x, y, w, h = _rect(rect)
    left, top, right, bottom = x, y, x + w, y + h
    if corner in ("tl", "bl"):
        left = min(max(left + float(dx), 0.0), right - MIN_SIZE)
    else:
        right = max(min(right + float(dx), 1.0), left + MIN_SIZE)
    if corner in ("tl", "tr"):
        top = min(max(top + float(dy), 0.0), bottom - MIN_SIZE)
    else:
        bottom = max(min(bottom + float(dy), 1.0), top + MIN_SIZE)
    return clean([left, top, right - left, bottom - top])


def snap(rect):
    """靠近畫布邊就貼齊（大小不變）。"""
    x, y, w, h = _rect(rect)
    if x < SNAP:
        x = 0.0
    elif 1.0 - (x + w) < SNAP:
        x = 1.0 - w
    if y < SNAP:
        y = 0.0
    elif 1.0 - (y + h) < SNAP:
        y = 1.0 - h
    return clean([x, y, w, h])


def describe(rect):
    x, y, w, h = clean(rect)
    return f"自訂位置：左 {x * 100:.0f}%、上 {y * 100:.0f}%，大小 {w * 100:.0f}% × {h * 100:.0f}%"

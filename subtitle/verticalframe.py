# -*- coding: utf-8 -*-
"""
剪輯器 E-11j1：預覽上畫 9:16 直式框、拖曳改焦點。

阿哲：雙人 Podcast 裁中間，兩個人都剩半張臉——現在焦點只能在智慧剪輯「直式短片」打 0～1 的數字，
看不到會裁到哪裡。這裡算框在畫面上的位置（跟真的輸出同一套算法 `shorts._crop_params`），
以及拖曳後的焦點：

- `frame(src_w, src_h, focus_x)`：直式框占原畫面的比例 (x, y, w, h)（0～1）。橫的片子框是窄的一條、
  焦點決定左右；本來就是直的（或更窄）整個畫面都在框裡、焦點沒有作用。
- `movable(src_w, src_h)`：框可以左右移多少（原畫面寬的比例）；0＝拖了也沒用。
- `drag(focus_x, dx, src_w, src_h)`：從 focus_x 開始往右拖 dx（原畫面寬的比例），新的焦點（夾在 0～1、兩位小數）。
- `label(focus_x, scope)`：寫在框上的一句話（偏左／置中／偏右＋數字；E-11j2 改切片籃某一段時寫是哪一段）。
- `hidden_reason(adjust)`：主片做過裁切、旋轉、翻轉時，預覽看到的不是原畫面，直式短片卻從原畫面裁——
  框畫上去會對不準，所以不畫，回傳一句原因（寧可不畫，也不畫一個騙人的框）。顏色（亮度等）不影響。

只放純計算（零 GUI 依賴、不 import config）；框在 `gui_qt/vertical_frame.py`。
"""
from subtitle import picture, shorts

OUT_W, OUT_H = 1080, 1920
GEOMETRY_KEYS = ("crop", "rotate", "flip_h", "flip_v")


def _clamp(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return 0.5
    return max(0.0, min(v, 1.0))


def frame(src_w, src_h, focus_x):
    """直式框在原畫面裡的位置 (x, y, w, h)，都是 0～1 的比例；量不到尺寸回傳 None。"""
    try:
        src_w, src_h = int(src_w), int(src_h)
    except (TypeError, ValueError):
        return None
    if src_w <= 0 or src_h <= 0:
        return None
    w, h, x, y = shorts._crop_params(src_w, src_h, OUT_W, OUT_H, _clamp(focus_x))
    return x / src_w, y / src_h, w / src_w, h / src_h


def movable(src_w, src_h):
    """框可以左右移動的範圍（原畫面寬的比例）。"""
    f = frame(src_w, src_h, 0.5)
    return 0.0 if f is None else max(0.0, 1.0 - f[2])


def drag(focus_x, dx, src_w, src_h):
    """往右拖 dx（原畫面寬的比例；往左是負的）之後的焦點。框不能動時照原本的。"""
    room = movable(src_w, src_h)
    focus_x = _clamp(focus_x)
    if room <= 1e-9:
        return round(focus_x, 2)
    return round(_clamp(focus_x + float(dx) / room), 2)


def label(focus_x, scope=""):
    """框上的字；scope 是在改哪一段（切片籃選的那段，E-11j2），空的是大家共用的焦點。"""
    focus_x = _clamp(focus_x)
    where = "偏左" if focus_x < 0.4 else "偏右" if focus_x > 0.6 else "置中"
    return f"直式 9:16｜{scope + '｜' if scope else ''}{where}（焦點 {focus_x:.2f}）"


def hidden_reason(adjust):
    """主片的畫面調整動到形狀（裁切、旋轉、翻轉）就不畫框：回傳原因；沒動到回傳空字串。"""
    try:
        full = picture.normalize(adjust)
    except picture.PictureError:
        return "主片的畫面調整讀不懂，先不畫直式框。"
    if any(full[k] != picture.DEFAULTS[k] for k in GEOMETRY_KEYS):
        return "主片做過裁切／旋轉／翻轉，預覽跟直式短片用的原畫面不一樣，先不畫直式框（焦點還是可以在智慧剪輯調）。"
    return ""

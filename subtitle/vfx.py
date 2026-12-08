# -*- coding: utf-8 -*-
"""
畫面特效（剪輯器 E-13e1；Premiere 的「視訊效果」、剪映的「特效／濾鏡」）。

一組特效是一個清單（可以直接存進時間軸／專案檔），每一項 `{"kind": 種類, "amount": 強度 1～100, "on": 開關}`：

* 同一種最多一項；順序固定照 `KINDS`（先調色、再模糊、再暈影、最後銳利），存檔時也照這個順序。
* `on` 是 False＝先關掉（設定留著，輸出與預覽都不套）。
* `amount` 是強度百分比；每一種的「100」是多強寫在 `filters` 的說明裡。

`filters(effects, height)` 回傳 ffmpeg 濾鏡鏈：放在縮放之後、補黑邊之前（模糊與暈影照縮好的畫面大小算，
不會把黑邊也算進去）；height 是縮好之後的畫面高，模糊的半徑照它換算（1080 高、強度 100 ≈ 半徑 32）。

零 GUI 依賴、不 import config。
"""
from __future__ import annotations

KINDS = {
    "mono": "黑白",
    "sepia": "懷舊",
    "cool": "冷色",
    "warm": "暖色",
    "punch": "高對比",
    "blur": "模糊",
    "vignette": "暈影",
    "sharpen": "銳利",
    "zoom": "鏡頭推近",
    "shake": "晃動",
}
TIPS = {
    "mono": "把顏色拿掉；強度越低留越多原本的顏色",
    "sepia": "老照片的褐色調",
    "cool": "偏藍：紅色少一點、藍色多一點",
    "warm": "偏橘：紅色多一點、藍色少一點",
    "punch": "對比與飽和度一起加強，畫面更搶眼",
    "blur": "整個畫面模糊（當背景或遮掉細節）",
    "vignette": "四個角落變暗，視線集中在中間",
    "sharpen": "邊緣更清楚（預覽看不出來，輸出才有）",
    "zoom": "從頭到尾慢慢放大（Ken Burns），讓靜態畫面有動感（預覽看不出來，輸出才有）",
    "shake": "畫面輕微晃動，像手持鏡頭（預覽看不出來，輸出才有）",
}
DEFAULT_AMOUNT = {"mono": 100, "sepia": 80, "cool": 50, "warm": 50, "punch": 50,
                  "blur": 30, "vignette": 50, "sharpen": 50, "zoom": 50, "shake": 30}
AMOUNT_RANGE = (1, 100)
NOT_PREVIEWED = ("sharpen", "zoom", "shake")  # 播放器預覽沒有（銳利要逐點算；推近、晃動要照時間動）
# 懷舊：常見的 sepia 色彩矩陣（強度 100 就是整個換成它）
SEPIA = ((0.393, 0.769, 0.189), (0.349, 0.686, 0.168), (0.272, 0.534, 0.131))
SHIFT = 0.2           # 冷色／暖色強度 100：紅、藍各加減兩成
PUNCH = (0.6, 0.5)    # 高對比強度 100：對比 ×1.6、飽和度 ×1.5
BLUR = 0.03           # 模糊強度 100：半徑＝畫面高的 3%
VIGNETTE = 1.0472     # 暈影強度 100：ffmpeg vignette 的角度 π/3
SHARPEN = 2.0         # 銳利強度 100：unsharp 的 2.0
ZOOM = 0.3            # 鏡頭推近強度 100：最後放大到 1.3 倍（E-13e3）
SHAKE = 0.03          # 晃動強度 100：最多偏離畫面寬高的 3%（E-13e3）
SHAKE_HZ = (1.7, 2.3)  # 晃動的左右、上下頻率（不一樣，看起來不像繞圈）


class VfxError(ValueError):
    """畫面特效的參數不合理。"""


def normalize(effects, where="畫面特效") -> list:
    """檢查並整理成照 KINDS 順序的新清單（不改原本的）。不合理就拋 VfxError，說哪一項怎麼不對。"""
    if effects is None:
        return []
    if not isinstance(effects, (list, tuple)):
        raise VfxError(f"{where}要是清單")
    found = {}
    for n, item in enumerate(effects, 1):
        if not isinstance(item, dict):
            raise VfxError(f"{where}第 {n} 項要是 dict")
        unknown = sorted(set(item) - {"kind", "amount", "on"})
        if unknown:
            raise VfxError(f"{where}第 {n} 項有不認得的欄位：{'、'.join(unknown)}")
        kind = item.get("kind")
        if kind not in KINDS:
            raise VfxError(f"{where}第 {n} 項的種類不認得：{kind!r}")
        if kind in found:
            raise VfxError(f"{where}的「{KINDS[kind]}」重複了")
        amount = item.get("amount", DEFAULT_AMOUNT[kind])
        if isinstance(amount, bool) or not isinstance(amount, (int, float)) or amount != amount:
            raise VfxError(f"{where}「{KINDS[kind]}」的強度不是數字：{amount!r}")
        amount = int(round(amount))
        low, high = AMOUNT_RANGE
        if not low <= amount <= high:
            raise VfxError(f"{where}「{KINDS[kind]}」的強度要在 {low}～{high} 之間（現在是 {amount}）")
        on = item.get("on", True)
        if not isinstance(on, bool):
            raise VfxError(f"{where}「{KINDS[kind]}」的開關要是 True 或 False")
        found[kind] = {"kind": kind, "amount": amount, "on": on}
    return [found[k] for k in KINDS if k in found]


def changes(effects) -> list:
    """存檔用：整理好、開著的項目不寫 "on"（關掉的才寫 "on": False）。"""
    out = []
    for item in normalize(effects):
        entry = {"kind": item["kind"], "amount": item["amount"]}
        if not item["on"]:
            entry["on"] = False
        out.append(entry)
    return out


def active(effects) -> list:
    """開著的項目（照順序）。"""
    return [item for item in normalize(effects) if item["on"]]


def describe(effects) -> str:
    """一句話：開著的「黑白 100%、暈影 50%」；有關掉的再寫幾項關著；沒有就是空字串。"""
    items = normalize(effects)
    on = [f"{KINDS[i['kind']]} {i['amount']}%" for i in items if i["on"]]
    off = sum(1 for i in items if not i["on"])
    text = "、".join(on)
    if off:
        text += ("（" if text else "") + f"{off} 項關著" + ("）" if text else "")
    return text


def with_effect(effects, kind, amount=None, on=None) -> list:
    """加上或改一種（amount／on 沒給就留原本的、新加的用預設）；回傳整理好的新清單。"""
    if kind not in KINDS:
        raise VfxError(f"種類不認得：{kind!r}")
    items = normalize(effects)
    current = next((i for i in items if i["kind"] == kind), None)
    entry = dict(current or {"kind": kind, "amount": DEFAULT_AMOUNT[kind], "on": True})
    if amount is not None:
        entry["amount"] = amount
    if on is not None:
        entry["on"] = on
    rest = [i for i in items if i["kind"] != kind]
    return normalize(rest + [entry])


def without_effect(effects, kind) -> list:
    """拿掉一種；回傳整理好的新清單。"""
    return [i for i in normalize(effects) if i["kind"] != kind]


def _f(value) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".")


def filters(effects, height: int = 1080, duration: float | None = None, start: float = 0.0) -> list:
    """
    ffmpeg 濾鏡鏈（只套開著的；什麼都沒開就是空清單）。a＝強度／100：

    * 黑白：hue 的飽和度 1−a。懷舊：colorchannelmixer，原色與 sepia 矩陣照 a 混。
    * 冷色／暖色：colorchannelmixer 紅、藍各 ±0.2a。高對比：eq 對比 1＋0.6a、飽和度 1＋0.5a。
    * 模糊：gblur 半徑 a×畫面高×3%。暈影：vignette 角度 a×π/3。銳利：unsharp 5×5、亮度 2a。
    * 鏡頭推近（E-13e3）：每一格照時間放大（scale 的 eval=frame），從 1 倍到 1＋0.3a 倍，再從中間裁回原本大小
      （crop 的寬高在第一格決定，那時還是原本大小；crop 的 in_w 不會跟著變大，置中的位置照同一個倍數從 out_w 算）。duration 是這一段多長、start 是這一段在時間上從哪裡開始
      （疊加素材的時間有位移）；沒給 duration 就不套推近。
    * 晃動（E-13e3）：先放大 1＋2×0.03a 倍，裁回原本大小，裁的位置照兩個不同頻率的正弦左右上下移動。
    """
    height = max(int(height or 0), 2)
    out = []
    for item in active(effects):
        a = item["amount"] / 100.0
        kind = item["kind"]
        if kind == "mono":
            out.append(f"hue=s={_f(1.0 - a)}")
        elif kind == "sepia":
            names = ("r", "g", "b")
            parts = []
            for row, out_c in enumerate(names):
                for col, in_c in enumerate(names):
                    value = (1.0 - a) * (1.0 if row == col else 0.0) + a * SEPIA[row][col]
                    parts.append(f"{out_c}{in_c}={_f(value)}")
            out.append("colorchannelmixer=" + ":".join(parts))
        elif kind in ("cool", "warm"):
            sign = 1.0 if kind == "warm" else -1.0
            out.append(f"colorchannelmixer=rr={_f(1.0 + sign * SHIFT * a)}:bb={_f(1.0 - sign * SHIFT * a)}")
        elif kind == "punch":
            out.append(f"eq=contrast={_f(1.0 + PUNCH[0] * a)}:saturation={_f(1.0 + PUNCH[1] * a)}")
        elif kind == "blur":
            out.append(f"gblur=sigma={_f(max(a * height * BLUR, 0.1))}")
        elif kind == "vignette":
            out.append(f"vignette=angle={_f(a * VIGNETTE)}")
        elif kind == "sharpen":
            out.append(f"unsharp=5:5:{_f(a * SHARPEN)}:5:5:0")
        elif kind == "zoom":
            if not duration or duration <= 0:
                continue
            z = f"(1+{_f(ZOOM * a)}*clip((t-{_f(start)})/{_f(duration)},0,1))"
            out.append(f"scale=w='trunc(iw*{z}/2)*2':h='trunc(ih*{z}/2)*2':eval=frame")
            # crop 的 in_w 停在第一格的大小（不跟著放大），中間的位置照同一個倍數從 out_w 算
            out.append(f"crop=w=iw:h=ih:x='(trunc(out_w*{z}/2)*2-out_w)/2':y='(trunc(out_h*{z}/2)*2-out_h)/2'")
        elif kind == "shake":
            m = 1.0 + 2.0 * SHAKE * a
            out.append(f"scale=w='trunc(iw*{_f(m)}/2)*2':h='trunc(ih*{_f(m)}/2)*2'")
            out.append(f"crop=w='trunc(iw/{_f(m)}/2)*2':h='trunc(ih/{_f(m)}/2)*2'"
                       f":x='(in_w-out_w)/2*(1+sin(2*PI*{_f(SHAKE_HZ[0])}*t))'"
                       f":y='(in_h-out_h)/2*(1+cos(2*PI*{_f(SHAKE_HZ[1])}*t))'")
    return out

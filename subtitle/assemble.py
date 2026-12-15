# -*- coding: utf-8 -*-
"""
3.0 第 7 項：多段素材與多軌——時間軸的資料模型，以及把它輸出成一支影片。

到第 6 項為止，所有流程都假設「一支輸入影片」。這裡把一條時間軸描述成三種軌：

* **主軌 `main`**：一段接一段播的片段 `{"path", "in", "out"}`（取來源的 in～out 秒）。
  `volume`（0～MAX_MAIN_VOLUME，省略＝1 原本的大小；E-12g）：這段自己的聲音大小。
  不同尺寸、不同影格率的素材都縮放置中補黑邊到同一張畫布、轉成同一個影格率；
  沒有聲音的片段補靜音，接起來才不會錯位。
* **疊加軌 `overlays`**：B-roll／圖片 `{"path", "at", "in", "out", "rect", "audio"}`，
  在輸出時間 `at` 秒開始蓋在主軌上，長度 `out - in`。`rect` 是畫布上的位置與大小
  （0～1 的比例：`[x, y, w, h]`，省略＝整張蓋滿）。圖片沒有 in/out，用 `duration`。
  `audio` 預設 False：B-roll 通常只要畫面，聲音要的話再打開。`opacity` 不透明度（0.1～1，
  省略＝1 完全不透明；浮水印、半透明子母畫面用），整個框一起變淡（框裡補的黑邊也是，跟預覽一樣）。
  `fade_in`／`fade_out`（秒，0～MAX_FADE，省略＝0）：這段自己的淡入淡出（從透明淡進來、淡到透明）；
  加起來比這段長時照比例縮到剛好（修短、分割之後不會變成輸出不了）。
* **音樂軌 `music`**：`{"path", "at", "in", "out", "volume", "loop", "duck"}`，從輸出
  時間 `at` 開始放；`loop` 會重複到片尾；`fade_in`／`fade_out` 跟疊加一樣（E-12f，音量淡入淡出，
  長度照時間軸上這段的長度）；`duck` 講話時自動把音樂壓低（沿用
  `audio.py` 背景音樂閃避：config 的 `ducking` 參數，「自動適應人聲音量」打開時先量
  主軌人聲的響度再算門檻——手動的 0.06 對一般音量的人聲只壓得下 3dB 左右，實測）。

整條時間軸的長度＝主軌總長；疊加與音樂超出片尾的部分剪掉。

資料都是單純的 dict／list（可以直接存成 JSON，第 10 項專案檔會用到）。
`normalize` 檢查並補齊預設值；`build_command` 只組指令（素材的「有沒有畫面／聲音、
是不是圖片」由呼叫端傳進來，測試不必真的有檔案）；`render` 真的跑 ffmpeg。
`apply_cuts` 把剪點（`cutmarks.kept_segments`）套到時間軸上：主軌與畫面跟著剪，音樂平移。

**轉場**（第 8 項）：主軌某一段可以帶 `"transition": {"type", "duration"}`，表示「從前一段
轉進這一段」。`dissolve` 溶接（兩段畫面交疊淡換）、`fadeblack` 黑場（前一段淡到黑、再從黑淡
出這一段）；兩種都讓前後兩段重疊 duration 秒，片長跟著少 duration 秒（ffmpeg `xfade`，聲音
`acrossfade`）。剪輯器 E-13c1 再加六種（都是 ffmpeg 4.3 起就有的 xfade 種類）：白場、擦除、左推、右推、
圓形展開、柔和擦除；重疊與片長的算法跟溶接一樣。整支片頭尾的淡入淡出是時間軸的 `fade_in`／`fade_out`（秒，從黑淡入／淡到黑，
聲音一起），不改片長。

**畫面調整**（第 9 項）：主軌與畫面素材的每一段都可以帶 `"adjust"`（亮度、對比、飽和度、
裁切、旋轉、翻轉，格式見 `picture.py`），在縮放置中之前套上去。

**文字軌 `texts`**（剪輯器 E-13f1a）：標題卡、下方字條這類自己放的字 `{"text", "at", "duration", …}`
（格式見 `texttrack.py`），像圖片疊加一樣用 at＋duration、跟著剪點剪；輸出時疊加都疊好之後、字幕之前燒進畫面
（字幕壓在文字上面），在片頭片尾淡入淡出之前。軌道名單 `TRACK_KINDS` 先不放它（介面還不認得，E-13f1b 再加），
時間軸的修頭尾、分割、跨度照 `EDIT_KINDS`。

**畫面特效**（剪輯器 E-13e1）：主軌與畫面素材的每一段也可以帶 `"effects"`（黑白、懷舊、模糊、暈影…，
格式見 `vfx.py`），在縮放之後、補黑邊之前套上去（模糊與暈影不會把黑邊算進去）。

**主片縮放**（剪輯器 E-13g4b）：主軌每一段可以帶 `"keys": {"zoom": [...]}`（`keyframes.py` 的格式，時間是這一段裡的
第幾秒，倍數 1～4），補好黑邊之後整個畫面以中心放大（慢慢推近、拉遠）。剪點切開時跟著挪。
E-13g7：`"zoom_anchor"` 選往哪裡放大（`ZOOM_ANCHORS`：中間、左上、上面…右下；中間不寫）。

零 GUI 依賴。
"""
from __future__ import annotations

import math
import os
import shutil
import subprocess
from typing import Callable, Optional

from . import burner, canvasaspect, keyframes, outputspec, picture, texttrack, vfx

IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif", ".tif", ".tiff")
SAMPLE_RATE = 48000
MIN_CLIP = 0.05          # 片段最短幾秒（太短的 trim 會讓 concat 出錯）
MAX_MAIN_CLIPS = 200     # filter_complex 太長會很慢；跟 jumpcut.MAX_SEGMENTS 同一個量級
DEFAULT_IMAGE_SECONDS = 3.0
OPACITY_MIN = 0.1  # 疊加畫面最淡 10%（再淡就看不到了，不如刪掉）
MAX_FADE = 10.0    # 疊加畫面的淡入、淡出最長幾秒
DEFAULT_MUSIC_VOLUME = 0.35   # 與 audio.DEFAULT_DUCKING["music_volume"] 一致
MAX_MAIN_VOLUME = 2.0         # 主軌一段的聲音最大放大到 200%（E-12g；跟音樂軌的 volume 同一個上限）
DEFAULT_DUCK = {"threshold": 0.06, "ratio": 8.0}  # 與 audio.DEFAULT_DUCKING 的手動預設值一致
# 轉場：名稱 → (說明, ffmpeg xfade 的 transition)
TRANSITIONS = {"dissolve": ("溶接", "fade"), "fadeblack": ("黑場", "fadeblack"),
               # E-13c1：再加六種（xfade 4.3 起就有）
               "fadewhite": ("白場", "fadewhite"), "wipeleft": ("擦除", "wipeleft"),
               "slideleft": ("左推", "slideleft"), "slideright": ("右推", "slideright"),
               "circleopen": ("圓形展開", "circleopen"), "smoothleft": ("柔和擦除", "smoothleft")}
# 每一種長什麼樣（介面的提示）
TRANSITION_TIPS = {
    "dissolve": "兩段畫面交疊淡換", "fadeblack": "前一段淡到黑、再從黑淡出下一段",
    "fadewhite": "前一段淡到白、再從白淡出下一段（閃白）", "wipeleft": "下一段從右往左把畫面擦過來",
    "slideleft": "前一段往左推出去、下一段從右邊跟著進來", "slideright": "前一段往右推出去、下一段從左邊跟著進來",
    "circleopen": "下一段從畫面中間開一個圓、越開越大", "smoothleft": "像擦除，但邊緣是柔和的漸層",
}
MIN_TRANSITION = 0.1
MAX_TRANSITION = 5.0
MAX_FADE = 10.0          # 片頭淡入、片尾淡出最長幾秒


class AssembleError(ValueError):
    """時間軸本身不合理（沒有主軌、片段長度不對、位置超出畫布…）。"""


# ===== 資料模型 ===========================================================

def is_image(path: str) -> bool:
    return os.path.splitext(str(path))[1].lower() in IMAGE_EXTS


def _num(value, name, where):
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise AssembleError(f"{where}的 {name} 不是數字：{value!r}") from None
    if value != value or value in (float("inf"), float("-inf")):
        raise AssembleError(f"{where}的 {name} 不是有限的數字")
    return value


def _span(item, where, image_default=None):
    """取出 (in, out)；圖片用 duration。"""
    if image_default is not None and is_image(item.get("path", "")):
        duration = _num(item.get("duration", image_default), "duration", where)
        start, end = 0.0, duration
    else:
        start = _num(item.get("in", 0.0), "in", where)
        if "out" not in item:
            raise AssembleError(f"{where}少了 out（取到來源的第幾秒）")
        end = _num(item["out"], "out", where)
    if start < 0:
        raise AssembleError(f"{where}的 in 不能小於 0")
    if end - start < MIN_CLIP:
        raise AssembleError(f"{where}太短（{end - start:.3f} 秒），至少要 {MIN_CLIP} 秒")
    return round(start, 3), round(end, 3)


def normalize(timeline: dict) -> dict:
    """
    檢查時間軸並補齊預設值，回傳新的 dict（不改原本的）。不合理就拋 AssembleError，
    訊息寫出是哪一軌第幾段、哪裡不對。不檢查檔案存不存在（那是 render 的事）。
    """
    if not isinstance(timeline, dict):
        raise AssembleError("時間軸要是 dict")
    main = timeline.get("main") or []
    if not main:
        raise AssembleError("主軌是空的：至少要放一段素材")
    if len(main) > MAX_MAIN_CLIPS:
        raise AssembleError(f"主軌片段太多（{len(main)} 段，上限 {MAX_MAIN_CLIPS}）")
    out = {"width": None, "height": None, "fps": None, "main": [], "overlays": [], "music": [], "texts": [],
           "fade_in": 0.0, "fade_out": 0.0}
    for key in ("width", "height"):
        if timeline.get(key) is not None:
            value = int(_num(timeline[key], key, "畫布"))
            if value < 16 or value > 7680:
                raise AssembleError(f"畫布的 {key} 要在 16～7680 之間")
            out[key] = value - value % 2
    aspect = timeline.get("aspect", canvasaspect.DEFAULT)  # E-13h2b2：專案畫面比例（照原片不寫）
    if not isinstance(aspect, str) or aspect not in canvasaspect.RATIOS:
        raise AssembleError("畫面比例要是 " + "、".join(canvasaspect.RATIOS) + " 其中一個")
    if aspect != canvasaspect.DEFAULT:
        out["aspect"] = aspect
    if timeline.get("fps") is not None:
        fps = _num(timeline["fps"], "fps", "畫布")
        if not 1 <= fps <= 120:
            raise AssembleError("畫布的 fps 要在 1～120 之間")
        out["fps"] = fps

    for i, clip in enumerate(main, 1):
        where = f"主軌第 {i} 段"
        if not clip.get("path"):
            raise AssembleError(f"{where}沒有指定檔案")
        start, end = _span(clip, where, image_default=DEFAULT_IMAGE_SECONDS)
        entry = {"path": str(clip["path"]), "in": start, "out": end}
        if clip.get("transition"):
            entry["transition"] = _transition(clip["transition"], where, i)
        volume = _num(clip.get("volume", 1.0), "volume", where)  # E-12g：這段自己的聲音大小
        if not 0.0 <= volume <= MAX_MAIN_VOLUME:
            raise AssembleError(f"{where}的音量要在 0～{MAX_MAIN_VOLUME:.0%} 之間")
        if volume != 1.0:
            entry["volume"] = round(volume, 2)  # 原本的大小不記（跟以前的時間軸一模一樣）
        _put_adjust(entry, clip, where)
        try:
            keys = main_keys(clip)  # E-13g4b：縮放（超出這一段的切掉，切點補那一刻的值）
        except keyframes.KeyframeError as exc:
            raise AssembleError(f"{where}的關鍵影格不對：{exc}") from None
        keys = {p: keyframes.split(k, end - start)[0] for p, k in keys.items()}
        keys = {p: k for p, k in keys.items() if k}
        if keys:
            entry["keys"] = keys
        anchor = clip.get("zoom_anchor", "center")  # E-13g7：往哪裡放大（中間不寫）
        if anchor not in ZOOM_ANCHOR_POINTS:
            raise AssembleError(f"{where}的縮放中心要是 " + "、".join(ZOOM_ANCHOR_POINTS) + " 其中一個")
        if anchor != "center":
            entry["zoom_anchor"] = anchor
        out["main"].append(entry)
    for i, clip in enumerate(out["main"], 1):
        # 一段的頭尾都可能被轉場吃掉：兩邊加起來要比這一段短，中間至少留 MIN_CLIP 秒
        eaten = transition_seconds(clip)
        if i < len(out["main"]):
            eaten += transition_seconds(out["main"][i])
        if eaten > clip["out"] - clip["in"] - MIN_CLIP + 1e-9:
            raise AssembleError(f"主軌第 {i} 段太短（{clip['out'] - clip['in']:.3f} 秒），放不下頭尾的轉場"
                                f"（共 {eaten:.3f} 秒）：請縮短轉場")
    total = main_duration(out)
    for key, label in (("fade_in", "片頭淡入"), ("fade_out", "片尾淡出")):
        if timeline.get(key):
            value = round(_num(timeline[key], key, label), 3)
            if not 0 <= value <= MAX_FADE:
                raise AssembleError(f"{label}要在 0～{MAX_FADE:g} 秒之間")
            out[key] = value
    if out["fade_in"] + out["fade_out"] > total + 1e-9:
        raise AssembleError(f"片頭淡入加片尾淡出（{out['fade_in'] + out['fade_out']:g} 秒）比片長"
                            f"（{total:.3f} 秒）還長")

    for i, item in enumerate(timeline.get("overlays") or [], 1):
        where = f"疊加軌第 {i} 段"
        if not item.get("path"):
            raise AssembleError(f"{where}沒有指定檔案")
        start, end = _span(item, where, image_default=DEFAULT_IMAGE_SECONDS)
        at = round(_num(item.get("at", 0.0), "at", where), 3)
        if at < 0 or at >= total:
            raise AssembleError(f"{where}的 at（{at} 秒）要在 0～{total:.3f} 秒（片長）之間")
        rect = item.get("rect") or [0.0, 0.0, 1.0, 1.0]
        try:
            rect = [float(v) for v in rect]
        except (TypeError, ValueError):
            raise AssembleError(f"{where}的 rect 要是四個數字 [x, y, w, h]") from None
        if len(rect) != 4 or rect[2] <= 0 or rect[3] <= 0 or min(rect[:2]) < 0 \
                or rect[0] + rect[2] > 1.0001 or rect[1] + rect[3] > 1.0001:
            raise AssembleError(f"{where}的 rect 要在畫布裡（0～1 的比例，[x, y, w, h]）")
        entry = {"path": str(item["path"]), "at": at, "in": start, "out": end,
                 "rect": rect, "audio": bool(item.get("audio", False))}
        opacity = _num(item.get("opacity", 1.0), "opacity", where)
        if not OPACITY_MIN <= opacity <= 1.0:
            raise AssembleError(f"{where}的不透明度要在 {OPACITY_MIN:.0%}～100% 之間")
        if opacity < 1.0:
            entry["opacity"] = round(opacity, 2)  # 完全不透明不記（跟以前的專案一模一樣）
        _put_fades(entry, item, where, end - start)
        _put_adjust(entry, item, where)
        _put_keys(entry, item, where, end - start)
        out["overlays"].append(entry)

    for i, item in enumerate(timeline.get("music") or [], 1):
        where = f"音樂軌第 {i} 段"
        if not item.get("path"):
            raise AssembleError(f"{where}沒有指定檔案")
        at = round(_num(item.get("at", 0.0), "at", where), 3)
        if at < 0 or at >= total:
            raise AssembleError(f"{where}的 at（{at} 秒）要在 0～{total:.3f} 秒（片長）之間")
        start = round(_num(item.get("in", 0.0), "in", where), 3)
        end = item.get("out")
        if end is not None:
            end = round(_num(end, "out", where), 3)
            if end - start < MIN_CLIP:
                raise AssembleError(f"{where}太短")
        volume = _num(item.get("volume", DEFAULT_MUSIC_VOLUME), "volume", where)
        if not 0 <= volume <= 2:
            raise AssembleError(f"{where}的 volume 要在 0～2 之間")
        entry = {"path": str(item["path"]), "at": at, "in": start, "out": end,
                 "volume": volume, "loop": bool(item.get("loop", False)),
                 "duck": bool(item.get("duck", False))}
        span = item_span("music", entry, total)
        _put_fades(entry, item, where, span[1] - span[0])  # E-12f：照時間軸上聽得到的長度
        try:  # E-13g3：音量的關鍵影格
            keys = music_keys(item, span[1] - span[0])
        except keyframes.KeyframeError as exc:
            raise AssembleError(f"{where}的關鍵影格不對：{exc}") from None
        if keys:
            entry["keys"] = keys
        out["music"].append(entry)

    texts = timeline.get("texts") or []
    if len(texts) > texttrack.MAX_TEXTS:
        raise AssembleError(f"文字軌太多段（{len(texts)} 段，上限 {texttrack.MAX_TEXTS}）")
    for i, item in enumerate(texts, 1):  # E-13f1a
        try:
            out["texts"].append(texttrack.normalize_item(item, total, f"文字軌第 {i} 段"))
        except texttrack.TextError as exc:
            raise AssembleError(str(exc)) from None
    return out


def _put_fades(entry: dict, item: dict, where: str, length: float) -> None:
    """檢查並記上這段的淡入淡出（E-12c 疊加、E-12f 音樂）：0 或省略不記；加起來比 length 長照比例縮。"""
    for key, label in (("fade_in", "淡入"), ("fade_out", "淡出")):
        seconds = _num(item.get(key, 0.0), key, where)
        if not 0.0 <= seconds <= MAX_FADE:
            raise AssembleError(f"{where}的{label}要在 0～{MAX_FADE:g} 秒之間")
        if seconds > 0:
            entry[key] = round(seconds, 3)
    entry.update(overlay_fades(entry, length))


def _music_fades(item: dict, total: float) -> str:
    """
    音樂段自己的淡入淡出（E-12f）：`afade=…,` 接在音量後面、adelay 前面（時間從這段的開頭算）。
    長度照時間軸上這段的長度（`item_span`，片尾剪掉的照剪完的算）；沒有淡就是空字串。
    """
    start, end = item_span("music", item, total)
    fades = overlay_fades(item, end - start)
    text = ""
    if fades.get("fade_in"):
        text += f"afade=t=in:st=0:d={_fmt(fades['fade_in'])},"
    if fades.get("fade_out"):
        text += f"afade=t=out:st={_fmt(round(end - start - fades['fade_out'], 3))}:d={_fmt(fades['fade_out'])},"
    return text


OVERLAY_KEY_PROPS = ("x", "y", "opacity", "scale")  # E-13g2 位置、不透明度；E-13g4a 大小（倍數，以框的中心放大縮小）
MUSIC_KEY_PROPS = ("volume",)               # E-13g3：音樂會變的值
MUSIC_MAX_VOLUME = 2.0                      # 同音樂段 volume 的上限
MAIN_KEY_PROPS = ("zoom",)                  # E-13g4b：主軌一段的縮放（倍數，以畫面中心放大；1＝原本）


def music_keys(item: dict, length: Optional[float] = None) -> dict:
    """E-13g3：音樂段的關鍵影格 {"volume": [...]}（整理過；音量夾在 0～MUSIC_MAX_VOLUME）。不合理拋 KeyframeError。"""
    raw = item.get("keys")
    if not raw:
        return {}
    if not isinstance(raw, dict):
        raise keyframes.KeyframeError("關鍵影格要是 {值: [...]}")
    out = {}
    for prop, value in raw.items():
        if prop not in MUSIC_KEY_PROPS:
            raise keyframes.KeyframeError(f"音樂不能打 {prop!r} 的關鍵影格")
        keys = [dict(k, v=min(k["v"], MUSIC_MAX_VOLUME)) for k in keyframes.normalize(value, prop, length)]
        if keys:
            out[prop] = keys
    return out


def main_keys(item: dict, length: Optional[float] = None) -> dict:
    """
    E-13g4b：主軌一段的關鍵影格 {"zoom": [...]}（整理過）。時間是這一段裡的第幾秒（0＝這一段的開頭，
    也就是原檔的 in）。不合理拋 KeyframeError。
    """
    raw = item.get("keys")
    if not raw:
        return {}
    if not isinstance(raw, dict):
        raise keyframes.KeyframeError("關鍵影格要是 {值: [...]}")
    out = {}
    for prop, value in raw.items():
        if prop not in MAIN_KEY_PROPS:
            raise keyframes.KeyframeError(f"主片不能打 {prop!r} 的關鍵影格")
        keys = keyframes.normalize(value, prop, length)
        if keys:
            out[prop] = keys
    return out


def main_zoom_at(item: dict, local: float) -> float:
    """E-13g4b：主軌一段第 local 秒的縮放倍數（沒有關鍵影格就是 1）。預覽用，跟輸出同一套補間。"""
    keys = track_keys_safe("main", item)
    return round(keyframes.value_at(keys["zoom"], local), 4) if keys.get("zoom") else 1.0


def clip_keys(clip: dict, offset: float, length: float) -> dict:
    """
    E-13g4b：主軌一段的關鍵影格，只取第 offset 秒起、長 length 秒那一截（時間改成從那一截的開頭算；
    兩端補那一刻的值，動作接得上、後面的關鍵影格被切掉也不會停住）。切片籃、剪點切段用。
    """
    out = {}
    for prop, keys in track_keys_safe("main", clip).items():
        piece = keyframes.split(keyframes.shift(keys, offset), length)[0] if keys else []
        if piece:
            out[prop] = piece
    return out


ZOOM_ANCHORS = (("center", "中間", (0.5, 0.5)), ("top_left", "左上", (0.0, 0.0)), ("top", "上面", (0.5, 0.0)),
                ("top_right", "右上", (1.0, 0.0)), ("left", "左邊", (0.0, 0.5)), ("right", "右邊", (1.0, 0.5)),
                ("bottom_left", "左下", (0.0, 1.0)), ("bottom", "下面", (0.5, 1.0)),
                ("bottom_right", "右下", (1.0, 1.0)))  # E-13g7：放大往哪裡（那一點放大前後不動）
ZOOM_ANCHOR_POINTS = {key: point for key, _name, point in ZOOM_ANCHORS}
ZOOM_ANCHOR_NAMES = {key: name for key, name, _point in ZOOM_ANCHORS}


def zoom_anchor(item: dict) -> tuple:
    """E-13g7：主軌一段往哪裡放大 (x, y)（0～1，畫面的比例；不認得、沒給是中間）。"""
    return ZOOM_ANCHOR_POINTS.get((item or {}).get("zoom_anchor"), (0.5, 0.5))


def zoom_filters(keys: list, width: int, height: int, anchor: tuple = (0.5, 0.5)) -> list:
    """
    E-13g4b：整個畫面（補好黑邊、寬高 width×height）照關鍵影格以中心放大：scale 每一格照運算式放大（eval=frame），
    crop 裁回 width×height、置中。裁的大小寫死數字、位置用同一個倍數算，第一格就放大也不會裁錯
    （crop 的 in_w 停在第一格的大小）。時間是這一段裡的第幾秒（setpts 從 0 開始）。
    anchor（E-13g7）：往哪裡放大 (x, y)——裁的位置是多出來的寬高乘上它（中間＝一半，跟以前一模一樣）。
    """
    z = f"max(1,{keyframes.expr(keys)})"
    w = f"2*trunc({width}*{z}/2)"
    h = f"2*trunc({height}*{z}/2)"

    def part(big, size, at):
        return f"({big}-{size})/2" if at == 0.5 else f"({big}-{size})*{_fmt(at)}"

    ax, ay = anchor
    return [f"scale=w={keyframes.quoted(w)}:h={keyframes.quoted(h)}:eval=frame",
            f"crop=w={width}:h={height}:x={keyframes.quoted(part(w, width, ax))}"
            f":y={keyframes.quoted(part(h, height, ay))}"]


def track_keys_safe(kind: str, item: dict) -> dict:
    """疊加、音樂或主軌一段（kind＝"main"）的關鍵影格（壞掉的當沒有）：預覽、屬性面板、時間軸用。"""
    try:
        if kind == "main":
            return main_keys(item)
        if kind == "overlays":
            return overlay_keys(item)
        if kind == "music":
            return music_keys(item)
    except (keyframes.KeyframeError, TypeError, ValueError):
        pass
    return {}


def key_times(kind: str, item: dict) -> list:
    """E-13g5：這一段所有關鍵影格的時間（不分哪一個值、同一個時間只算一次、照時間排）。時間軸畫小菱形、拖曳用。"""
    return sorted({k["t"] for v in track_keys_safe(kind, item).values() for k in v})


def move_track_key(kind: str, item: dict, t: float, new_t: float, length: Optional[float] = None) -> dict:
    """
    E-13g5：時間軸上拖一個小菱形——這一段在 t 秒（NEAR 內）的關鍵影格，每一個值的都一起拖到 new_t（夾在
    0～length）；撞到別的時間就蓋掉那一個（同 keyframes.move_key）。回傳新的 dict（不改原本的）；t 沒有關鍵影格原樣回傳複本。
    """
    keys = track_keys_safe(kind, item)
    moved = {prop: keyframes.move_key(v, t, new_t, prop, length) for prop, v in keys.items()}
    if moved == keys:
        return dict(item)
    return dict(item, keys={prop: v for prop, v in moved.items() if v})


def music_volume_at(item: dict, local: float) -> float:
    """E-13g3：音樂段第 local 秒（這一段裡）的音量：有關鍵影格照補間，沒有就是固定的 volume。"""
    keys = track_keys_safe("music", item)
    if keys.get("volume"):
        return round(keyframes.value_at(keys["volume"], local), 4)
    try:
        return float(item.get("volume", DEFAULT_MUSIC_VOLUME))
    except (TypeError, ValueError):
        return DEFAULT_MUSIC_VOLUME


def overlay_keys(item: dict, length: Optional[float] = None, rect=None) -> dict:
    """
    E-13g2：這段疊加的關鍵影格 {"x"|"y"|"opacity": [...]}（整理過；沒有的值不列）。時間是這一段裡的第幾秒
    （0＝疊加開始的那一刻）。位置夾在畫布裡（x ≤ 1−寬、y ≤ 1−高，同 rect 的規則）。不合理拋 KeyframeError。
    """
    raw = item.get("keys")
    if not raw:
        return {}
    if not isinstance(raw, dict):
        raise keyframes.KeyframeError("關鍵影格要是 {值: [...]}")
    rect = [float(v) for v in (rect or item.get("rect") or [0.0, 0.0, 1.0, 1.0])]
    out = {}
    for prop, value in raw.items():
        if prop not in OVERLAY_KEY_PROPS:
            raise keyframes.KeyframeError(f"疊加不能打 {prop!r} 的關鍵影格")
        keys = keyframes.normalize(value, prop, length)
        if prop in ("x", "y"):
            room = round(max(0.0, 1.0 - rect[2 if prop == "x" else 3]), 4)
            keys = [dict(k, v=min(k["v"], room)) for k in keys]
        if keys:
            out[prop] = keys
    return out


def _put_keys(entry: dict, item: dict, where: str, length: float) -> None:
    try:
        keys = overlay_keys(item, length, entry["rect"])
    except keyframes.KeyframeError as exc:
        raise AssembleError(f"{where}的關鍵影格不對：{exc}") from None
    if keys:
        entry["keys"] = keys


def _put_adjust(entry: dict, item: dict, where: str) -> None:
    """有畫面調整就檢查並記上（只記跟預設不一樣的項目；什麼都沒改就不記）。"""
    if item.get("adjust"):
        try:
            adjust = picture.changes(picture.normalize(item["adjust"], where))
        except picture.PictureError as exc:
            raise AssembleError(str(exc)) from None
        if adjust:
            entry["adjust"] = adjust
    if item.get("effects"):
        try:
            effects = vfx.changes(vfx.normalize(item["effects"], where + "的畫面特效"))
        except vfx.VfxError as exc:
            raise AssembleError(str(exc)) from None
        if effects:
            entry["effects"] = effects


def _transition(value, where, index):
    if index == 1:
        raise AssembleError(f"{where}是第一段，前面沒有東西可以轉場（片頭請用 fade_in）")
    if not isinstance(value, dict):
        raise AssembleError(f"{where}的 transition 要是 {{\"type\", \"duration\"}}")
    kind = value.get("type")
    if kind not in TRANSITIONS:
        raise AssembleError(f"{where}的轉場 {kind!r} 不認得（可用：{'、'.join(TRANSITIONS)}）")
    duration = round(_num(value.get("duration", 1.0), "轉場長度", where), 3)
    if not MIN_TRANSITION <= duration <= MAX_TRANSITION:
        raise AssembleError(f"{where}的轉場長度要在 {MIN_TRANSITION:g}～{MAX_TRANSITION:g} 秒之間")
    return {"type": kind, "duration": duration}


def transition_seconds(clip: dict) -> float:
    """這一段開頭的轉場吃掉幾秒（沒有轉場是 0）。"""
    return float((clip.get("transition") or {}).get("duration", 0.0))


def main_duration(timeline: dict) -> float:
    """主軌總長（＝輸出片長）：每段長度加起來，減掉轉場重疊的部分。"""
    return round(sum(c["out"] - c["in"] - transition_seconds(c) for c in timeline["main"]), 3)


def main_spans(timeline: dict) -> list:
    """
    主軌每一段在輸出時間軸上的位置：[(開始, 結束, 片段), ...]。有轉場時，這一段比前一段的
    結束早 duration 秒開始（兩段重疊）。
    """
    spans, t = [], 0.0
    for clip in timeline["main"]:
        start = max(0.0, t - transition_seconds(clip))
        end = round(start + clip["out"] - clip["in"], 3)
        spans.append((round(start, 3), end, clip))
        t = end
    return spans


def source_at(timeline: dict, t: float):
    """
    輸出時間 t 秒播的是主軌哪一段的第幾秒：回傳 (第幾段, 來源秒數)；超出片長回 None。
    接縫上算後一段（跟播放器「到了就換下一段」一致）；轉場重疊的那幾秒也算後一段。
    """
    found = None
    for index, (start, end, clip) in enumerate(main_spans(timeline)):
        if start <= t < end:
            found = index, round(clip["in"] + (t - start), 3)
    return found


# ===== 組指令 =============================================================

def _fmt(value):
    return f"{value:.3f}".rstrip("0").rstrip(".") or "0"


def build_command(timeline: dict, output_path: str, media: dict,
                  canvas: Optional[tuple] = None, duck: Optional[dict] = None,
                  burn: Optional[str] = None, spec: Optional[dict] = None) -> list:
    """
    組出 ffmpeg 指令。timeline 要先 normalize。

    media：{路徑: {"video": bool, "audio": bool}}——每個素材有沒有畫面、有沒有聲音
    （圖片看副檔名）。canvas：(寬, 高, fps)，時間軸沒指定的部分用它補（render 會拿主軌
    第一段量到的值）；兩邊都沒有就用 1920x1080、30fps。duck：閃避的 {"threshold", "ratio"}，
    省略用 DEFAULT_DUCK。burn（E-11a）：疊加都疊好之後再套在畫面上的濾鏡（燒字幕的 `ass='…'`），
    在片頭片尾淡入淡出之前——淡出時字幕跟畫面一起暗。spec（E-11f）：輸出規格（`outputspec`）——縮放與幀率
    放在最後（字幕、淡出都照原尺寸做完再縮）、CRF 與聲音位元率；省略＝照現在（CRF 20、192k、原尺寸）。
    """
    duck = dict(DEFAULT_DUCK, **(duck or {}))
    width, height, fps = canvas_size(timeline, canvas)
    total = main_duration(timeline)

    inputs, filters = [], []

    def add_input(path, image_seconds=None, loop=False, seek=None):
        # seek=(進點, 長度)：在輸入端就跳到進點、只讀那一段（-ss 放在 -i 前面）。用 trim 濾鏡的話
        # 每一段都要從檔頭解碼到進點，跟剪點一起輸出時同一支片會切成幾十段，慢一倍以上（實測）。
        if image_seconds is not None:
            inputs.extend(["-loop", "1", "-framerate", _fmt(fps), "-t", _fmt(image_seconds), "-i", path])
        elif loop:
            inputs.extend(["-stream_loop", "-1", "-i", path])
        elif seek is not None:
            inputs.extend(["-ss", _fmt(seek[0]), "-t", _fmt(seek[1]), "-i", path])
        else:
            inputs.extend(["-i", path])
        return inputs.count("-i") - 1

    def info(path):
        found = media.get(path) or media.get(os.path.abspath(path)) or {}
        if is_image(path):
            return {"video": True, "audio": False}
        return {"video": bool(found.get("video", True)), "audio": bool(found.get("audio", False)),
                "mono": found.get("channels") == 1}

    def stereo(meta):
        """
        轉成立體聲（E-12i）：單聲道兩邊都放原本的大小（ffmpeg 自己補的話每邊只有 0.707，小聲 3dB）；
        其他的照 aformat 轉。
        """
        mono = "pan=stereo|c0=c0|c1=c0," if meta.get("mono") else ""
        return f"{mono}aformat=sample_rates={SAMPLE_RATE}:channel_layouts=stereo"

    def fit(label_in, label_out, w, h, pts_offset=0.0, adjust=None, effects=None, length=None, zoom=None,
            anchor=(0.5, 0.5)):
        chain = [f"[{label_in}]"]
        parts = []
        parts.append("setpts=PTS-STARTPTS" + (f"+{_fmt(pts_offset)}/TB" if pts_offset else ""))
        parts.extend(picture.filters(adjust) if adjust else [])  # 畫面調整：縮放置中之前
        parts.append(f"scale={w}:{h}:force_original_aspect_ratio=decrease")
        # 畫面特效：縮好之後、補黑邊之前；推近照這一段的長度與起點（E-13e3）
        parts.extend(vfx.filters(effects, h, length, pts_offset) if effects else [])
        parts.append(f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black")
        parts.extend(zoom_filters(zoom, w, h, anchor) if zoom else [])  # E-13g4b：主片縮放（黑邊一起放大，同預覽）
        parts.append("setsar=1")
        parts.append(f"fps={_fmt(fps)}")
        filters.append("".join(chain) + ",".join(parts) + f"[{label_out}]")

    # ---- 主軌 ----
    for n, clip in enumerate(timeline["main"]):
        meta = info(clip["path"])
        length = clip["out"] - clip["in"]
        if is_image(clip["path"]):
            idx = add_input(clip["path"], image_seconds=length)
            fit(f"{idx}:v", f"mv{n}", width, height, adjust=clip.get("adjust"), effects=clip.get("effects"),
                length=length, zoom=(clip.get("keys") or {}).get("zoom"), anchor=zoom_anchor(clip))
        else:
            idx = add_input(clip["path"], seek=(clip["in"], length))
            if not meta["video"]:
                raise AssembleError(f"主軌第 {n + 1} 段沒有畫面：{os.path.basename(clip['path'])}"
                                    "（只有聲音的請放音樂軌）")
            fit(f"{idx}:v", f"mv{n}", width, height, adjust=clip.get("adjust"), effects=clip.get("effects"),
                length=length, zoom=(clip.get("keys") or {}).get("zoom"), anchor=zoom_anchor(clip))
        if meta["audio"]:
            filters.append(f"[{idx}:a]asetpts=PTS-STARTPTS,{stereo(meta)},apad,atrim=duration={_fmt(length)}"
                           + (f",volume={_fmt(clip['volume'])}" if clip.get("volume", 1.0) != 1.0 else "")
                           + f"[ma{n}]")
        else:
            filters.append(f"anullsrc=r={SAMPLE_RATE}:cl=stereo,atrim=duration={_fmt(length)}[ma{n}]")
    if not any(transition_seconds(c) for c in timeline["main"]):
        pairs = "".join(f"[mv{n}][ma{n}]" for n in range(len(timeline["main"])))
        filters.append(f"{pairs}concat=n={len(timeline['main'])}:v=1:a=1[base0][voice]")
    else:
        _join_with_transitions(timeline["main"], filters)

    # ---- 疊加軌 ----
    video = "base0"
    extra_audio = []
    for n, item in enumerate(timeline["overlays"]):
        meta = info(item["path"])
        length = min(item["out"] - item["in"], total - item["at"])
        ox, oy, ow, oh = overlay_box(item["rect"], width, height)
        if is_image(item["path"]):
            idx = add_input(item["path"], image_seconds=length)
            fit(f"{idx}:v", f"ov{n}", ow, oh, pts_offset=item["at"], adjust=item.get("adjust"),
                effects=item.get("effects"), length=length)
        else:
            if not meta["video"]:
                raise AssembleError(f"疊加軌第 {n + 1} 段沒有畫面：{os.path.basename(item['path'])}")
            idx = add_input(item["path"], seek=(item["in"], length))
            fit(f"{idx}:v", f"ov{n}", ow, oh, pts_offset=item["at"], adjust=item.get("adjust"),
                effects=item.get("effects"), length=length)
        end = round(item["at"] + length, 3)
        layer = f"ov{n}"
        alpha = []
        keys = item.get("keys") or {}
        if keys.get("opacity"):  # E-13g2：不透明度會變（每一格乘上運算式；時間是輸出的時間）
            alpha.append(keyframes.alpha_filter(keys["opacity"], item["at"]))
        elif item.get("opacity", 1.0) < 1.0:  # 不透明度：整個框（含補的黑邊）一起變淡，同預覽
            alpha.append(f"colorchannelmixer=aa={_fmt(item['opacity'])}")
        x_expr = f"{width}*({keyframes.expr(keys['x'], item['at'])})" if keys.get("x") else None
        y_expr = f"{height}*({keyframes.expr(keys['y'], item['at'])})" if keys.get("y") else None
        fades = overlay_fades(item, length)  # 片尾剪掉的那段：淡出照剪完的長度算
        if fades.get("fade_in"):  # E-12c：這段自己的淡入淡出（時間是輸出的時間，素材已經挪到 at）
            alpha.append(f"fade=t=in:st={_fmt(item['at'])}:d={_fmt(fades['fade_in'])}:alpha=1")
        if fades.get("fade_out"):
            alpha.append(f"fade=t=out:st={_fmt(round(item['at'] + length - fades['fade_out'], 3))}:"
                         f"d={_fmt(fades['fade_out'])}:alpha=1")
        if alpha:
            filters.append(f"[ov{n}]format=yuva420p,{','.join(alpha)}[ovo{n}]")
            layer = f"ovo{n}"
        if keys.get("scale"):  # E-13g4a：大小會變——每一格重新縮放，以框的中心放大縮小（overlay 的 w／h 是這一格的大小）
            s = keyframes.expr(keys["scale"], item["at"])
            filters.append(f"[{layer}]scale=w='max(2,2*trunc({ow}*({s})/2))':h='max(2,2*trunc({oh}*({s})/2))'"
                           f":eval=frame[ovs{n}]")
            layer = f"ovs{n}"
            x_expr = f"{x_expr or ox}+({ow}-w)/2"
            y_expr = f"{y_expr or oy}+({oh}-h)/2"
        if x_expr:  # E-13g2：位置會變（overlay 每一格重算 x／y）
            ox = keyframes.quoted(x_expr)
        if y_expr:
            oy = keyframes.quoted(y_expr)
        filters.append(f"[{video}][{layer}]overlay={ox}:{oy}:eof_action=pass:"
                       f"enable='between(t,{_fmt(item['at'])},{_fmt(end)})'[base{n + 1}]")
        video = f"base{n + 1}"
        if item["audio"] and meta["audio"] and not is_image(item["path"]):
            delay = int(round(item["at"] * 1000))
            filters.append(f"[{idx}:a]asetpts=PTS-STARTPTS,{stereo(meta)},adelay={delay}|{delay}[oa{n}]")
            extra_audio.append(f"oa{n}")

    # ---- 音樂軌 ----
    music = []
    ducked = any(m["duck"] for m in timeline["music"])
    if ducked:
        filters.append("[voice]asplit=2[voice][sidechain]")
        side_count = sum(1 for m in timeline["music"] if m["duck"])
        if side_count > 1:
            filters.append("[sidechain]asplit=" + str(side_count)
                           + "".join(f"[sc{k}]" for k in range(side_count)))
            side_labels = [f"sc{k}" for k in range(side_count)]
        else:
            side_labels = ["sidechain"]
    for n, item in enumerate(timeline["music"]):
        meta = info(item["path"])
        if not meta["audio"]:
            raise AssembleError(f"音樂軌第 {n + 1} 段沒有聲音：{os.path.basename(item['path'])}")
        room = round(total - item["at"], 3)
        idx = add_input(item["path"], loop=item["loop"])
        trim = f"atrim=start={_fmt(item['in'])}"
        if item["out"] is not None and not item["loop"]:
            trim += f":end={_fmt(item['out'])}"
        length_cap = room
        if item["loop"] and item["out"] is not None:
            # 循環一段（in～out）：先取那一段再重複
            trim = f"atrim=start={_fmt(item['in'])}:end={_fmt(item['out'])},aloop=loop=-1:size=2e9"
        delay = int(round(item["at"] * 1000))
        volume = _fmt(item["volume"])
        if (item.get("keys") or {}).get("volume"):  # E-13g3：音量照關鍵影格變（時間從這段開頭算）
            volume = keyframes.quoted(keyframes.expr(item["keys"]["volume"])) + ":eval=frame"
        filters.append(f"[{idx}:a]{trim},asetpts=PTS-STARTPTS,{stereo(meta)},"
                       f"atrim=duration={_fmt(length_cap)},volume={volume},"
                       + _music_fades(item, total) + f"adelay={delay}|{delay}[mu{n}]")
        label = f"mu{n}"
        if item["duck"]:
            side = side_labels.pop(0)
            filters.append(f"[{label}][{side}]sidechaincompress=threshold={duck['threshold']:.4f}:"
                           f"ratio={_fmt(duck['ratio'])}:attack=5:release=300:makeup=1[md{n}]")
            label = f"md{n}"
        music.append(label)

    mix = ["voice"] + extra_audio + music
    if len(mix) > 1:
        filters.append("".join(f"[{m}]" for m in mix)
                       + f"amix=inputs={len(mix)}:duration=first:dropout_transition=0:normalize=0[aout]")
        audio_label = "aout"
    else:
        audio_label = "voice"

    if burn:
        filters.append(f"[{video}]{burn}[vsub]")
        video = "vsub"

    # ---- 片頭淡入、片尾淡出：整個畫面（含疊加）與混好的聲音一起 ----
    fades_v, fades_a = [], []
    if timeline.get("fade_in"):
        fades_v.append(f"fade=t=in:st=0:d={_fmt(timeline['fade_in'])}")
        fades_a.append(f"afade=t=in:st=0:d={_fmt(timeline['fade_in'])}")
    if timeline.get("fade_out"):
        start = _fmt(round(total - timeline["fade_out"], 3))
        fades_v.append(f"fade=t=out:st={start}:d={_fmt(timeline['fade_out'])}")
        fades_a.append(f"afade=t=out:st={start}:d={_fmt(timeline['fade_out'])}")
    if fades_v:
        filters.append(f"[{video}]" + ",".join(fades_v) + "[vfade]")
        filters.append(f"[{audio_label}]" + ",".join(fades_a) + "[afade]")
        video, audio_label = "vfade", "afade"

    if not outputspec.has_video(spec):
        # E-22a：只輸出聲音——畫面那一條接到 nullsink（濾鏡圖的輸出不能空著），只 map 聲音
        filters.append(f"[{video}]nullsink")
        return (["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"] + inputs
                + ["-filter_complex", ";".join(filters), "-map", f"[{audio_label}]", "-vn",
                   *outputspec.audio_args(spec), "-t", _fmt(total),
                   "-progress", "pipe:1", output_path])
    final = outputspec.video_filter(spec)
    if final:
        filters.append(f"[{video}]{final}[vspec]")
        video = "vspec"
    return (["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"] + inputs
            + ["-filter_complex", ";".join(filters),
               "-map", f"[{video}]", "-map", f"[{audio_label}]",
               *outputspec.video_args(spec), "-pix_fmt", outputspec.pix_fmt(spec),
               *outputspec.audio_args(spec), "-t", _fmt(total),
               "-progress", "pipe:1", output_path])


def canvas_size(timeline: dict, canvas: Optional[tuple] = None) -> tuple:
    """輸出畫布 (寬, 高, fps)：時間軸指定的優先，沒有用 canvas（主軌第一段量到的），都沒有 1920x1080、30fps。"""
    cw, ch, cfps = canvas or (None, None, None)
    width = timeline.get("width") or cw or 1920
    height = timeline.get("height") or ch or 1080
    fps = timeline.get("fps") or cfps or 30.0
    return int(width) - int(width) % 2, int(height) - int(height) % 2, fps


def _join_with_transitions(main: list, filters: list) -> None:
    """
    有轉場時把主軌接起來：沒有轉場的相鄰幾段先 concat 成一組，組與組之間用 xfade（畫面）
    與 acrossfade（聲音）接。xfade 的 offset＝前面已經接好的長度減掉轉場長度。
    輸出 [base0][voice]，跟沒有轉場時一樣。
    """
    groups = []  # [(第幾段起, 第幾段止, 進這一組的轉場)]
    for n, clip in enumerate(main):
        if n == 0 or transition_seconds(clip):
            groups.append([n, n, clip.get("transition")])
        else:
            groups[-1][1] = n
    lengths = []
    for g, (first, last, _t) in enumerate(groups):
        count = last - first + 1
        pairs = "".join(f"[mv{n}][ma{n}]" for n in range(first, last + 1))
        # 統一像素格式與時基：xfade 要兩邊一模一樣
        filters.append(f"{pairs}concat=n={count}:v=1:a=1[gc{g}][ga{g}]")
        filters.append(f"[gc{g}]format=yuv420p,settb=AVTB[gv{g}]")
        lengths.append(sum(main[n]["out"] - main[n]["in"] for n in range(first, last + 1)))
    video, audio, done = "gv0", "ga0", lengths[0]
    for g in range(1, len(groups)):
        transition = groups[g][2]
        d = float(transition["duration"])
        kind = TRANSITIONS[transition["type"]][1]
        last = g == len(groups) - 1
        v_out, a_out = ("base0", "voice") if last else (f"xv{g}", f"xa{g}")
        filters.append(f"[{video}][gv{g}]xfade=transition={kind}:duration={_fmt(d)}:"
                       f"offset={_fmt(round(done - d, 3))}[{v_out}]")
        filters.append(f"[{audio}][ga{g}]acrossfade=d={_fmt(d)}:c1=tri:c2=tri[{a_out}]")
        video, audio = v_out, a_out
        done = done - d + lengths[g]


# ===== 給時間軸介面用 =====================================================
# 介面（gui_qt）只負責畫與拖；「新加進來的素材長什麼樣、佔時間軸的哪一段、拖到哪裡
# 要夾住」都在這裡，之後換介面不用重寫。

TRACK_KINDS = ("overlays", "music")
TEXT_KIND = "texts"  # E-13f1a：文字軌（介面認得之前不放進 TRACK_KINDS）
EDIT_KINDS = TRACK_KINDS + (TEXT_KIND,)  # 時間軸上能修頭尾、分割、算跨度的軌


def _timed(kind: str, item: dict) -> bool:
    """這段用 at＋duration（圖片疊加、文字），不是 in～out。"""
    return kind == TEXT_KIND or (kind == "overlays" and is_image(item.get("path", "")))


def probe_seconds(path: str) -> Optional[float]:
    """
    素材片長（秒）。量不到（沒有 ffprobe、檔案壞掉、圖片）回傳 None——不猜：
    `media.probe_duration` 失敗時回 60 秒，拿來當素材長度會憑空多出一段。
    """
    import shutil
    if is_image(path) or not shutil.which("ffprobe"):
        return None
    try:
        done = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                               "-of", "default=noprint_wrappers=1:nokey=1", path],
                              capture_output=True, timeout=30)
        value = float((done.stdout or b"").decode("utf-8", errors="ignore").strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return round(value, 3) if done.returncode == 0 and value > 0 else None


def clamp_at(at: float, total: float) -> float:
    """開始時間夾在 0～片尾前 MIN_CLIP 秒（再往後就放不下任何東西）。"""
    return round(max(0.0, min(float(at), float(total) - MIN_CLIP)), 3)


def new_overlay(path: str, at: float, total: float, seconds: Optional[float] = None) -> dict:
    """
    在 at 秒加一段疊加：圖片放 DEFAULT_IMAGE_SECONDS 秒；影片整段（seconds＝它的片長，
    量不到就拋 AssembleError）。位置預設蓋滿整張畫面，聲音預設關。

    影片與音樂另外記 `length`（素材本身多長），修頭尾時才知道最多能拉到哪；normalize
    不看它，輸出不受影響。
    """
    at = clamp_at(at, total)
    if is_image(path):
        return {"path": path, "at": at, "duration": DEFAULT_IMAGE_SECONDS}
    if not seconds or seconds < MIN_CLIP:
        raise AssembleError(f"量不到這段影片有多長：{os.path.basename(path)}")
    seconds = round(float(seconds), 3)
    return {"path": path, "at": at, "in": 0.0, "out": seconds, "length": seconds}


def new_music(path: str, at: float, total: float, seconds: Optional[float] = None) -> dict:
    """在 at 秒加一段音樂：整首、預設音量、不循環、講話時自動壓低（配樂最常見的用法）。"""
    if is_image(path):
        raise AssembleError(f"圖片不能放音樂軌：{os.path.basename(path)}")
    if not seconds or seconds < MIN_CLIP:
        raise AssembleError(f"量不到這段聲音有多長：{os.path.basename(path)}")
    seconds = round(float(seconds), 3)
    return {"path": path, "at": clamp_at(at, total), "in": 0.0, "out": seconds, "length": seconds,
            "volume": DEFAULT_MUSIC_VOLUME, "loop": False, "duck": True}


def without_tracks(timeline: dict, off) -> dict:
    """
    關掉的軌不算（E-12h，軌道標頭的隱藏／靜音）：回傳新的時間軸，off 裡的軌（"overlays"／"music"／"texts"）換成空的。
    其他照舊（不改原本的）。不認得的軌拋 ValueError。
    """
    off = set(off or ())
    unknown = off - set(EDIT_KINDS)
    if unknown:
        raise ValueError(f"不認得的軌：{sorted(unknown)}")
    out = dict(timeline)
    for kind in off:
        out[kind] = []
    return out


def item_span(kind: str, item: dict, total: float) -> tuple:
    """
    這段素材佔輸出時間軸的 (開始, 結束)，超出片尾的剪掉（跟輸出時一樣）。
    循環的音樂、沒給 out 的音樂一路到片尾。
    """
    if kind not in EDIT_KINDS:
        raise ValueError(f"不認得的軌：{kind!r}")
    at = float(item.get("at", 0.0))
    if _timed(kind, item):
        length = float(item.get("duration", DEFAULT_IMAGE_SECONDS))
    elif kind == "music" and (item.get("loop") or item.get("out") is None):
        length = float(total) - at
    else:
        length = float(item["out"]) - float(item.get("in", 0.0))
    return round(at, 3), round(min(at + length, float(total)), 3)


def trimmable_edges(kind: str, item: dict) -> tuple:
    """這段素材哪些邊能拖：循環或沒給 out 的音樂一路到片尾，只有頭能修。"""
    if kind == "music" and (item.get("loop") or item.get("out") is None):
        return ("start",)
    return ("start", "end")


def trim_item(kind: str, item: dict, edge: str, t: float, total: float) -> dict:
    """
    把一段素材的頭（edge="start"）或尾（"end"）拖到輸出的第 t 秒，回傳新的 dict（不改
    原本的）。跟剪片軟體一樣：

    * 拖頭：開始時間與素材的進點一起動，尾巴不動（影片／音樂往右拖＝剪掉前面一段）。
      進點不能小於 0；圖片沒有進點，只改 duration。
    * 拖尾：只改出點（圖片改 duration），最多到素材本身的長度（`length`，沒記就不限）
      與片尾。
    * 不論哪一邊，至少留 MIN_CLIP 秒；開始時間夾在片內。
    """
    if edge not in trimmable_edges(kind, item):
        return dict(item)
    total = float(total)
    out = dict(item)
    at = float(item.get("at", 0.0))
    image = _timed(kind, item)
    if image:
        length = float(item.get("duration", DEFAULT_IMAGE_SECONDS))
    else:
        start_in = float(item.get("in", 0.0))
        length = float(item["out"]) - start_in
    end = at + length
    t = float(t)
    if edge == "start":
        low = 0.0 if image else max(0.0, at - start_in)
        new_at = min(max(t, low), end - MIN_CLIP, total - MIN_CLIP)
        new_at = round(max(new_at, low), 3)
        out["at"] = new_at
        if image:
            out["duration"] = round(end - new_at, 3)
        else:
            out["in"] = round(start_in + (new_at - at), 3)
        keys = track_keys_safe(kind, item)
        if keys:  # E-13g2：關鍵影格跟著內容走
            out["keys"] = {p: keyframes.shift(v, new_at - at) for p, v in keys.items()}
        return out
    if image:
        out["duration"] = round(min(max(t - at, MIN_CLIP), max(total - at, MIN_CLIP)), 3)
        return out
    limit = start_in + (total - at)
    if item.get("length"):
        limit = min(limit, float(item["length"]))
    out["out"] = round(min(max(start_in + (t - at), start_in + MIN_CLIP), max(limit, start_in + MIN_CLIP)), 3)
    return out


def split_item(kind: str, item: dict, t: float, total: float) -> tuple:
    """
    在輸出的第 t 秒把一段素材切成兩段（剪片軟體的「分割」），回傳 (前段, 後段) 兩個新的 dict（不改原本的）。
    後段從 t 開始、進點往後挪同樣的秒數（圖片改 duration）；其他屬性（音量、位置、畫面調整…）兩段都留著。
    t 要在這段素材裡面、離頭尾至少 MIN_CLIP 秒；循環或沒給 out 的音樂一路到片尾，不能切（拋 AssembleError）。
    """
    if kind == "music" and (item.get("loop") or item.get("out") is None):
        raise AssembleError("循環播放的音樂一路到片尾，不能分割（先關掉「循環」）")
    start, end = item_span(kind, item, total)
    t = round(float(t), 3)
    if not start + MIN_CLIP <= t <= end - MIN_CLIP:
        raise AssembleError("播放頭要在這段素材裡面，離頭尾至少 0.05 秒")
    offset = round(t - float(item.get("at", 0.0)), 3)
    head, tail = dict(item), dict(item)
    tail["at"] = t
    if _timed(kind, item):
        duration = float(item.get("duration", DEFAULT_IMAGE_SECONDS))
        head["duration"] = offset
        tail["duration"] = round(duration - offset, 3)
    else:
        cut = round(float(item.get("in", 0.0)) + offset, 3)
        head["out"] = cut
        tail["in"] = cut
    head.pop("fade_out", None)  # 淡出留在後段的尾巴、淡入留在前段的開頭（切開的地方不淡）
    tail.pop("fade_in", None)
    keys = track_keys_safe(kind, item)
    if keys:  # E-13g2：關鍵影格切成兩半（切點補那一刻的值）
        halves = {p: keyframes.split(v, offset) for p, v in keys.items()}
        head["keys"] = {p: h for p, (h, _t) in halves.items() if h}
        tail["keys"] = {p: t for p, (_h, t) in halves.items() if t}
        for part in (head, tail):
            if not part["keys"]:
                part.pop("keys")
    if kind == TEXT_KIND:  # 文字的出場動畫留在後段、入場留在前段（E-13f1a）
        head.pop("anim_out", None)
        tail.pop("anim_in", None)
    return head, tail


# 子畫面的預設位置（rect 是畫布上 0～1 的比例 [x, y, w, h]）。小畫面佔寬高的三分之一，
# 離邊 4%：常見的「右上角放一個講者」。
OVERLAY_POSITIONS = (
    ("full", "蓋滿整個畫面", [0.0, 0.0, 1.0, 1.0]),
    ("top_right", "右上小畫面", [0.62, 0.04, 0.34, 0.34]),
    ("top_left", "左上小畫面", [0.04, 0.04, 0.34, 0.34]),
    ("bottom_right", "右下小畫面", [0.62, 0.62, 0.34, 0.34]),
    ("bottom_left", "左下小畫面", [0.04, 0.62, 0.34, 0.34]),
)


def overlay_box(rect, width: int, height: int) -> tuple:
    """
    疊加在 width x height 的畫布上佔的框 (x, y, w, h)（像素，寬高取偶數，x264 的要求）。
    輸出與播放器的預覽都用這一個，兩邊才會擺在同一個地方。素材在框裡等比縮小、置中，
    空出來的地方補黑（見 fit_inside）。
    """
    x, y, w, h = (float(v) for v in (rect or [0.0, 0.0, 1.0, 1.0]))
    ow = max(2, int(round(width * w / 2.0)) * 2)
    oh = max(2, int(round(height * h / 2.0)) * 2)
    return int(round(width * x)), int(round(height * y)), ow, oh


def fit_inside(src_w: float, src_h: float, box_w: float, box_h: float) -> tuple:
    """素材在框裡的位置 (x, y, w, h)：等比縮放到放得進框、置中（同 ffmpeg 的 decrease＋pad）。"""
    if src_w <= 0 or src_h <= 0:
        return 0.0, 0.0, float(box_w), float(box_h)
    scale = min(box_w / float(src_w), box_h / float(src_h))
    w, h = src_w * scale, src_h * scale
    return (box_w - w) / 2.0, (box_h - h) / 2.0, w, h


def overlays_at(overlays, t: float, total: float) -> list:
    """
    輸出第 t 秒有哪幾段疊加：[(第幾段, 素材的第幾秒)]，照疊上去的順序（後加的在上面）。
    圖片沒有「第幾秒」，回傳 None。給播放器的預覽用，時間範圍跟輸出一樣（item_span）。
    """
    t = float(t)
    out = []
    for index, item in enumerate(overlays or []):
        start, end = item_span("overlays", item, total)
        if start <= t < end:
            source = None if is_image(item.get("path", "")) else \
                round(float(item.get("in", 0.0)) + (t - float(item.get("at", 0.0))), 3)
            out.append((index, source))
    return out


def overlay_position(item: dict) -> str:
    """這段疊加用的是哪個預設位置；不是任何一個時回傳 "custom"。沒給 rect＝蓋滿。"""
    rect = [float(v) for v in (item.get("rect") or [0.0, 0.0, 1.0, 1.0])]
    for key, _label, preset in OVERLAY_POSITIONS:
        if all(abs(a - b) < 1e-6 for a, b in zip(rect, preset)):
            return key
    return "custom"


def overlay_opacity(item: dict) -> float:
    """這段疊加的不透明度（0.1～1；沒給、壞掉的值＝1）。預覽與屬性面板用；輸出照 normalize 檢查過的。"""
    try:
        value = float(item.get("opacity", 1.0))
    except (TypeError, ValueError):
        return 1.0
    if value != value:  # NaN
        return 1.0
    return min(max(value, OPACITY_MIN), 1.0)


def overlay_fades(item: dict, length: float) -> dict:
    """
    這段疊加（或音樂，E-12f）實際的 {"fade_in", "fade_out"}（秒；0 的不放）。兩個加起來比 length 長時照比例縮到剛好
    （修短、分割、片尾剪掉之後還是輸出得了）。壞掉的值當 0。
    """
    def seconds(key):
        try:
            value = float(item.get(key, 0.0))
        except (TypeError, ValueError):
            return 0.0
        return min(max(value, 0.0), MAX_FADE)  # NaN 比什麼都不大，最後不會被放進去

    fade_in, fade_out = seconds("fade_in"), seconds("fade_out")
    length = max(float(length), 0.0)
    if fade_in + fade_out > length > 0:
        scale = length / (fade_in + fade_out)
        fade_in, fade_out = fade_in * scale, fade_out * scale
    out = {}
    if fade_in > 0:
        out["fade_in"] = round(fade_in, 3)
    if fade_out > 0:
        out["fade_out"] = round(fade_out, 3)
    return out


def drag_fade(item: dict, key: str, seconds: float, total: float, kind: str = "overlays") -> dict:
    """
    在時間軸上拖淡入（或淡出）的把手到 seconds 秒長（E-12e；kind="music" 是音樂段，E-12f）：
    回傳新的 dict（不改原本的）。
    夾在 0～MAX_FADE、不超過這段的長度減掉另一邊；四捨五入到 0.1 秒；0 拿掉這個鍵。
    """
    if key not in ("fade_in", "fade_out"):
        raise ValueError(f"不認得的淡入淡出：{key!r}")
    start, end = item_span(kind, item, total)
    other = overlay_fades(item, end - start).get("fade_out" if key == "fade_in" else "fade_in", 0.0)
    value = min(max(float(seconds), 0.0), MAX_FADE, max(end - start - other, 0.0))
    value = round(round(value * 10) / 10.0, 3)
    if value > end - start - other:  # 四捨五入進位超過了：往下取
        value = round(int((end - start - other) * 10) / 10.0, 3)
    out = dict(item)
    if value > 0:
        out[key] = value
    else:
        out.pop(key, None)
    return out


def overlay_keys_safe(item: dict) -> dict:
    try:
        return overlay_keys(item)
    except (keyframes.KeyframeError, TypeError, ValueError):
        return {}


def overlay_rect_at(item: dict, seconds: float, total: float) -> list:
    """E-13g2：輸出的第 seconds 秒這段疊加的框（位置有關鍵影格就照補間；預覽與把手用，跟輸出同一套）。"""
    rect = [float(v) for v in (item.get("rect") or [0.0, 0.0, 1.0, 1.0])]
    keys = overlay_keys_safe(item)
    if keys.get("x") or keys.get("y") or keys.get("scale"):
        start, _end = item_span("overlays", item, total)
        local = float(seconds) - start
        for prop, n in (("x", 0), ("y", 1)):
            if keys.get(prop):
                rect[n] = round(keyframes.value_at(keys[prop], local), 4)
        if keys.get("scale"):  # E-13g4a：以框的中心放大縮小
            s = keyframes.value_at(keys["scale"], local)
            cx, cy = rect[0] + rect[2] / 2, rect[1] + rect[3] / 2
            w, h = rect[2] * s, rect[3] * s
            rect = [round(cx - w / 2, 4), round(cy - h / 2, 4), round(w, 4), round(h, 4)]
    return rect


def overlay_opacity_at(item: dict, local: float) -> float:
    """E-13g2：這段疊加第 local 秒（這一段裡）的不透明度：有關鍵影格照補間，沒有就是固定的那個。"""
    keys = overlay_keys_safe(item)
    if keys.get("opacity"):
        return min(max(keyframes.value_at(keys["opacity"], local), 0.0), 1.0)
    return overlay_opacity(item)


def overlay_alpha(item: dict, seconds: float, total: float) -> float:
    """
    輸出的第 seconds 秒這段疊加的不透明度（不透明度 × 淡入淡出，0～1；不在這段裡回傳 0）。
    預覽用；跟輸出一樣是直線淡。
    """
    start, end = item_span("overlays", item, total)
    t = float(seconds)
    if not start <= t < end:
        return 0.0
    fades = overlay_fades(item, end - start)
    factor = 1.0
    if fades.get("fade_in"):
        factor = min(factor, (t - start) / fades["fade_in"])
    if fades.get("fade_out"):
        factor = min(factor, (end - t) / fades["fade_out"])
    return round(overlay_opacity_at(item, t - start) * min(max(factor, 0.0), 1.0), 4)


def position_rect(key: str) -> list:
    for name, _label, rect in OVERLAY_POSITIONS:
        if name == key:
            return list(rect)
    raise ValueError(f"不認得的位置：{key!r}")


# ===== 跟剪點一起輸出（第五階段） =========================================

def usable_keep(keep) -> list:
    """剪點留下的片段裡，夠長（≥ MIN_CLIP）才能接的那些；主軌、素材、字幕都照這一份對時間。"""
    return [(round(float(s), 3), round(float(e), 3)) for s, e in keep or []
            if float(e) - float(s) >= MIN_CLIP - 1e-9]


def cut_time(t: float, keep, seams=None) -> float:
    """
    原本的第 t 秒 → 剪後的第幾秒。keep 是 `usable_keep` 過的保留片段；seams 是每段開頭的
    接縫轉場吃掉幾秒（`seam_durations`，省略＝硬切，結果跟 `cutmarks.remap_time` 一樣）。
    落在保留片段裡：照那一段算（有轉場時這一段整段往前挪，跟前一段重疊）；落在剪掉的
    地方：下一段保留片段的開頭；最後一段之後：剪後的片尾。
    """
    t = float(t)
    if not is_time_ordered(keep):
        return _cut_time_ordered(t, keep, seams)
    position = 0.0
    for k, (start, end) in enumerate(keep):
        position -= float(seams[k]) if seams else 0.0
        if t < start:
            return round(position, 3)
        if t <= end:
            return round(position + (t - start), 3)
        position += end - start
    return round(position, 3)


def is_time_ordered(keep) -> bool:
    """保留片段是照時間排的（沒有被重排過，E-10e）。"""
    starts = [float(s) for s, _e in keep or []]
    return starts == sorted(starts)


def _cut_time_ordered(t: float, keep, seams=None) -> float:
    """
    cut_time 的重排版（E-10e2）：keep 照輸出的順序排（不一定照時間）。落在某段裡：那段在輸出的位置
    ＋段內偏移；落在剪掉的地方：原片裡下一段的開頭；原片最後一段之後：那一段在輸出的結尾。
    """
    from .cutmarks import ordered_index_at
    positions, position = [], 0.0
    for k, (start, end) in enumerate(keep):
        position -= float(seams[k]) if seams else 0.0
        positions.append(position)
        position += end - start
    i = ordered_index_at(keep, t)
    if i >= 0:
        start, end = keep[i]
        return round(positions[i] + min(max(t - start, 0.0), end - start), 3)
    later = [(start, j) for j, (start, _end) in enumerate(keep) if start > t]
    if later:
        return round(positions[min(later)[1]], 3)
    last = max(range(len(keep)), key=lambda j: keep[j][1])
    return round(positions[last] + keep[last][1] - keep[last][0], 3)


def _cut_main(timeline: dict, keep) -> tuple:
    """主軌照 keep 切段：([(第幾段保留片段, 片段), ...], 原本的片長)。"""
    clips = []
    for i, clip in enumerate(timeline.get("main") or [], 1):
        start, end = _span(clip, f"主軌第 {i} 段", image_default=DEFAULT_IMAGE_SECONDS)
        clips.append(dict(clip, **{"in": start, "out": end}))
    spans = main_spans({"main": clips})
    total = spans[-1][1] if spans else 0.0
    pieces = []
    for k, (s, e) in enumerate(keep):
        for start, end, clip in spans:
            a, b = max(s, start), min(e, end)
            if b - a < MIN_CLIP - 1e-9:
                continue
            piece = {key: v for key, v in clip.items() if key not in ("in", "out", "duration", "transition")}
            if clip.get("keys"):  # E-13g4b：關鍵影格的時間是這一段裡的，跟著切出來的位置挪
                keys = clip_keys(clip, a - start, b - a)
                if keys:
                    piece["keys"] = keys
                else:
                    piece.pop("keys")
            if is_image(clip["path"]):
                piece["duration"] = round(b - a, 3)
            else:
                piece["in"] = round(clip["in"] + (a - start), 3)
                piece["out"] = round(clip["in"] + (b - start), 3)
            pieces.append((k, piece))
    return pieces, total


def _piece_length(piece: dict) -> float:
    return float(piece["duration"]) if "duration" in piece else float(piece["out"]) - float(piece["in"])


def seam_key(at) -> float:
    """E-13c2：接縫怎麼認：下一段保留片段在原片從哪一秒開始（keep[k][0]，取到毫秒）。"""
    return round(float(at), 3)


def seam_plan(keep, transition=None) -> list:
    """
    E-13c2：每個接縫用哪一種轉場：[每段保留片段一個，None＝第一段或硬切，否則 {"type", "duration"}]。
    transition：{"type", "duration", "seams"}——type 是整支的預設（"" 或省略＝硬切），
    seams 是個別改過的接縫 [{"at": 下一段在原片從哪一秒開始（`seam_key`）, "type": 轉場或 ""＝這個接縫硬切,
    "duration": 這個接縫自己的長度（E-13c3b1，可省略＝跟整支一樣）}]；
    對不上的（那段已經剪掉或改了範圍）不管。整個省略＝全部硬切。
    """
    plan = [None] * len(keep)
    if not transition:
        return plan
    if not isinstance(transition, dict):
        raise AssembleError("剪點接縫的 transition 要是 {\"type\", \"duration\"}")
    base = transition.get("type") or ""
    duration = transition.get("duration", 1.0)
    own = {}
    seams = transition.get("seams") or []
    if not isinstance(seams, (list, tuple)):
        raise AssembleError("剪點接縫的 seams 要是清單")
    for item in seams:
        if not isinstance(item, dict) or isinstance(item.get("at"), bool) \
                or not isinstance(item.get("at"), (int, float)) or not math.isfinite(item["at"]):
            raise AssembleError("剪點接縫的 seams 每一項要是 {\"at\": 秒, \"type\"}")
        if "duration" in item and (isinstance(item["duration"], bool) or not isinstance(item["duration"], (int, float))):
            raise AssembleError("剪點接縫的 seams 每一項的 duration 要是秒數")
        own[seam_key(item["at"])] = (item.get("type") or "", item.get("duration", duration))
    # 先檢查一遍（片子只有一段、用不到也一樣）：寫錯的種類或長度不要等到有接縫才發現
    if base:
        _transition({"type": base, "duration": duration}, "剪點接縫", 2)
    for kind, length in own.values():
        if kind:  # 硬切的接縫用不到長度
            _transition({"type": kind, "duration": length}, "剪點接縫", 2)
    for k in range(1, len(keep)):
        kind, length = own.get(seam_key(keep[k][0]), (base, duration))
        if kind:
            plan[k] = _transition({"type": kind, "duration": length}, "剪點接縫", 2)
    return plan


def seam_durations(timeline: dict, keep, transition=None) -> list:
    """
    剪點接縫的轉場各吃掉幾秒：[每段保留片段一個數字]，第一段與硬切是 0。每個接縫最多吃掉
    前後兩段各 (長度 − MIN_CLIP) 的一半（一段頭尾都有轉場也放得下），不到 MIN_TRANSITION 就
    改硬切。keep 要先過 `usable_keep`。transition 照 `seam_plan`（E-13c2：每個接縫可以不一樣）。
    """
    seams = [0.0] * len(keep)
    plan = seam_plan(keep, transition)
    if not any(plan):
        return seams
    pieces, _total = _cut_main(timeline, keep)
    first, last = {}, {}
    for k, piece in pieces:
        first.setdefault(k, piece)
        last[k] = piece
    for k in range(1, len(keep)):
        if not plan[k] or k not in first or k - 1 not in last:
            continue
        room = min(_piece_length(last[k - 1]), _piece_length(first[k])) - MIN_CLIP
        d = int(min(plan[k]["duration"], room / 2.0) * 1000) / 1000.0
        seams[k] = d if d >= MIN_TRANSITION - 1e-9 else 0.0
    return seams


def seam_overlaps(keep, seams) -> list:
    """
    接縫轉場在**原本**時間軸上吃掉的地方：[(開始, 結束), ...]，每個接縫兩段——前一段保留片段
    的最後 d 秒、下一段的最前 d 秒（輸出時這兩截疊在一起淡換）。給時間軸標出來用。
    """
    spans = []
    for k in range(1, len(keep)):
        d = float(seams[k]) if seams and k < len(seams) else 0.0
        if d > 0:
            spans.append((round(keep[k - 1][1] - d, 3), round(keep[k - 1][1], 3)))
            spans.append((round(keep[k][0], 3), round(keep[k][0] + d, 3)))
    return spans


def apply_cuts(timeline: dict, keep, transition=None) -> dict:
    """
    把剪點套到多軌時間軸上，回傳新的時間軸（不改原本的）。keep：要保留的 (開始, 結束)，
    是**原本**輸出時間軸上的秒數（`cutmarks.kept_segments`），不重疊；照輸出的順序排（一般照時間，
    E-10e 重排過就照重排的順序：主軌照這個順序接、疊加跟著它蓋到的那段走、音樂從開頭對到的位置起播）；
    先過 `usable_keep`。transition：接縫的轉場 `{"type", "duration"}`（第 8 項第二階段；E-13c2 起可以帶
    "seams" 個別改接縫，見 `seam_plan`），
    省略＝硬切。規則：

    * **主軌**：只留 keep 那幾段（跨過主軌接縫的切成兩段），一段接一段。有接縫轉場時，
      每段保留片段的第一片帶上轉場（長度照 `seam_durations`），片長再少掉那幾秒。
    * **畫面（疊加）**：跟著剪——剪掉的地方蓋到的那一截裁掉，其餘平移到剪後的位置
      （B-roll 對的是講者那句話，話被剪掉，畫面也該一起剪）。影片素材的進點跟著跳；
      圖片剪完頭尾相接，接回一段。整段都在剪掉的地方就拿掉。有接縫轉場時，同一段影片
      素材前一片的尾巴跟下一片重疊的那幾秒裁掉（不會兩片疊在一起、聲音也不會重複）。
    * **音樂**：不跟著剪（剪了會一跳一跳）：開始時間平移到剪後的位置（落在剪掉的地方
      就從接縫開始），從同一個進點一路播，長度縮成剪後那一段的長度；循環或沒給 out
      的一樣一路到片尾。剪後長度不到 MIN_CLIP 就拿掉。
    * **文字**（E-13f1a，`texts`）：跟圖片疊加一樣剪（剪掉的地方裁掉、頭尾相接的接回一段）。

    時間都用 `cut_time` 對（字幕用 `cut_cues`，同一套）。其他欄位（rect、audio、volume、
    length…）照抄。剪完片段太多（> MAX_MAIN_CLIPS）、什麼都不剩時拋 AssembleError。
    """
    if any((c or {}).get("transition") for c in timeline.get("main") or []):
        # 轉場讓前後兩段重疊，剪點的秒數對到哪一段說不清楚；先不支援
        raise AssembleError("主軌有轉場時還不能跟剪點一起輸出：請先拿掉轉場")
    keep = usable_keep(keep)
    if not keep:
        raise AssembleError("剪完什麼都不剩：請停用幾段剪點")
    seams = seam_durations(timeline, keep, transition)
    plan = seam_plan(keep, transition)
    pieces, total = _cut_main(timeline, keep)
    main, seen = [], set()
    for k, piece in pieces:
        if k not in seen and seams[k]:
            piece = dict(piece, transition={"type": plan[k]["type"], "duration": seams[k]})
        seen.add(k)
        main.append(piece)
    if not main:
        raise AssembleError("剪完什麼都不剩：請停用幾段剪點")
    if len(main) > MAX_MAIN_CLIPS:
        raise AssembleError(f"剪完主軌片段太多（{len(main)} 段，上限 {MAX_MAIN_CLIPS}）：請停用一些剪點")

    ordered = is_time_ordered(keep)  # 重排過也一樣照 keep 的順序走：每一截的 at 只會往後，前後截的裁切與合併照舊
    cut_length = sum(e - s for s, e in keep) - sum(seams)
    overlays = _cut_layer("overlays", timeline.get("overlays") or [], keep, seams, total)
    texts = _cut_layer(TEXT_KIND, timeline.get(TEXT_KIND) or [], keep, seams, total)  # E-13f1a：跟圖片疊加一樣剪
    for kind, items in (("畫面素材", overlays), ("文字", texts)):
        if len(items) > MAX_MAIN_CLIPS:
            raise AssembleError(f"剪完{kind}太多段（{len(items)} 段，上限 {MAX_MAIN_CLIPS}）："
                                "請停用一些剪點或縮短素材")

    music = []
    for item in timeline.get("music") or []:
        start, end = item_span("music", item, total)
        at, stop = cut_time(start, keep, seams), cut_time(end, keep, seams)
        if not ordered:  # 重排過（E-10e2）：從開頭對到的位置起播，長度＝它蓋到的保留秒數（不超過片尾）
            kept = sum(max(min(e, end) - max(s, start), 0.0) for s, e in keep)
            stop = min(at + kept, cut_length)
        if stop - at < MIN_CLIP - 1e-9:
            continue
        piece = dict(item, at=at)
        if not item.get("loop") and item.get("out") is not None:
            piece["out"] = round(float(item.get("in", 0.0)) + (stop - at), 3)
        music.append(piece)

    out = {k: v for k, v in timeline.items() if k not in ("main", "overlays", "music", TEXT_KIND)}
    out.update(main=main, overlays=overlays, music=music)
    if texts or TEXT_KIND in timeline:
        out[TEXT_KIND] = texts
    return out


def _cut_layer(kind: str, items, keep, seams, total) -> list:
    """apply_cuts 的畫面那一層（疊加、文字）：剪掉的地方蓋到的那一截裁掉，其餘平移到剪後的位置。"""
    out = []
    for item in items:
        start, end = item_span(kind, item, total)
        timed = _timed(kind, item)
        previous = None
        for s, e in keep:
            a, b = max(s, start), min(e, end)
            if b - a < MIN_CLIP - 1e-9:
                continue
            at = cut_time(a, keep, seams)
            if timed:
                if previous is not None and at <= previous["at"] + previous["duration"] + 0.002:
                    previous["duration"] = round(max(previous["at"] + previous["duration"], at + (b - a))
                                                 - previous["at"], 3)
                    continue
                piece = dict(item, at=at, duration=round(b - a, 3))
            else:
                if previous is not None and previous["at"] + previous["out"] - previous["in"] > at + 1e-9:
                    previous["out"] = round(previous["in"] + (at - previous["at"]), 3)  # 重疊的尾巴裁掉
                    if previous["out"] - previous["in"] < MIN_CLIP - 1e-9:
                        out.remove(previous)
                source = float(item.get("in", 0.0)) + (a - float(item.get("at", 0.0)))
                piece = dict(item, at=at, **{"in": round(source, 3), "out": round(source + (b - a), 3)})
            previous = piece
            out.append(piece)
    return out


def cut_cues(cues, keep, seams=None) -> tuple:
    """
    字幕對齊到剪後的時間軸（跟 `apply_cuts` 同一套 `cut_time`）：回傳 (新字幕, 拿掉幾句)。
    有接縫轉場時，接縫前一句的結尾可能跑到下一句的開頭後面（兩段畫面重疊那幾秒），
    就把前一句收到下一句開始為止；收完太短的也拿掉。keep 要先過 `usable_keep`。
    """
    from .cutmarks import MIN_CUE, remap_cues, remap_cues_ordered
    if is_time_ordered(keep):
        out, dropped = remap_cues(cues, keep, mapper=lambda t: cut_time(t, keep, seams))
    else:  # 重排過（E-10e2）：一句跨段只留重疊最多那段，照新順序排
        out, dropped = remap_cues_ordered(cues, keep, mapper=lambda t: cut_time(t, keep, seams))
    fixed = []
    for i, cue in enumerate(out):
        if i + 1 < len(out) and cue["end"] > out[i + 1]["start"]:
            end = out[i + 1]["start"]
            if end - cue["start"] < MIN_CUE - 1e-9:
                dropped += 1
                continue
            cue = dict(cue, end=end)
            if cue.get("words"):
                cue["words"] = [dict(w, start=min(w["start"], end), end=min(w["end"], end))
                                if "start" in w and "end" in w else w for w in cue["words"]]
        fixed.append(cue)
    return fixed, dropped


def cut_preview(timeline: dict, keep, transition=None, cues=()) -> dict:
    """
    剪後檢視（E-10g）要畫的東西：跟輸出用同一套（`apply_cuts`、`cut_cues`），看到的就是輸出的樣子。
    回傳 {"length": 剪後總長, "main": [(開始, 結束, 原片開始, 原片結束)], "overlays": [(開始, 結束, 檔名)],
    "music": [(開始, 結束, 檔名)], "texts": [(開始, 結束, 文字與位置)]（E-13f1a）, "cues": [(開始, 結束, 文字)],
    "seams": [接縫在剪後的秒數]}，秒數都是剪後的。
    另外 "cue_index"／"overlays_index"／"music_index"／"texts_index"（E-10g2）：跟 cues／overlays／music 一一對應，
    是那一塊在原本清單裡的第幾個（剪後檢視點了選取、拖了改時間要對回去；一段素材被剪成兩截時兩塊同一個號碼）。
    keep 照輸出的順序（可以是重排過的）；剪完什麼都不剩時拋 AssembleError。
    """
    keep = usable_keep(keep)
    timeline = dict(timeline, **{kind: [dict(item, _i=i) for i, item in enumerate(timeline.get(kind) or [])]
                                 for kind in EDIT_KINDS})
    cut = apply_cuts(timeline, keep, transition)
    seams = seam_durations(timeline, keep, transition)
    main, position = [], 0.0
    for k, (start, end) in enumerate(keep):
        position -= float(seams[k])
        main.append((round(position, 3), round(position + end - start, 3), float(start), float(end)))
        position += end - start
    length = round(position, 3)

    def spans(kind):
        out, index = [], []
        for item in cut.get(kind) or []:
            a, b = item_span(kind, item, length)
            if b - a > 1e-9:
                name = texttrack.describe(item) if kind == TEXT_KIND else os.path.basename(item.get("path", ""))
                out.append((a, b, name))
                index.append(item["_i"])
        return out, index

    overlays, overlays_index = spans("overlays")
    music, music_index = spans("music")
    texts, texts_index = spans(TEXT_KIND)
    new_cues, _dropped = cut_cues([dict(c, _i=i) for i, c in enumerate(cues or ())], keep, seams)
    return {"length": length, "main": main, "overlays": overlays, "music": music,
            "cues": [(c["start"], c["end"], c.get("text", "")) for c in new_cues],
            "seams": [m[0] for m in main[1:]], "cue_index": [c["_i"] for c in new_cues],
            "overlays_index": overlays_index, "music_index": music_index,
            "texts": texts, "texts_index": texts_index}


# ===== 真的輸出 ===========================================================

def audio_channels(media_path: str):
    """
    第一條聲音有幾個聲道（E-12i：單聲道補成立體聲時兩邊要放原本的大小）。量不到（沒有 ffprobe、沒有聲音、
    讀不出來）回傳 None。
    """
    import subprocess as probe_subprocess  # 量素材跟輸出的 ffmpeg 分開（測試只換輸出那一個，同 media.py 的量法）
    if not shutil.which("ffprobe"):
        return None
    try:
        completed = probe_subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels",
             "-of", "csv=p=0", media_path],
            capture_output=True, timeout=30,
        )
    except (OSError, probe_subprocess.SubprocessError):
        return None
    text = (completed.stdout or b"").decode("utf-8", errors="ignore").strip().split("\n")[0].strip(" ,")
    return int(text) if text.isdigit() and int(text) > 0 else None


def probe_media(path: str) -> dict:
    """有沒有畫面、有沒有聲音、畫面尺寸與影格率（給 build_command 與畫布預設值用）。"""
    from .media import has_audio_stream, has_video_stream, probe_dimensions, probe_fps
    if is_image(path):
        width, height = probe_dimensions(path)
        return {"video": True, "audio": False, "width": width, "height": height, "fps": None}
    video = has_video_stream(path)
    info = {"video": video, "audio": has_audio_stream(path), "width": None, "height": None, "fps": None}
    if info["audio"]:
        info["channels"] = audio_channels(path)  # E-12i：單聲道要另外補成立體聲
    if video:
        info["width"], info["height"] = probe_dimensions(path)
        info["fps"] = probe_fps(path)
    return info


def all_paths(timeline: dict) -> list:
    seen = []
    for key in ("main", "overlays", "music"):
        for item in timeline[key]:
            if item["path"] not in seen:
                seen.append(item["path"])
    return seen


def duck_settings(timeline: dict, media: dict, config: Optional[dict] = None) -> dict:
    """
    閃避參數：照 config 的 ducking（同一般版的背景音樂閃避）。「自動適應人聲音量」打開時，
    量主軌第一段有聲音的片段（in～out）的響度，換算門檻；量不到就用手動值。
    """
    from . import audio
    settings = audio.resolve_ducking_settings(config)
    result = {"threshold": settings["duck_sensitivity"], "ratio": settings["duck_strength"]}
    if settings["auto_sensitivity"]:
        for clip in timeline["main"]:
            if (media.get(clip["path"]) or {}).get("audio"):
                measured = audio.measure_loudness(clip["path"], clip["in"], clip["out"] - clip["in"])
                value = audio.compute_auto_sensitivity(measured.get("input_i")) if measured else None
                if value is not None:
                    result["threshold"] = value
                break
    return result


def render(timeline: dict, output_path: str,
           progress_cb: Optional[Callable[[float, str], None]] = None,
           config: Optional[dict] = None, burn_cues=None, burn_style: Optional[dict] = None,
           spec: Optional[dict] = None) -> dict:
    """
    照時間軸輸出一支影片。回傳 {"output", "duration", "width", "height", "fps"}。
    config：完整設定（只用到 ducking）。burn_cues（E-11a）：照剪後時間對齊好的字幕，照 burn_style
    燒進畫面（同一次編碼）；None 或空的照舊不燒。spec（E-11f）：輸出規格（`outputspec`），省略照現在。

    素材不存在、輸出蓋到任何一個素材、ffmpeg 失敗 → 拋錯（AssembleError／RuntimeError）。
    先寫到同資料夾的暫存檔，成功才換名：失敗或中途停下（progress_cb 拋例外，例如使用者
    按取消）不留下半支檔案，目的地原本就有的檔案也不會被動到。
    """
    timeline = normalize(timeline)
    paths = all_paths(timeline)
    missing = [p for p in paths if not os.path.isfile(p)]
    if missing:
        raise AssembleError("找不到素材：" + "、".join(os.path.basename(p) for p in missing))
    target = os.path.abspath(output_path)
    if any(os.path.abspath(p) == target for p in paths):
        raise AssembleError("輸出檔跟其中一個素材是同一個檔案，會把素材蓋掉；請換個檔名")
    missing_enc = [] if outputspec.is_default(spec) else outputspec.missing_encoders(spec, burner.ffmpeg_encoders())
    if missing_enc:  # E-22a：先講清楚，不要等 ffmpeg 跑到一半才失敗
        raise AssembleError("這台電腦的 ffmpeg 沒有 " + "、".join(missing_enc)
                            + " 編碼器；請在匯出設定換一種編碼器，或換一版完整的 ffmpeg")
    if not outputspec.has_video(spec):
        burn_cues = None  # 只輸出聲音：沒有畫面可以燒字幕
    media = {p: probe_media(p) for p in paths}
    first = media[timeline["main"][0]["path"]]
    canvas = (first.get("width"), first.get("height"), first.get("fps"))
    if first.get("width") and first.get("height") and timeline["main"][0].get("adjust"):
        # 第一段裁過或轉過：畫布照調整完的大小（直的轉成橫的不會被補一圈黑邊）
        canvas = picture.output_size(timeline["main"][0]["adjust"], first["width"], first["height"]) + (canvas[2],)
    size = canvasaspect.canvas_size(canvas[0], canvas[1], timeline.get("aspect"))
    if size:  # E-13h2b2：專案畫面比例——短邊照第一段（調整完的）、主片縮進去補黑邊
        canvas = size + (canvas[2],)
    duck = duck_settings(timeline, media, config) if any(m["duck"] for m in timeline["music"]) else None
    width, height, _fps = canvas_size(timeline, canvas)
    with texttrack.burn_filter(timeline["texts"], width, height, output_path, main_duration(timeline)) as texts, \
            burner.burn_filter(burn_cues, burn_style, output_path) as subs:
        # E-13f1a：文字先燒、字幕再燒（字幕壓在文字上面）
        burn = ",".join(f for f in (texts, subs) if f) or None
        return _run_render(timeline, output_path, progress_cb, media, canvas, duck, burn, spec)


def _run_render(timeline, output_path, progress_cb, media, canvas, duck, burn, spec=None):
    """render 的後半：組指令、跑 ffmpeg、成功才把暫存檔換名（burn 是燒字幕的濾鏡，暫存 ASS 由 render 管）。"""
    root, ext = os.path.splitext(output_path)
    temp = f"{root}.tmp-{os.getpid()}{ext or '.mp4'}"
    command = build_command(timeline, temp, media, canvas, duck, burn, spec)
    total = main_duration(timeline)
    if progress_cb:
        progress_cb(0.0, "正在組合時間軸…" if not burn else "正在組合時間軸、燒進字幕…")
    try:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, encoding="utf-8", errors="ignore")
    except OSError as exc:
        raise RuntimeError(f"無法啟動 ffmpeg：{exc}") from exc
    try:
        for line in process.stdout:
            key, _, value = line.strip().partition("=")
            if key in ("out_time_us", "out_time_ms") and progress_cb and total > 0:
                try:
                    ratio = min(int(value) / 1e6 / total, 0.99)
                except ValueError:
                    continue
                progress_cb(ratio, "正在組合時間軸…")
        stderr = process.stderr.read() or ""
        ret = process.wait()
    except BaseException:
        process.kill()
        process.wait()
        _remove(temp)
        raise
    finally:
        process.stdout.close()
        process.stderr.close()
    if ret != 0:
        _remove(temp)
        detail = stderr.strip().splitlines()
        raise RuntimeError("組合失敗" + (f"：{detail[-1]}" if detail else ""))
    try:
        os.replace(temp, output_path)
    except OSError:
        _remove(temp)
        raise
    if progress_cb:
        progress_cb(1.0, "組合完成")
    width = timeline["width"] or canvas[0] or 1920
    height = timeline["height"] or canvas[1] or 1080
    width, height = outputspec.output_size(width - width % 2, height - height % 2, spec)  # E-11f：照規格縮過的
    fps = outputspec.FRAME_FPS.get(outputspec.normalize(spec)["fps"]) or timeline["fps"] or canvas[2] or 30.0
    return {"output": output_path, "duration": total, "width": width, "height": height, "fps": fps}


def _remove(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass

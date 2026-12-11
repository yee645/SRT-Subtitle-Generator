# -*- coding: utf-8 -*-
"""
3.0 第 10 項：專案檔——把整條時間軸存成可以重開的檔案。

剪接的決定一多（素材放哪、剪點停用哪幾個、畫面怎麼調），每次重開都要重做就不能用了。專案檔
是一個 JSON（副檔名 `.srtproj`），記：

* `media`：主片（路徑）與它的畫面調整（`subtitle/picture.py` 的格式，只記改過的）。
* `subtitles`：字幕檔的路徑（存字幕時寫回哪裡），以及**字幕內容本身**（`cues`）：字幕可能在
  時間軸上改過還沒存，重開要看到的是存專案那一刻的樣子。
* `tracks`：素材軌（`assemble` 的格式：疊加畫面、背景音樂與各段的屬性、調整）。
* `cuts`：剪點顯示哪一種（`cutmarks.SOURCES`），以及使用者對剪點的微調（停用、改範圍，照剪點的
  key 記）。剪點本身每次照字幕重算，所以只記微調。`manual`（E-10a，選填、不升版本，同 `bin`）是剪輯師
  自己用 I／O 標、X 剪掉的範圍 `[[開始, 結束], …]`，存的就是範圍本身；沒有手動剪點就不寫。`splits`（E-10b，
  同樣選填）是主片在畫面軌上的切點 `[秒, …]`。`order`（E-10e，同樣選填）是片段重排後的順序，
  存每一段保留片段的開頭秒數 `[秒, …]`；照時間排的不寫。
* `seam`：剪點接縫的轉場（硬切／溶接／黑場與長度）。
* `style`：字幕樣式（`exporter.clean_style` 的格式：位置、字型、字級、顏色、重點字、動態）。
  第 2 版才有；空的 `{}`＝專案沒記樣式（第 1 版存的），開的時候沿用目前的樣式。
* `bin`：剪輯器版面的素材庫清單（E-8a，檔案位置的清單）。**選填、不升版本**：舊一點的程式只讀它認得的
  項目，看到 `bin` 照樣打得開（只是沒有素材庫）；沒有 `bin` 的檔＝素材庫是空的。升版本反而會讓已經發出去
  的程式拒開新存的檔。
* `markers`：審片標記（E-10c，`[{"t": 秒, "note": 備註}, …]`）。同 `bin`：選填、不升版本；沒有標記就不寫。
* `basket`：切片籃（E-11e1，`[{"start": 秒, "end": 秒, "name": 名字}, …]`，`subtitle/clipbasket.py`）。
  同 `markers`：選填、不升版本；切片籃空的就不寫。
* `texts`：文字軌（E-13f1a，標題卡、下方字條…，`subtitle/texttrack.py` 的格式；沒有檔案路徑）。同 `markers`：
  選填、不升版本；沒有文字就不寫。不放進 `tracks`：舊一點的程式看到 `tracks` 裡不認得的軌會整個拒開。

**路徑**：每個檔案記兩種——相對於專案檔的位置（整個資料夾搬走、換電腦還開得起來）與絕對路徑。
讀的時候先找相對的、再找絕對的；兩個都找不到的不算錯，列在 `missing` 讓介面說清楚（使用者可能
只是外接硬碟沒插）。Windows 上不同磁碟機算不出相對路徑，就只記絕對的。

**版本**：`version` 是格式的版本。讀到較舊的照 `MIGRATIONS` 一步一步升到現在的；較新的（新版
程式存的）不硬讀，說清楚要更新程式。

**檢查**：讀進來的每一項都照存的時候同一套規則檢查（素材軌照 `assemble.normalize`、調整照
`picture.normalize`），不合理就拋 `ProjectError`，說是哪一項。檔案寫入先寫暫存檔再換名，存到一半
當掉不會留下半個專案檔。

零 GUI 依賴。
"""
from __future__ import annotations

import json
import math
import os
import tempfile

from . import assemble, canvasaspect, clipbasket, cutmarks, exporter, mediabin, picture, playhead, vfx

FORMAT = "srt-subtitle-generator-project"
VERSION = 2
SUFFIX = ".srtproj"
MAX_BYTES = 20 * 1024 * 1024   # 再大就不是正常的專案檔（字幕幾萬句也才幾 MB）
MAX_CUES = 50000
MAX_BIN = 2000                 # 素材庫最多記幾個檔
SEAM_TYPES = ("",) + tuple(assemble.TRANSITIONS)
DEFAULT_SEAM = {"type": "", "duration": 0.5}


def _v1_to_v2(doc):
    """第 1 版沒有字幕樣式：記成空的（＝沒記，開的時候沿用目前的樣式，不換成預設）。"""
    return dict(doc, style={})


# 舊版 → 新一版的轉換：{舊版號: 函式(doc) → 新 doc}。
MIGRATIONS = {1: _v1_to_v2}


class ProjectError(ValueError):
    """專案檔讀不進來或內容不合理。"""


def new_state() -> dict:
    """空的專案狀態（還沒開影片）。"""
    return {"media": "", "adjust": {}, "subtitles": "", "cues": [],
            "tracks": {"overlays": [], "music": []},
            "cuts": {"source": "", "overrides": {}}, "seam": dict(DEFAULT_SEAM), "style": {}, "bin": []}


# ---- 檢查 ------------------------------------------------------------------

def _finite(value, what):
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ProjectError(f"{what}不是數字：{value!r}") from None
    if not math.isfinite(number):
        raise ProjectError(f"{what}不是有限的數字")
    return number


def _plain(value, what):
    """只收 JSON 認得的值（字串、數字、布林、None、清單、dict），其他的（物件）不收。"""
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, (int, float)):
        _finite(value, what)
        return value
    if isinstance(value, (list, tuple)):
        return [_plain(v, what) for v in value]
    if isinstance(value, dict):
        return {str(k): _plain(v, what) for k, v in value.items()}
    raise ProjectError(f"{what}有存不進專案檔的值：{type(value).__name__}")


def _cues(cues):
    if not isinstance(cues, list):
        raise ProjectError("字幕要是清單")
    if len(cues) > MAX_CUES:
        raise ProjectError(f"字幕太多（{len(cues)} 句，上限 {MAX_CUES}）")
    out = []
    for i, cue in enumerate(cues, 1):
        if not isinstance(cue, dict):
            raise ProjectError(f"第 {i} 句字幕要是 dict")
        start = _finite(cue.get("start"), f"第 {i} 句字幕的開始")
        end = _finite(cue.get("end"), f"第 {i} 句字幕的結束")
        if start < 0 or end < start:
            raise ProjectError(f"第 {i} 句字幕的時間不合理（{start:g}～{end:g}）")
        if not isinstance(cue.get("text", ""), str):
            raise ProjectError(f"第 {i} 句字幕的文字要是字串")
        out.append(_plain(dict(cue, start=start, end=end, text=cue.get("text", "")), f"第 {i} 句字幕"))
    return out


def _tracks(tracks, media):
    if not isinstance(tracks, dict) or set(tracks) - set(assemble.TRACK_KINDS):
        raise ProjectError("素材軌要是 {\"overlays\": [...], \"music\": [...]}")
    out = {kind: [] for kind in assemble.TRACK_KINDS}
    for kind in assemble.TRACK_KINDS:
        items = tracks.get(kind) or []
        if not isinstance(items, list):
            raise ProjectError(f"素材軌 {kind} 要是清單")
        for i, item in enumerate(items, 1):
            if not isinstance(item, dict) or not item.get("path"):
                raise ProjectError(f"素材軌 {kind} 第 {i} 段沒有檔案")
            out[kind].append(_plain(item, f"素材軌 {kind} 第 {i} 段"))
    # 照輸出同一套規則檢查（主軌放一段夠長的假片，只為了讓素材的時間有地方放）
    try:
        assemble.normalize({"main": [{"path": media or "主片", "out": 10.0 ** 6}], **out})
    except assemble.AssembleError as exc:
        raise ProjectError(f"素材軌不合理：{exc}") from None
    return out


def _texts(texts):
    """文字軌（E-13f1a）：照輸出同一套規則（`assemble.normalize`）檢查，主軌放一段夠長的假片。"""
    if not isinstance(texts, list):
        raise ProjectError("文字軌要是清單")
    for i, item in enumerate(texts, 1):
        if not isinstance(item, dict):
            raise ProjectError(f"文字軌第 {i} 段要是 dict")
    plain = [_plain(item, f"文字軌第 {i} 段") for i, item in enumerate(texts, 1)]
    try:
        return assemble.normalize({"main": [{"path": "主片", "out": 10.0 ** 6}], "texts": plain})["texts"]
    except assemble.AssembleError as exc:
        raise ProjectError(f"文字軌不合理：{exc}") from None


def _cuts(cuts):
    if not isinstance(cuts, dict):
        raise ProjectError("剪點要是 dict")
    source = cuts.get("source") or ""
    if source not in ("",) + tuple(cutmarks.SOURCES):
        raise ProjectError(f"不認得的剪點種類：{source!r}")
    overrides = cuts.get("overrides") or {}
    if not isinstance(overrides, dict):
        raise ProjectError("剪點的微調要是 dict")
    out = {}
    for key, change in overrides.items():
        if not isinstance(change, dict) or set(change) - {"enabled", "start", "end"}:
            raise ProjectError(f"剪點 {key} 的微調只能有 enabled、start、end")
        item = {}
        if "enabled" in change:
            item["enabled"] = bool(change["enabled"])
        if ("start" in change) != ("end" in change):
            raise ProjectError(f"剪點 {key} 的範圍要同時有 start 與 end")
        if "start" in change:
            start = _finite(change["start"], f"剪點 {key} 的開始")
            end = _finite(change["end"], f"剪點 {key} 的結束")
            if start < 0 or end <= start:
                raise ProjectError(f"剪點 {key} 的範圍不合理（{start:g}～{end:g}）")
            item["start"], item["end"] = round(start, 3), round(end, 3)
        out[str(key)] = item
    result = {"source": source, "overrides": out}
    manual = _manual_cuts(cuts.get("manual") or [])
    if manual:  # 選填（E-10a）：沒有手動剪點就不寫，舊專案與舊程式都照舊
        result["manual"] = manual
    splits = _main_splits(cuts.get("splits") or [])
    if splits:  # 選填（E-10b）：主片在畫面軌上的切點
        result["splits"] = splits
    order = _segment_order(cuts.get("order") or [])
    if order:  # 選填（E-10e）：片段重排的順序
        result["order"] = order
    return result


def _segment_order(order):
    """片段排序（E-10e）：[保留片段的開頭秒數, …]，照想要的順序；每一個都要是 0 以上的數字。"""
    if not isinstance(order, (list, tuple)):
        raise ProjectError("片段排序要是清單")
    times = []
    for at, item in enumerate(order, 1):
        t = _finite(item, f"片段排序的第 {at} 個")
        if t < 0:
            raise ProjectError(f"片段排序的第 {at} 個不能是負的（{t:g}）")
        times.append(t)
    return cutmarks.normalize_order(times)


def _main_splits(splits):
    """主片切點（E-10b）：[秒, …]，每一個都要是 0 以上的數字；整理成排序、去重過的清單。"""
    if not isinstance(splits, (list, tuple)):
        raise ProjectError("主片切點要是清單")
    times = []
    for at, item in enumerate(splits, 1):
        t = _finite(item, f"第 {at} 個主片切點")
        if t < 0:
            raise ProjectError(f"第 {at} 個主片切點不能是負的（{t:g}）")
        times.append(t)
    return cutmarks.normalize_splits(times)


def _manual_cuts(manual):
    """手動剪點（E-10a）：[[開始, 結束], …]，每一段都要合理；整理成排序、合併過的清單。"""
    if not isinstance(manual, (list, tuple)):
        raise ProjectError("手動剪點要是清單")
    spans = []
    for at, item in enumerate(manual, 1):
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            raise ProjectError(f"第 {at} 段手動剪點要是 [開始, 結束]")
        start = _finite(item[0], f"第 {at} 段手動剪點的開始")
        end = _finite(item[1], f"第 {at} 段手動剪點的結束")
        if start < 0 or end <= start:
            raise ProjectError(f"第 {at} 段手動剪點的範圍不合理（{start:g}～{end:g}）")
        spans.append((start, end))
    return [[s, e] for s, e in cutmarks.normalize_manual(spans)]


def _markers(markers):
    """審片標記（E-10c）：[{"t": 秒, "note": 備註}, …]；整理成排序、去重過的清單。"""
    if not isinstance(markers, (list, tuple)):
        raise ProjectError("審片標記要是清單")
    items = []
    for at, item in enumerate(markers, 1):
        if not isinstance(item, dict) or "t" not in item or set(item) - {"t", "note"}:
            raise ProjectError(f"第 {at} 個審片標記要是 {{\"t\": 秒, \"note\": 備註}}")
        t = _finite(item["t"], f"第 {at} 個審片標記的時間")
        if t < 0:
            raise ProjectError(f"第 {at} 個審片標記的時間不能是負的（{t:g}）")
        note = item.get("note", "")
        if not isinstance(note, str):
            raise ProjectError(f"第 {at} 個審片標記的備註要是文字")
        items.append({"t": t, "note": note})
    return playhead.normalize_markers(items)


def _seam(seam):
    if not isinstance(seam, dict):
        raise ProjectError("接縫要是 dict")
    kind = seam.get("type") or ""
    if kind not in SEAM_TYPES:
        raise ProjectError(f"不認得的接縫轉場：{kind!r}")
    duration = round(_finite(seam.get("duration", DEFAULT_SEAM["duration"]), "接縫轉場的長度"), 3)
    if not assemble.MIN_TRANSITION <= duration <= assemble.MAX_TRANSITION:
        raise ProjectError(f"接縫轉場的長度要在 {assemble.MIN_TRANSITION:g}～{assemble.MAX_TRANSITION:g} 秒之間")
    out = {"type": kind, "duration": duration}
    # E-13c2：個別改過的接縫 [{"at": 下一段在原片從哪一秒開始, "type"(, "duration")}]，照 at 排、同一個接縫只留最後一筆；沒有就不寫
    own = {}
    seams = seam.get("seams") or []
    if not isinstance(seams, list):
        raise ProjectError("個別接縫的轉場要是清單")
    for item in seams:
        if not isinstance(item, dict):
            raise ProjectError("個別接縫的轉場每一項要是 dict")
        at = round(_finite(item.get("at"), "接縫的位置"), 3)
        if at < 0:
            raise ProjectError("接縫的位置不能是負的")
        kind = item.get("type") or ""
        if kind not in SEAM_TYPES:
            raise ProjectError(f"不認得的接縫轉場：{kind!r}")
        own[at] = {"at": at, "type": kind}
        if "duration" in item:  # E-13c3b1：這個接縫自己的長度（省略＝跟整支一樣）
            length = round(_finite(item["duration"], "接縫轉場的長度"), 3)
            if not assemble.MIN_TRANSITION <= length <= assemble.MAX_TRANSITION:
                raise ProjectError(f"接縫轉場的長度要在 {assemble.MIN_TRANSITION:g}～{assemble.MAX_TRANSITION:g} 秒之間")
            own[at]["duration"] = length
    if own:
        out["seams"] = [own[at] for at in sorted(own)]
    return out


def _style(style):
    """字幕樣式：空的＝沒記；有記就照 exporter.clean_style 整理（缺的補預設、超出範圍的夾回來）。"""
    if not isinstance(style, dict):
        raise ProjectError("字幕樣式要是 dict")
    if not style:
        return {}
    return exporter.clean_style(_plain(style, "字幕樣式"))


def _bin(paths):
    """素材庫：檔案路徑的清單，只收影片、圖片、聲音；重複的（同一個檔）只留第一個，順序照舊。"""
    if not isinstance(paths, list):
        raise ProjectError("素材庫要是檔案路徑的清單")
    if len(paths) > MAX_BIN:
        raise ProjectError(f"素材庫太多（{len(paths)} 個，上限 {MAX_BIN}）")
    out, seen = [], set()
    for i, path in enumerate(paths, 1):
        if not isinstance(path, str) or not path:
            raise ProjectError(f"素材庫第 {i} 個要是檔案路徑（字串）")
        if mediabin.kind_of(path) is None:
            raise ProjectError(f"素材庫第 {i} 個不是影片、圖片或聲音：{os.path.basename(path)}")
        key = os.path.normcase(os.path.abspath(path))
        if key not in seen:
            seen.add(key)
            out.append(path)
    return out


# 選填的項目（new_state 不帶，有內容才寫）：E-10c 審片標記、E-11e1 切片籃、E-12g 主片音量（原本的大小不寫）、
# E-12h 關掉的軌（都開著不寫）
OPTIONAL_KEYS = {"markers", "basket", "volume", "tracks_off", "tracks_locked",  # E-12j 鎖住的軌（都沒鎖不寫）
                 "muted",  # E-12l 主片靜音（沒靜音不寫）
                 "effects",  # E-13e1 主片的畫面特效（沒有不寫）
                 "keys",  # E-13g4b 主片的關鍵影格（縮放；沒有不寫）
                 "aspect",  # E-13h2b1 專案畫面比例（照原片不寫）
                 "zoom_anchor",  # E-13g7 主片往哪裡放大（中間不寫）
                 "texts"}  # E-13f1a 文字軌（沒有不寫）


def _tracks_off(value) -> list:
    """關掉的軌（E-12h）：assemble.TRACK_KINDS 裡的名字，不重複、照固定順序。"""
    if not isinstance(value, (list, tuple)) or not all(isinstance(v, str) for v in value):
        raise ProjectError("關掉的軌要是軌名的清單")
    unknown = sorted(set(value) - set(assemble.TRACK_KINDS))
    if unknown:
        raise ProjectError(f"關掉的軌有不認得的：{'、'.join(unknown)}")
    return [kind for kind in assemble.TRACK_KINDS if kind in value]


def _track_names(value, label) -> list:
    """一串軌名（E-12j 鎖住的軌；同 _tracks_off）：assemble.TRACK_KINDS 裡的名字，不重複、照固定順序。"""
    if not isinstance(value, (list, tuple)) or not all(isinstance(v, str) for v in value):
        raise ProjectError(f"{label}要是軌名的清單")
    unknown = sorted(set(value) - set(assemble.TRACK_KINDS))
    if unknown:
        raise ProjectError(f"{label}有不認得的：{'、'.join(unknown)}")
    return [kind for kind in assemble.TRACK_KINDS if kind in value]


def _main_volume(value) -> float:
    """主片音量（E-12g）：0～assemble.MAX_MAIN_VOLUME 的數字，取到小數兩位。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        raise ProjectError("主片音量要是數字")
    if not 0.0 <= value <= assemble.MAX_MAIN_VOLUME:
        raise ProjectError(f"主片音量要在 0～{assemble.MAX_MAIN_VOLUME:.0%} 之間")
    return round(float(value), 2)


def normalize_state(state) -> dict:
    """檢查一份專案狀態，回傳整理過的新 dict（缺的補預設）；不合理就拋 ProjectError。"""
    if not isinstance(state, dict):
        raise ProjectError("專案內容要是 dict")
    unknown = sorted(set(state) - set(new_state()) - OPTIONAL_KEYS)
    if unknown:
        raise ProjectError(f"專案裡有不認得的項目：{'、'.join(unknown)}")
    out = new_state()
    for key in ("media", "subtitles"):
        value = state.get(key) or ""
        if not isinstance(value, str):
            raise ProjectError(f"{key} 要是檔案路徑（字串）")
        out[key] = value
    try:
        out["adjust"] = picture.changes(picture.normalize(state.get("adjust") or {}, "主片的畫面調整"))
    except picture.PictureError as exc:
        raise ProjectError(str(exc)) from None
    try:
        effects = vfx.changes(vfx.normalize(state.get("effects") or [], "主片的畫面特效"))
    except vfx.VfxError as exc:
        raise ProjectError(str(exc)) from None
    if effects:  # 選填（E-13e1）：沒有特效就不寫，舊專案與舊程式都照舊
        out["effects"] = effects
    try:  # E-13g4b：主片的關鍵影格（時間是原檔的第幾秒）；沒有就不寫
        keys = assemble.main_keys({"keys": state.get("keys")})
    except (assemble.keyframes.KeyframeError, TypeError, ValueError) as exc:
        raise ProjectError(f"主片的關鍵影格不對：{exc}") from None
    if keys:
        out["keys"] = keys
    anchor = state.get("zoom_anchor", "center")  # E-13g7：主片往哪裡放大（中間不寫）
    if not isinstance(anchor, str) or anchor not in assemble.ZOOM_ANCHOR_POINTS:
        raise ProjectError("縮放中心要是 " + "、".join(assemble.ZOOM_ANCHOR_POINTS) + " 其中一個")
    if anchor != "center":
        out["zoom_anchor"] = anchor
    off = _tracks_off(state.get("tracks_off") or [])
    if off:
        out["tracks_off"] = off
    locked = _track_names(state.get("tracks_locked") or [], "鎖住的軌")
    if locked:
        out["tracks_locked"] = locked
    volume = _main_volume(state.get("volume", 1.0))
    if volume != 1.0:
        out["volume"] = volume
    muted = state.get("muted", False)
    if not isinstance(muted, bool):
        raise ProjectError("主片靜音要是 true 或 false")
    if muted:  # E-12l：主片靜音（音量另外記著，打開時回到原本的大小）
        out["muted"] = True
    aspect = state.get("aspect", canvasaspect.DEFAULT)
    if not isinstance(aspect, str) or aspect not in canvasaspect.RATIOS:
        raise ProjectError("畫面比例要是 " + "、".join(canvasaspect.RATIOS) + " 其中一個")
    if aspect != canvasaspect.DEFAULT:  # E-13h2b1：照原片不寫，舊專案與舊程式都照舊
        out["aspect"] = aspect
    out["cues"] = _cues(state.get("cues") or [])
    out["tracks"] = _tracks(state.get("tracks") or {}, out["media"])
    texts = _texts(state.get("texts") or [])
    if texts:  # 選填（E-13f1a）：沒有文字就不寫，舊專案與舊程式都照舊
        out["texts"] = texts
    out["cuts"] = _cuts(state.get("cuts") or {})
    out["seam"] = _seam(state.get("seam") or DEFAULT_SEAM)
    out["style"] = _style(state.get("style") if state.get("style") is not None else {})
    out["bin"] = _bin(state.get("bin") if state.get("bin") is not None else [])
    markers = _markers(state.get("markers") or [])
    if markers:  # 選填（E-10c）：沒有審片標記就不寫，舊專案與舊程式都照舊
        out["markers"] = markers
    try:
        basket = clipbasket.normalize(state.get("basket") or [])
    except clipbasket.BasketError as exc:
        raise ProjectError(str(exc)) from None
    if basket:  # 選填（E-11e1）：切片籃空的就不寫，舊專案與舊程式都照舊
        out["basket"] = basket
    if (out["tracks"]["overlays"] or out["tracks"]["music"] or out["adjust"] or "volume" in out or "muted" in out
         or "effects" in out or "texts" in out or "keys" in out or "zoom_anchor" in out) and not out["media"]:
        raise ProjectError("有素材軌或畫面調整，卻沒有主片")
    return out


# ---- 路徑 ------------------------------------------------------------------

def _portable(path, base):
    """記一個檔案：{"path": 相對於專案檔的路徑（用 /）, "absolute": 絕對路徑}；算不出相對的就只記絕對的。"""
    absolute = os.path.abspath(path)
    entry = {"absolute": absolute}
    try:
        entry["path"] = os.path.relpath(absolute, base).replace(os.sep, "/")
    except ValueError:  # Windows 不同磁碟機
        pass
    return entry


def _resolve(entry, base, what, missing):
    """照專案檔的位置找回檔案：先相對、再絕對；都找不到就記進 missing，回傳最可能的那個。"""
    if isinstance(entry, str):
        entry = {"absolute": entry}
    if not isinstance(entry, dict) or not (entry.get("path") or entry.get("absolute")):
        raise ProjectError(f"{what}的檔案位置不合理")
    candidates = []
    if entry.get("path"):
        candidates.append(os.path.normpath(os.path.join(base, *str(entry["path"]).split("/"))))
    if entry.get("absolute"):
        candidates.append(os.path.normpath(str(entry["absolute"])))
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    missing.append((what, candidates[0]))
    return candidates[0]


# ---- 文件 ------------------------------------------------------------------

def to_document(state, project_path) -> dict:
    """專案狀態 → 要寫進檔案的 dict（路徑換成相對＋絕對兩種）。"""
    state = normalize_state(state)
    base = os.path.dirname(os.path.abspath(project_path))
    tracks = {kind: [dict(item, path=_portable(item["path"], base)) for item in items]
              for kind, items in state["tracks"].items()}
    return {
        "format": FORMAT,
        "version": VERSION,
        "media": {"file": _portable(state["media"], base) if state["media"] else None,
                  "adjust": state["adjust"], **({"volume": state["volume"]} if "volume" in state else {}),
                  **({"muted": True} if state.get("muted") else {}),
                  **({"effects": state["effects"]} if state.get("effects") else {}),
                  **({"keys": state["keys"]} if state.get("keys") else {}),
                  **({"zoom_anchor": state["zoom_anchor"]} if state.get("zoom_anchor") else {})},
        "subtitles": {"file": _portable(state["subtitles"], base) if state["subtitles"] else None,
                      "cues": state["cues"]},
        "tracks": tracks,
        **({"texts": state["texts"]} if state.get("texts") else {}),
        **({"aspect": state["aspect"]} if state.get("aspect") else {}),
        **({"tracks_off": state["tracks_off"]} if state.get("tracks_off") else {}),
        **({"tracks_locked": state["tracks_locked"]} if state.get("tracks_locked") else {}),
        "cuts": state["cuts"],
        "seam": state["seam"],
        "style": state["style"],
        "bin": [_portable(path, base) for path in state["bin"]],
        **({"markers": state["markers"]} if state.get("markers") else {}),
        **({"basket": state["basket"]} if state.get("basket") else {}),
    }


def upgrade(doc) -> dict:
    """舊版的專案檔一步一步升到現在的版本；較新的（新版程式存的）不硬讀。"""
    if not isinstance(doc, dict) or doc.get("format") != FORMAT:
        raise ProjectError("這不是本程式的專案檔")
    version = doc.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise ProjectError(f"專案檔的版本不合理：{version!r}")
    if version > VERSION:
        raise ProjectError(f"這個專案檔是較新版本的程式存的（格式第 {version} 版，這個程式只認得到第 {VERSION} 版），"
                           "請先更新程式")
    while version < VERSION:
        step = MIGRATIONS.get(version)
        if step is None:
            raise ProjectError(f"不知道怎麼把第 {version} 版的專案檔升上來")
        doc = step(dict(doc))
        version += 1
        doc["version"] = version
    return doc


def from_document(doc, project_path):
    """檔案裡的 dict → (專案狀態, 找不到的檔案 [(哪一個, 路徑)])。"""
    doc = upgrade(doc)
    base = os.path.dirname(os.path.abspath(project_path))
    missing = []
    media = doc.get("media") or {}
    subtitles = doc.get("subtitles") or {}
    if not isinstance(media, dict) or not isinstance(subtitles, dict):
        raise ProjectError("專案檔的 media／subtitles 要是 dict")
    tracks = doc.get("tracks") or {}
    if not isinstance(tracks, dict):
        raise ProjectError("素材軌要是 dict")
    stored_bin = doc.get("bin") if doc.get("bin") is not None else []
    if not isinstance(stored_bin, list):
        raise ProjectError("素材庫要是清單")
    resolved = {}
    for kind, items in tracks.items():
        if not isinstance(items, list):
            raise ProjectError(f"素材軌 {kind} 要是清單")
        resolved[kind] = []
        for i, item in enumerate(items, 1):
            if not isinstance(item, dict):
                raise ProjectError(f"素材軌 {kind} 第 {i} 段要是 dict")
            label = "疊加素材" if kind == "overlays" else "音樂"
            resolved[kind].append(dict(item, path=_resolve(item.get("path"), base, f"{label}第 {i} 段", missing)))
    state = {
        "media": _resolve(media["file"], base, "主片", missing) if media.get("file") else "",
        "adjust": media.get("adjust") or {},
        "volume": media.get("volume", 1.0),
        "muted": media.get("muted", False),
        "effects": media.get("effects") or [],
        "keys": media.get("keys") or {},
        "zoom_anchor": media.get("zoom_anchor") or "center",
        "subtitles": _resolve(subtitles["file"], base, "字幕檔", missing) if subtitles.get("file") else "",
        "cues": subtitles.get("cues") or [],
        "tracks": resolved,
        "tracks_off": doc.get("tracks_off") or [],
        "tracks_locked": doc.get("tracks_locked") or [],
        "cuts": doc.get("cuts") or {},
        "seam": doc.get("seam") or DEFAULT_SEAM,
        "style": doc.get("style") if doc.get("style") is not None else {},
        "markers": doc.get("markers") or [],
        "basket": doc.get("basket") or [],
        "texts": doc.get("texts") or [],
        "aspect": doc.get("aspect") or canvasaspect.DEFAULT,
    }
    # 素材庫排在最後找：找不到的列在主片、字幕、素材軌後面（素材庫找不到的只是不放進素材庫）
    state["bin"] = [_resolve(entry, base, f"素材庫第 {i} 個", missing) for i, entry in enumerate(stored_bin, 1)]
    # 字幕檔找不到不要緊（內容在專案裡），只是存字幕時要另外選地方：照樣列出來
    return normalize_state(state), missing


def save(state, path) -> str:
    """存成專案檔（先寫暫存檔再換名）。回傳實際寫入的路徑（沒有副檔名時補上 .srtproj）。"""
    path = os.path.abspath(path)
    if not path.lower().endswith(SUFFIX):
        path += SUFFIX
    doc = to_document(state, path)
    data = json.dumps(doc, ensure_ascii=False, indent=2).encode("utf-8")
    folder = os.path.dirname(path)
    fd, temp = tempfile.mkstemp(prefix=".srtproj-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(temp, path)
    except BaseException:
        try:
            os.remove(temp)
        except OSError:
            pass
        raise
    return path


def load(path):
    """讀專案檔 → (專案狀態, 找不到的檔案)。讀不進來或內容不合理就拋 ProjectError。"""
    path = os.path.abspath(path)
    try:
        size = os.path.getsize(path)
    except OSError as exc:
        raise ProjectError(f"打不開專案檔：{exc}") from None
    if size > MAX_BYTES:
        raise ProjectError(f"專案檔太大（{size // 1024 // 1024} MB），不像是本程式存的")
    try:
        with open(path, "rb") as fh:
            doc = json.loads(fh.read().decode("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        raise ProjectError("這不是本程式的專案檔（讀不出內容）") from None
    return from_document(doc, path)


# ===== 剪輯器 E-11b：自動存檔 =====
#
# 自動存檔是另一個專案檔（格式一樣、副檔名也是 .srtproj，〔開專案〕打得開），放在專案檔旁邊
# 「專案名.autosave.srtproj」；還沒存過專案時放在影片旁邊「影片名.autosave.srtproj」。不蓋原檔：
# 使用者按〔存專案〕之前，原本的專案檔照舊是上次自己存的樣子。真的存成功或選了「不存」就刪掉。

AUTOSAVE_TAG = ".autosave"


def autosave_path(project_path="", media_path=""):
    """這個專案（或還沒存過專案時這支影片）的自動存檔放哪；兩個都沒有回 ""。"""
    base = project_path or media_path
    if not base:
        return ""
    root, ext = os.path.splitext(os.path.abspath(base))
    if project_path and ext.lower() == SUFFIX and root.endswith(AUTOSAVE_TAG):
        return os.path.abspath(base)  # 開的就是自動存檔：存回它自己，不要越疊越長
    return root + AUTOSAVE_TAG + SUFFIX


def is_autosave(path):
    return os.path.splitext(path or "")[0].endswith(AUTOSAVE_TAG)


def newer_autosave(project_path="", media_path=""):
    """
    有沒有值得問要不要還原的自動存檔：有、而且比專案檔新（還沒存過專案：比影片新）。回傳路徑或 ""。
    讀不到時間（檔案被鎖、權限）當作沒有——寧可不問，不要問了又打不開。
    """
    path = autosave_path(project_path, media_path)
    if not path or not os.path.isfile(path):  # 開的就是自動存檔：下面跟自己比，不會比較新
        return ""
    against = project_path or media_path
    try:
        return path if os.path.getmtime(path) > os.path.getmtime(against) else ""
    except OSError:
        return ""


def remove_autosave(project_path="", media_path=""):
    """刪掉自動存檔（存成功、或使用者選了不存）。回傳有沒有刪；本來就沒有不算錯。"""
    path = autosave_path(project_path, media_path)
    if not path or (project_path and path == os.path.abspath(project_path)):
        return False
    try:
        os.unlink(path)
        return True
    except OSError:
        return False

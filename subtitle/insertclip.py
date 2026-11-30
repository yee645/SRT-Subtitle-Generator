# -*- coding: utf-8 -*-
"""
剪輯器 E-10f2：來源監看〔插入〕——把素材的一段插進主片的播放頭，後面全部往後推（照 Premiere 的 Insert）。

主片在這個程式裡是一支檔案（播放、剪點、字幕都照它的秒數），所以插入的做法是：
1. `insert_timeline`：組一條「主片前段＋素材那一段＋主片後段」的多軌時間軸，交給 `assemble.render`
   輸出成一支**新的**主片檔（原本的主片不動，放在旁邊，檔名 `insert_output_path`）。
2. `shift_state`：整份專案狀態（`subtitle/project.py` 的格式）在插入點之後往後推 length 秒——字幕、手動剪點、
   主片切點、片段排序、審片標記、疊加與音樂素材；跨過插入點的字幕與剪點切成前後兩截（插進來的那段不蓋到）。
   插入點與插入段的結尾各加一個主片切點，插進來的那段在畫面軌上就是獨立的一段（可以選、刪、拖去排序）。
   自動剪點的微調（overrides）照 key 記、key 跟著字幕走，推不動：清掉，並回傳清掉幾筆（介面講一聲）。
只放純計算（零 GUI 依賴、不 import config）。
"""
import copy
import os

from . import clipbasket

_EPS = 0.001


def insert_timeline(main_path, main_duration, at, clip_path, span):
    """
    新主片的多軌時間軸：主片 0～at、素材 span、主片 at～片尾（at 在片頭或片尾時少一段）。
    span＝(素材開始, 素材結束)。at 夾在 0～片長。
    """
    duration = float(main_duration)
    at = min(max(float(at), 0.0), duration)
    start, end = float(span[0]), float(span[1])
    if end - start <= _EPS:
        raise ValueError("插入的那一段太短")
    main = []
    if at > _EPS:
        main.append({"path": main_path, "in": 0.0, "out": round(at, 3)})
    main.append({"path": clip_path, "in": round(start, 3), "out": round(end, 3)})
    if duration - at > _EPS:
        main.append({"path": main_path, "in": round(at, 3), "out": round(duration, 3)})
    return {"main": main, "overlays": [], "music": []}


def insert_output_path(main_path, exists=os.path.exists, tag="插入"):
    """新主片檔放在原本主片旁邊：「片名_插入1.mp4」（接片是「片名_接片1.mp4」），已經有就 2、3…（不蓋掉任何檔案）。"""
    base, _ext = os.path.splitext(main_path)
    n = 1
    while exists(f"{base}_{tag}{n}.mp4"):
        n += 1
    return f"{base}_{tag}{n}.mp4"


APPEND_TAG = "接片"


def append_timeline(main_path, main_duration, clips):
    """
    接片（E-11d1）：主片整支＋clips 依序整支接在後面。clips＝[(路徑, 秒數)]。
    回傳 (多軌時間軸, 每一支的 (接在哪一秒, 長度))；之後照 `append_state` 整理專案。
    """
    at = float(main_duration)
    if at <= _EPS:
        raise ValueError("主片還沒有長度，先開好影片再接")
    main = [{"path": main_path, "in": 0.0, "out": round(at, 3)}]
    steps = []
    for path, seconds in clips:
        seconds = float(seconds or 0.0)
        if seconds <= _EPS:
            raise ValueError(f"讀不出 {os.path.basename(str(path))} 的長度")
        main.append({"path": path, "in": 0.0, "out": round(seconds, 3)})
        steps.append((round(at, 3), round(seconds, 3)))
        at += seconds
    if not steps:
        raise ValueError("沒有要接的影片")
    return {"main": main, "overlays": [], "music": []}, steps


def append_state(state, steps, new_media):
    """
    接片之後的專案狀態：每一支照 `shift_state` 在片尾插入（接縫各加一個主片切點，接上來的每一支是獨立的一段）。
    接在最後、前面的字幕都沒動，所以自動剪點的微調照留（插入才需要清掉）。
    """
    overrides = copy.deepcopy((state.get("cuts") or {}).get("overrides") or {})
    st = state
    for at, length in steps:
        st, _dropped = shift_state(st, at, length, new_media)
    if not steps:
        st = copy.deepcopy(state)
    st.setdefault("cuts", {})["overrides"] = overrides
    return st


def shift_time(t, at, length):
    """插入點之後（含插入點）的秒數往後推 length；之前的不動。"""
    t = float(t)
    return round(t + length, 3) if t >= float(at) - _EPS else round(t, 3)


def _split_range(start, end, at, length):
    """一段 (開始, 結束) 插入後變成哪幾段：整段在前、整段在後（推），跨過插入點的切成兩截。"""
    start, end, at = float(start), float(end), float(at)
    if end <= at + _EPS:
        return [(round(start, 3), round(end, 3))]
    if start >= at - _EPS:
        return [(round(start + length, 3), round(end + length, 3))]
    return [(round(start, 3), round(at, 3)), (round(at + length, 3), round(end + length, 3))]


def shift_cues(cues, at, length):
    """字幕往後推；跨過插入點的一句切成前後兩句（文字一樣，逐字時間照各自那一截分）。"""
    out = []
    for cue in cues:
        pieces = _split_range(cue["start"], cue["end"], at, length)
        for a, b in pieces:
            new = dict(cue, start=a, end=b)
            if cue.get("words"):
                words = []
                for w in cue["words"]:
                    if "start" not in w or "end" not in w:
                        words.append(dict(w))
                        continue
                    ws, we = shift_time(w["start"], at, length), shift_time(w["end"], at, length)
                    if len(pieces) == 1 or (a - _EPS <= ws and we <= b + _EPS):
                        words.append(dict(w, start=ws, end=we))
                new["words"] = words
            out.append(new)
    return out


def shift_state(state, at, length, new_media):
    """
    整份專案狀態插入後的樣子（不改傳進來的）：回傳 (新狀態, 清掉幾筆自動剪點的微調)。
    new_media：新的主片檔路徑。
    """
    at, length = float(at), float(length)
    st = copy.deepcopy(state)
    st["media"] = new_media
    st["cues"] = shift_cues(st.get("cues") or [], at, length)
    cuts = st.get("cuts") or {}
    manual = []
    for a, b in cuts.get("manual") or []:
        manual.extend([list(r) for r in _split_range(a, b, at, length)])
    if manual:
        cuts["manual"] = manual
    splits = sorted({shift_time(t, at, length) for t in cuts.get("splits") or []} | {round(at, 3),
                                                                                     round(at + length, 3)})
    cuts["splits"] = [t for t in splits if t > _EPS]
    if cuts.get("order"):
        cuts["order"] = [shift_time(t, at, length) for t in cuts["order"]]
    dropped = len([k for k, v in (cuts.get("overrides") or {}).items() if v])
    cuts["overrides"] = {}
    st["cuts"] = cuts
    if st.get("markers"):
        st["markers"] = [dict(m, t=shift_time(m["t"], at, length)) for m in st["markers"]]
    if st.get("basket"):  # E-11e1：切片籃的每一段照秒數推（跨過插入點的那段把插進來的包進去）
        st["basket"] = clipbasket.shift(st["basket"], at, length, shift_time)
    tracks = st.get("tracks") or {}
    for kind in ("overlays", "music"):
        # 插入點之後開始的往後推；之前開始的（就算蓋過插入點）不動，shift_time 本來就這樣算
        tracks[kind] = [dict(item, at=shift_time(item.get("at", 0.0), at, length)) for item in tracks.get(kind) or []]
    st["tracks"] = tracks
    return st, dropped

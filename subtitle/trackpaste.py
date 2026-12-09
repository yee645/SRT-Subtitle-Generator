# -*- coding: utf-8 -*-
"""
素材複製貼上（剪輯器 E-12p，照剪映、Premiere 的 Ctrl+C／Ctrl+V）：複製一段疊加或配樂（E-13f1b 起也可以是文字），貼在播放頭。

貼上的是同一列、同樣設定（進出點、音量、位置、不透明度、淡入淡出…）的一份，只換開始時間；
超出片尾的照「拖尾」的規則截在片尾（循環或沒給出點的音樂本來就一路到片尾）。
零 GUI 依賴、不 import config。
"""
import copy

from subtitle import assemble as assemble_mod


def can_paste(at, total):
    """播放頭在這裡貼得下嗎（離片尾至少 MIN_CLIP 秒）。"""
    return float(total) > 0 and 0.0 <= float(at) <= float(total) - assemble_mod.MIN_CLIP


def paste_item(kind, item, at, total):
    """
    複製的那段素材貼在輸出的第 at 秒，回傳新的 dict（不改原本的）。超出片尾就截在片尾（截掉尾巴時淡出不留，
    跟分割一樣：截斷的地方不淡）。at 小於 0 當 0；貼不下（片子沒有長度、離片尾不到 MIN_CLIP 秒）拋 ValueError。
    """
    if kind not in assemble_mod.EDIT_KINDS:  # E-13f1b：文字也能複製貼上
        raise ValueError(f"不認得的軌：{kind!r}")
    total = float(total)
    at = round(max(float(at), 0.0), 3)
    if not can_paste(at, total):
        raise ValueError("播放頭太靠近片尾，貼不下")
    out = copy.deepcopy(item)
    out["at"] = at
    if "end" in assemble_mod.trimmable_edges(kind, out):
        start, end = assemble_mod.item_span(kind, dict(out), float("inf"))
        if end > total:
            out = assemble_mod.trim_item(kind, out, "end", total, total)
            out.pop("fade_out", None)
            out.pop("anim_out", None)  # 文字的出場動畫也是（截斷的地方不演出場）
    return out

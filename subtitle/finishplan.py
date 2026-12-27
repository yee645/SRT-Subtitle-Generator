# -*- coding: utf-8 -*-
"""
〔一鍵完成輸出〕要照什麼輸出（剪輯器 E-16a：2026-12-12 群體試用評估全員投票的第一名）。

以前一鍵完成輸出燒的是**整支原片**（剪點、素材軌、轉場、畫面調整都不算），新手按了以為做完了，拿到的卻是
沒剪過的片子。現在：時間軸上有任何剪輯（`edit_reasons` 列出來），一鍵完成輸出就照**時間軸**輸出剪好的影片
（勾了燒錄就把字幕燒進去），字幕檔照**剪後的時間**；沒有剪輯就跟以前一樣照原片做。

* `edit_reasons(state)`：時間軸上有哪些剪輯（給人看的短句）。
* `plan(media_path, automation, reasons, exists)`：這次輸出哪些檔、叫什麼名字（同名加編號、不覆蓋）。
* `describe(plan, reasons)`：按鈕旁那一句「這次會做什麼」。
* `branding_step(wanted, configured, has_video)`（E-23e1）：勾了「做完接著套品牌套版」時，那一句後面接的說明。

零 GUI 依賴、不 import config。輸出本身照舊交給剪輯器原本的〔照剪點輸出〕〔輸出多軌〕。
"""
from __future__ import annotations

import os

from subtitle import pipeline

TIMELINE, ORIGINAL = "timeline", "original"


def edit_reasons(state: dict) -> list:
    """
    時間軸上有哪些剪輯：state 是 {"cut_count": 啟用中的剪點, "reordered": 片段重排過, "tracks": 素材軌幾段
    （疊加、音樂、文字）, "transitions": 接縫有轉場, "picture": 主片調過畫面／特效／音量／比例,
    "spec": 輸出規格不是照原片}，缺的當沒有。回傳短句清單（空的＝沒有剪輯）。
    """
    out = []
    if state.get("cut_count"):
        out.append(f"剪掉 {int(state['cut_count'])} 處")
    if state.get("reordered"):
        out.append("片段重排過")
    if state.get("tracks"):
        out.append(f"素材軌 {int(state['tracks'])} 段")
    if state.get("transitions"):
        out.append("接縫轉場")
    if state.get("picture"):
        out.append("主片畫面或聲音調整")
    if state.get("spec"):
        out.append("輸出規格")
    return out


def plan(media_path: str, automation: dict, reasons, exists=os.path.exists, ext: str = ".mp4") -> dict:
    """
    這次輸出什麼：{"mode": TIMELINE／ORIGINAL, "burn": bool, "video": 影片路徑或 None,
    "subtitles": [(副檔名, 路徑), ...], "dir": 輸出資料夾}。
    照時間軸時一定出一支剪好的影片（勾了燒錄＝字幕燒進去，檔名 `_subtitled`；沒勾＝`_剪好`），
    字幕檔跟著影片的檔名（剪後的時間）；.srt 由剪輯器的輸出順便寫在影片旁，所以這裡不另外列。
    照原片時跟 `pipeline.export_and_burn` 一樣。同名加編號（`pipeline.unique_path` 的規則；exists 給測試換）。
    """
    automation = automation or {}
    formats = pipeline.enabled_export_formats(automation)
    burn = bool(automation.get("burn_video"))
    folder = pipeline.resolve_output_dir(media_path, automation)
    base = os.path.splitext(os.path.basename(media_path))[0]

    def unique(path):
        if not exists(path):
            return path
        root, ext = os.path.splitext(path)
        n = 1
        while exists(f"{root} ({n}){ext}"):
            n += 1
        return f"{root} ({n}){ext}"

    if not reasons:
        return {"mode": ORIGINAL, "burn": burn, "dir": folder,
                "video": unique(os.path.join(folder, f"{base}_subtitled.mp4")) if burn else None,
                "subtitles": [(ext, unique(os.path.join(folder, base + ext))) for ext in formats]}
    video = unique(os.path.join(folder, f"{base}_{'subtitled' if burn else '剪好'}{ext}"))  # E-22a：照匯出設定的檔案類型
    stem = os.path.splitext(video)[0]
    return {"mode": TIMELINE, "burn": burn, "dir": folder, "video": video,
            "subtitles": [(ext, unique(stem + ext)) for ext in formats if ext != ".srt"]}


def describe(result: dict, reasons) -> str:
    """按鈕旁那一句：這次照什麼輸出、會做出哪些檔。"""
    names = [ext.lstrip(".").upper() for ext, _p in result["subtitles"]]
    if result["mode"] == ORIGINAL:
        if not names and not result["burn"]:
            return "尚未勾選任何輸出：請勾選要匯出的字幕格式，或勾選「燒錄硬字幕影片」。"
        parts = (["匯出 " + "、".join(names)] if names else []) + (["燒錄硬字幕影片"] if result["burn"] else [])
        return "時間軸上沒有剪輯，照原片：" + "＋".join(parts) + "。"
    video = "剪好的影片（字幕燒進畫面）" if result["burn"] else "剪好的影片（字幕不燒進畫面）"  # E-33d：沒燒也明講
    subs = "、".join(["SRT"] + names)
    return (f"時間軸上有剪輯（{'、'.join(reasons)}），照時間軸輸出：{video}＋字幕檔 {subs}（照剪後的時間）。"
            f"原片不動。")


# E-23e1：一鍵完成輸出做完，接著自動套品牌套版（仍是兩次編碼：先輸出、再套版；只是不用再按一次）
BRAND_AFTER_LABEL = "做完接著套品牌套版"
BRAND_AFTER_TIP = ("完成輸出做好影片後，接著用下面「品牌套版」的設定接片頭、片尾、疊浮水印，另存成「_套版」那一支；"
                   "會再編碼一次，比較花時間")
BRAND_NOT_SET = "品牌套版還沒設片頭、片尾或浮水印，不會套"
BRAND_NO_VIDEO = "這次沒有輸出影片，不會套品牌套版"


def branding_step(wanted: bool, configured: bool, has_video: bool) -> str:
    """勾了接著套版時，「這次會輸出」後面接的一句；沒勾回傳空字串。"""
    if not wanted:
        return ""
    if not has_video:
        return BRAND_NO_VIDEO
    if not configured:
        return BRAND_NOT_SET
    return "做完接著套品牌套版（另存「_套版」那一支）"

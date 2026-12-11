# -*- coding: utf-8 -*-
"""
輸出完〔打開資料夾〕（剪輯器 E-16b：群體試用評估裡林老師找不到輸出的檔）。

* `command(path, platform)`：在檔案總管裡打開這個檔所在的資料夾要跑的指令。Windows 用
  `explorer /select,"檔案"`（打開並選中那個檔；用一整串字，因為 explorer 不吃 Python 幫忙加的引號）；
  macOS 用 `open -R`（同樣選中）；其他用 `xdg-open 資料夾`。
* `reveal(path, run, platform)`：真的去開。檔案不在了就開它的資料夾；資料夾也不在回傳 False。
* `where(path)`：結果那一行寫的「在 資料夾」。

零 GUI 依賴、不 import config；不連網。
"""
from __future__ import annotations

import os
import subprocess
import sys


def command(path: str, platform: str = sys.platform):
    """打開 path 所在資料夾的指令（Windows 是一整串字，其他是清單）。path 是資料夾時直接開它。"""
    path = os.path.abspath(path)
    is_dir = os.path.isdir(path)
    if platform.startswith("win"):
        path = os.path.normpath(path)
        return f'explorer "{path}"' if is_dir else f'explorer /select,"{path}"'
    if platform == "darwin":
        return ["open", path] if is_dir else ["open", "-R", path]
    return ["xdg-open", path if is_dir else os.path.dirname(path)]


def reveal(path: str, run=subprocess.Popen, platform: str = sys.platform) -> bool:
    """在檔案總管裡打開 path（選中它）；檔案不在了開它的資料夾；都不在回傳 False。不等它關。"""
    if not path:
        return False
    target = os.path.abspath(path)
    if not os.path.exists(target):
        target = os.path.dirname(target)
        if not os.path.isdir(target):
            return False
    try:
        run(command(target, platform))
    except OSError:
        return False
    return True


def where(path: str) -> str:
    """「在 C:\\影片\\輸出」：結果那一行接在檔名後面，讓人知道檔案放在哪。"""
    return f"在 {os.path.dirname(os.path.abspath(path))}" if path else ""

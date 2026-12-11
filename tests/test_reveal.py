# -*- coding: utf-8 -*-
"""剪輯器 E-16b：subtitle/reveal.py——輸出完〔打開資料夾〕的指令與退路。"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import reveal  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


tmp = tempfile.mkdtemp()
video = os.path.join(tmp, "我的 影片.mp4")
open(video, "wb").close()

# ----- command -----
win = reveal.command(video, "win32")
check("Windows：explorer /select 選中那個檔、路徑加引號（有空白）",
      win == f'explorer /select,"{os.path.normpath(video)}"', win)
check("Windows：一整串字（explorer 不吃清單加的引號）", isinstance(win, str))
check("Windows：資料夾直接開", reveal.command(tmp, "win32") == f'explorer "{os.path.normpath(tmp)}"')
check("macOS：open -R 選中", reveal.command(video, "darwin") == ["open", "-R", video])
check("macOS：資料夾 open", reveal.command(tmp, "darwin") == ["open", tmp])
check("Linux：xdg-open 資料夾", reveal.command(video, "linux") == ["xdg-open", tmp])
check("Linux：資料夾本身", reveal.command(tmp, "linux") == ["xdg-open", tmp])
check("相對路徑變絕對", reveal.command("x.mp4", "linux") == ["xdg-open", os.getcwd()])

# ----- reveal -----
ran = []
check("有檔：開、選中它", reveal.reveal(video, ran.append, "linux") is True and ran == [["xdg-open", tmp]], str(ran))
ran.clear()
gone = os.path.join(tmp, "刪掉了.mp4")
check("檔案不在了：開它的資料夾", reveal.reveal(gone, ran.append, "darwin") is True and ran == [["open", tmp]], str(ran))
ran.clear()
check("資料夾也不在：不開、回傳 False", reveal.reveal(os.path.join(tmp, "沒有", "a.mp4"), ran.append, "linux") is False
      and ran == [])
check("空的：不開", reveal.reveal("", ran.append) is False and ran == [])


def broken(_cmd):
    raise OSError("沒有 xdg-open")


check("開不起來（沒有檔案總管）：回傳 False、不丟例外", reveal.reveal(video, broken, "linux") is False)

# ----- where -----
check("where：在 資料夾", reveal.where(video) == f"在 {tmp}")
check("where：空的給空字串", reveal.where("") == "")

print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
sys.exit(1 if failures else 0)

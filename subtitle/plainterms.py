# -*- coding: utf-8 -*-
"""
剪輯器 E-11g：術語的白話說明（林老師：看不懂就不敢按）。

剪輯器的提示裡出現這些詞時，在提示最後補一行白話說明（`annotate`）；說明只補一次、照提示原本是純文字
還是 HTML 用對的換行。剪輯器建好之後把所有元件的提示走一遍（`gui_qt/editor.py` 的 `explain_terms`）。

只放資料與純計算（零 GUI 依賴、不 import config）。
"""
import re

# (要找的詞, 說明)：照順序找，同一個提示最多補 MAX_NOTES 條（太長反而看不下去）
TERMS = (
    ("代理檔", "代理檔＝剪輯時用的小一號複本，播放、拖時間軸比較順；輸出一律用原檔，畫質不受影響"),
    ("入點", "入點／出點＝你要的那一段的開頭（I）與結尾（O）"),
    ("出點", "入點／出點＝你要的那一段的開頭（I）與結尾（O）"),
    ("LUFS", "LUFS＝聲音的整體音量單位；YouTube 大約 -14，數字越接近 0 越大聲"),
    ("ASS", "ASS＝可以帶字型、顏色、位置的字幕檔格式；SRT 只有文字與時間"),
    ("燒", "燒進畫面（燒錄）＝字幕直接變成畫面的一部分，觀眾關不掉；不燒就是另外附字幕檔，平台上可以開關"),
    ("CRF", "CRF＝畫質設定，數字越小畫質越好、檔案越大"),
    ("EDL", "EDL＝剪輯清單檔，Premiere、DaVinci Resolve 讀得進去，接著在那邊細修"),
)
MAX_NOTES = 2
MARK = "白話："
_ASCII_WORD = re.compile(r"[A-Za-z]+")


def _has(tip, word):
    if _ASCII_WORD.fullmatch(word):  # 英文縮寫要整個字（「CLASS」裡的 ASS 不算）
        return re.search(rf"(?<![A-Za-z]){word}(?![A-Za-z])", tip) is not None
    return word in tip


def notes_for(tip):
    """這段提示要補哪幾條說明（照 TERMS 的順序、不重複、最多 MAX_NOTES 條）。"""
    out = []
    for word, note in TERMS:
        if _has(tip or "", word) and note not in out:
            out.append(note)
    return out[:MAX_NOTES]


def is_rich(tip):
    """提示是不是 HTML（Qt 照開頭的標籤判斷；這裡用同一個簡單規則）。"""
    return bool(re.match(r"\s*<(p|html|b|qt|div|br)\b", tip or "", re.I))


def annotate(tip, label=""):
    """
    在提示最後補白話說明；沒有術語、已經補過的原樣回傳。label：元件上的字（例如勾選框「編輯用代理檔」），
    術語在字上、提示裡沒寫也照樣補（看得到那個詞的人才會想問）。
    """
    if not tip or MARK in tip:
        return tip
    notes = notes_for(f"{label or ''}\n{tip}")
    if not notes:
        return tip
    if is_rich(tip):
        return tip + "".join(f"<p>{MARK}{n}</p>" for n in notes)
    return tip + "".join(f"\n{MARK}{n}" for n in notes)

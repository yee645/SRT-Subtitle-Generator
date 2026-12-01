# -*- coding: utf-8 -*-
"""
剪輯器 E-11k1：字幕清單上直接改字（雙擊、F2）。

清單一行放一句：雙行字幕用「 / 」接起來（`gui_qt/cue_panel.display_text`）。在清單上改的時候也是這一行，
改完再照「 / 」切回兩行。這裡放這個來回的規則：

- `to_inline(text)`：兩行 → 「上 / 下」。
- `from_inline(line)`：「上 / 下」→ 兩行（只認前後有空白的「 / 」，打「50/50」不會被切開；每行去頭尾空白、空的行拿掉）。
- `inline_safe(text)`：這句能不能在清單上改——字本身就有「 / 」（例如「A / B 測試」）的話，切回去會多出一行，
  改了一個字整句就變了。這種句子不在清單上改（雙擊改到下面的編輯框），寧可多點一下，也不要偷偷改了換行。

只放純計算（零 GUI 依賴、不 import config）；介面在 `gui_qt/cue_panel.py`。
"""
SEP = " / "


def to_inline(text):
    """兩行字幕接成一行（清單上顯示、在清單上改的時候用）。"""
    return SEP.join(str(text or "").split("\n"))


def from_inline(line):
    """清單上改好的一行切回字幕：「 / 」是換行；每行去頭尾空白、空的行拿掉。"""
    parts = (part.strip() for part in str(line or "").replace("\r", "").replace("\n", SEP).split(SEP))
    return "\n".join(part for part in parts if part)


def inline_safe(text):
    """這句在清單上改得回去嗎（接成一行再切回來跟原本一樣）。"""
    text = str(text or "")
    return SEP not in text and from_inline(to_inline(text)) == "\n".join(
        line.strip() for line in text.split("\n") if line.strip())

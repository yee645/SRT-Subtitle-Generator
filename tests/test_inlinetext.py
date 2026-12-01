# -*- coding: utf-8 -*-
"""
剪輯器 E-11k1：字幕清單上直接改字的來回規則（`subtitle/inlinetext.py`）。

1. to_inline：兩行接成「上 / 下」；一行照舊；空的是空字串。
2. from_inline：「 / 」切回兩行、每行去頭尾空白、空的行拿掉；只認前後有空白的「 / 」（「50/50」「A/B」不切）；
   貼進來的換行也當換行。
3. inline_safe：一般的句子、雙行字幕、行首是「/ 」（切得回去）可以；字裡本來就有「 / 」、或行尾是「 /」接下一行（切回去會變）不行。
4. 來回：可以在清單上改的句子，接成一行再切回來跟整理過的原文一樣（逐句試一批真的字幕寫法）。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import cueedit  # noqa: E402
from subtitle import inlinetext as it  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("PASS" if cond else f"FAIL {detail}"), name)
    if not cond:
        failures.append(name)


print("1. to_inline")
check("兩行接成「上 / 下」", it.to_inline("上一行\n下一行") == "上一行 / 下一行")
check("一行照舊", it.to_inline("一句話") == "一句話")
check("空的", it.to_inline("") == "" and it.to_inline(None) == "")

print("2. from_inline")
check("切回兩行", it.from_inline("上一行 / 下一行") == "上一行\n下一行")
check("去頭尾空白", it.from_inline("  上  /  下 ") == "上\n下", repr(it.from_inline("  上  /  下 ")))
check("「50/50」不切", it.from_inline("機率 50/50") == "機率 50/50")
check("「A/B」不切", it.from_inline("做 A/B 測試") == "做 A/B 測試")
check("空的行拿掉", it.from_inline(" / 上 /  / 下 / ") == "上\n下", repr(it.from_inline(" / 上 /  / 下 / ")))
check("貼進來的換行也當換行", it.from_inline("上\r\n下") == "上\n下")
check("全是空白：空字串", it.from_inline("   /   ") == "")

print("3. inline_safe")
check("一般的句子可以", it.inline_safe("大家好"))
check("雙行字幕可以", it.inline_safe("上一行\n下一行"))
check("「A/B」沒空白可以", it.inline_safe("A/B 測試"))
check("字裡有「 / 」不行", not it.inline_safe("A / B 測試"))
check("行尾「 /」接下一行不行", not it.inline_safe("今天 /\n明天"))
check("行首「/ 」切得回去：可以", it.inline_safe("今天\n/ 明天") and it.from_inline(it.to_inline("今天\n/ 明天")) == "今天\n/ 明天")

print("4. 來回")
samples = ["大家好，歡迎收看", "第一行\n第二行", " 前後有空白 ", "50/50 的機會", "數字 1/2\n第二行",
           "English line\n中文第二行", "♪ 音樂 ♪", "（笑）", "a\n\nb"]
for text in samples:
    if it.inline_safe(text):
        check(f"來回一樣：{text!r}", it.from_inline(it.to_inline(text)) == cueedit.clean_text(text),
              repr(it.from_inline(it.to_inline(text))))
    else:
        check(f"不能在清單上改的不在範例裡：{text!r}", False)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

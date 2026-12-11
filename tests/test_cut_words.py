# -*- coding: utf-8 -*-
"""剪輯器 E-16f：剪掉的口頭禪、重講，字幕文字一起拿掉（subtitle/cutmarks.strip_cut_words，remap 都走它）。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble, cutmarks  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def W(word, a, b):
    return {"word": word, "start": a, "end": b}


zh = {"start": 0.0, "end": 3.0, "text": "嗯那個今天天氣很好",
      "words": [W("嗯", 0.0, 0.3), W("那個", 0.3, 0.8), W("今天", 0.8, 1.4), W("天氣很好", 1.4, 3.0)]}
keep = [(0.8, 3.0)]

# ----- strip_cut_words -----
r = cutmarks.strip_cut_words(zh, keep)
check("中文：剪掉的「嗯那個」從文字拿掉", r["text"] == "今天天氣很好", r["text"])
check("逐字也只留沒剪掉的", [w["word"] for w in r["words"]] == ["今天", "天氣很好"])
check("不改原本那一句", zh["text"] == "嗯那個今天天氣很好" and len(zh["words"]) == 4)
check("沒剪到字：回傳原本那一句", cutmarks.strip_cut_words(zh, [(0.0, 3.0)]) is zh)
check("字的中點在剪點外才算剪掉（只擦到邊不算）", cutmarks.strip_cut_words(zh, [(0.1, 3.0)])["text"] == "嗯那個今天天氣很好")
check("全剪光：None", cutmarks.strip_cut_words(zh, [(5.0, 6.0)]) is None)
edited = dict(zh, text="今天天氣真好")
check("字幕被人改過（逐字拼不回文字）：照原樣（寧可漏改）", cutmarks.strip_cut_words(edited, keep) is edited)
check("沒有逐字時間：照原樣", cutmarks.strip_cut_words({"start": 0, "end": 3, "text": "嗯那個今天"}, keep)["text"] == "嗯那個今天")
partial = dict(zh, words=[W("嗯", 0.0, 0.3), {"word": "那個今天天氣很好"}])
check("逐字缺時間：照原樣", cutmarks.strip_cut_words(partial, keep) is partial)
lines = dict(zh, text="嗯那個今天\n天氣很好")
check("文字有換行也認得（比對不算空白）", cutmarks.strip_cut_words(lines, keep)["text"] == "今天天氣很好")

en = {"start": 0.0, "end": 2.0, "text": "um hello world",
      "words": [W("um", 0.0, 0.4), W(" hello", 0.4, 1.0), W(" world", 1.0, 2.0)]}
check("英文（逐字自帶空白）：拿掉 um", cutmarks.strip_cut_words(en, [(0.4, 2.0)])["text"] == "hello world")
en2 = dict(en, words=[W("um", 0.0, 0.4), W("hello", 0.4, 1.0), W("world", 1.0, 2.0)])
check("英文（逐字沒帶空白）：用空白接", cutmarks.strip_cut_words(en2, [(0.4, 2.0)])["text"] == "hello world")
mid = dict(en2, text="hello um world", words=[W("hello", 0.0, 0.6), W("um", 0.6, 1.0), W("world", 1.0, 2.0)])
check("中間的口頭禪：前後接起來", cutmarks.strip_cut_words(mid, [(0.0, 0.6), (1.0, 2.0)])["text"] == "hello world")

# ----- remap_cues／remap_cues_ordered／assemble.cut_cues 都套 -----
out, dropped = cutmarks.remap_cues([zh], keep)
check("remap_cues：文字拿掉、時間對齊", out[0]["text"] == "今天天氣很好" and out[0]["start"] == 0.0 and out[0]["end"] == 2.2
      and dropped == 0, str(out))
only = {"start": 0.0, "end": 0.8, "text": "嗯那個", "words": [W("嗯", 0.0, 0.3), W("那個", 0.3, 0.8)]}
out, dropped = cutmarks.remap_cues([only, zh], [(0.8, 3.0)])
check("整句都是剪掉的字：拿掉、算進被拿掉的句數", len(out) == 1 and dropped == 1, str(out))
out, dropped = cutmarks.remap_cues_ordered([zh], [(1.4, 3.0), (0.8, 1.4)])
check("重排過：也拿掉剪掉的字", out and all("嗯" not in c["text"] for c in out), str(out))
out, dropped = assemble.cut_cues([zh], assemble.usable_keep(keep))
check("多軌輸出（assemble.cut_cues）也拿掉", out[0]["text"] == "今天天氣很好", str(out))
mixed = dict(zh, start=0.0, end=3.0)
long_cut = [(0.0, 0.3), (0.8, 3.0)]  # 只剪「那個」
check("只剪中間的「那個」", cutmarks.remap_cues([mixed], long_cut)[0][0]["text"] == "嗯今天天氣很好")

print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
sys.exit(1 if failures else 0)

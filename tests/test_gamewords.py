# -*- coding: utf-8 -*-
"""
剪輯器 E-15i1：興奮詞評分的核心（subtitle/gamewords.py）。

1. 中文一個字一筆也找得到，位置換回時間；繁簡都算。
2. 英文不分大小寫、不看標點；要對齊詞的邊界（nicely、egg 不算）；幾個詞接起來的也算（oh my god）。
3. 同一段字不重複算；同一個詞最多算 MAX_REPEAT 次；權重照分類。
4. 壞資料略過。
5. 排序：分數高的在前、同分照原順序、沒分數當 0。
6. 轉寫設定一定走本機（雲端 API 關掉），不改到原本的設定。
"""
import copy
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import gamewords as gw  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def chars(text, start=0.0, step=0.2):
    return [{"word": ch, "start": start + i * step, "end": start + (i + 1) * step} for i, ch in enumerate(text)]


def words(*pairs):
    return [{"word": w, "start": t, "end": t + 0.3} for w, t in pairs]


# ----- 1 -----
hits = gw.find_hits(chars("剛剛那個笑死我了", start=10.0))
check("中文一個字一筆：找得到、時間是第一個字的", [(round(h[0], 2), h[1], h[2]) for h in hits] == [(10.8, "笑死", "笑")], str(hits))
check("簡體也算", [h[1] for h in gw.find_hits(chars("卧槽太强了"))] == ["卧槽"]
      and [h[1] for h in gw.find_hits(chars("臥槽太強了"))] == ["臥槽", "太強"])
check("中文詞在一筆裡也找得到", [h[1] for h in gw.find_hits(words(("太神了吧", 3.0)))] == ["太神"])

# ----- 2 -----
check("英文不分大小寫、不看標點", [h[1] for h in gw.find_hits(words(("NICE!", 1.0)))] == ["nice"])
check("幾個詞接起來：oh my god", [(h[0], h[1]) for h in gw.find_hits(words(("Oh", 2.0), ("my", 2.3), ("god!", 2.6)))]
      == [(2.0, "ohmygod")])
check("英文要對齊詞的邊界", gw.find_hits(words(("nicely", 1.0), ("egg", 2.0), ("aces", 3.0))) == [])
check("英文詞後面接中文也算邊界", [h[1] for h in gw.find_hits(words(("gg", 1.0), ("了", 1.2)))] == ["gg"])
check("全形也算", [h[1] for h in gw.find_hits(words(("ＯＭＧ", 1.0)))] == ["omg"])

# ----- 3 -----
s, hits = gw.score(chars("哈哈哈哈哈哈哈哈哈哈"))
check("一直哈哈：最多算 3 次", len(hits) == 5 and s == 3 * 2.0, f"{s} {hits}")
s2, _ = gw.score(chars("好好笑"))
check("好好笑算一次（不再拆出別的）", s2 == 2.0 and len(gw.find_hits(chars("好好笑"))) == 1)
s3, h3 = gw.score(words(("OMG", 1.0)) + chars("太猛了", start=2.0) + chars("笑死", start=3.0))
check("權重照分類：驚嘆 1.5、稱讚 1、笑 2", s3 == 4.5 and [h[2] for h in h3] == ["驚嘆", "稱讚", "笑"], f"{s3} {h3}")
check("重疊的詞：長的先算（我的天啊＝我的天，不再算天啊）", [h[1] for h in gw.find_hits(chars("我的天啊"))] == ["我的天"])
check("沒有興奮詞：0 分", gw.score(chars("我去買個飲料")) == (0.0, []))

# ----- 4 -----
bad = [None, "x", {"word": "笑死"}, {"word": "笑死", "start": True}, {"word": "", "start": 1.0}, {"start": 1.0},
       {"word": "笑死", "start": 5.0}]
check("壞資料略過", [(h[0], h[1]) for h in gw.find_hits(bad)] == [(5.0, "笑死")])
check("空的", gw.find_hits(None) == [] and gw.score([]) == (0.0, []))

# ----- 5 -----
check("分數高的在前、同分照原順序、沒分數當 0", gw.rank(["a", "b", "c", "d"], [1.0, None, 3.0, 1.0]) == ["c", "a", "d", "b"])
check("排序：空的", gw.rank([], []) == [])

# ----- 6 -----
cfg = {"transcription": {"use_api": True, "api_key": "k", "model": "small"}, "theme": "dark"}
orig = copy.deepcopy(cfg)
local = gw.local_config(cfg)
check("轉寫一定走本機、其他照舊", local["transcription"] == {"use_api": False, "api_key": "k", "model": "small"}
      and local["theme"] == "dark")
check("不改到原本的設定", cfg == orig)
check("沒有設定也行", gw.local_config(None) == {"transcription": {"use_api": False}})

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("興奮詞評分核心（E-15i1）測試全數通過。")

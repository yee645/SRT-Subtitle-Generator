# -*- coding: utf-8 -*-
"""
剪輯器 E-10f：來源監看的規則（`subtitle/mediabin.py` 的 source_range、trim_item、range_label）。介面在
test_qt_source_monitor.py。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble  # noqa: E402
from subtitle import mediabin as mb  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


r = mb.source_range
check("沒標入出點：整段", r(None, None, 5) == (0.0, 5.0))
check("標了入出點：那一段", r(1.234567, 3, 5) == (1.235, 3.0))
check("只標入點：到結尾", r(2, None, 5) == (2.0, 5.0) and r(None, 4, 5) == (0.0, 4.0))
check("超出素材：夾在 0～長度", r(-1, 9, 5) == (0.0, 5.0))
check("出點在入點前面或太短：None", r(3, 1, 5) is None and r(2, 2.05, 5) is None)
check("剛好 0.1 秒：可以", r(2, 2.1, 5) == (2.0, 2.1))
check("長度不明：None", r(None, None, 0) is None)

video = assemble.new_overlay("/x/a.mp4", 3, 30, 10)
t = mb.trim_item(video, (2.0, 4.5))
check("影片只用那一段：in／out 換掉、位置與長度記錄不變", t["in"] == 2.0 and t["out"] == 4.5 and t["at"] == 3.0
      and t["length"] == 10.0 and video["in"] == 0.0)
music = assemble.new_music("/x/a.m4a", 0, 30, 60)
check("音樂一樣", mb.trim_item(music, (10, 20))["in"] == 10.0 and mb.trim_item(music, (10, 20))["out"] == 20.0)
image = assemble.new_overlay("/x/a.png", 0, 30)
check("圖片沒有 in／out：原樣", mb.trim_item(image, (1, 2)) == image)
check("span 是 None：原樣（複本）", mb.trim_item(video, None) == video and mb.trim_item(video, None) is not video)
check("播出來的長度＝出點減入點", assemble.item_span("overlays", t, 30) == (3.0, 5.5))

check("標籤：入出點與用幾秒", mb.range_label(1.2, 4, 10) == "入點 0:01.2　出點 0:04.0　用 2.8 秒")
check("標籤：沒標的寫頭、尾", mb.range_label(None, None, 62) == "入點 頭　出點 尾　用 62.0 秒")
check("標籤：反了講出點要在後面", mb.range_label(4, 1, 10).endswith("出點要在入點之後"))

print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
sys.exit(1 if failures else 0)

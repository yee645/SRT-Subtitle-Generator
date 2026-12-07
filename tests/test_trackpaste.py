# -*- coding: utf-8 -*-
"""
剪輯器 E-12p：`subtitle/trackpaste.py`（素材複製貼上：貼在播放頭、超出片尾截掉）。

1. 貼上的是一份新的 dict：只換開始時間，進出點、音量、位置、不透明度、淡入淡出照舊；改新的不動到原本的（深拷貝）。
2. 超出片尾：影片疊加與音樂截出點、圖片截 duration，跟拖尾一樣；截到尾巴時淡出不留；沒超出的淡出留著。
3. 循環或沒給出點的音樂本來就一路到片尾：不截、設定照舊。
4. 負的秒數當 0；離片尾不到 MIN_CLIP、片子沒有長度：拋 ValueError；不認得的軌拋 ValueError。
5. can_paste 的邊界。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble as assemble_mod  # noqa: E402
from subtitle import trackpaste  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


image = {"path": "/x/紅.png", "at": 1.0, "duration": 3.0, "rect": [0.6, 0.04, 0.33, 0.33], "opacity": 0.5,
         "fade_in": 0.5, "fade_out": 0.8, "adjust": {"crop": [0, 0, 1, 1]}}
video = {"path": "/x/畫面.mp4", "at": 0.0, "in": 2.0, "out": 6.0, "length": 10.0, "rect": [0, 0, 1, 1],
         "fade_out": 1.0, "audio": True}
music = {"path": "/x/歌.m4a", "at": 0.0, "in": 1.0, "out": 4.0, "volume": 0.4, "fade_in": 1.0, "fade_out": 1.5}

# 1
new = trackpaste.paste_item("overlays", image, 5.0, 20.0)
check("圖片：只換開始時間", new == dict(image, at=5.0), str(new))
new["rect"][0] = 0.0
new["adjust"]["crop"][0] = 0.5
check("改貼上的那份不動到原本的（深拷貝）", image["rect"][0] == 0.6 and image["adjust"]["crop"][0] == 0, str(image))
new = trackpaste.paste_item("music", music, 7.25, 20.0)
check("音樂：進出點、音量、淡入淡出照舊", new == dict(music, at=7.25), str(new))
check("回傳的是新的 dict", new is not music and music["at"] == 0.0)
check("貼上的位置量到千分之一秒", trackpaste.paste_item("music", music, 2.12345, 20.0)["at"] == 2.123)

# 2
new = trackpaste.paste_item("overlays", image, 18.5, 20.0)
check("圖片超出片尾：duration 截到片尾、淡出不留", new["duration"] == 1.5 and "fade_out" not in new
      and new["fade_in"] == 0.5 and new["at"] == 18.5, str(new))
check("截完的範圍剛好到片尾", assemble_mod.item_span("overlays", new, 20.0) == (18.5, 20.0))
new = trackpaste.paste_item("overlays", video, 18.0, 20.0)
check("影片疊加超出片尾：出點截掉（進點不動）、淡出不留", new["in"] == 2.0 and new["out"] == 4.0
      and "fade_out" not in new, str(new))
new = trackpaste.paste_item("music", music, 19.0, 20.0)
check("音樂超出片尾：出點截掉、淡入留著", new["out"] == 2.0 and new["fade_in"] == 1.0 and "fade_out" not in new, str(new))
new = trackpaste.paste_item("music", music, 17.0, 20.0)
check("剛好到片尾（沒超出）：不截、淡出留著", new == dict(music, at=17.0), str(new))
check("原本的淡出還在（截的是貼上的那份）", image["fade_out"] == 0.8 and music["fade_out"] == 1.5)

# 3
loop = dict(music, loop=True)
check("循環的音樂：不截", trackpaste.paste_item("music", loop, 19.0, 20.0) == dict(loop, at=19.0))
open_end = {k: v for k, v in music.items() if k != "out"}
check("沒給出點的音樂：不截", trackpaste.paste_item("music", open_end, 19.0, 20.0) == dict(open_end, at=19.0))

# 4
check("負的秒數當 0", trackpaste.paste_item("overlays", image, -3.0, 20.0)["at"] == 0.0)
for name, args in (("離片尾不到 MIN_CLIP", ("overlays", image, 20.0 - assemble_mod.MIN_CLIP / 2, 20.0)),
                   ("在片尾之後", ("music", music, 25.0, 20.0)),
                   ("片子沒有長度", ("overlays", image, 0.0, 0.0)),
                   ("不認得的軌", ("main", image, 1.0, 20.0))):
    try:
        trackpaste.paste_item(*args)
        ok = False
    except ValueError:
        ok = True
    check(f"{name}：拋 ValueError", ok)

# 5
check("can_paste：片頭可以", trackpaste.can_paste(0.0, 10.0))
check("can_paste：片尾前剛好 MIN_CLIP 可以", trackpaste.can_paste(10.0 - assemble_mod.MIN_CLIP, 10.0))
check("can_paste：再晚一點不行", not trackpaste.can_paste(10.0 - assemble_mod.MIN_CLIP + 0.001, 10.0))
check("can_paste：負的不行、沒片長不行", not trackpaste.can_paste(-0.1, 10.0) and not trackpaste.can_paste(0.0, 0.0))

print()
print("全部通過" if not failures else f"{len(failures)} 項失敗：{failures}")
sys.exit(1 if failures else 0)

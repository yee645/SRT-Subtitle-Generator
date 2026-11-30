# -*- coding: utf-8 -*-
"""
剪輯器 E-10f2：來源監看〔插入〕的規則（`subtitle/insertclip.py`）。介面在 test_qt_insert_clip.py。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import insertclip as ic  # noqa: E402
from subtitle import project  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1. 新主片的時間軸 -----
tl = ic.insert_timeline("/m.mp4", 10, 4, "/c.mp4", (1, 3))
check("前段＋素材那一段＋後段", [(c["path"], c["in"], c["out"]) for c in tl["main"]]
      == [("/m.mp4", 0.0, 4.0), ("/c.mp4", 1.0, 3.0), ("/m.mp4", 4.0, 10.0)] and tl["overlays"] == [] == tl["music"])
check("插在片頭：沒有前段", [c["path"] for c in ic.insert_timeline("/m.mp4", 10, 0, "/c.mp4", (0, 2))["main"]]
      == ["/c.mp4", "/m.mp4"])
check("插在片尾之後：夾在片尾（前段整支、沒有後段）",
      [(c["path"], c["in"], c["out"]) for c in ic.insert_timeline("/m.mp4", 10, 12, "/c.mp4", (0, 2))["main"]]
      == [("/m.mp4", 0.0, 10.0), ("/c.mp4", 0.0, 2.0)])
check("插在負的秒數：當作片頭",
      [(c["path"], c["in"], c["out"]) for c in ic.insert_timeline("/m.mp4", 10, -3, "/c.mp4", (0, 2))["main"]]
      == [("/c.mp4", 0.0, 2.0), ("/m.mp4", 0.0, 10.0)])
try:
    ic.insert_timeline("/m.mp4", 10, 4, "/c.mp4", (2, 2))
    check("太短的一段拒收", False)
except ValueError:
    check("太短的一段拒收", True)

# ----- 2. 新檔名 -----
taken = {"/x/a_插入1.mp4"}
check("檔名放在原片旁邊、已經有就換下一個號碼", ic.insert_output_path("/x/a.mov", taken.__contains__) == "/x/a_插入2.mp4")

# ----- 3. 推時間 -----
check("插入點之前不動、之後（含）往後推", ic.shift_time(3.9, 4, 2) == 3.9 and ic.shift_time(4, 4, 2) == 6.0
      and ic.shift_time(7, 4, 2) == 9.0)
cues = [{"start": 1, "end": 2, "text": "前"}, {"start": 3, "end": 5, "text": "跨",
                                               "words": [{"start": 3, "end": 3.8, "w": "跨"}, {"start": 4.2, "end": 5, "w": "過"}]},
        {"start": 6, "end": 7, "text": "後"}]
out = ic.shift_cues(cues, 4, 2)
check("字幕：前面不動、後面推、跨過插入點的切成兩句", [(c["text"], c["start"], c["end"]) for c in out]
      == [("前", 1.0, 2.0), ("跨", 3.0, 4.0), ("跨", 6.0, 7.0), ("後", 8.0, 9.0)], str(out))
check("切開的兩句：逐字時間各歸各的", out[1]["words"] == [{"start": 3.0, "end": 3.8, "w": "跨"}]
      and out[2]["words"] == [{"start": 6.2, "end": 7.0, "w": "過"}], str(out[1:3]))
check("不改傳進來的字幕", cues[2]["start"] == 6)

# ----- 4. 整份專案 -----
state = project.normalize_state({
    "media": "/x/a.mp4", "cues": cues,
    "cuts": {"source": "", "overrides": {"pause:1": {"enabled": False}}, "manual": [[1, 2], [3.5, 4.5]],
             "splits": [2.5, 6], "order": [6.0, 0.0]},
    "markers": [{"t": 2, "note": "前"}, {"t": 5, "note": "後"}],
    "tracks": {"overlays": [{"path": "/x/o.png", "at": 1, "duration": 2}, {"path": "/x/o.png", "at": 5, "duration": 1}],
               "music": [{"path": "/x/m.m4a", "at": 4.5, "in": 0, "out": 3}]}})
st, dropped = ic.shift_state(state, 4, 2, "/x/a_插入1.mp4")
check("主片換成新檔", st["media"] == "/x/a_插入1.mp4" and state["media"] == "/x/a.mp4")
check("手動剪點：前面不動、跨過的切兩截、推後", st["cuts"]["manual"] == [[1.0, 2.0], [3.5, 4.0], [6.0, 6.5]],
      str(st["cuts"]["manual"]))
check("主片切點：推後，插入點與插入段結尾各加一個（插進來的那段獨立一段）",
      st["cuts"]["splits"] == [2.5, 4.0, 6.0, 8.0], str(st["cuts"]["splits"]))
check("片段排序：開頭秒數跟著推", st["cuts"]["order"] == [8.0, 0.0])
check("自動剪點的微調推不動：清掉、回報幾筆", st["cuts"]["overrides"] == {} and dropped == 1)
check("審片標記跟著推", [m["t"] for m in st["markers"]] == [2.0, 7.0])
check("素材：插入點之後的推、之前開始的不動", [o["at"] for o in st["tracks"]["overlays"]] == [1, 7.0]
      and st["tracks"]["music"][0]["at"] == 6.5)
check("推完的狀態專案檔照樣收", project.normalize_state(st)["cuts"]["splits"] == [2.5, 4.0, 6.0, 8.0])
check("插在片頭：切點 0 不留", ic.shift_state(state, 0, 2, "/n.mp4")[0]["cuts"]["splits"][0] == 2.0)

print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
sys.exit(1 if failures else 0)

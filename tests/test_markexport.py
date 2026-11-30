# -*- coding: utf-8 -*-
"""
剪輯器 E-11e3：切片籃匯出 EDL、審片標記匯出 EDL 標記與 YouTube 章節（`subtitle/markexport.py`）。
1. 影格率：EDL 用整數（29.97 → 30、23.976 → 24），讀不到用 30、夾在 1～120。
2. 時間碼：HH:MM:SS:FF、四捨五入到格、負的當 0、超過一小時。
3. 切片籃 EDL：CMX3600 標頭；一段一事件、照切片籃順序；來源＝主片那一段；記錄一段接一段、用整格算不累積誤差；
   FROM CLIP NAME 只寫檔名；COMMENT 是段名（沒取名「片段02」）；`|`、換行換掉；空的講清楚。
4. 標記 EDL：Resolve 格式（一格長、|C: |M: |D:1）；照時間排；記錄加一小時；沒有備註用「標記N」；沒有標記講清楚。
5. 章節：首章 0:00（10 秒內的標記拉到 0:00，不然補「開頭」）；同一秒只留一個；標題用備註、太長截掉；
   照 YouTube 規則檢查（不夠 3 章、太短會講）；沒有標記不給文字。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import markexport as me  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def raises(fn):
    try:
        fn()
    except ValueError as exc:
        return str(exc)
    return ""


# ----- 1 -----
check("29.97 → 30、23.976 → 24、25 照舊", (me.edl_fps(29.97), me.edl_fps(23.976), me.edl_fps(25)) == (30, 24, 25))
check("讀不到用 30、夾在 1～120", (me.edl_fps(None), me.edl_fps("x"), me.edl_fps(0), me.edl_fps(500)) == (30, 30, 1, 120))

# ----- 2 -----
check("時間碼：四捨五入到格", me.timecode(1.5, 30) == "00:00:01:15" and me.timecode(1.49, 25) == "00:00:01:12")
check("時間碼：.5 一律進位（不是逢五取偶）", me.timecode(0.5, 1) == "00:00:01:00" and me.timecode(2.5, 1) == "00:00:03:00")
check("時間碼：負的當 0、超過一小時", me.timecode(-3, 30) == "00:00:00:00" and me.timecode(3723.5, 24) == "01:02:03:12")

# ----- 3 -----
items = [{"start": 1.5, "end": 3.0, "name": "開場"}, {"start": 10.0, "end": 12.04, "name": ""},
         {"start": 0.01, "end": 0.04, "name": "A|B\nC"}]
edl = me.basket_edl(items, "/影片/主片.mp4", 29.97, "訪談")
lines = edl.split("\n")
check("標頭：TITLE、非丟格", lines[:3] == ["TITLE: 訪談", "FCM: NON-DROP FRAME", ""], str(lines[:3]))
events = [line for line in lines if line[:3].isdigit()]
check("一段一事件、照切片籃順序編號", [e[:3] for e in events] == ["001", "002", "003"])
check("第一段：來源＝主片那一段、記錄從 0 起", events[0].split()[-4:]
      == ["00:00:01:15", "00:00:03:00", "00:00:00:00", "00:00:01:15"], events[0])
check("第二段：記錄接在第一段後面", events[1].split()[-4:]
      == ["00:00:10:00", "00:00:12:01", "00:00:01:15", "00:00:03:16"], events[1])
check("第三段：用整格算（記錄長度＝來源長度）", events[2].split()[-4:]
      == ["00:00:00:00", "00:00:00:01", "00:00:03:16", "00:00:03:17"], events[2])
check("FROM CLIP NAME 只寫檔名", lines.count("* FROM CLIP NAME: 主片.mp4") == 3)
check("COMMENT 是段名、沒取名用預設", "* COMMENT: 開場" in lines and "* COMMENT: 片段02" in lines)
check("段名裡的 | 與換行換掉（一行一筆）", "* COMMENT: A／B C" in lines, edl)
check("空的：講清楚", "空的" in raises(lambda: me.basket_edl([], "/m.mp4")))

# ----- 4 -----
medl = me.marker_edl([{"t": 5.0, "note": "講錯|要剪"}, {"t": 1.0, "note": ""}], 25, "訪談")
mlines = medl.split("\n")
mev = [line for line in mlines if line[:3].isdigit()]
check("標記 EDL：照時間排、一格長、記錄加一小時", [e.split()[-4:] for e in mev]
      == [["00:00:01:00", "00:00:01:01", "01:00:01:00", "01:00:01:01"],
          ["00:00:05:00", "00:00:05:01", "01:00:05:00", "01:00:05:01"]], str(mev))
check("標記 EDL：Resolve 的顏色／備註／長度那一行", " |C:ResolveColorBlue |M:標記1 |D:1" in mlines
      and " |C:ResolveColorBlue |M:講錯／要剪 |D:1" in mlines, medl)
check("標記 EDL：起點可以改", me.marker_edl([{"t": 1.0, "note": "a"}], 30, start=0).split("\n")[3].split()[-2]
      == "00:00:01:00")
check("沒有標記：講要先按 M", "M" in raises(lambda: me.marker_edl([])))

# ----- 5 -----
text, chapters, result = me.marker_chapters([{"t": 30.4, "note": "第二段"}, {"t": 5.0, "note": ""},
                                             {"t": 70.0, "note": "第三段"}, {"t": 70.6, "note": "同一秒"}], 100)
check("10 秒內的第一個標記拉到 0:00；同一秒只留一個", text == "0:00 標記1\n0:30 第二段\n1:10 第三段", text)
check("合 YouTube 規則：ok、沒有問題", result["ok"] and me.chapter_problems(result) == [], str(result))
text2, chapters2, result2 = me.marker_chapters([{"t": 40.0, "note": "正題"}, {"t": 90.0, "note": "收尾"}], 200)
check("第一個標記在 10 秒以後：補一章「開頭」", text2 == "0:00 開頭\n0:40 正題\n1:30 收尾", text2)
text3, _c, result3 = me.marker_chapters([{"t": 40.0, "note": "x" * 60}], 200)
problems = me.chapter_problems(result3)
check("不夠 3 章：照樣給文字、講出來", text3.startswith("0:00 開頭\n0:40 " + "x" * 40) and not result3["ok"]
      and any("3 章" in p for p in problems), str(problems))
check("標題太長截掉", text3.split("\n")[1] == "0:40 " + "x" * 40)
_t, _c, result4 = me.marker_chapters([{"t": 15.0, "note": "a"}, {"t": 20.0, "note": "b"}, {"t": 80, "note": "c"}], 200)
check("太短的章節會講", any("長度" in p for p in me.chapter_problems(result4)), str(me.chapter_problems(result4)))
check("沒有標記：沒有文字", me.marker_chapters([], 100)[0] == "")

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

# -*- coding: utf-8 -*-
"""剪輯器 E-16e：整條時間軸匯出 EDL（subtitle/markexport.drop_frame／df_timecode／timeline_edl）。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import markexport as m  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- drop_frame -----
check("29.97 用丟格（30、每分鐘丟 2）", m.drop_frame(29.97) == (30, 2) and m.drop_frame(30000 / 1001) == (30, 2))
check("59.94 用丟格（60、每分鐘丟 4）", m.drop_frame(59.94) == (60, 4))
check("量到的影格率有一點誤差也認得（29.985、59.93）", m.drop_frame(29.985) == (30, 2) and m.drop_frame(59.93) == (60, 4))
check("25／30／23.976 不丟格", m.drop_frame(25) is None and m.drop_frame(30) is None and m.drop_frame(23.976) is None)
check("讀不到的不丟格", m.drop_frame(None) is None and m.drop_frame("x") is None)

# ----- df_timecode（SMPTE 丟格的標準對照） -----
cases = {0: "00:00:00;00", 1799: "00:00:59;29", 1800: "00:01:00;02", 1801: "00:01:00;03",
         3596: "00:01:59;28", 3597: "00:01:59;29", 3598: "00:02:00;02", 17981: "00:09:59;29",
         17982: "00:10:00;00", 17983: "00:10:00;01", 19781: "00:10:59;29", 19782: "00:11:00;02",
         107892: "01:00:00;00"}
bad = {f: m.df_timecode(f) for f, want in cases.items() if m.df_timecode(f) != want}
check("29.97 丟格對照表（每分鐘開頭跳過 ;00 ;01、逢十分鐘不跳、一小時＝107892 格）", not bad, str(bad))
check("59.94：每分鐘跳 4 個號碼", m.df_timecode(3600, 60, 4) == "00:01:00;04" and m.df_timecode(35964, 60, 4) == "00:10:00;00",
      m.df_timecode(3600, 60, 4) + " " + m.df_timecode(35964, 60, 4))
check("負的當 0", m.df_timecode(-5) == "00:00:00;00")

# ----- timeline_edl -----
text = m.timeline_edl([(10.0, 12.5), (1.0, 3.0)], "/影片/訪談 final.mp4", 25, title="訪談 final")
lines = text.split("\n")
check("標題、非丟格", lines[0] == "TITLE: 訪談 final" and lines[1] == "FCM: NON-DROP FRAME")
events = [l for l in lines if l[:3].isdigit()]
check("照輸出順序（重排過的順序）兩個事件、影音都有（AA/V）", len(events) == 2 and all(" AA/V " in e for e in events), str(events))
check("第一段：來源 10～12.5 秒、記錄從 0 開始",
      events[0].split()[-4:] == ["00:00:10:00", "00:00:12:13", "00:00:00:00", "00:00:02:13"], events[0])
check("第二段接在後面：來源 1～3 秒、記錄 2.5 秒起",
      events[1].split()[-4:] == ["00:00:01:00", "00:00:03:00", "00:00:02:13", "00:00:04:13"], events[1])
check("每個事件寫主片檔名", text.count("* FROM CLIP NAME: 訪談 final.mp4") == 2)
check("CMX3600 欄位對齊（跟切片籃 EDL 一樣的寬度）",
      events[0].startswith("001  AX       AA/V  C        ") and len(events[0]) == len(m.basket_edl(
          [{"start": 10.0, "end": 12.5, "name": "a"}], "/a.mp4", 25).split("\n")[3]), events[0])

df = m.timeline_edl([(0.0, 70.0), (100.0, 101.0)], "a.mp4", 29.97)
dl = [l for l in df.split("\n") if l[:3].isdigit()]
check("29.97：FCM 寫丟格、時間碼用 ;", "FCM: DROP FRAME" in df and all(";" in e for e in dl))
check("29.97：70 秒＝2098 格→ 00:01:10;00（跟牆上時鐘對得上）", dl[0].split()[-1] == "00:01:10;00", dl[0])
check("29.97：第二段記錄接在 2098 格後、來源 100 秒＝2997 格", dl[1].split()[-2] == "00:01:10;00" and dl[1].split()[-4] == "00:01:39;29", dl[1])

check("太短變 0 格的段落跳過", len([l for l in m.timeline_edl([(0.0, 1.0), (5.0, 5.001)], "a.mp4", 25).split("\n")
                                   if l[:3].isdigit()]) == 1)
try:
    m.timeline_edl([], "a.mp4", 25)
    check("空的：丟 ValueError", False)
except ValueError as exc:
    check("空的：丟 ValueError", "空的" in str(exc))
try:
    m.timeline_edl([(3.0, 3.0)], "a.mp4", 25)
    check("沒有長度的：丟 ValueError", False)
except ValueError:
    check("沒有長度的：丟 ValueError", True)

print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
sys.exit(1 if failures else 0)

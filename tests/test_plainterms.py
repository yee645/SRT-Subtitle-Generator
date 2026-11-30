# -*- coding: utf-8 -*-
"""
剪輯器 E-11g：術語白話說明（`subtitle/plainterms.py`）與介面字級（`designtokens.font_px`）。
1. annotate：提示裡有術語補一行白話；純文字用換行、HTML 用 <p>；已經補過、沒有術語、空的原樣；
   最多兩條、不重複（入點／出點同一條）；英文縮寫要整個字；元件上的字也算。
2. 字級：標準＝原本的字級；大／特大照倍數放大、四捨五入；不認得的當標準；樣式表裡的字級全部跟著放大。
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import designtokens as dt  # noqa: E402
from subtitle import plainterms as pt  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
plain = pt.annotate("勾了用代理檔播放")
check("純文字：換行補一行白話", plain.startswith("勾了用代理檔播放\n白話：代理檔＝") and plain.count("\n") == 1, plain)
rich = pt.annotate("<p>字幕燒進畫面</p>")
check("HTML：用 <p> 補", rich.startswith("<p>字幕燒進畫面</p><p>白話：燒進畫面") and rich.endswith("</p>"), rich)
check("已經補過：不再補", pt.annotate(plain) == plain)
check("沒有術語、空的：原樣", pt.annotate("播放／暫停") == "播放／暫停" and pt.annotate("") == "" and pt.annotate(None) is None)
both = pt.annotate("標入點、出點")
check("入點、出點同一條（不重複）", both.count("白話：") == 1 and "開頭（I）與結尾（O）" in both, both)
many = pt.annotate("代理檔、入點、LUFS、ASS、燒錄")
check("最多兩條", many.count("白話：") == pt.MAX_NOTES == 2, many)
check("英文縮寫要整個字", pt.annotate("CLASS 與 PASSWORD") == "CLASS 與 PASSWORD"
      and "ASS＝" in pt.annotate("存成 ASS 檔") and "LUFS＝" in pt.annotate("目標 -14LUFS"))
check("元件上的字也算（提示沒寫）", "代理檔＝" in pt.annotate("改播小一號的版本", label="編輯用代理檔"))
check("元件上有字、提示是空的：不補（沒有提示可以掛）", pt.annotate("", label="編輯用代理檔") == "")
check("每個術語都有白話說明（＝）", all("＝" in note for _w, note in pt.TERMS))
check("is_rich", pt.is_rich("<p>a</p>") and pt.is_rich(" <b>x</b>") and not pt.is_rich("a <b>b</b>"))

# ----- 2 -----
check("標準＝原本的字級", {k: dt.font_px("standard")[k] for k in dt.FONT_PX} == dt.FONT_PX)
check("標準：另外兩個字級照舊（14、11）", dt.font_px()["app_name"] == 14 and dt.font_px()["rail"] == 11)
check("大：×1.15 四捨五入", dt.font_px("large")["ui"] == 15 and dt.font_px("large")["rail"] == 13, str(dt.font_px("large")))
check("特大：×1.3", dt.font_px("xlarge")["ui"] == 17 and dt.font_px("xlarge")["app_name"] == 18, str(dt.font_px("xlarge")))
check("不認得：當標準", dt.font_px("huge") == dt.font_px() and dt.font_scale(None) == 1.0)
check("三個字級、標籤是白話", [label for _k, label, _f in dt.FONT_SCALES] == ["標準", "大", "特大"])

try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication  # noqa: E402

    _app = QApplication.instance() or QApplication([])
    from gui_qt import theme  # noqa: E402
except ImportError:
    theme = None
if theme is not None:
    def sizes(css):
        return sorted(set(int(x) for x in re.findall(r"font-size:\s*(\d+)px", css)))

    std, big = theme.stylesheet("dark"), theme.stylesheet("dark", "xlarge")
    check("樣式表：標準的字級跟以前一樣（11、12、13、14）", sizes(std) == [11, 12, 13, 14], str(sizes(std)))
    check("樣式表：特大的每一個字級都放大", sizes(big) == sorted({int(round(x * 1.3)) for x in sizes(std)}),
          str(sizes(big)))
    check("樣式表：沒有寫死的字級漏掉（每個 font-size 都照字級表）",
          set(sizes(big)) <= set(dt.font_px("xlarge").values()), str(sizes(big)))
    app_name = re.search(r"#appName\s*\{[^}]*font-size:\s*(\d+)px", big)
    check("樣式表：特大的 App 名稱也放大（18）", app_name is not None and app_name.group(1) == "18",
          app_name.group(0) if app_name else "找不到 #appName")
else:
    print("SKIP 樣式表（沒有 PySide6）")

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

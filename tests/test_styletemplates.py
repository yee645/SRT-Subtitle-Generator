# -*- coding: utf-8 -*-
"""
剪輯器 E-13b1：字幕樣式模板的規則（subtitle/styletemplates.py）。

1. 模板齊全、代號不重複、每組都過得了 clean_style（套上去不會被夾掉或換回預設）。
2. 套用：外觀換成模板的；字型、重點字詞、水平位置照使用者的；其他不認得的欄位不洗掉。
3. 認得「正好是哪個模板」；微調過就不算；套哪個就認得哪個。
4. 縮圖用的樣式：有重點字的模板用固定示範字詞；沒有的不加。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import exporter  # noqa: E402
from subtitle import styletemplates as st  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
codes = [t["code"] for t in st.TEMPLATES]
check("6～8 組", 6 <= len(codes) <= 8)
check("代號不重複、名稱不重複", len(set(codes)) == len(codes) and len({t["name"] for t in st.TEMPLATES}) == len(codes))
check("每組都有說明", all(t["tip"] for t in st.TEMPLATES))
for t in st.TEMPLATES:
    cleaned = exporter.clean_style(dict(t["style"]))
    check(f"{t['name']}：值都在範圍內（不會被夾掉）", all(cleaned[k] == v for k, v in t["style"].items()),
          str({k: (v, cleaned[k]) for k, v in t["style"].items() if cleaned[k] != v}))
    check(f"{t['name']}：不碰使用者的內容", not set(t["style"]) & set(st.KEEP))
check("有頂部的、有逐字的、有直式大字", st.TEMPLATE["top"]["style"]["position_y"] < 0.34
      and st.TEMPLATE["karaoke"]["style"]["dynamic_mode"] == "karaoke"
      and st.TEMPLATE["vertical"]["style"]["font_size"] > st.TEMPLATE["classic"]["style"]["font_size"])

# ----- 2 -----
mine = exporter.clean_style({"font_family": "標楷體", "emphasis_words": "折扣, 限時", "position_x": 0.3,
                             "font_size": 50, "text_color": "#00FF00", "future_key": 7})
out = st.apply(mine, "variety")
check("外觀換成模板的", out["font_size"] == 34 and out["text_color"] == "#FFE14D" and out["stroke_width"] == 5
      and out["emphasis_enabled"] is True and out["emphasis_color"] == "#FF4040")
check("字型、重點字詞、水平位置照留", out["font_family"] == "標楷體" and out["emphasis_words"] == "折扣, 限時"
      and out["position_x"] == 0.3)
check("不認得的欄位不洗掉", out.get("future_key") == 7)
check("不改到傳進來的", mine["font_size"] == 50)
check("模板沒寫的欄位照留（例如重點字顏色）", st.apply(dict(mine, emphasis_color="#123456"), "classic")["emphasis_color"]
      == "#123456")
check("空的也能套", st.apply(None, "cinema")["font_size"] == 22)

# ----- 3 -----
check("套哪個就認得哪個", all(st.current_template(st.apply(mine, c)) == c for c in codes),
      str([(c, st.current_template(st.apply(mine, c))) for c in codes]))
tweaked = dict(st.apply(mine, "talk"), font_size=31)
check("微調過就不算", st.current_template(tweaked) == "" and not st.matches(tweaked, "talk"))
check("字型、字詞不同不影響認得", st.matches(dict(st.apply(mine, "talk"), font_family="Arial", emphasis_words=""), "talk"))
check("預設樣式＝白字黑邊", st.current_template(exporter.clean_style({})) == "classic")

# ----- 4 -----
pv = st.preview_style("variety", mine)
check("縮圖：重點字用示範字詞", pv["emphasis_words"] == st.SAMPLE_EMPHASIS and st.SAMPLE_EMPHASIS in st.SAMPLE_TEXT)
check("縮圖：沒重點字的不加", st.preview_style("classic", mine)["emphasis_words"] == "折扣, 限時")
check("縮圖：字型照使用者的", pv["font_family"] == "標楷體")

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("字幕樣式模板（E-13b1）規則測試全數通過。")

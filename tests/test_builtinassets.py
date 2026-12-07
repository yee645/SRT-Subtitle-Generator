# -*- coding: utf-8 -*-
"""
內建素材（subtitle/builtinassets.py，剪輯器 E-13a2）：

1. 清單：純色底、漸層底各 6 色 × 橫直兩種、3-2-1 倒數片、5 種圖形；代號、檔名不重複；每次給新的一份。
2. 圖形的幾何：每一筆都在畫布裡面（留邊）、箭頭往右、對話框有尖角、底條是長條；不認得的拋錯。
3. 倒數：數字 3、2、1；ffmpeg 參數（一秒一張、補成 30 fps、H.264、yuv420p、長度 3 秒）。
4. 產生過沒有：沒有記號、記號壞掉、舊版＝要產生；記好之後不用。
5. 登記進索引：分類、來源、授權、標籤照清單；已經有的不重複；影片量長度；不改傳進來的；讀得回來。
"""
import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assetlib, builtinassets  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
cat = builtinassets.catalog()
kinds = {}
for spec in cat:
    kinds[spec["draw"]["type"]] = kinds.get(spec["draw"]["type"], 0) + 1
check("純色 12、漸層 12、倒數 1、圖形 5", kinds == {"solid": 12, "gradient": 12, "countdown": 1, "shape": 5}, str(kinds))
check("代號、檔名都不重複", len({s["key"] for s in cat}) == len(cat) and len({s["file"] for s in cat}) == len(cat))
check("檔名不帶資料夾（相對內建資料夾）", all("/" not in s["file"] and os.sep not in s["file"] for s in cat))
check("橫式 1920×1080、直式 1080×1920", {tuple(s["draw"]["size"]) for s in cat if s["draw"]["type"] == "solid"}
      == {(1920, 1080), (1080, 1920)})
check("種類對：倒數是影片、其他是圖片", all((s["kind"] == "video") == (s["draw"]["type"] == "countdown") for s in cat))
check("副檔名跟種類一致", all(s["file"].endswith(".mp4" if s["kind"] == "video" else ".png") for s in cat))
check("分類：底圖、倒數、圖形", {s["category"] for s in cat} == {"底圖", "倒數", "圖形"})
check("顏色都是 #rrggbb", all(len(c) == 7 and c[0] == "#" for s in cat for c in s["draw"]["colors"]))
check("直式的檔名寫直式", all(("直式" in s["file"]) == (tuple(s["draw"]["size"]) == (1080, 1920))
                          for s in cat if s["draw"]["type"] in ("solid", "gradient")))
cat[0]["tags"].append("改了")
check("每次給新的一份", "改了" not in builtinassets.catalog()[0]["tags"])

# ----- 2 -----


def inside(part, w, h):
    if part["op"] == "polygon":
        xs = [x for x, _ in part["points"]]
        ys = [y for _, y in part["points"]]
        box = (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
    else:
        box = part["box"]
    half = part["stroke"] / 2
    return box[0] - half >= 0 and box[1] - half >= 0 and box[0] + box[2] + half <= w and box[1] + box[3] + half <= h


for code, _name, (w, h) in builtinassets.SHAPES:
    parts = builtinassets.shape_parts(code, w, h)
    check(f"{code}：都在畫布裡面", parts and all(inside(p, w, h) for p in parts), str(parts))
arrow = builtinassets.shape_parts("arrow", 800, 800)[0]["points"]
check("箭頭往右（最右邊那點在中線上）", max(arrow)[0] > 700 and abs(max(arrow)[1] - 400) < 1)
bubble = builtinassets.shape_parts("bubble", 800, 800)
check("對話框：框＋往下的尖角", [p["op"] for p in bubble] == ["rect", "polygon"]
      and max(y for _, y in bubble[1]["points"]) > bubble[0]["box"][1] + bubble[0]["box"][3])
bar = builtinassets.shape_parts("bar", 1600, 240)[0]
check("底條：實心長條、兩頭圓", bar["fill"] and bar["box"][2] > 5 * bar["box"][3] and bar["radius"] * 2 == bar["box"][3])
check("圓圈與框是空心", not builtinassets.shape_parts("circle", 800, 800)[0]["fill"]
      and not builtinassets.shape_parts("frame", 800, 800)[0]["fill"])
try:
    builtinassets.shape_parts("star", 10, 10)
    check("不認得的圖形拋錯", False)
except ValueError:
    check("不認得的圖形拋錯", True)

# ----- 3 -----
check("倒數數字", builtinassets.countdown_numbers() == [3, 2, 1] and builtinassets.countdown_numbers(5) == [5, 4, 3, 2, 1])
args = builtinassets.countdown_command("/t/%d.png", "/o/x.mp4")
check("倒數 ffmpeg 參數", args[args.index("-framerate") + 1] == "1" and args[args.index("-i") + 1] == "/t/%d.png"
      and "fps=30,format=yuv420p" in args and args[args.index("-t") + 1] == "3" and "libx264" in args
      and args[-1] == "/o/x.mp4" and args[args.index("-start_number") + 1] == "1", str(args))

# ----- 4 -----
tmp = tempfile.mkdtemp()
root = os.path.join(tmp, "內建")
check("沒有記號：要產生", builtinassets.needs_build(root) and builtinassets.built_version(root) == 0)
os.makedirs(root)
with open(os.path.join(root, builtinassets.MARKER), "w", encoding="utf-8") as fp:
    fp.write("{壞")
check("記號壞掉：要產生", builtinassets.needs_build(root))
with open(os.path.join(root, builtinassets.MARKER), "w", encoding="utf-8") as fp:
    json.dump({"version": True}, fp)
check("版本不是整數：要產生", builtinassets.needs_build(root))
with open(os.path.join(root, builtinassets.MARKER), "w", encoding="utf-8") as fp:
    json.dump({"version": builtinassets.VERSION - 1}, fp)
check("舊版：要產生", builtinassets.needs_build(root))
builtinassets.mark_built(root, ["a", "b"])
check("記好之後不用產生", not builtinassets.needs_build(root) and builtinassets.built_version(root) == builtinassets.VERSION)

# ----- 5 -----
specs = builtinassets.catalog()
items, added = builtinassets.register([], specs, "2026-12-08", seconds_of=lambda s: 3.0)
check("全部登記", len(items) == len(specs) == len(added))
first = items[0]
check("欄位照清單", first["id"] == "builtin-" + specs[0]["key"] and first["category"] == "底圖"
      and first["source"] == "內建" and first["license"] == builtinassets.LICENSE and first["added"] == "2026-12-08"
      and first["tags"] == specs[0]["tags"] and first["seconds"] is None)
video = [i for i in items if i["kind"] == "video"][0]
check("影片量長度", video["seconds"] == 3.0 and video["category"] == "倒數")
again, more = builtinassets.register(items, specs, "2026-12-09")
check("已經有的不重複", len(again) == len(items) and more == [])
again[0]["name"] = "改了"
check("不改傳進來的", items[0]["name"] != "改了")
assetlib.save_index(root, items)
back, note = assetlib.load_index(root)
check("存進索引讀得回來（欄位都合格）", len(back) == len(items) and note == "" and back[0]["license"] == builtinassets.LICENSE)
check("搜尋：漸層＋直式", len(assetlib.search(back, "漸層 直式")) == 6)

shutil.rmtree(tmp, ignore_errors=True)
print()
print("全部通過" if not failures else f"{len(failures)} 項失敗：{failures}")
sys.exit(1 if failures else 0)

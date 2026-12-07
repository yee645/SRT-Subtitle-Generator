# -*- coding: utf-8 -*-
"""
剪輯器 E-13a1a：`subtitle/assetlib.py`（全域素材庫：索引、匯入、分類、標籤、搜尋、排序、刪除）。

1. 索引：沒有＝空的；寫了讀得回來（欄位齊全、相對路徑）；壞掉的改名成 .bad 留著、從空的開始；
   欄位型別不對換預設、沒有 id／file、種類不認得、重複 id 的略過；寫到一半不留半個檔（暫存檔換上）。
2. 分類：聲音 10 秒內是音效、更長或量不到是音樂；影片、圖片照種類；自訂分類列在內建的後面。
3. 標籤：資料夾名、檔名拆的詞（英文小寫、兩個字母以上、中文整串、純數字不算）、短／長、橫式／直式／方形、
   有聲音／無聲；不分大小寫去重。
4. 匯入：複製進「素材庫/<分類名稱>/」、原檔不動、同名加編號、同樣內容（換了檔名也一樣）不重複收、
   同一次匯入重複的也略過、不認得的種類與找不到的檔案講原因、傳進來的清單不被改。
5. 搜尋：每個詞都要對到名稱、標籤或作者（不分大小寫）；分類、種類、長度篩選；排序是星號、最近用過、新加的。
   專案素材照檔名搜。
6. 刪除：連同素材庫裡的複本一起刪；指到素材庫外面的檔不碰；mark_used 記時間。
"""
import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assetlib  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


tmp = tempfile.mkdtemp()
lib = os.path.join(tmp, "素材庫")
src = os.path.join(tmp, "下載的素材")
os.makedirs(src)


def make(name, content, folder=src):
    path = os.path.join(folder, name)
    with open(path, "wb") as fp:
        fp.write(content)
    return path


# ----- 1. 索引 -----
items, note = assetlib.load_index(lib)
check("沒有索引：空的、沒有備註", items == [] and note == "")
sample = assetlib._blank({"id": "a1", "file": os.path.join("音樂", "歌.mp3"), "kind": "audio", "category": "music",
                          "tags": ["鋼琴", " 鋼琴 ", "Piano", "piano", ""], "name": "歌", "seconds": 12,
                          "star": True, "added": "2026-12-08"})
check("標籤去頭尾空白、不分大小寫去重", sample["tags"] == ["鋼琴", "Piano"], str(sample["tags"]))
path = assetlib.save_index(lib, [sample])
check("寫出 index.json、沒留暫存檔", os.path.isfile(path) and not os.path.exists(path + ".tmp"))
with open(path, encoding="utf-8") as fp:
    raw = json.load(fp)
check("索引有版本與每個欄位", raw["version"] == assetlib.VERSION and set(raw["items"][0]) == set(assetlib.FIELDS))
back, note = assetlib.load_index(lib)
check("讀得回來", back == [sample] and note == "", str(back))
with open(path, "w", encoding="utf-8") as fp:
    json.dump({"version": 1, "items": [
        {"id": "ok", "file": "圖片/a.png", "kind": "image", "tags": "不是清單", "seconds": -3, "star": "yes",
         "name": 5},
        {"id": "ok", "file": "圖片/b.png", "kind": "image"},           # 重複 id
        {"id": "", "file": "x.png", "kind": "image"},                  # 沒有 id
        {"id": "nofile", "kind": "image"},                             # 沒有 file
        {"id": "odd", "file": "x.doc", "kind": "document"},            # 種類不認得
        "不是一筆",
    ]}, fp)
back, note = assetlib.load_index(lib)
check("型別不對換預設、壞的那幾筆略過", len(back) == 1 and back[0]["tags"] == [] and back[0]["seconds"] is None
      and back[0]["star"] is False and back[0]["name"] == "" and back[0]["file"] == "圖片/a.png", str(back))
with open(path, "w", encoding="utf-8") as fp:
    fp.write("{壞掉")
back, note = assetlib.load_index(lib)
check("索引壞掉：空的、改名成 .bad 留著、備註講清楚", back == [] and os.path.isfile(path + ".bad")
      and not os.path.exists(path) and "index.json.bad" in note, note)
with open(path, "w", encoding="utf-8") as fp:
    json.dump([1, 2], fp)
back, note = assetlib.load_index(lib)
check("格式不對（不是 {items: [...]}）也一樣", back == [] and "格式不對" in note, note)

# ----- 2. 分類 -----
check("聲音 10 秒內是音效", assetlib.guess_category("audio", 10.0) == "sfx"
      and assetlib.guess_category("audio", 0.4) == "sfx")
check("聲音超過 10 秒、量不到是音樂", assetlib.guess_category("audio", 10.01) == "music"
      and assetlib.guess_category("audio", None) == "music")
check("影片、圖片照種類", assetlib.guess_category("video", 3) == "video" and assetlib.guess_category("image", None) == "image")
cats = assetlib.categories_in([{"category": "片頭"}, {"category": "music"}, {"category": "片頭"}, {"category": "轉場"}])
check("分類選單：內建的全列、自訂的接在後面不重複", [c for c, _ in cats] ==
      ["music", "sfx", "video", "image", "graphic", "片頭", "轉場"] and cats[5] == ("片頭", "片頭"), str(cats))
check("分類名稱", assetlib.category_name("sfx") == "音效" and assetlib.category_name("片頭") == "片頭")

# ----- 3. 標籤 -----
check("檔名拆詞", assetlib.name_words("Happy_Piano-loop 02 開場音樂v2") == ["happy", "piano", "loop", "開場音樂"],
      str(assetlib.name_words("Happy_Piano-loop 02 開場音樂v2")))
tags = assetlib.auto_tags(os.path.join(tmp, "Vlog 配樂", "Piano_intro.mp3"), "audio", {"seconds": 75})
check("聲音：資料夾、檔名、長", tags == ["Vlog 配樂", "piano", "intro", "長"], str(tags))
tags = assetlib.auto_tags(os.path.join(tmp, "拍攝", "街景.mp4"), "video",
                          {"seconds": 6, "width": 1080, "height": 1920, "audio": False})
check("影片：短、直式、無聲", tags == ["拍攝", "街景", "短", "直式", "無聲"], str(tags))
tags = assetlib.auto_tags(os.path.join(tmp, "x", "logo.png"), "image", {"width": 500, "height": 500, "seconds": 3})
check("圖片：方形、不加長短", tags == ["x", "logo", "方形"], str(tags))
tags = assetlib.auto_tags(os.path.join(tmp, "x", "a.mp4"), "video", {"seconds": 30, "width": 1920, "height": 1080,
                                                                      "audio": True})
check("中等長度不加長短、橫式、有聲音（單一字母的檔名不算）", tags == ["x", "橫式", "有聲音"], str(tags))
check("量不到就不加那一類", assetlib.auto_tags(os.path.join(tmp, "x", "song.wav"), "audio", {}) == ["x", "song"])

# ----- 4. 匯入 -----
shutil.rmtree(lib)
song = make("歌.mp3", b"song" * 50000)          # 200KB：比 SAMPLE_BYTES 大，頭尾都取
ding = make("叮.wav", b"ding" * 100)
pic = make("圖.png", b"png")
same = make("歌的另一份.mp3", b"song" * 50000)   # 跟歌.mp3 同樣內容
doc = make("說明.txt", b"txt")
infos = {song: {"seconds": 95.0}, ding: {"seconds": 0.8}, pic: {"width": 800, "height": 600}}
before = []
items, added, skipped = assetlib.import_files(lib, before, [song, ding, pic, same, doc, os.path.join(src, "沒有.mp3"),
                                                            song], "2026-12-08", infos.get)
check("加了三個", [i["name"] for i in added] == ["歌", "叮", "圖"], str([i["name"] for i in added]))
check("傳進來的清單不被改", before == [])
why = {os.path.basename(p): w for p, w in skipped}
check("同樣內容換了檔名：略過、講是哪一個", "歌的另一份.mp3" in why and "已經有（歌）" in why["歌的另一份.mp3"], str(why))
check("不認得的種類、找不到的檔案講原因", why.get("說明.txt") == "不是影片、圖片或聲音" and why.get("沒有.mp3") == "找不到檔案")
check("同一次匯入重複的也略過", sum(1 for p, _w in skipped if os.path.basename(p) == "歌.mp3") == 1, str(skipped))
s, d, p = added
check("照分類放：音樂、音效、圖片", (s["category"], d["category"], p["category"]) == ("music", "sfx", "image")
      and s["file"] == os.path.join("音樂", "歌.mp3") and d["file"] == os.path.join("音效", "叮.wav")
      and p["file"] == os.path.join("圖片", "圖.png"), str((s["file"], d["file"], p["file"])))
check("複製進來了、內容一樣、原檔還在", all(os.path.isfile(assetlib.path_of(lib, i)) for i in added)
      and open(assetlib.path_of(lib, s), "rb").read() == b"song" * 50000 and os.path.isfile(song))
check("記下長度、日期、來源、標籤、id", s["seconds"] == 95.0 and s["added"] == "2026-12-08" and s["source"] == "匯入"
      and s["tags"] == ["下載的素材", "歌", "長"] and len(s["id"]) == 12 and p["seconds"] is None
      and "橫式" in p["tags"], str(s))
check("每筆 id 不一樣", len({i["id"] for i in items}) == 3)
other = os.path.join(tmp, "別的資料夾")
os.makedirs(other)
song2 = make("歌.mp3", b"another song" * 100, other)
items, added2, skipped2 = assetlib.import_files(lib, items, [song2], "2026-12-09", lambda _p: {"seconds": 40})
check("同名不同內容：加編號、不蓋掉原本的", added2 and added2[0]["file"] == os.path.join("音樂", "歌 (2).mp3")
      and open(assetlib.path_of(lib, s), "rb").read() == b"song" * 50000, str(added2))
check("info_of 回傳 None 也行", assetlib.import_files(lib, [], [make("n.wav", b"x")], "d", lambda _p: None)[1][0]
      ["category"] == "music")
shutil.rmtree(os.path.join(lib, "音樂"))  # 前一行的 n.wav 沒寫進 items，跟著清掉；歌.mp3 的複本也不見了
os.makedirs(os.path.join(lib, "音樂"))
check("檔案不見的那幾筆列得出來", [i["name"] for i in assetlib.missing(lib, items)] == ["歌", "歌"])
items, added3, _sk = assetlib.import_files(lib, items, [song], "2026-12-10", infos.get)
check("索引裡的複本不見了：同樣內容可以再匯入", len(added3) == 1)

# ----- 5. 搜尋 -----
pool = [assetlib._blank(x) for x in (
    {"id": "1", "file": "a", "kind": "audio", "category": "music", "name": "Happy Piano", "tags": ["開場"],
     "added": "2026-12-01", "seconds": 90},
    {"id": "2", "file": "b", "kind": "audio", "category": "sfx", "name": "叮咚", "tags": ["提示音", "鋼琴"],
     "added": "2026-12-05", "seconds": 1.2, "author": "Ann"},
    {"id": "3", "file": "c", "kind": "video", "category": "video", "name": "街景", "tags": ["直式"],
     "added": "2026-12-03", "seconds": 30},
    {"id": "4", "file": "d", "kind": "image", "category": "image", "name": "logo", "tags": [],
     "added": "2026-12-04", "star": True},
    {"id": "5", "file": "e", "kind": "audio", "category": "music", "name": "Sad piano", "tags": [],
     "added": "2026-12-02", "seconds": 200, "used": "2026-12-07T10:00"},
)]
ids = lambda found: [i["id"] for i in found]  # noqa: E731
check("沒打字：星號、最近用過、新加的", ids(assetlib.search(pool)) == ["4", "5", "2", "3", "1"],
      str(ids(assetlib.search(pool))))
check("搜名稱不分大小寫", ids(assetlib.search(pool, "PIANO")) == ["5", "1"])
check("搜標籤、作者", ids(assetlib.search(pool, "提示")) == ["2"] and ids(assetlib.search(pool, "ann")) == ["2"])
check("每個詞都要對到", ids(assetlib.search(pool, "piano 開場")) == ["1"] and ids(assetlib.search(pool, "鋼琴，叮")) == ["2"])
check("對不到是空的", assetlib.search(pool, "爵士") == [])
check("分類篩選", ids(assetlib.search(pool, category="music")) == ["5", "1"])
check("種類篩選", ids(assetlib.search(pool, kind="audio")) == ["5", "2", "1"])
check("長度篩選（圖片沒有長度，篩長度時不列）", ids(assetlib.search(pool, length="short")) == ["2"]
      and ids(assetlib.search(pool, length="medium")) == ["3"] and ids(assetlib.search(pool, length="long")) == ["5", "1"])
found = assetlib.search(pool, "piano")
found[0]["name"] = "改了"
check("回傳的是複本", pool[4]["name"] == "Sad piano")
check("長度分組邊界", assetlib.length_of(10.0) == "short" and assetlib.length_of(59.9) == "medium"
      and assetlib.length_of(60) == "long" and assetlib.length_of(None) == "")
paths = ["/a/Intro Song.mp3", "/a/街景.mp4", "/b/intro.png"]
check("專案素材照檔名搜、照原本順序", assetlib.search_paths(paths, "intro") == ["/a/Intro Song.mp3", "/b/intro.png"]
      and assetlib.search_paths(paths, "intro", kind="image") == ["/b/intro.png"] and assetlib.search_paths(paths) == paths)

# ----- 6. 刪除與使用 -----
outside = make("外面.png", b"keep")
items.append(assetlib._blank({"id": "out", "file": os.path.relpath(outside, lib), "kind": "image", "name": "外面"}))
target = [i for i in items if i["name"] == "叮"][0]
kept, gone = assetlib.remove_items(lib, items, [target["id"], "out"])
check("刪了兩筆、清單少兩筆", [g["name"] for g in gone] == ["叮", "外面"] and len(kept) == len(items) - 2)
check("素材庫裡的複本刪掉了", not os.path.exists(assetlib.path_of(lib, target)))
check("指到素材庫外面的檔不碰", os.path.isfile(outside))
used = assetlib.mark_used(kept, [kept[0]["id"]], "2026-12-08T03:20")
check("mark_used 記時間、不改原本的", used[0]["used"] == "2026-12-08T03:20" and kept[0]["used"] == "")

# ----- 7. 標籤、分類、星號（E-13a1b）-----
check("打的標籤拆開、去重", assetlib.split_tags(" 鋼琴, 抒情、 鋼琴  Piano piano") == ["鋼琴", "抒情", "Piano"])
pool = [assetlib._blank({"id": "a", "file": "a.mp3", "kind": "audio", "tags": ["鋼琴", "短"], "category": "music"}),
        assetlib._blank({"id": "b", "file": "b.mp3", "kind": "audio", "tags": ["Piano", "鋼琴"], "category": "music"}),
        assetlib._blank({"id": "c", "file": "c.png", "kind": "image", "tags": ["logo"], "category": "image"})]
edited, n = assetlib.edit_tags(pool, ["a", "b"], add=["抒情", " "], remove=["PIANO", "短"])
check("增刪標籤：只改選的、拿掉不分大小寫", [i["tags"] for i in edited] == [["鋼琴", "抒情"], ["鋼琴", "抒情"], ["logo"]]
      and n == 2, str([i["tags"] for i in edited]))
check("增刪標籤不改原本的清單", pool[0]["tags"] == ["鋼琴", "短"])
check("加已經有的（不同大小寫）不算改到", assetlib.edit_tags(pool, ["c"], add=["LOGO"])[1] == 0)
check("分類名稱換回代號", assetlib.category_code(" 音效 ") == "sfx" and assetlib.category_code("片頭") == "片頭"
      and assetlib.category_code("") == "")
moved, n = assetlib.set_category(pool, ["a", "c"], "片頭")
check("改分類（自訂）", [i["category"] for i in moved] == ["片頭", "music", "片頭"] and n == 2
      and pool[0]["category"] == "music")
check("空的分類不換、一樣的不算", assetlib.set_category(pool, ["a"], " ")[1] == 0
      and assetlib.set_category(pool, ["a"], "音樂")[1] == 0)
check("自訂分類進選單", ("片頭", "片頭") in assetlib.categories_in(moved))
starred = assetlib.set_star(pool, ["b"], True)
check("加星號、不改原本的", starred[1]["star"] is True and pool[1]["star"] is False and starred[0]["star"] is False)
check("星號拿掉", assetlib.set_star(starred, ["b"], False)[1]["star"] is False)
check("星號的排最前面", [i["id"] for i in assetlib.search(starred)][0] == "b")
check("標籤用量：多的在前、大小寫算同一個", assetlib.tag_counts(pool + [assetlib._blank(
      {"id": "d", "file": "d", "kind": "image", "tags": ["LOGO"]})]) == [("鋼琴", 2), ("logo", 2), ("短", 1), ("Piano", 1)],
      str(assetlib.tag_counts(pool)))
check("選的幾筆：都有的、部分有的", assetlib.shared_tags(pool, ["a", "b"]) == (["鋼琴"], ["短", "Piano"])
      and assetlib.shared_tags(pool, []) == ([], []))

shutil.rmtree(tmp, ignore_errors=True)
print()
print("全部通過" if not failures else f"{len(failures)} 項失敗：{failures}")
sys.exit(1 if failures else 0)

# -*- coding: utf-8 -*-
"""
剪輯器 E-13a3a：線上免費素材的規則（subtitle/freeassets.py）。不打真網路：fetch 換成假的、回應照 Openverse 的格式。

1. 授權代號：各網站的寫法（代號、CC 網址、Freesound 的文字）都認得；認不得的回傳空的。
2. 預設只列 CC0、公眾領域、CC BY；勾 SA／NC／ND 才各自多列；pixabay 自己的授權照列。
3. 查詢：只送關鍵字、種類、授權篩選、頁數；關鍵字整理過；空的、不認得的來源或種類、要金鑰沒給都擋。
4. 解析：網站給錯授權也再篩一次；沒有 https 下載網址、副檔名不對的丟掉；長度從毫秒換成秒；mp32 當 mp3。
5. 搜尋：送出去的網址只有該送的東西；504 再試一次、其他錯誤照丟；回應壞掉寫明。
6. 下載：存到資料夾（同名加編號）、不是 https 不下載、太大不存、半途失敗不留 .part。
7. 收進全域素材庫：照 assetlib 的規則（同樣內容不重複收），分類照搜尋的種類，作者、授權、出處、來源填好。
8. 專案下載的紀錄（credits.json）、出處文字：只列要附出處的、同一個只列一次。
9. 設定：整理過（不認得的來源、選項丟掉、金鑰去空白）；第一次用的說明寫明送什麼給誰、不送什麼。
10. E-13a3c：專案用到的檔案找授權資料——全域素材庫照路徑、下載紀錄照檔名；收進專案資料夾（換了路徑、改了名）
    照內容指紋還認得；沒授權資料的不列、同一個檔只列一次；紀錄裡記了指紋。
11. E-13a3b：Freesound（金鑰放標頭、不放網址；授權篩選照 Freesound 的寫法；30 秒內當音效）與 Pixabay（金鑰只送
    pixabay.com；圖片、影片各自的網址）——沒金鑰不送；解析照各自的格式、授權再篩一次（Sampling+、NC 預設不列）；
    Pixabay 授權不用附出處；隱私說明寫金鑰怎麼送。
"""
import json
import os
import shutil
import sys
import tempfile
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assetlib  # noqa: E402
from subtitle import freeassets as fa  # noqa: E402
from subtitle import netpolicy  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def ov_item(n, license="by", url=None, filetype="mp3", duration=10193, source="freesound", **extra):
    item = {"id": f"id{n}", "title": f"Glass {n}", "foreign_landing_url": f"https://freesound.org/s/{n}",
            "url": url if url is not None else f"https://cdn.freesound.org/previews/{n}-hq.mp3",
            "creator": f"user{n}", "license": license, "license_version": "4.0", "provider": source,
            "source": source, "filetype": filetype, "duration": duration,
            "tags": [{"name": "glass"}, {"name": "Glass"}, {"name": "break"}], "thumbnail": None}
    item.update(extra)
    return item


def ov_page(items, count=None):
    return {"result_count": count if count is not None else len(items), "page_count": 3, "page_size": 20,
            "page": 1, "results": items}


# ----- 1 -----
check("代號照收", fa.license_code("by") == "by" and fa.license_code("BY-NC") == "by-nc")
check("CC 網址", fa.license_code("http://creativecommons.org/publicdomain/zero/1.0/") == "cc0"
      and fa.license_code("https://creativecommons.org/licenses/by-nc-nd/4.0/") == "by-nc-nd"
      and fa.license_code("https://creativecommons.org/publicdomain/mark/1.0/") == "pdm")
check("Freesound 的文字", fa.license_code("Attribution") == "by"
      and fa.license_code("Attribution NonCommercial") == "by-nc" and fa.license_code("Creative Commons 0") == "cc0")
check("認不得回傳空的", fa.license_code("All rights reserved") == "" and fa.license_code(None) == ""
      and fa.license_code("https://creativecommons.org/licenses/sampling+/1.0/") == "")

# ----- 2 -----
check("預設只列 CC0、公眾領域、CC BY", fa.allowed_codes() == ["cc0", "pdm", "by"])
check("勾 NC 只多 by-nc", fa.allowed_codes(["nc"]) == ["cc0", "pdm", "by", "by-nc"])
check("勾 NC＋ND 不會帶出 SA", set(fa.allowed_codes(["nc", "nd"])) == {"cc0", "pdm", "by", "by-nc", "by-nd", "by-nc-nd"})
check("三個都勾＝全部 CC", len(fa.allowed_codes(["sa", "nc", "nd"])) == 8)
check("license_ok", fa.license_ok("by") and not fa.license_ok("by-nc") and fa.license_ok("by-nc", ["nc"])
      and not fa.license_ok("") and fa.license_ok("pixabay"))
check("每個選項都寫明限制", all(desc for _c, _n, desc in fa.OPTIONS)
      and "不可商用" in fa.license_limits("by-nc") and "不可改作" in fa.license_limits("by-nd"))
check("授權顯示與拆回", fa.license_label("by", "4.0") == "CC BY 4.0" and fa.parse_label("CC BY 4.0") == ("by", "4.0")
      and fa.parse_label("CC0 1.0") == ("cc0", "1.0") and fa.parse_label("自己的授權") == ("", ""))
check("條款網址", fa.license_url("by", "3.0") == "https://creativecommons.org/licenses/by/3.0/"
      and fa.license_url("cc0").endswith("/zero/1.0/") and fa.license_url("") == "")

# ----- 3 -----
url, headers = fa.search_request("openverse", "  glass   break ", "sfx")
q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
check("送到 Openverse 的 audio", url.startswith("https://api.openverse.org/v1/audio/?"))
check("只送關鍵字、授權、頁數、篩選", set(q) == {"q", "page", "page_size", "license", "mature", "source"}
      and q["q"] == ["glass break"] and q["license"] == ["cc0,pdm,by"], str(q))
check("沒有帶任何身分", "Authorization" not in headers and "Cookie" not in headers)
url, _h = fa.search_request("openverse", "piano", "music", page=2, options=["nc"])
q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
check("音樂：category=music、第 2 頁、勾 NC 多送 by-nc", q.get("category") == ["music"] and q["page"] == ["2"]
      and q["license"] == ["cc0,pdm,by,by-nc"], str(q))
url, _h = fa.search_request("openverse", "sunset", "image")
check("圖片送到 images", "/v1/images/?" in url)
for args, word in ((("openverse", "  ", "sfx"), "關鍵字"), (("youtube", "x", "sfx"), "不認得"),
                   (("openverse", "x", "video"), "沒有影片")):
    try:
        fa.search_request(*args)
        check(f"擋：{args}", False)
    except ValueError as exc:
        check(f"擋：{args}", word in str(exc), str(exc))
check("關鍵字最多 200 字", len(fa.clean_query("字" * 500)) == 200)

# ----- 4 -----
items = [ov_item(1), ov_item(2, license="by-nc"), ov_item(3, license="cc0", url="http://x/3.mp3"),
         ov_item(4, url="https://cdn.freesound.org/4.exe", filetype="exe"), ov_item(5, license="weird"),
         ov_item(6, url="https://prod-1.storage.jamendo.com/?trackid=6&format=mp32", filetype="mp32",
                 source="jamendo"),
         ov_item(7, license="pdm"), "壞掉的"]
res, total, pages = fa.parse_results("openverse", "sfx", ov_page(items, count=99))
ids = [r["id"] for r in res]
check("網站給 NC 也不列、不是 https 不列、副檔名不對不列、認不得的授權不列", ids == ["id1", "id6", "id7"], str(ids))
check("總數與頁數照網站", total == 99 and pages == 3)
r1 = res[0]
check("長度換成秒", abs(r1["seconds"] - 10.193) < 1e-6)
check("標籤去重", r1["tags"] == ["glass", "break"], str(r1["tags"]))
check("聲音的試聽就是檔案本身", r1["preview"] == r1["download"] and r1["media"] == "audio")
check("mp32 當 mp3", res[1]["ext"] == "mp3")
res_nc, _t, _p = fa.parse_results("openverse", "sfx", ov_page(items), options=["nc"])
check("勾 NC 才列 NC", "id2" in [r["id"] for r in res_nc])
img = dict(ov_item(8, url="https://live.staticflickr.com/8.jpg", filetype=None, duration=None),
           width=716, height=1024, thumbnail="https://api.openverse.org/v1/images/8/thumb/")
res_img, _t, _p = fa.parse_results("openverse", "image", ov_page([img]))
check("圖片：縮圖、尺寸、沒有試聽", res_img and res_img[0]["thumb"].endswith("/thumb/")
      and res_img[0]["width"] == 716 and res_img[0]["preview"] == "" and res_img[0]["seconds"] is None)
check("說明寫授權與限制、出處", "CC BY 4.0" in fa.describe(r1) and "要附出處" in fa.describe(r1)
      and "freesound.org/s/1" in fa.describe(r1) and "尺寸：716×1024" in fa.describe(res_img[0]))
check("壞掉的回應不出錯", fa.parse_results("openverse", "sfx", None) == ([], 0, 0)
      and fa.parse_results("openverse", "sfx", {"results": None})[0] == [])


# ----- 5 -----
class FakeNet:
    def __init__(self, routes, fail=()):
        self.routes, self.fail, self.calls = routes, list(fail), []

    def __call__(self, url, headers):
        self.calls.append((url, dict(headers)))
        if self.fail:
            exc = OSError("網站忙")
            exc.code = self.fail.pop(0)
            raise exc
        for prefix, body in self.routes.items():
            if url.startswith(prefix):
                return body
        raise OSError(f"沒有這個網址：{url}")


net = FakeNet({"https://api.openverse.org/": json.dumps(ov_page([ov_item(1)])).encode()})
res, _t, _p = fa.search("openverse", "玻璃 破掉", "sfx", net)
sent = urllib.parse.parse_qs(urllib.parse.urlparse(net.calls[0][0]).query)
check("搜尋：只打一次、送的關鍵字對", len(net.calls) == 1 and sent["q"] == ["玻璃 破掉"] and len(res) == 1)
net = FakeNet({"https://api.openverse.org/": json.dumps(ov_page([ov_item(1)])).encode()}, fail=[504])
res, _t, _p = fa.search("openverse", "glass", "sfx", net)
check("504 再試一次", len(net.calls) == 2 and len(res) == 1)
net = FakeNet({}, fail=[429])
try:
    fa.search("openverse", "glass", "sfx", net)
    check("429 不重試、照丟", False)
except OSError:
    check("429 不重試、照丟", len(net.calls) == 1)
try:
    fa.search("openverse", "glass", "sfx", FakeNet({"https://api.openverse.org/": b"<html>"}))
    check("回應壞掉寫明", False)
except ValueError as exc:
    check("回應壞掉寫明", "讀不懂" in str(exc))

# ----- 6 -----
tmp = tempfile.mkdtemp()
try:
    audio = fa.parse_results("openverse", "sfx", ov_page([ov_item(1)]))[0][0]
    net = FakeNet({"https://cdn.freesound.org/": b"ID3" + b"\0" * 100})
    folder = os.path.join(tmp, "dl")
    p1 = fa.download(audio, folder, net)
    p2 = fa.download(audio, folder, net)
    check("下載存到資料夾、同名加編號", os.path.basename(p1) == "Glass 1.mp3" and os.path.basename(p2) == "Glass 1 (2).mp3"
          and os.path.getsize(p1) == 103)
    check("沒有留 .part", not [n for n in os.listdir(folder) if n.endswith(".part")])
    check("檔名去掉不能用的字", fa.file_name(dict(audio, title='a/b:c*?"')) == "a b c.mp3"
          and fa.file_name(dict(audio, title="  ")) == "id1.mp3")
    for bad, word in ((dict(audio, download="http://x/1.mp3"), "沒有可以下載"),):
        try:
            fa.download(bad, folder, net)
            check("不是 https 不下載", False)
        except ValueError as exc:
            check("不是 https 不下載", word in str(exc) and len(os.listdir(folder)) == 2)
    old_max = fa.MAX_BYTES
    fa.MAX_BYTES = 10
    try:
        fa.download(audio, folder, net)
        check("太大不存", False)
    except ValueError as exc:
        check("太大不存", "太大" in str(exc) and len(os.listdir(folder)) == 2)
    finally:
        fa.MAX_BYTES = old_max
    try:
        fa.download(audio, folder, FakeNet({"https://cdn.freesound.org/": b""}))
        check("空的不存", False)
    except ValueError:
        check("空的不存", len(os.listdir(folder)) == 2)
    try:
        fa.default_fetch("http://example.com/x", {})
        check("default_fetch 只接受 https", False)
    except ValueError:
        check("default_fetch 只接受 https", True)

    # ----- 7 -----
    lib = os.path.join(tmp, "lib")
    items, new, why = fa.add_to_library(lib, [], p1, audio, "2026-12-08", info_of=lambda p: {"seconds": 40.0})
    check("收進全域素材庫", new is not None and why == "" and len(items) == 1, why)
    check("分類照搜尋的種類（40 秒的音效照樣放音效）", new["category"] == "sfx" and new["file"].startswith("音效")
          and os.path.isfile(assetlib.path_of(lib, new)), str(new))
    check("作者、授權、出處、來源、名稱填好", new["author"] == "user1" and new["license"] == "CC BY 4.0"
          and new["url"] == "https://freesound.org/s/1" and new["source"] == "Openverse／freesound"
          and new["name"] == "Glass 1", str(new))
    check("標籤有網站的標籤與來源", "glass" in new["tags"] and "Openverse" in new["tags"], str(new["tags"]))
    check("索引裡那一筆也更新了", items[0]["license"] == "CC BY 4.0")
    items2, new2, why2 = fa.add_to_library(lib, items, p2, audio, "2026-12-08")
    check("同樣內容不重複收（照 assetlib 的規則）", new2 is None and "已經有" in why2 and len(items2) == 1, why2)
    assetlib.save_index(lib, items)
    back, _note = assetlib.load_index(lib)
    check("存進索引讀得回來", back[0]["license"] == "CC BY 4.0" and back[0]["author"] == "user1")
    music = dict(audio, kind="music", title="Song")
    items3, new3, _w = fa.add_to_library(lib, items, os.path.join(folder, "Glass 1 (2).mp3"),
                                          music, "2026-12-08", info_of=lambda p: {"seconds": 3.0})
    check("3 秒的音樂照樣放音樂（不靠猜）", new3 is None or new3["category"] == "music")

    # ----- 8 -----
    rec = fa.save_record(folder, p1, audio)
    check("專案下載的紀錄", fa.load_records(folder)["Glass 1.mp3"]["license"] == "CC BY 4.0" and rec)
    with open(os.path.join(folder, fa.RECORD_NAME), "w", encoding="utf-8") as fp:
        fp.write("{壞掉")
    check("紀錄壞掉回傳空的", fa.load_records(folder) == {})
    by = fa.meta_of(audio)
    cc0 = dict(by, license="CC0 1.0", name="Free")
    line = fa.credit_line(by)
    check("出處一行：名稱、作者、授權與條款、出處", "「Glass 1」" in line and "作者：user1" in line
          and "CC BY 4.0（https://creativecommons.org/licenses/by/4.0/）" in line
          and "出處：https://freesound.org/s/1" in line, line)
    text = fa.credits_text([by, cc0, by, {"license": "自己的授權"}])
    check("出處文字只列要附的、同一個只列一次", text.startswith("素材出處：") and text.count("Glass 1") == 1
          and "Free" not in text, text)
    check("都不用附回傳空的", fa.credits_text([cc0]) == "")
    check("needs_credit", fa.needs_credit(by) and not fa.needs_credit(cc0)
          and fa.needs_credit({"license": "CC BY-NC 3.0"}))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# ----- 10 -----
tmp = tempfile.mkdtemp()
try:
    net = FakeNet({"https://cdn.freesound.org/": b"ID3" + b"\1" * 200})
    audio = fa.parse_results("openverse", "sfx", ov_page([ov_item(1)]))[0][0]
    other = fa.parse_results("openverse", "sfx", ov_page([ov_item(2, license="cc0")]))[0][0]
    lib = os.path.join(tmp, "lib")
    got = fa.download(audio, os.path.join(tmp, "dl1"), net)
    items, new, _w = fa.add_to_library(lib, [], got, audio, "2026-12-09")
    lib_file = assetlib.path_of(lib, new)
    proj = os.path.join(tmp, "proj", "素材")
    net2 = FakeNet({"https://cdn.freesound.org/": b"ID3" + b"\2" * 200})
    dl = fa.download(other, proj, net2)
    fa.save_record(proj, dl, other)
    check("紀錄記了指紋", fa.load_records(proj)[os.path.basename(dl)].get("fingerprint") == assetlib.fingerprint(dl))
    plain = os.path.join(tmp, "自己的.mp3")
    with open(plain, "wb") as fp:
        fp.write(b"ID3" + b"\3" * 200)
    found = fa.credits_for([lib_file, dl, plain, lib_file, ""], lib, items)
    check("全域照路徑、下載照紀錄；沒資料的不列、同一個只列一次", [p for p, _m in found] == [lib_file, dl], str(found))
    check("帶出作者、授權、出處", found[0][1]["license"] == "CC BY 4.0" and found[0][1]["author"] == "user1"
          and found[1][1]["license"].startswith("CC0"))
    moved = os.path.join(tmp, "proj2", "素材", "改名.mp3")
    os.makedirs(os.path.dirname(moved))
    shutil.copy2(lib_file, moved)
    moved2 = os.path.join(tmp, "proj2", "素材", "下載的.mp3")
    shutil.copy2(dl, moved2)
    found = fa.credits_for([moved, moved2], lib, items, record_folders=[proj])
    check("收進專案資料夾、改了名：照指紋還認得（全域與下載紀錄都是）",
          [m["author"] for _p, m in found] == ["user1", "user2"], str(found))
    calls = []
    fa.credits_for([lib_file], lib, items, fingerprint=lambda p: calls.append(p) or "x")
    check("路徑對得到就不算指紋（不逐一讀檔）", calls == [])
    text = fa.credits_text([m for _p, m in fa.credits_for([lib_file, dl], lib, items)])
    check("出處文字只有 CC BY 那個", "Glass 1" in text and "Glass 2" not in text, text)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# ----- 11 -----
for prov in ("freesound", "pixabay"):
    try:
        fa.search_request(prov, "glass", fa.PROVIDER_KINDS[prov][0])
        check(f"{prov}：沒金鑰不送", False)
    except ValueError as exc:
        check(f"{prov}：沒金鑰不送", "金鑰" in str(exc), str(exc))
url, headers = fa.search_request("freesound", "glass break", "sfx", key=" k123 ")
q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
check("Freesound：送到官方 API、金鑰放標頭不放網址", url.startswith("https://freesound.org/apiv2/search/text/?")
      and headers.get("Authorization") == "Token k123" and "k123" not in url, url)
check("Freesound：只送關鍵字、頁數、欄位、篩選", set(q) == {"query", "page", "page_size", "fields", "filter"}
      and q["query"] == ["glass break"], str(q))
check("Freesound：預設只有 CC0 與 Attribution、30 秒內", q["filter"] == [
    'license:("Creative Commons 0" OR "Attribution") duration:[0 TO 30]'], str(q["filter"]))
url, _h = fa.search_request("freesound", "piano", "music", options=["nc"], key="k")
q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
check("Freesound：音樂 30 秒以上、勾 NC 才多 NonCommercial", "duration:[30 TO *]" in q["filter"][0]
      and '"Attribution NonCommercial"' in q["filter"][0], str(q["filter"]))
url, headers = fa.search_request("pixabay", "sunset", "image", key="p9")
q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
check("Pixabay 圖片：只送到 pixabay.com、金鑰在網址、不帶標頭", url.startswith("https://pixabay.com/api/?")
      and q["key"] == ["p9"] and q["image_type"] == ["photo"] and q["safesearch"] == ["true"]
      and "Authorization" not in headers, url)
url, _h = fa.search_request("pixabay", "sunset", "video", key="p9")
check("Pixabay 影片：videos 網址", url.startswith("https://pixabay.com/api/videos/?"))
for prov, kind in (("pixabay", "music"), ("freesound", "image")):
    try:
        fa.search_request(prov, "x", kind, key="k")
        check(f"{prov} 沒有{kind}", False)
    except ValueError:
        check(f"{prov} 沒有{kind}", True)

fs = {"count": 45, "results": [
    {"id": 1, "name": "Glass smash", "username": "u1", "license": "http://creativecommons.org/licenses/by/4.0/",
     "url": "https://freesound.org/people/u1/sounds/1/", "duration": 2.5, "tags": ["glass", "smash"],
     "previews": {"preview-hq-mp3": "https://cdn.freesound.org/previews/0/1-hq.mp3"}},
    {"id": 2, "name": "NC", "username": "u2", "license": "https://creativecommons.org/licenses/by-nc/4.0/",
     "url": "https://freesound.org/s/2/", "duration": 1, "previews": {"preview-hq-mp3": "https://cdn.freesound.org/2.mp3"}},
    {"id": 3, "name": "Sampling", "username": "u3", "license": "http://creativecommons.org/licenses/sampling+/1.0/",
     "url": "https://freesound.org/s/3/", "duration": 1, "previews": {"preview-hq-mp3": "https://cdn.freesound.org/3.mp3"}},
    {"id": 4, "name": "Zero", "username": "u4", "license": "http://creativecommons.org/publicdomain/zero/1.0/",
     "url": "https://freesound.org/s/4/", "duration": 3, "previews": {}},
    {"id": 5, "name": "Zero2", "username": "u5", "license": "http://creativecommons.org/publicdomain/zero/1.0/",
     "url": "https://freesound.org/s/5/", "duration": 3, "previews": {"preview-hq-mp3": "https://cdn.freesound.org/5.mp3"}},
]}
res, total, pages = fa.parse_results("freesound", "sfx", fs)
check("Freesound：NC、Sampling+、沒有試聽檔的不列", [r["id"] for r in res] == ["1", "5"], str([r["id"] for r in res]))
r = res[0]
check("Freesound：名稱、作者、授權版本、出處、試聽檔＝下載檔、長度、標籤", r["title"] == "Glass smash"
      and r["author"] == "u1" and r["license"] == "by" and r["version"] == "4.0"
      and r["page"] == "https://freesound.org/people/u1/sounds/1/" and r["download"].endswith("1-hq.mp3")
      and r["preview"] == r["download"] and r["seconds"] == 2.5 and r["tags"] == ["glass", "smash"], str(r))
check("Freesound：總數與頁數", total == 45 and pages == 3)
check("Freesound：勾 NC 才列 NC", "2" in [x["id"] for x in fa.parse_results("freesound", "sfx", fs, ["nc"])[0]])
px = {"totalHits": 21, "hits": [
    {"id": 7, "pageURL": "https://pixabay.com/photos/7/", "tags": "sunset, sea, sky, red", "user": "pu",
     "previewURL": "https://cdn.pixabay.com/7_150.jpg", "largeImageURL": "https://pixabay.com/get/7_1280.jpg",
     "imageWidth": 4000, "imageHeight": 3000},
    {"id": 8, "pageURL": "https://pixabay.com/photos/8/", "tags": "x", "largeImageURL": "http://insecure/8.jpg"}]}
res, total, pages = fa.parse_results("pixabay", "image", px)
check("Pixabay 圖片：不是 https 的不列", [r["id"] for r in res] == ["7"])
r = res[0]
check("Pixabay 圖片：標題取前三個標籤、縮圖、尺寸、授權", r["title"] == "sunset, sea, sky" and r["author"] == "pu"
      and r["thumb"].endswith("7_150.jpg") and r["width"] == 4000 and r["license"] == "pixabay"
      and r["preview"] == "" and r["ext"] == "jpg", str(r))
check("Pixabay：頁數", total == 21 and pages == 2)
pv = {"totalHits": 1, "hits": [{"id": 9, "pageURL": "https://pixabay.com/videos/9/", "tags": "ocean", "user": "vu",
                                "duration": 12, "videos": {"large": {"url": "https://cdn.pixabay.com/9_l.mp4"},
                                                            "medium": {"url": "https://cdn.pixabay.com/9_m.mp4",
                                                                       "width": 1280, "height": 720,
                                                                       "thumbnail": "https://cdn.pixabay.com/9.jpg"}}}]}
res, _t, _p = fa.parse_results("pixabay", "video", pv)
check("Pixabay 影片：取中等大小、縮圖、長度", len(res) == 1 and res[0]["download"].endswith("9_m.mp4")
      and res[0]["thumb"].endswith("9.jpg") and res[0]["seconds"] == 12.0 and res[0]["media"] == "video", str(res))
meta = fa.meta_of(res[0])
check("Pixabay 授權：寫明、不用附出處", meta["license"] == "Pixabay 授權" and not fa.needs_credit(meta)
      and "不用附出處" in fa.describe(res[0]))
check("隱私說明寫金鑰怎麼送", "標頭" in fa.notice("freesound") and "freesound.org" in fa.notice("freesound")
      and "查詢網址" in fa.notice("pixabay") and "金鑰" not in fa.notice("openverse"))
check("申請金鑰的網頁", fa.KEY_PAGES["freesound"].startswith("https://freesound.org/")
      and fa.KEY_PAGES["pixabay"].startswith("https://pixabay.com/"))

# ----- 9 -----
s = fa.settings_of({fa.CONFIG_KEY: {"seen": ["openverse", "youtube", 3], "options": ["nc", "xx"],
                                    "keys": {"freesound": "  k1 ", "pixabay": "", "x": 3}}})
check("設定整理過", s == {"seen": ["openverse"], "options": ["nc"], "keys": {"freesound": "k1"}}, str(s))
check("設定壞掉用預設", fa.settings_of({fa.CONFIG_KEY: "壞"}) == {"seen": [], "options": [], "keys": {}}
      and fa.settings_of(None)["seen"] == [])
note = fa.notice("openverse")
check("第一次用的說明：送什麼、給誰、不送什麼、只限本機", "關鍵字" in note and "api.openverse.org" in note
      and "不會送出你的影片" in note and "只限本機" in note)
check("只限本機擋得到這個功能", netpolicy.blocked_reason("freeassets", {"qt_privacy": {"local_only": True}}) != ""
      and netpolicy.blocked_reason("freeassets", {}) == "")

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

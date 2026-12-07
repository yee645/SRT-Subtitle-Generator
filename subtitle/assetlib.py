# -*- coding: utf-8 -*-
"""
全域素材庫（剪輯器 E-13a1a）：每個專案都看得到的素材，跟只存在專案裡的素材庫（`mediabin`、專案的 `bin`）分開。

素材庫是一個資料夾（位置由外面傳進來，通常在程式設定檔旁邊的「素材庫」）：

    素材庫/index.json        索引（下面的格式）
    素材庫/音樂/…、音效/…    匯入時複製進來的檔案，照分類放

索引是 {"version": 1, "items": [...]}，每一筆：

    {"id": "a1b2c3d4e5f6", "file": "音樂/歌.mp3", "kind": "audio", "category": "music", "tags": ["鋼琴"],
     "name": "歌", "source": "匯入", "author": "", "license": "", "url": "", "added": "2026-12-08",
     "seconds": 12.5, "star": false, "used": ""}

`file` 是相對素材庫的路徑（整個資料夾搬走也找得到）。索引壞掉時改名成 index.json.bad 留著、從空的開始，
不讓整個程式打不開。

只放資料與純計算＋檔案複製（零 GUI 依賴、不 import config）；量長度、畫面尺寸由外面量好傳進來
（`info`：{"seconds", "width", "height", "audio"}），測試不用 ffmpeg 也能跑。
"""
import copy
import hashlib
import json
import os
import re
import shutil
import uuid

from subtitle import mediabin

INDEX_NAME = "index.json"
VERSION = 1
# 內建分類：(代號, 名稱)。使用者自己加的分類代號就是名稱本身（E-13a1b）
CATEGORIES = (("music", "音樂"), ("sfx", "音效"), ("video", "影片"), ("image", "圖片"), ("graphic", "圖形"))
CATEGORY_NAMES = dict(CATEGORIES)
SFX_SECONDS = 10.0       # 聲音這麼短以內猜成音效
SHORT_SECONDS = 10.0     # 「短」標籤；LONG_SECONDS 以上是「長」
LONG_SECONDS = 60.0
LENGTHS = (("short", "10 秒內"), ("medium", "10 秒～1 分"), ("long", "1 分以上"))
SAMPLE_BYTES = 65536     # 比對內容：檔案大小＋頭尾各這麼多位元組的雜湊（大影片不用整支讀完）
FIELDS = ("id", "file", "kind", "category", "tags", "name", "source", "author", "license", "url", "added",
          "seconds", "star", "used")


# ---- 索引 -------------------------------------------------------------------------------------------

def _blank(item):
    """補齊欄位、型別不對的換成預設值（讀進來的索引可能是舊版或被手改過）。"""
    out = {"id": "", "file": "", "kind": "", "category": "", "tags": [], "name": "", "source": "", "author": "",
           "license": "", "url": "", "added": "", "seconds": None, "star": False, "used": ""}
    for key in ("id", "file", "kind", "category", "name", "source", "author", "license", "url", "added", "used"):
        if isinstance(item.get(key), str):
            out[key] = item[key]
    tags = item.get("tags")
    if isinstance(tags, list):
        out["tags"] = _clean_tags(t for t in tags if isinstance(t, str))
    seconds = item.get("seconds")
    if isinstance(seconds, (int, float)) and not isinstance(seconds, bool) and seconds >= 0:
        out["seconds"] = float(seconds)
    out["star"] = item.get("star") is True
    return out


def load_index(root):
    """
    讀素材庫的索引，回傳 (清單, 備註)。沒有索引＝空的（備註是 ""）；壞掉（不是 JSON、格式不對）的改名成
    index.json.bad 留著，回傳空清單與一句說明。kind 不認得、沒有 id 或 file 的那幾筆略過。
    """
    path = os.path.join(root, INDEX_NAME)
    if not os.path.isfile(path):
        return [], ""
    try:
        with open(path, "r", encoding="utf-8") as fp:
            data = json.load(fp)
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            raise ValueError("格式不對")
    except (OSError, ValueError) as exc:
        bad = path + ".bad"
        try:
            os.replace(path, bad)
        except OSError:
            pass
        return [], f"素材庫的索引讀不出來（{exc}），已改名成 {os.path.basename(bad)} 留著，從空的開始"
    items, seen = [], set()
    for raw in data["items"]:
        if not isinstance(raw, dict):
            continue
        item = _blank(raw)
        if not item["id"] or not item["file"] or item["kind"] not in mediabin.KINDS or item["id"] in seen:
            continue
        seen.add(item["id"])
        items.append(item)
    return items, ""


def save_index(root, items):
    """寫索引：先寫暫存檔再換上（寫到一半當掉不會留下半個檔）。"""
    os.makedirs(root, exist_ok=True)
    path = os.path.join(root, INDEX_NAME)
    temp = path + ".tmp"
    data = {"version": VERSION, "items": [{k: item[k] for k in FIELDS} for item in items]}
    with open(temp, "w", encoding="utf-8") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=1)
    os.replace(temp, path)
    return path


def path_of(root, item):
    """這一筆素材在磁碟上的完整路徑。"""
    return os.path.normpath(os.path.join(root, item["file"]))


def missing(root, items):
    """索引裡有、檔案卻不見了的那幾筆（被手動刪掉）。"""
    return [item for item in items if not os.path.isfile(path_of(root, item))]


# ---- 分類與標籤 ---------------------------------------------------------------------------------------

def guess_category(kind, seconds):
    """照種類與長度猜分類：聲音 SFX_SECONDS 秒內＝音效、其他聲音＝音樂；影片、圖片照種類。"""
    if kind == "audio":
        return "sfx" if seconds is not None and seconds <= SFX_SECONDS else "music"
    return {"video": "video", "image": "image"}.get(kind, "")


def category_name(code):
    """分類代號 → 畫面上的名稱（自己加的分類就是名稱本身）。"""
    return CATEGORY_NAMES.get(code, code)


def categories_in(items):
    """選單用：內建分類全部列，加上素材裡用到的自訂分類（照第一次出現的順序）。回傳 [(代號, 名稱)]。"""
    out = list(CATEGORIES)
    known = {code for code, _ in out}
    for item in items:
        code = item.get("category", "")
        if code and code not in known:
            known.add(code)
            out.append((code, code))
    return out


_WORD = re.compile(r"[A-Za-z]+|[㐀-鿿豈-﫿]+|\d+")


def _clean_tags(tags):
    """去頭尾空白、去重（不分大小寫，留第一次的寫法）、拿掉空的。"""
    out, seen = [], set()
    for tag in tags:
        tag = str(tag).strip()
        if tag and tag.lower() not in seen:
            seen.add(tag.lower())
            out.append(tag)
    return out


def name_words(name):
    """檔名（不含副檔名）拆出的詞：英文詞（兩個字母以上，小寫）、一串中文字；純數字不算。"""
    words = []
    for word in _WORD.findall(name):
        if word.isdigit():
            continue
        if word.isascii():
            if len(word) < 2:
                continue
            word = word.lower()
        words.append(word)
    return _clean_tags(words)


def auto_tags(path, kind, info=None):
    """
    匯入時自動加的標籤：來源資料夾名稱、檔名拆出的詞、短／長（影片與聲音）、橫式／直式／方形（影片與圖片）、
    有聲音／無聲（影片）。info＝{"seconds", "width", "height", "audio"}，量不到的就不加那一類。
    """
    info = info or {}
    tags = []
    folder = os.path.basename(os.path.dirname(os.path.abspath(path)))
    if folder:
        tags.append(folder)
    tags += name_words(os.path.splitext(os.path.basename(path))[0])
    seconds = info.get("seconds")
    if kind in ("video", "audio") and isinstance(seconds, (int, float)):
        if seconds <= SHORT_SECONDS:
            tags.append("短")
        elif seconds >= LONG_SECONDS:
            tags.append("長")
    width, height = info.get("width"), info.get("height")
    if kind in ("video", "image") and width and height:
        tags.append("橫式" if width > height else ("直式" if height > width else "方形"))
    if kind == "video" and info.get("audio") is not None:
        tags.append("有聲音" if info["audio"] else "無聲")
    return _clean_tags(tags)


# ---- 匯入 ---------------------------------------------------------------------------------------------

def fingerprint(path):
    """比對用的指紋：檔案大小＋頭尾各 SAMPLE_BYTES 的 SHA-1（同樣內容換了檔名也認得出來）。"""
    size = os.path.getsize(path)
    digest = hashlib.sha1(str(size).encode())
    with open(path, "rb") as fp:
        digest.update(fp.read(SAMPLE_BYTES))
        if size > SAMPLE_BYTES:
            fp.seek(max(size - SAMPLE_BYTES, SAMPLE_BYTES))
            digest.update(fp.read(SAMPLE_BYTES))
    return digest.hexdigest()


def _free_name(folder, name):
    """folder 裡沒被用的檔名：歌.mp3 → 歌 (2).mp3 → 歌 (3).mp3…"""
    stem, ext = os.path.splitext(name)
    candidate, n = name, 1
    while os.path.exists(os.path.join(folder, candidate)):
        n += 1
        candidate = f"{stem} ({n}){ext}"
    return candidate


def import_files(root, items, paths, today, info_of=None, source="匯入"):
    """
    把 paths 複製進素材庫（不改原檔、不改傳進來的清單）。回傳 (新的清單, 加了哪些, 略過哪些)；
    略過的是 [(路徑, 原因)]：不認得的種類、找不到檔案、素材庫裡已經有同樣內容的（同一次匯入重複的也算）、
    複製失敗。info_of(path) 回傳 {"seconds", "width", "height", "audio"}（量不到可以回傳 {}），用來猜分類、
    加標籤、記長度。檔案複製進 `root/<分類名稱>/`，同名加編號。
    """
    out = [copy.deepcopy(item) for item in items]
    known = {}
    for item in out:
        full = path_of(root, item)
        if os.path.isfile(full):
            try:
                known[fingerprint(full)] = item
            except OSError:
                pass
    added, skipped = [], []
    for raw in paths:
        path = os.path.abspath(str(raw))
        kind = mediabin.kind_of(path)
        if kind is None:
            skipped.append((path, "不是影片、圖片或聲音"))
            continue
        if not os.path.isfile(path):
            skipped.append((path, "找不到檔案"))
            continue
        try:
            mark = fingerprint(path)
        except OSError as exc:
            skipped.append((path, f"讀不出來（{exc}）"))
            continue
        if mark in known:
            skipped.append((path, f"全域素材庫裡已經有（{known[mark]['name']}）"))
            continue
        info = (info_of(path) if info_of else None) or {}
        seconds = info.get("seconds")
        seconds = float(seconds) if isinstance(seconds, (int, float)) and seconds >= 0 else None
        category = guess_category(kind, seconds)
        folder = os.path.join(root, category_name(category))
        try:
            os.makedirs(folder, exist_ok=True)
            name = _free_name(folder, os.path.basename(path))
            shutil.copy2(path, os.path.join(folder, name))
        except OSError as exc:
            skipped.append((path, f"複製失敗（{exc}）"))
            continue
        item = _blank({"id": uuid.uuid4().hex[:12], "file": os.path.join(category_name(category), name),
                       "kind": kind, "category": category, "tags": auto_tags(path, kind, info),
                       "name": os.path.splitext(os.path.basename(path))[0], "source": source,
                       "added": today, "seconds": seconds})
        out.append(item)
        added.append(item)
        known[mark] = item
    return out, added, skipped


def remove_items(root, items, ids):
    """
    從素材庫刪掉這幾筆（連同複製進來的那份檔案；不改傳進來的清單）。回傳 (新的清單, 刪了哪些)。
    檔案已經不見的照樣從索引拿掉；只刪素材庫資料夾裡面的檔，指到外面的不碰。
    """
    ids = set(ids)
    keep, gone = [], []
    real_root = os.path.realpath(root)
    for item in items:
        if item["id"] not in ids:
            keep.append(copy.deepcopy(item))
            continue
        gone.append(copy.deepcopy(item))
        full = os.path.realpath(path_of(root, item))
        if full.startswith(real_root + os.sep) and os.path.isfile(full):
            try:
                os.remove(full)
            except OSError:
                pass
    return keep, gone


def mark_used(items, ids, when):
    """這幾筆剛用過（放上時間軸）：記下時間，排序時往前排。回傳新的清單。"""
    ids = set(ids)
    return [dict(copy.deepcopy(item), used=when) if item["id"] in ids else copy.deepcopy(item) for item in items]


# ---- 搜尋與排序 ---------------------------------------------------------------------------------------

def length_of(seconds):
    """長度分組：short／medium／long；量不到（圖片）是 ""。"""
    if seconds is None:
        return ""
    if seconds <= SHORT_SECONDS:
        return "short"
    return "medium" if seconds < LONG_SECONDS else "long"


def matches(item, words):
    """每個詞（不分大小寫）都要出現在名稱、某個標籤或作者裡。"""
    hay = [item.get("name", "").lower(), item.get("author", "").lower()] + [t.lower() for t in item.get("tags", ())]
    return all(any(word in text for text in hay) for word in words)


def query_words(text):
    """搜尋框的字拆成詞（空白、逗號、頓號隔開）。"""
    return [w.lower() for w in re.split(r"[\s,，、]+", str(text or "").strip()) if w]


def search(items, text="", category="", kind="", length=""):
    """
    照搜尋框與篩選挑出素材，排好順序回傳（複本）：加星號的在前，再來是最近用過的，再來是新加的。
    category／kind／length 是 "" 就不篩。
    """
    words = query_words(text)
    hits = [item for item in items
            if (not category or item.get("category") == category)
            and (not kind or item.get("kind") == kind)
            and (not length or length_of(item.get("seconds")) == length)
            and matches(item, words)]
    order = sorted(hits, key=lambda i: (i.get("added", ""), i.get("id", "")), reverse=True)  # 新加的在前
    order = sorted(order, key=lambda i: i.get("used", ""), reverse=True)  # 最近用過的在前（穩定排序）
    order = sorted(order, key=lambda i: not i.get("star"))                # 星號在最前
    return [copy.deepcopy(item) for item in order]


def search_paths(paths, text="", kind=""):
    """專案素材（只有路徑）的搜尋：檔名對得到每個詞、種類符合。照原本的順序回傳。"""
    words = query_words(text)
    out = []
    for path in paths:
        name = os.path.basename(path).lower()
        if kind and mediabin.kind_of(path) != kind:
            continue
        if all(word in name for word in words):
            out.append(path)
    return out


# ---- 標籤、分類、星號（E-13a1b）-------------------------------------------------------------------------

def split_tags(text):
    """使用者打的標籤（逗號、頓號、空白隔開）→ 清單（去重、去空白）。"""
    return _clean_tags(re.split(r"[\s,，、]+", str(text or "")))


def edit_tags(items, ids, add=(), remove=()):
    """
    這幾筆加上 add、拿掉 remove 的標籤（拿掉不分大小寫；不改傳進來的清單）。回傳 (新的清單, 改到幾筆)。
    """
    ids, add = set(ids), _clean_tags(add)
    gone = {str(t).strip().lower() for t in remove}
    out, changed = [], 0
    for item in items:
        item = copy.deepcopy(item)
        if item["id"] in ids:
            tags = _clean_tags([t for t in item["tags"] if t.lower() not in gone] + add)
            if tags != item["tags"]:
                item["tags"] = tags
                changed += 1
        out.append(item)
    return out, changed


def category_code(text):
    """使用者選的或打的分類 → 代號：內建分類的名稱換回代號（「音樂」→ music），其他的就是名稱本身。"""
    text = str(text or "").strip()
    names = {name: code for code, name in CATEGORIES}
    return names.get(text, text)


def set_category(items, ids, text):
    """這幾筆換分類（內建或自己加的；空的不換）。只改索引，檔案不搬。回傳 (新的清單, 改到幾筆)。"""
    code, ids = category_code(text), set(ids)
    out, changed = [], 0
    for item in items:
        item = copy.deepcopy(item)
        if code and item["id"] in ids and item["category"] != code:
            item["category"] = code
            changed += 1
        out.append(item)
    return out, changed


def set_star(items, ids, on):
    """這幾筆加星號（on=True）或拿掉。回傳新的清單。"""
    ids = set(ids)
    return [dict(copy.deepcopy(item), star=bool(on)) if item["id"] in ids else copy.deepcopy(item)
            for item in items]


def tag_counts(items):
    """每個標籤用在幾筆：[(標籤, 筆數)]，多的在前、一樣多照第一次出現的順序。大小寫不同算同一個。"""
    counts, first = {}, {}
    for item in items:
        for tag in item.get("tags", ()):
            key = tag.lower()
            first.setdefault(key, (len(first), tag))
            counts[key] = counts.get(key, 0) + 1
    order = sorted(counts, key=lambda k: (-counts[k], first[k][0]))
    return [(first[k][1], counts[k]) for k in order]


def shared_tags(items, ids):
    """選的這幾筆的標籤：(每一筆都有的, 只有部分有的)，照 tag_counts 的順序。"""
    chosen = [item for item in items if item["id"] in set(ids)]
    if not chosen:
        return [], []
    every, some = [], []
    for tag, count in tag_counts(chosen):
        (every if count == len(chosen) else some).append(tag)
    return every, some

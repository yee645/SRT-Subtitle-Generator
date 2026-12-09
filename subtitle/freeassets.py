# -*- coding: utf-8 -*-
"""
線上免費素材（剪輯器 E-13a3）：從素材網站的**官方 API** 找可以合法使用的音樂、音效、圖片，下載進素材庫。

規則（只放資料、純計算與「呼叫外面給的 fetch」，零 GUI 依賴、不 import config）：

- 來源（PROVIDERS）：Openverse（不用金鑰，彙整 Freesound、Jamendo、Wikimedia、ccMixter、Flickr 等開放授權的
  素材）。Freesound、Pixabay 要使用者自己的免費金鑰（E-13a3b）。只打官方 API，不爬網頁。
- 授權：預設只列 CC0、公眾領域（PDM）與 CC BY（可以商用、可以改作，BY 要附出處）。SA（相同方式分享）、
  NC（不可商用）、ND（不可改作）預設不列，要勾才列，並寫明限制。送出去的查詢帶授權篩選，**回來的結果
  再篩一次**（網站給錯也不會混進來）；認不得的授權一律不列（寧可漏翻、不可誤送）。
- 隱私：搜尋只送出關鍵字與篩選（種類、授權、第幾頁），不送檔案、專案或字幕；`notice(provider)` 是第一次
  用時要給使用者看的那段話。「只限本機」由 `subtitle/netpolicy.py` 的 "freeassets" 擋。
- 下載：只接受 https 網址、副檔名要是影片／圖片／聲音、大小有上限；先寫暫存檔、下載完才改名。
- 出處：CC BY（含 SA）的素材要附出處，`credit_line`／`credits_text` 產生「素材出處」文字（E-13a3c 接到輸出）。

網路呼叫都經過傳進來的 `fetch(url, headers) -> bytes`（測試換成假的，不打真網路）；`default_fetch` 用 urllib、
照系統的代理與憑證設定。
"""
import json
import os
import re
import urllib.parse
import urllib.request

from subtitle import assetlib
from subtitle import mediabin

CONFIG_KEY = "qt_freeassets"
PAGE_SIZE = 20
MAX_BYTES = 300 * 1024 * 1024   # 單一檔案下載上限
TIMEOUT = 30
RETRY_CODES = (502, 503, 504)

# ---- 來源 ----------------------------------------------------------------------------------------------

# (代號, 名稱, 要不要金鑰, 送到哪個網址, 有哪些種類)
PROVIDERS = (
    ("openverse", "Openverse", False, "api.openverse.org", ("music", "sfx", "image")),
    ("freesound", "Freesound", True, "freesound.org", ("sfx", "music")),      # E-13a3b
    ("pixabay", "Pixabay", True, "pixabay.com", ("image", "video")),          # E-13a3b
)
# 申請免費金鑰的網頁（使用者自己去申請，程式不代填）
KEY_PAGES = {"freesound": "https://freesound.org/apiv2/apply/", "pixabay": "https://pixabay.com/api/docs/"}
# 金鑰怎麼送：Freesound 放在 Authorization 標頭；Pixabay 的 API 只收網址上的 key 參數
KEY_WAYS = {"freesound": "放在連線標頭裡", "pixabay": "放在查詢網址裡（Pixabay 只收這種寫法）"}
PROVIDER_NAMES = {code: name for code, name, _k, _h, _t in PROVIDERS}
PROVIDER_HOSTS = {code: host for code, _n, _k, host, _t in PROVIDERS}
PROVIDER_KINDS = {code: kinds for code, _n, _k, _h, kinds in PROVIDERS}
NEEDS_KEY = {code: need for code, _n, need, _h, _t in PROVIDERS}
# 種類：(代號, 名稱, 素材種類)
KINDS = (("music", "音樂", "audio"), ("sfx", "音效", "audio"), ("image", "圖片", "image"), ("video", "影片", "video"))
KIND_NAMES = {code: name for code, name, _k in KINDS}
MEDIA_KIND = {code: kind for code, _n, kind in KINDS}
# 素材庫的分類（下載到全域時用；照種類放，不用再猜）
LIBRARY_CATEGORY = {"music": "music", "sfx": "sfx", "image": "image", "video": "video"}

OPENVERSE_API = "https://api.openverse.org/v1/"
FREESOUND_API = "https://freesound.org/apiv2/search/text/"
PIXABAY_API = "https://pixabay.com/api/"
FREESOUND_FIELDS = "id,name,username,license,url,previews,duration,tags,type"
FREESOUND_SFX_SECONDS = 30  # Freesound 沒有音樂、音效之分：30 秒內當音效、以上當音樂
# Freesound 的授權寫法（搜尋篩選用）；Freesound 只有這三種 CC（另有已停用的 Sampling+，一律不列）
FREESOUND_LICENSES = {"cc0": "Creative Commons 0", "by": "Attribution", "by-nc": "Attribution NonCommercial"}


def notice(provider):
    """第一次用某個來源時給使用者看的話：會送什麼、送給誰、不送什麼。"""
    name = PROVIDER_NAMES.get(provider, provider)
    host = PROVIDER_HOSTS.get(provider, "")
    key = f"、你的金鑰（{KEY_WAYS.get(provider, '')}）" if NEEDS_KEY.get(provider) else ""
    return (f"搜尋時會把你打的關鍵字、選的種類與授權篩選{key}送到 {name}（{host}）。"
            "不會送出你的影片、聲音、字幕或專案。看縮圖、試聽、下載時，會從素材所在的網站讀那個檔案。"
            "「只限本機」開著時整個功能關掉。")


# ---- 授權 ----------------------------------------------------------------------------------------------

# 代號 → (顯示名稱, 限制說明)。代號照 Openverse／Creative Commons 的寫法
LICENSES = {
    "cc0": ("CC0", "公眾領域：可以商用、可以改作，不用附出處"),
    "pdm": ("公眾領域", "公眾領域：可以商用、可以改作，不用附出處"),
    "by": ("CC BY", "可以商用、可以改作，要附出處"),
    "by-sa": ("CC BY-SA", "要附出處；改作後的作品要用同樣的授權分享"),
    "by-nc": ("CC BY-NC", "不可商用（營利影片、業配不能用）；要附出處"),
    "by-nc-sa": ("CC BY-NC-SA", "不可商用；要附出處；改作要用同樣的授權"),
    "by-nd": ("CC BY-ND", "不可改作（不能剪、不能混音）；要附出處"),
    "by-nc-nd": ("CC BY-NC-ND", "不可商用、不可改作；要附出處"),
    "pixabay": ("Pixabay 授權", "可以商用、可以改作，不用附出處；不能原封不動拿去賣或放到別的素材網站"),
}
FREE = ("cc0", "pdm", "by")           # 預設就列的
NEEDS_CREDIT = ("by", "by-sa", "by-nc", "by-nc-sa", "by-nd", "by-nc-nd")
# 勾選項：(代號, 名稱, 說明)
OPTIONS = (
    ("sa", "也列 SA（相同方式分享）", "改作後的影片要用同樣的 CC 授權分享"),
    ("nc", "也列 NC（不可商用）", "營利影片、業配、廣告不能用"),
    ("nd", "也列 ND（不可改作）", "不能剪短、不能混音、不能改顏色"),
)


def license_code(text):
    """把各網站的授權寫法整理成代號（"BY"、"by"、CC 網址、"Attribution NonCommercial"…）；認不得回傳 ""。"""
    raw = str(text or "").strip().lower()
    if not raw:
        return ""
    if raw in LICENSES:
        return raw
    if "publicdomain/zero" in raw or raw in ("cc0", "creative commons 0") or raw.startswith("cc0"):
        return "cc0"
    if "publicdomain/mark" in raw or raw in ("public domain", "pdm"):
        return "pdm"
    m = re.search(r"creativecommons\.org/licenses/([a-z-]+)/", raw)
    if m and m.group(1) in LICENSES:
        return m.group(1)
    if raw.startswith("cc "):
        raw = raw[3:].strip()
    if raw.replace(" ", "-") in LICENSES:
        return raw.replace(" ", "-")
    words = raw.replace("-", " ").split()
    if words and words[0] == "attribution":
        parts = ["by"]
        joined = " ".join(words)
        if "noncommercial" in joined or "non commercial" in joined:
            parts.append("nc")
        if "noderivs" in joined or "no derivatives" in joined or "noderivatives" in joined:
            parts.append("nd")
        if "sharealike" in joined or "share alike" in joined:
            parts.append("sa")
        code = "-".join(parts)
        return code if code in LICENSES else ""
    return ""


def allowed_codes(options=()):
    """勾了哪些選項（"sa"、"nc"、"nd"）→ 可以列的授權代號（照 LICENSES 的順序）。"""
    opts = set(options or ())
    out = []
    for code in LICENSES:
        if code == "pixabay":
            continue
        parts = set(code.split("-")[1:]) if code.startswith("by-") else set()
        if parts <= opts:
            out.append(code)
    return out


def license_ok(code, options=()):
    """這個授權在目前的勾選下能不能列（pixabay 自己的授權等同免費）。"""
    return code == "pixabay" or (bool(code) and code in allowed_codes(options))


def license_label(code, version=""):
    """顯示名稱：CC BY 4.0、CC0 1.0、公眾領域。"""
    name = LICENSES.get(code, ("", ""))[0] or code
    return f"{name} {version}".strip() if version and code not in ("pdm", "pixabay") else name


def license_limits(code):
    """限制說明（一句話）。"""
    return LICENSES.get(code, ("", "授權認不得：不要用"))[1]


def license_url(code, version=""):
    """授權條款的網址（CC 的部分照代號與版本組出來；認不得回傳 ""）。"""
    if code == "cc0":
        return f"https://creativecommons.org/publicdomain/zero/{version or '1.0'}/"
    if code == "pdm":
        return "https://creativecommons.org/publicdomain/mark/1.0/"
    if code == "pixabay":
        return "https://pixabay.com/service/license-summary/"
    if code in NEEDS_CREDIT:
        return f"https://creativecommons.org/licenses/{code}/{version or '4.0'}/"
    return ""


def parse_label(text):
    """素材庫裡存的授權欄（"CC BY 4.0"）拆回 (代號, 版本)；認不得回傳 ("", "")。"""
    raw = str(text or "").strip()
    m = re.match(r"^(.*?)\s+(\d+(?:\.\d+)*)$", raw)
    name, version = (m.group(1), m.group(2)) if m else (raw, "")
    for code, (label, _l) in LICENSES.items():
        if label.lower() == name.lower():
            return code, version
    return "", ""


# ---- 設定 ----------------------------------------------------------------------------------------------

DEFAULT_SETTINGS = {"seen": [], "options": [], "keys": {}}


def settings_of(config):
    """設定 qt_freeassets：{"seen": 看過說明的來源, "options": 勾的授權選項, "keys": {來源: 金鑰}}（整理過）。"""
    raw = (config or {}).get(CONFIG_KEY) if isinstance(config, dict) else None
    raw = raw if isinstance(raw, dict) else {}
    seen = [p for p in raw.get("seen", []) if isinstance(p, str) and p in PROVIDER_NAMES] \
        if isinstance(raw.get("seen"), list) else []
    opts = [o for o in raw.get("options", []) if o in {c for c, _n, _d in OPTIONS}] \
        if isinstance(raw.get("options"), list) else []
    keys = {k: v.strip() for k, v in raw.get("keys", {}).items()
            if isinstance(k, str) and isinstance(v, str) and v.strip()} if isinstance(raw.get("keys"), dict) else {}
    return {"seen": sorted(set(seen)), "options": sorted(set(opts)), "keys": keys}


# ---- 查詢 ----------------------------------------------------------------------------------------------

def clean_query(text):
    """關鍵字整理：去頭尾空白、空白縮成一個、最多 200 字。"""
    return re.sub(r"\s+", " ", str(text or "")).strip()[:200]


def search_request(provider, query, kind, page=1, options=(), key=""):
    """
    組出要送的查詢：回傳 (網址, 標頭)。送出去的只有關鍵字、種類、授權篩選、頁數（與那個網站的金鑰）。
    不認得的來源或種類、關鍵字是空的、要金鑰卻沒給：丟 ValueError（寫明原因）。
    """
    query = clean_query(query)
    if provider not in PROVIDER_NAMES:
        raise ValueError("不認得的素材網站")
    if kind not in PROVIDER_KINDS[provider]:
        raise ValueError(f"{PROVIDER_NAMES[provider]} 沒有{KIND_NAMES.get(kind, kind)}")
    if not query:
        raise ValueError("先打要找的關鍵字")
    if NEEDS_KEY[provider] and not str(key or "").strip():
        raise ValueError(f"{PROVIDER_NAMES[provider]} 要先填你自己的免費金鑰")
    page = max(1, int(page or 1))
    if provider == "openverse":
        params = {"q": query, "page": page, "page_size": PAGE_SIZE,
                  "license": ",".join(allowed_codes(options)), "mature": "false"}
        if kind == "image":
            path = "images/"
        else:
            path = "audio/"
            # Openverse 的「音效」分類幾乎是空的：音效改找 Freesound 來的（那邊幾乎都是音效）
            if kind == "music":
                params["category"] = "music"
            else:
                params["source"] = "freesound"
        return OPENVERSE_API + path + "?" + urllib.parse.urlencode(params), {"Accept": "application/json"}
    key = str(key).strip()
    if provider == "freesound":
        names = [FREESOUND_LICENSES[c] for c in allowed_codes(options) if c in FREESOUND_LICENSES]
        span = f"[0 TO {FREESOUND_SFX_SECONDS}]" if kind == "sfx" else f"[{FREESOUND_SFX_SECONDS} TO *]"
        lic = " OR ".join(f'"{n}"' for n in names)
        params = {"query": query, "page": page, "page_size": PAGE_SIZE, "fields": FREESOUND_FIELDS,
                  "filter": f"license:({lic}) duration:{span}"}
        return (FREESOUND_API + "?" + urllib.parse.urlencode(params),
                {"Accept": "application/json", "Authorization": f"Token {key}"})
    if provider == "pixabay":
        params = {"key": key, "q": query[:100], "page": page, "per_page": PAGE_SIZE, "safesearch": "true"}
        if kind == "image":
            params["image_type"] = "photo"
            return PIXABAY_API + "?" + urllib.parse.urlencode(params), {"Accept": "application/json"}
        return PIXABAY_API + "videos/?" + urllib.parse.urlencode(params), {"Accept": "application/json"}
    raise ValueError("不認得的素材網站")


def _result(provider, kind, **fields):
    """一筆搜尋結果（整理成同一個樣子）。"""
    out = {"provider": provider, "kind": kind, "media": MEDIA_KIND.get(kind, ""), "id": "", "title": "",
           "author": "", "license": "", "version": "", "page": "", "download": "", "preview": "", "thumb": "",
           "ext": "", "seconds": None, "width": None, "height": None, "tags": [], "source": ""}
    out.update({k: v for k, v in fields.items() if v is not None or k in ("seconds", "width", "height")})
    for key in ("id", "title", "author", "license", "version", "page", "download", "preview", "thumb", "ext",
                "source"):
        out[key] = str(out[key] or "").strip()
    out["ext"] = out["ext"].lower().lstrip(".")
    return out


def _https(url):
    url = str(url or "").strip()
    return url if url.lower().startswith("https://") else ""


# 網站寫的檔案類型 → 副檔名（Jamendo 寫 mp32）
FILETYPE_EXT = {"mp32": "mp3", "mpeg": "mp3", "jpeg": "jpg", "oga": "ogg"}


def _ext_from(url, fallback=""):
    """副檔名：網址路徑上有就用那個，沒有用網站寫的檔案類型。"""
    path = urllib.parse.urlparse(str(url or "")).path
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    if not ext or mediabin.kind_of("x." + ext) is None:
        ext = str(fallback or "").lower().lstrip(".") or ext
    return FILETYPE_EXT.get(ext, ext)


def parse_results(provider, kind, data, options=()):
    """
    把 API 回應（已經 json 解開的 dict）整理成結果清單；授權不能列的、沒有 https 下載網址的、副檔名不是那個種類
    的一律丟掉。回傳 (結果, 總共幾筆, 總共幾頁)。
    """
    if not isinstance(data, dict):
        return [], 0, 0
    out = []
    if provider == "openverse":
        for raw in data.get("results") or []:
            if not isinstance(raw, dict):
                continue
            code = license_code(raw.get("license"))
            if not license_ok(code, options):
                continue
            seconds = raw.get("duration")
            seconds = seconds / 1000.0 if isinstance(seconds, (int, float)) and seconds > 0 else None
            download = _https(raw.get("url"))
            tags = [t.get("name") for t in raw.get("tags") or [] if isinstance(t, dict) and t.get("name")]
            item = _result(provider, kind, id=raw.get("id"), title=raw.get("title") or "未命名",
                           author=raw.get("creator") or "", license=code, version=raw.get("license_version") or "",
                           page=_https(raw.get("foreign_landing_url")), download=download,
                           preview=download if kind != "image" else "",
                           thumb=_https(raw.get("thumbnail")), ext=_ext_from(download, raw.get("filetype")),
                           seconds=seconds, width=raw.get("width"), height=raw.get("height"),
                           tags=_tags(tags), source=raw.get("source") or raw.get("provider") or "")
            if _usable(item):
                out.append(item)
        total = data.get("result_count") if isinstance(data.get("result_count"), int) else len(out)
        pages = data.get("page_count") if isinstance(data.get("page_count"), int) else 1
        return out, total, pages
    if provider == "freesound":
        for raw in data.get("results") or []:
            if not isinstance(raw, dict):
                continue
            lic = str(raw.get("license") or "")
            code = license_code(lic)
            if not license_ok(code, options):
                continue
            m = re.search(r"/(\d+(?:\.\d+)*)/?$", lic)
            previews = raw.get("previews") if isinstance(raw.get("previews"), dict) else {}
            download = _https(previews.get("preview-hq-mp3"))  # 原檔要 OAuth 登入：先用高品質試聽檔
            seconds = raw.get("duration")
            item = _result(provider, kind, id=raw.get("id"), title=raw.get("name") or "未命名",
                           author=raw.get("username") or "", license=code, version=m.group(1) if m else "",
                           page=_https(raw.get("url")), download=download, preview=download,
                           ext=_ext_from(download, "mp3"),
                           seconds=float(seconds) if isinstance(seconds, (int, float)) and seconds > 0 else None,
                           tags=_tags(t for t in raw.get("tags") or [] if isinstance(t, str)), source="")
            if _usable(item):
                out.append(item)
        total = data.get("count") if isinstance(data.get("count"), int) else len(out)
        return out, total, max(1, -(-total // PAGE_SIZE)) if total else 0
    if provider == "pixabay":
        for raw in data.get("hits") or []:
            if not isinstance(raw, dict):
                continue
            tags = [t.strip() for t in str(raw.get("tags") or "").split(",")]
            title = ", ".join(t for t in tags[:3] if t) or f"Pixabay {raw.get('id', '')}"
            if kind == "video":
                videos = raw.get("videos") if isinstance(raw.get("videos"), dict) else {}
                pick = next((videos[k] for k in ("medium", "small", "large", "tiny")
                             if isinstance(videos.get(k), dict) and _https(videos[k].get("url"))), {})
                download = _https(pick.get("url"))
                seconds = raw.get("duration")
                item = _result(provider, kind, id=raw.get("id"), title=title, author=raw.get("user") or "",
                               license="pixabay", page=_https(raw.get("pageURL")), download=download,
                               thumb=_https(pick.get("thumbnail")), ext=_ext_from(download, "mp4"),
                               seconds=float(seconds) if isinstance(seconds, (int, float)) and seconds > 0 else None,
                               width=pick.get("width"), height=pick.get("height"), tags=_tags(tags))
            else:
                download = _https(raw.get("largeImageURL")) or _https(raw.get("webformatURL"))
                item = _result(provider, kind, id=raw.get("id"), title=title, author=raw.get("user") or "",
                               license="pixabay", page=_https(raw.get("pageURL")), download=download,
                               thumb=_https(raw.get("previewURL")), ext=_ext_from(download, "jpg"),
                               width=raw.get("imageWidth"), height=raw.get("imageHeight"), tags=_tags(tags))
            if _usable(item):
                out.append(item)
        total = data.get("totalHits") if isinstance(data.get("totalHits"), int) else len(out)
        return out, total, max(1, -(-total // PAGE_SIZE)) if total else 0
    return [], 0, 0


def _tags(tags, limit=12):
    seen, out = set(), []
    for tag in tags:
        tag = str(tag).strip()
        if tag and tag.lower() not in seen:
            seen.add(tag.lower())
            out.append(tag)
        if len(out) >= limit:
            break
    return out


def _usable(item):
    """有 https 下載網址、副檔名對得上種類（mp3 是聲音、jpg 是圖片…）。"""
    if not _https(item.get("download")) or not item.get("ext"):
        return False
    return mediabin.kind_of("x." + item["ext"]) == item["media"]


def search(provider, query, kind, fetch, page=1, options=(), key=""):
    """送出查詢、整理結果。回傳 (結果, 總共幾筆, 總共幾頁)；連不上或回應壞掉丟 OSError／ValueError（寫明原因）。"""
    url, headers = search_request(provider, query, kind, page, options, key)
    try:
        body = fetch(url, headers)
    except OSError as exc:
        if getattr(exc, "code", None) not in RETRY_CODES:
            raise
        body = fetch(url, headers)  # 網站忙（502／503／504）再試一次
    try:
        data = json.loads(body.decode("utf-8") if isinstance(body, bytes) else body)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError(f"{PROVIDER_NAMES[provider]} 的回應讀不懂") from exc
    return parse_results(provider, kind, data, options)


def describe(item):
    """結果的說明（給清單的提示與下面的說明欄）：名稱、作者、長度或尺寸、授權與限制、出處。"""
    lines = [item["title"]]
    if item["author"]:
        lines.append(f"作者：{item['author']}")
    if item.get("seconds"):
        s = int(round(item["seconds"]))
        lines.append(f"長度：{s // 60}:{s % 60:02d}")
    elif item.get("width") and item.get("height"):
        lines.append(f"尺寸：{item['width']}×{item['height']}")
    lines.append(f"授權：{license_label(item['license'], item['version'])}——{license_limits(item['license'])}")
    via = PROVIDER_NAMES.get(item["provider"], item["provider"])
    if item.get("source") and item["source"].lower() != item["provider"]:
        via += f"（來自 {item['source']}）"
    lines.append(f"來源：{via}")
    if item["page"]:
        lines.append(f"出處：{item['page']}")
    return "\n".join(lines)


# ---- 下載 ----------------------------------------------------------------------------------------------

def file_name(item):
    """存檔的檔名：標題（去掉不能當檔名的字）＋副檔名；標題空的用 id。"""
    stem = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", item.get("title") or "").strip(" .")[:60].strip()
    stem = stem or (str(item.get("id") or "素材")[:12])
    return f"{stem}.{item['ext']}"


def download(item, folder, fetch):
    """
    下載到 folder（同名加編號），回傳存好的完整路徑。不是 https、副檔名不對、太大、是空的：丟 ValueError；
    寫檔失敗丟 OSError。先寫 .part 暫存檔，完整才改名（半途失敗不留半個檔）。
    """
    if not _usable(item):
        raise ValueError("這個素材沒有可以下載的檔案")
    body = fetch(item["download"], {})
    if not body:
        raise ValueError("下載到的是空的")
    if len(body) > MAX_BYTES:
        raise ValueError(f"檔案太大（超過 {MAX_BYTES // (1024 * 1024)} MB），沒存")
    os.makedirs(folder, exist_ok=True)
    name = assetlib._free_name(folder, file_name(item))
    final = os.path.join(folder, name)
    part = final + ".part"
    try:
        with open(part, "wb") as fp:
            fp.write(body)
        os.replace(part, final)
    except OSError:
        if os.path.exists(part):
            os.remove(part)
        raise
    return final


def meta_of(item):
    """存進素材資料的欄位：來源、作者、授權（顯示名稱＋版本）、出處網址、名稱、標籤。"""
    via = PROVIDER_NAMES.get(item["provider"], item["provider"])
    if item.get("source") and item["source"].lower() != item["provider"]:
        via += f"／{item['source']}"
    return {"source": via, "author": item.get("author", ""),
            "license": license_label(item["license"], item.get("version", "")),
            "url": item.get("page") or item.get("download", ""), "name": item.get("title", ""),
            "tags": list(item.get("tags", ())) + [via.split("／")[0]]}


def add_to_library(root, items, path, item, today, info_of=None):
    """
    下載好的檔案收進全域素材庫：照 assetlib.import_files 的規則複製（去重、同名加編號），分類照搜尋的種類，
    來源、作者、授權、出處填好。回傳 (新的清單, 加了的那一筆或 None, 略過的原因或 "")。
    """
    out, added, skipped = assetlib.import_files(root, items, [path], today, info_of=info_of,
                                                source=meta_of(item)["source"])
    if not added:
        return out, None, (skipped[0][1] if skipped else "沒有加進去")
    meta = meta_of(item)
    new = added[0]
    category = LIBRARY_CATEGORY.get(item["kind"])
    if category and category != new["category"]:
        old_full = assetlib.path_of(root, new)
        folder = os.path.join(root, assetlib.category_name(category))
        try:
            os.makedirs(folder, exist_ok=True)
            name = assetlib._free_name(folder, os.path.basename(old_full))
            os.replace(old_full, os.path.join(folder, name))
            new["file"] = os.path.join(assetlib.category_name(category), name)
            new["category"] = category
        except OSError:
            pass  # 搬不動就留在猜的分類
    for key in ("author", "license", "url"):
        new[key] = meta[key]
    if meta["name"]:
        new["name"] = meta["name"]
    new["tags"] = assetlib._clean_tags(list(new["tags"]) + meta["tags"])
    out = [dict(new) if entry["id"] == new["id"] else entry for entry in out]
    return out, dict(new), ""


# ---- 專案下載的紀錄（下載到這個專案的素材，授權記在資料夾的 credits.json） -----------------------------

RECORD_NAME = "credits.json"


def load_records(folder):
    """讀下載資料夾的紀錄：{檔名: 素材資料}；沒有或壞掉回傳 {}。"""
    try:
        with open(os.path.join(folder, RECORD_NAME), encoding="utf-8") as fp:
            data = json.load(fp)
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, dict)} \
        if isinstance(data, dict) else {}


def save_record(folder, path, item):
    """記下這個下載的檔案的素材資料（來源、作者、授權、出處）。"""
    records = load_records(folder)
    meta = meta_of(item)
    try:
        meta["fingerprint"] = assetlib.fingerprint(path)  # 檔案搬家、改名後（E-13a1c 收素材）還認得出來
    except OSError:
        pass
    records[os.path.basename(path)] = meta
    tmp = os.path.join(folder, RECORD_NAME + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fp:
        json.dump(records, fp, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(folder, RECORD_NAME))
    return records


# ---- 出處 ----------------------------------------------------------------------------------------------

def needs_credit(meta):
    """這份素材資料（素材庫的一筆或下載紀錄）要不要附出處。"""
    code, _v = parse_label(meta.get("license", ""))
    return code in NEEDS_CREDIT


def credit_line(meta):
    """一行出處：「名稱」作者：X｜授權：CC BY 4.0（條款網址）｜出處：網址。"""
    code, version = parse_label(meta.get("license", ""))
    name = meta.get("name") or "未命名"
    parts = [f"「{name}」"]
    if meta.get("author"):
        parts.append(f"作者：{meta['author']}")
    terms = license_url(code, version)
    parts.append(f"授權：{meta.get('license', '')}" + (f"（{terms}）" if terms else ""))
    if meta.get("url"):
        parts.append(f"出處：{meta['url']}")
    if meta.get("source"):
        parts.append(f"經由：{meta['source']}")
    return "｜".join(parts)


def credits_for(paths, library_root, library_items, record_folders=(), fingerprint=assetlib.fingerprint):
    """
    專案用到的檔案裡，哪些有授權資料（E-13a3c）：回傳 [(路徑, 素材資料)]，同一個檔只列一次、照 paths 的順序。
    先照路徑對：全域素材庫裡的那一份、或同資料夾 credits.json 記的那個檔名；對不到再照內容指紋對（收進專案資料夾、
    改了名的也認得）。素材資料是 {"name", "author", "license", "url", "source"}；沒有授權資料的不列。
    """
    def norm(path):
        return os.path.normcase(os.path.realpath(path))

    by_path, prints = {}, []
    for item in library_items or ():
        meta = {k: item.get(k, "") for k in ("name", "author", "license", "url", "source")}
        if not meta["license"]:
            continue
        full = assetlib.path_of(library_root, item)
        by_path[norm(full)] = meta
        prints.append((full, None, meta))
    folders = {os.path.abspath(f) for f in record_folders if f}
    folders |= {os.path.dirname(os.path.abspath(p)) for p in paths if p}
    for folder in sorted(folders):
        for name, rec in load_records(folder).items():
            meta = {k: str(rec.get(k, "") or "") for k in ("name", "author", "license", "url", "source")}
            if not meta["license"]:
                continue
            by_path.setdefault(norm(os.path.join(folder, name)), meta)
            prints.append((os.path.join(folder, name), rec.get("fingerprint") or None, meta))
    known_prints = None
    out, seen = [], set()
    for path in paths:
        if not path:
            continue
        key = norm(path)
        if key in seen:
            continue
        seen.add(key)
        meta = by_path.get(key)
        if meta is None and os.path.isfile(path):
            if known_prints is None:  # 對不到路徑才算指紋（全域素材庫的檔逐一讀頭尾）
                known_prints = {}
                for full, mark, m in prints:
                    try:
                        known_prints.setdefault(mark or fingerprint(full), m)
                    except OSError:
                        continue
            try:
                meta = known_prints.get(fingerprint(path))
            except OSError:
                meta = None
        if meta is not None:
            out.append((path, dict(meta)))
    return out


def credits_text(metas):
    """要附出處的素材整理成一段「素材出處」文字（同一個出處只列一次）；都不用附回傳 ""。"""
    lines, seen = [], set()
    for meta in metas:
        if not needs_credit(meta):
            continue
        line = credit_line(meta)
        if line not in seen:
            seen.add(line)
            lines.append(line)
    return ("素材出處：\n" + "\n".join(lines)) if lines else ""


# ---- 預設的連線 ----------------------------------------------------------------------------------------

def default_fetch(url, headers, timeout=TIMEOUT, limit=MAX_BYTES):
    """用 urllib 讀網址（照系統的代理與憑證設定；只接受 https；超過 limit 就停）。"""
    if not str(url).lower().startswith("https://"):
        raise ValueError("只接受 https 網址")
    req = urllib.request.Request(url, headers=dict({"User-Agent": "SRT-Subtitle-Generator"}, **(headers or {})))
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 — 上面已經限定 https
        body = resp.read(limit + 1)
    if len(body) > limit:
        raise ValueError(f"檔案太大（超過 {limit // (1024 * 1024)} MB），沒存")
    return body

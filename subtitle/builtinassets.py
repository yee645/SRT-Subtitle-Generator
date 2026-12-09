# -*- coding: utf-8 -*-
"""
內建素材（剪輯器 E-13a2，剪映的「素材」頁）：全域素材庫裡的「內建」分類，第一次打開全域素材庫時在本機現場產生，
全部自製、沒有版權問題（媒體頁素材庫的〔內建〕分頁，跟使用者匯入的全域素材分開放）——純色底、漸層底（橫式 1920×1080、直式 1080×1920）、3-2-1 倒數片、常用圖形
（箭頭、圓圈、框、對話框、底條，透明 PNG）。

這裡只放清單、圖形的幾何（多邊形、橢圓、圓角框，用比例算好）、倒數片的 ffmpeg 指令與登記進索引的規則
（零 GUI 依賴、不 import config）；真的畫圖在 `gui_qt/builtin_assets.py`（QPainter）。
素材的顏色是素材本身的內容（不是介面顏色），所以寫在這裡、不走介面色票。
"""
import copy
import json
import os

VERSION = 1
FOLDER = "內建"           # 全域素材庫資料夾裡的子資料夾，有自己的 index.json（跟使用者匯入的分開）
MARKER = ".builtin.json"   # 內建資料夾裡記「產生過哪一版」
BACKGROUND, COUNTDOWN, GRAPHIC_CATEGORY = "底圖", "倒數", "圖形"  # 分類（assetlib 的自訂分類代號就是名稱）
SOURCE = "內建"
LICENSE = "自製（可自由使用）"
LANDSCAPE = (1920, 1080)
PORTRAIT = (1080, 1920)
GRAPHIC = (800, 800)
BAR = (1600, 240)
COUNTDOWN_SECONDS = 3
COUNTDOWN_FPS = 30

# (代號, 名稱, 顏色)
SOLIDS = (("black", "黑", "#000000"), ("white", "白", "#ffffff"), ("gray", "灰", "#3a3a3c"),
          ("navy", "藏青", "#14213d"), ("teal", "青綠", "#0f766e"), ("rose", "玫瑰", "#be123c"))
# (代號, 名稱, 上方顏色, 下方顏色)
GRADIENTS = (("dusk", "黃昏", "#f97316", "#7c3aed"), ("ocean", "海洋", "#06b6d4", "#1e3a8a"),
             ("forest", "森林", "#84cc16", "#14532d"), ("peach", "蜜桃", "#fecdd3", "#fb7185"),
             ("night", "夜空", "#1e293b", "#020617"), ("mint", "薄荷", "#ecfeff", "#5eead4"))
SHAPES = (("arrow", "箭頭", GRAPHIC), ("circle", "圓圈", GRAPHIC), ("frame", "框", GRAPHIC),
          ("bubble", "對話框", GRAPHIC), ("bar", "底條", BAR))


def catalog():
    """
    全部內建素材的清單（每次呼叫給新的一份）：{"key", "name", "kind", "category", "file", "tags", "draw"}。
    file 是相對內建資料夾的路徑；draw 是怎麼畫（交給介面那邊畫）。
    """
    out = []
    for orient, size, word in (("h", LANDSCAPE, "橫式"), ("v", PORTRAIT, "直式")):
        for code, name, color in SOLIDS:
            out.append({"key": f"solid-{code}-{orient}", "name": f"純色底 {name}（{word}）", "kind": "image", "category": BACKGROUND,
                        "file": f"純色底_{name}_{word}.png", "tags": ["底圖", "純色", name, word],
                        "draw": {"type": "solid", "size": size, "colors": [color]}})
        for code, name, top, bottom in GRADIENTS:
            out.append({"key": f"gradient-{code}-{orient}", "name": f"漸層底 {name}（{word}）", "kind": "image", "category": BACKGROUND,
                        "file": f"漸層底_{name}_{word}.png", "tags": ["底圖", "漸層", name, word],
                        "draw": {"type": "gradient", "size": size, "colors": [top, bottom]}})
    out.append({"key": "countdown-321", "name": "3-2-1 倒數", "kind": "video", "category": COUNTDOWN,
                "file": "倒數_321.mp4",
                "tags": ["倒數", "片頭", "橫式"],
                "draw": {"type": "countdown", "size": LANDSCAPE, "seconds": COUNTDOWN_SECONDS,
                         "colors": ["#111111", "#ffffff"]}})
    for code, name, size in SHAPES:
        out.append({"key": f"shape-{code}", "name": f"圖形 {name}", "kind": "image", "category": GRAPHIC_CATEGORY,
                    "file": f"圖形_{name}.png",
                    "tags": ["圖形", name, "透明"],
                    "draw": {"type": "shape", "shape": code, "size": size, "colors": ["#ffffff", "#111111"]}})
    return copy.deepcopy(out)


# ---- 圖形的幾何（比例換成像素）-------------------------------------------------------------------------

def shape_parts(shape, width, height):
    """
    一個圖形拆成幾筆：[{"op": "polygon", "points": [(x, y), ...]} | {"op": "ellipse"/"rect", "box": (x, y, w, h),
    "radius": r}]，每筆都帶 "fill"（True＝填滿、False＝只描邊）與 "stroke"（線寬，像素）。
    座標都在畫布裡面、留邊（描邊不會被切掉）。不認得的圖形拋 ValueError。
    """
    w, h = float(width), float(height)
    pad = round(min(w, h) * 0.06)
    line = max(2.0, round(min(w, h) * 0.05))
    if shape == "arrow":  # 往右的箭頭：桿＋三角形箭頭，一個多邊形
        mid, shaft = h / 2, h * 0.14
        head_x = w * 0.58
        points = [(pad, mid - shaft), (head_x, mid - shaft), (head_x, pad + h * 0.12), (w - pad, mid),
                  (head_x, h - pad - h * 0.12), (head_x, mid + shaft), (pad, mid + shaft)]
        return [{"op": "polygon", "points": points, "fill": True, "stroke": line / 3}]
    if shape == "circle":  # 圈重點用：空心的圓
        return [{"op": "ellipse", "box": (pad, pad, w - 2 * pad, h - 2 * pad), "fill": False, "stroke": line}]
    if shape == "frame":  # 空心的圓角框
        return [{"op": "rect", "box": (pad, pad, w - 2 * pad, h - 2 * pad), "radius": round(min(w, h) * 0.08),
                 "fill": False, "stroke": line}]
    if shape == "bubble":  # 對話框：圓角框＋左下角的尖角
        body_h = h * 0.68
        tail = [(w * 0.22, pad + body_h - line), (w * 0.18, h - pad), (w * 0.42, pad + body_h - line)]
        return [{"op": "rect", "box": (pad, pad, w - 2 * pad, body_h), "radius": round(min(w, h) * 0.1),
                 "fill": True, "stroke": line / 3},
                {"op": "polygon", "points": tail, "fill": True, "stroke": line / 3}]
    if shape == "bar":  # 底條（放名字、標題用）：實心圓角長條
        return [{"op": "rect", "box": (pad, pad, w - 2 * pad, h - 2 * pad), "radius": round((h - 2 * pad) / 2),
                 "fill": True, "stroke": line / 3}]
    raise ValueError(f"不認得的圖形：{shape}")


def countdown_numbers(seconds=COUNTDOWN_SECONDS):
    """倒數每一秒顯示的數字：3 秒 → [3, 2, 1]。"""
    return list(range(int(seconds), 0, -1))


def countdown_command(frame_pattern, out_path, seconds=COUNTDOWN_SECONDS, fps=COUNTDOWN_FPS):
    """
    一秒一張的畫格（frame_pattern 是 printf 樣式，例如 /tmp/x/%d.png，從 1 開始）→ 倒數片的 ffmpeg 參數
    （不含開頭的 "ffmpeg"）。H.264、yuv420p，每一秒一張、補成 fps 張（剪輯起來每格都是完整畫面）。
    """
    return ["-v", "error", "-y", "-framerate", "1", "-start_number", "1", "-i", frame_pattern,
            "-vf", f"fps={int(fps)},format=yuv420p", "-t", str(int(seconds)), "-c:v", "libx264",
            "-movflags", "+faststart", out_path]


# ---- 產生過沒有、登記進索引 ---------------------------------------------------------------------------

def built_version(root):
    """素材庫資料夾裡記的版本；沒產生過或讀不出來是 0。"""
    try:
        with open(os.path.join(root, MARKER), "r", encoding="utf-8") as fp:
            data = json.load(fp)
        version = data.get("version") if isinstance(data, dict) else 0
        return version if isinstance(version, int) and not isinstance(version, bool) else 0
    except (OSError, ValueError):
        return 0


def needs_build(root):
    return built_version(root) < VERSION


def mark_built(root, keys):
    """記下產生過這一版（與產生了哪幾個）。"""
    os.makedirs(root, exist_ok=True)
    with open(os.path.join(root, MARKER), "w", encoding="utf-8") as fp:
        json.dump({"version": VERSION, "keys": list(keys)}, fp, ensure_ascii=False)


def item_id(key):
    return f"builtin-{key}"


def register(items, specs, today, seconds_of=None):
    """
    產生好的內建素材（specs：catalog() 的那幾筆）加進索引清單；已經有同一個 id 的不重複加。不改傳進來的清單。
    seconds_of(spec) 回傳影片長度（量不到回傳 None）。回傳 (新的清單, 加了哪些)。
    """
    out = [copy.deepcopy(item) for item in items]
    have = {item["id"] for item in out}
    added = []
    for spec in specs:
        if item_id(spec["key"]) in have:
            continue
        seconds = seconds_of(spec) if (seconds_of and spec["kind"] == "video") else None
        item = {"id": item_id(spec["key"]), "file": spec["file"], "kind": spec["kind"], "category": spec["category"],
                "tags": list(spec["tags"]), "name": spec["name"], "source": SOURCE, "author": "", "license": LICENSE,
                "url": "", "added": today, "seconds": seconds, "star": False, "used": ""}
        out.append(item)
        added.append(item)
        have.add(item["id"])
    return out, added

# -*- coding: utf-8 -*-
"""
剪輯器 E-11f：輸出規格——解析度、幀率、品質、聲音位元率。

阿凱：現在輸出寫死 libx264 CRF 20、聲音 192k、照原片尺寸，上傳前常常還要另外轉一次。這裡給四個選項：

- 解析度：原尺寸／1080p／720p。「1080p」是**短邊** 1080（直的片子是寬 1080），照比例縮、寬高取偶數；
  原片比較小就不放大（放大只會變糊、檔案變大）。
- 幀率：原本／30／60（ffmpeg `fps` 濾鏡）。
- 品質：高（CRF 18）／標準（CRF 20，照現在）／檔案小（CRF 26）。
- 聲音：128k／192k（照現在）／256k。

預設全部照現在：預設值不改任何一個 ffmpeg 參數，舊的輸出結果一模一樣。給 `assemble.render(spec=…)` 用；
剪點輸出在規格不是預設時改走 `assemble.render`（`jumpcut` 是舊檔，不動它的介面）。

只放資料與純計算（零 GUI 依賴、不 import config）；選單在 `gui_qt/player.py`，存在設定的 "qt_output_spec"。
"""

RESOLUTIONS = (("source", "原尺寸", None), ("1080p", "1080p", 1080), ("720p", "720p", 720))
FRAME_RATES = (("source", "原本", None), ("30", "30", 30), ("60", "60", 60))
QUALITIES = (("high", "高", 18), ("standard", "標準", 20), ("small", "檔案小", 26))
AUDIO_RATES = (("128", "128k", "128k"), ("192", "192k", "192k"), ("256", "256k", "256k"))
FIELDS = {"resolution": RESOLUTIONS, "fps": FRAME_RATES, "quality": QUALITIES, "audio": AUDIO_RATES}
FRAME_FPS = {k: v for k, _label, v in FRAME_RATES}  # "30" → 30；"source" → None
DEFAULT = {"resolution": "source", "fps": "source", "quality": "standard", "audio": "192"}


def _value(field, key):
    return next(v for k, _label, v in FIELDS[field] if k == key)


def _label(field, key):
    return next(label for k, label, _v in FIELDS[field] if k == key)


def normalize(spec):
    """整理成四個欄位都合法的 dict：不認得、沒給的用預設（設定檔被改壞也照樣輸出）。"""
    spec = spec if isinstance(spec, dict) else {}
    out = {}
    for field, choices in FIELDS.items():
        key = str(spec.get(field, DEFAULT[field]))
        out[field] = key if any(k == key for k, _l, _v in choices) else DEFAULT[field]
    return out


def is_default(spec):
    return normalize(spec) == DEFAULT


def video_filter(spec):
    """畫面要多套的濾鏡（沒有就空字串）：縮放（短邊、不放大、取偶數）＋幀率。"""
    spec = normalize(spec)
    parts = []
    short = _value("resolution", spec["resolution"])
    if short:
        # 橫的（寬 >= 高）：高＝min(原高, 目標)，寬照比例取偶數；直的反過來。引號保護運算式裡的逗號
        parts.append(f"scale=w='if(gte(iw,ih),-2,2*trunc(min(iw,{short})/2))'"
                     f":h='if(gte(iw,ih),2*trunc(min(ih,{short})/2),-2)':flags=lanczos")
    fps = _value("fps", spec["fps"])
    if fps:
        parts.append(f"fps={fps}")
    return ",".join(parts)


def video_args(spec):
    """畫面的編碼參數（預設＝現在的 libx264 medium CRF 20）。"""
    return ["-c:v", "libx264", "-preset", "medium", "-crf", str(_value("quality", normalize(spec)["quality"]))]


def audio_args(spec):
    """聲音的編碼參數（預設＝現在的 AAC 192k）。"""
    return ["-c:a", "aac", "-b:a", _value("audio", normalize(spec)["audio"])]


def output_size(width, height, spec):
    """照規格算輸出尺寸（給說明文字與測試用）：(寬, 高)；不知道原尺寸回傳 None。"""
    if not width or not height:
        return None
    short = _value("resolution", normalize(spec)["resolution"])
    width, height = int(width), int(height)
    if not short:
        return width, height

    def even(x):
        return int(x) // 2 * 2

    if width >= height:
        h = even(min(height, short))
        return max(2, int(round(width * h / height / 2)) * 2), h
    w = even(min(width, short))
    return w, max(2, int(round(height * w / width / 2)) * 2)


def summary(spec):
    """一行講現在的規格：「1080p、30 格／秒、品質高、聲音 256k」；預設回傳「照原片（品質標準、聲音 192k）」。"""
    spec = normalize(spec)
    if spec == DEFAULT:
        return "照原片（品質標準、聲音 192k）"
    size = _label("resolution", spec["resolution"])
    fps = "原本的幀率" if spec["fps"] == "source" else f"{_label('fps', spec['fps'])} 格／秒"
    return f"{size}、{fps}、品質{_label('quality', spec['quality'])}、聲音 {_label('audio', spec['audio'])}"

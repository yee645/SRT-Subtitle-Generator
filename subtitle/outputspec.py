# -*- coding: utf-8 -*-
"""
剪輯器 E-11f：輸出規格——解析度、幀率、品質、聲音位元率。E-22a：進階匯出設定（參考 Adobe Premiere Pro 的匯出設定）。

阿凱：現在輸出寫死 libx264 CRF 20、聲音 192k、照原片尺寸，上傳前常常還要另外轉一次。這裡給四個選項：

- 解析度：原尺寸／2160p／1440p／1080p／720p／480p／自訂寬高。「1080p」是**短邊** 1080（直的片子是寬 1080），
  照比例縮、寬高取偶數；原片比較小就不放大（放大只會變糊、檔案變大）。自訂寬高照比例縮進去、不足的補黑邊
  （同 Premiere「縮放以符合」）。
- 幀率：原本／23.976／24／25／29.97／30／50／59.94／60（ffmpeg `fps` 濾鏡）。
- 品質：高／標準（照現在）／檔案小，對應各編碼器的 CRF（H.264 為 18／20／26）。
- 聲音：96k～320k（192k 照現在）。

E-22a 的進階欄位（`ADVANCED`，Premiere 匯出設定的「格式」「視訊」「音訊」三塊）：

- 檔案類型（容器）：MP4／MOV／MKV／WebM，或只輸出聲音（M4A／MP3／WAV／FLAC）。
- 視訊：編碼器（H.264／H.265／AV1／VP9／ProRes）、位元率編碼（固定品質 CRF／變動位元率 VBR／固定位元率 CBR）、
  目標與最高位元率、編碼速度（preset）、設定檔（profile）、層級（level）、色彩位元深度、ProRes 種類、關鍵影格間隔。
- 音訊：編碼器（AAC／MP3／Opus／AC-3／PCM／FLAC）、採樣率、聲道、位元深度（PCM／FLAC）。時間軸的混音固定是
  48 kHz 立體聲（`assemble.SAMPLE_RATE`），所以採樣率與聲道的「預設」就是 48 kHz、立體聲。

容器與編碼器要搭得起來（例如 WebM 只收 VP9／AV1 與 Opus）：`normalize` 會把搭不起來的換成這個容器的第一個選項，
採樣率、聲道超出編碼器能收的範圍也換成能收的（Opus 只收 48 kHz、MP3 最多兩聲道）。

預設全部照現在：預設值不改任何一個 ffmpeg 參數，舊的輸出結果一模一樣。`normalize` 回傳的 dict 一定有四個基本欄位，
進階欄位**只有跟預設不同才放進去**——舊設定檔、`exportpurpose` 的比對、`is_default` 都不受影響。
給 `assemble.render(spec=…)` 用；剪點輸出在規格不是預設時改走 `assemble.render`（`jumpcut` 是舊檔，不動它的介面）。

只放資料與純計算（零 GUI 依賴、不 import config）；四個基本選單在 `gui_qt/player.py`、進階設定視窗在
`gui_qt/export_settings.py`，存在設定的 "qt_output_spec"。
"""

import os

RESOLUTIONS = (("source", "原尺寸", None), ("2160p", "2160p（4K）", 2160), ("1440p", "1440p", 1440),
               ("1080p", "1080p", 1080), ("720p", "720p", 720), ("480p", "480p", 480),
               ("custom", "自訂寬高", None))
FRAME_RATES = (("source", "原本", None), ("23.976", "23.976", 24000 / 1001), ("24", "24", 24), ("25", "25", 25),
               ("29.97", "29.97", 30000 / 1001), ("30", "30", 30), ("50", "50", 50),
               ("59.94", "59.94", 60000 / 1001), ("60", "60", 60))
QUALITIES = (("high", "高", 18), ("standard", "標準", 20), ("small", "檔案小", 26))
AUDIO_RATES = (("96", "96k", "96k"), ("128", "128k", "128k"), ("160", "160k", "160k"), ("192", "192k", "192k"),
               ("256", "256k", "256k"), ("320", "320k", "320k"))
FIELDS = {"resolution": RESOLUTIONS, "fps": FRAME_RATES, "quality": QUALITIES, "audio": AUDIO_RATES}
FRAME_FPS = {k: v for k, _label, v in FRAME_RATES}  # "30" → 30；"source" → None
FPS_EXPR = {"23.976": "24000/1001", "29.97": "30000/1001", "59.94": "60000/1001"}  # 其他照代碼
DEFAULT = {"resolution": "source", "fps": "source", "quality": "standard", "audio": "192"}

# ---------- E-22a：檔案類型（容器） ----------
# (代碼, 選單文字, 副檔名, 收的視訊編碼器, 收的音訊編碼器)；視訊是空的＝只輸出聲音
CONTAINERS = (
    ("mp4", "MP4（最通用）", ".mp4", ("h264", "h265", "av1"), ("aac", "mp3", "ac3", "opus")),
    ("mov", "QuickTime（MOV）", ".mov", ("h264", "h265", "prores"), ("aac", "pcm", "ac3")),
    ("mkv", "Matroska（MKV）", ".mkv", ("h264", "h265", "av1", "vp9"), ("aac", "opus", "mp3", "ac3", "flac", "pcm")),
    ("webm", "WebM（網頁用）", ".webm", ("vp9", "av1"), ("opus",)),
    ("m4a", "只有聲音：AAC（M4A）", ".m4a", (), ("aac",)),
    ("mp3", "只有聲音：MP3", ".mp3", (), ("mp3",)),
    ("wav", "只有聲音：WAV（未壓縮）", ".wav", (), ("pcm",)),
    ("flac", "只有聲音：FLAC（無損壓縮）", ".flac", (), ("flac",)),
)
# (代碼, 選單文字, ffmpeg 編碼器, CRF（高／標準／檔案小）；ProRes 不用 CRF)
VIDEO_CODECS = (
    ("h264", "H.264（AVC）", "libx264", (18, 20, 26)),
    ("h265", "H.265（HEVC）", "libx265", (20, 23, 28)),
    ("av1", "AV1", "libsvtav1", (24, 32, 40)),
    ("vp9", "VP9", "libvpx-vp9", (24, 31, 37)),
    ("prores", "Apple ProRes", "prores_ks", None),
)
RATE_MODES = (("crf", "固定品質（CRF）"), ("vbr", "變動位元率（VBR）"), ("cbr", "固定位元率（CBR）"))
# x264／x265 的 preset；AV1（SVT-AV1 的 preset 數字）、VP9（cpu-used）照同一個順序對過去
SPEEDS = (("ultrafast", "ultrafast（最快）", 12, 8), ("superfast", "superfast", 11, 7), ("veryfast", "veryfast", 10, 6),
          ("faster", "faster", 9, 5), ("fast", "fast", 8, 4), ("medium", "medium（照現在）", 7, 3),
          ("slow", "slow", 5, 2), ("slower", "slower", 4, 1), ("veryslow", "veryslow（最慢、檔案最小）", 2, 0))
H264_PROFILES = (("auto", "自動"), ("baseline", "Baseline"), ("main", "Main"), ("high", "High"))
LEVELS = (("auto", "自動"), ("3.1", "3.1"), ("4.0", "4.0"), ("4.1", "4.1"), ("4.2", "4.2"), ("5.0", "5.0"),
          ("5.1", "5.1"), ("5.2", "5.2"))
BIT_DEPTHS = (("8", "8 位元"), ("10", "10 位元（HDR、漸層較不易斷層）"))
PRORES_PROFILES = (("proxy", "ProRes 422 Proxy", 0), ("lt", "ProRes 422 LT", 1), ("standard", "ProRes 422", 2),
                   ("hq", "ProRes 422 HQ", 3), ("4444", "ProRes 4444", 4))
KEYFRAME_INTERVALS = (("auto", "自動"), ("1", "每 1 秒"), ("2", "每 2 秒"), ("5", "每 5 秒"), ("10", "每 10 秒"))
# (代碼, 選單文字, ffmpeg 編碼器, 無損, 收的採樣率（None＝都收）, 最多聲道)
AUDIO_CODECS = (
    ("aac", "AAC", "aac", False, None, 6),
    ("mp3", "MP3", "libmp3lame", False, (22050, 32000, 44100, 48000), 2),
    ("opus", "Opus", "libopus", False, (48000,), 2),
    ("ac3", "Dolby Digital（AC-3）", "ac3", False, (32000, 44100, 48000), 6),
    ("pcm", "PCM（未壓縮）", None, True, None, 6),
    ("flac", "FLAC（無損壓縮）", "flac", True, None, 6),
)
SAMPLE_RATES = (("source", "預設（48 kHz）"), ("22050", "22.05 kHz"), ("32000", "32 kHz"), ("44100", "44.1 kHz"),
                ("48000", "48 kHz"), ("88200", "88.2 kHz"), ("96000", "96 kHz"))
CHANNELS = (("source", "預設（立體聲）"), ("1", "單聲道"), ("2", "立體聲"), ("6", "5.1 聲道"))
AUDIO_BITS = (("16", "16 位元"), ("24", "24 位元"))

ADVANCED_CHOICES = {
    "container": tuple(c[:2] for c in CONTAINERS), "vcodec": tuple(c[:2] for c in VIDEO_CODECS),
    "rate": RATE_MODES, "speed": tuple(s[:2] for s in SPEEDS), "profile": H264_PROFILES, "level": LEVELS,
    "bitdepth": BIT_DEPTHS, "prores": tuple(p[:2] for p in PRORES_PROFILES), "keyint": KEYFRAME_INTERVALS,
    "acodec": tuple(c[:2] for c in AUDIO_CODECS), "samplerate": SAMPLE_RATES, "channels": CHANNELS,
    "abits": AUDIO_BITS,
}
# 數字欄位：(預設, 最小, 最大)。位元率單位 Mbps；自訂寬高單位像素（取偶數）
NUMBERS = {"vbitrate": (10.0, 0.1, 800.0), "vmaxrate": (16.0, 0.1, 800.0),
           "width": (1920, 16, 8192), "height": (1080, 16, 8192)}
ADVANCED_DEFAULT = {"container": "mp4", "vcodec": "h264", "rate": "crf", "speed": "medium", "profile": "auto",
                    "level": "auto", "bitdepth": "8", "prores": "hq", "keyint": "auto", "acodec": "aac",
                    "samplerate": "source", "channels": "source", "abits": "16",
                    **{k: v[0] for k, v in NUMBERS.items()}}
ADVANCED = tuple(ADVANCED_DEFAULT)


def _value(field, key):
    return next(v for k, _label, v in FIELDS[field] if k == key)


def _label(field, key):
    return next(label for k, label, _v in FIELDS[field] if k == key)


def _row(table, key):
    return next(row for row in table if row[0] == key)


def choice_label(field, key):
    """任何一個選單欄位（基本或進階）的選項文字。"""
    table = FIELDS.get(field) or ADVANCED_CHOICES[field]
    return next(row[1] for row in table if row[0] == key)


def _number(field, raw):
    default, low, high = NUMBERS[field]
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return default
    if value != value:  # NaN
        return default
    value = min(max(value, low), high)
    if isinstance(default, int):
        return int(value) // 2 * 2  # 寬高取偶數
    return round(value, 2)


def _pick(raw, table, default):
    key = str(raw) if raw is not None else default
    return key if any(row[0] == key for row in table) else default


def full(spec):
    """整理成**所有**欄位都合法、搭得起來的 dict（給設定視窗與產生參數用）。"""
    spec = spec if isinstance(spec, dict) else {}
    out = {}
    for field, choices in FIELDS.items():
        out[field] = _pick(spec.get(field, DEFAULT[field]), choices, DEFAULT[field])
    for field, choices in ADVANCED_CHOICES.items():
        out[field] = _pick(spec.get(field, ADVANCED_DEFAULT[field]), choices, ADVANCED_DEFAULT[field])
    for field in NUMBERS:
        out[field] = _number(field, spec.get(field, ADVANCED_DEFAULT[field]))
    _key, _label_, _ext, vcodecs, acodecs = _row(CONTAINERS, out["container"])
    if vcodecs and out["vcodec"] not in vcodecs:
        out["vcodec"] = vcodecs[0]
    if not vcodecs:
        out["vcodec"] = ADVANCED_DEFAULT["vcodec"]  # 只有聲音：視訊欄位不用，回到預設（不留在 normalize 裡）
    if out["acodec"] not in acodecs:
        out["acodec"] = acodecs[0]
    if out["vcodec"] == "av1" and out["rate"] == "cbr":
        out["rate"] = "vbr"  # SVT-AV1 沒有真正的固定位元率
    if out["vmaxrate"] < out["vbitrate"]:
        out["vmaxrate"] = out["vbitrate"]
    _a, _l, _enc, _lossless, rates, max_channels = _row(AUDIO_CODECS, out["acodec"])
    if rates and out["samplerate"] != "source" and int(out["samplerate"]) not in rates:
        out["samplerate"] = "48000"  # 每一種都收 48 kHz
    if out["channels"] != "source" and int(out["channels"]) > max_channels:
        out["channels"] = str(max_channels)
    return out


def normalize(spec):
    """
    整理成合法的 dict：不認得、沒給的用預設（設定檔被改壞也照樣輸出）。一定有四個基本欄位；
    進階欄位只有跟預設不同才放進去（預設的規格跟 E-11f 一模一樣）。
    """
    filled = full(spec)
    out = {field: filled[field] for field in FIELDS}
    for field in ADVANCED:
        if filled[field] != ADVANCED_DEFAULT[field]:
            out[field] = filled[field]
    return out


def is_default(spec):
    return normalize(spec) == DEFAULT


def has_video(spec):
    """這個規格有沒有畫面（只輸出聲音的檔案類型沒有）。"""
    return bool(_row(CONTAINERS, full(spec)["container"])[3])


def extension(spec):
    """這個規格的副檔名（含點），預設 .mp4。"""
    return _row(CONTAINERS, full(spec)["container"])[2]


def with_extension(path, spec):
    """把路徑的副檔名換成這個規格的（「a_剪輯.mov」選了 MKV → 「a_剪輯.mkv」）。"""
    return os.path.splitext(path)[0] + extension(spec)


def file_filter(spec):
    """存檔視窗的檔案類型篩選字串。"""
    ext = extension(spec)
    kind = "影片" if has_video(spec) else "聲音"
    return f"{ext[1:].upper()} {kind} (*{ext});;所有檔案 (*)"


def video_codecs(container):
    """這個容器收的視訊編碼器 [(代碼, 文字)]，照容器列的順序（第一個是換容器時的預設）；只有聲音的回傳空的。"""
    allowed = _row(CONTAINERS, _pick(container, CONTAINERS, "mp4"))[3]
    return [(k, _row(VIDEO_CODECS, k)[1]) for k in allowed]


def audio_codecs(container):
    """這個容器收的音訊編碼器 [(代碼, 文字)]，照容器列的順序。"""
    allowed = _row(CONTAINERS, _pick(container, CONTAINERS, "mp4"))[4]
    return [(k, _row(AUDIO_CODECS, k)[1]) for k in allowed]


def is_lossless_audio(spec):
    return _row(AUDIO_CODECS, full(spec)["acodec"])[3]


def _mbps(value):
    return f"{value:g}M"


def video_filter(spec):
    """畫面要多套的濾鏡（沒有就空字串）：縮放（短邊、不放大、取偶數；或自訂寬高補黑邊）＋幀率。"""
    spec = full(spec)
    parts = []
    if spec["resolution"] == "custom":
        w, h = spec["width"], spec["height"]
        parts.append(f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,"
                     f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1")
    else:
        short = _value("resolution", spec["resolution"])
        if short:
            # 橫的（寬 >= 高）：高＝min(原高, 目標)，寬照比例取偶數；直的反過來。引號保護運算式裡的逗號
            parts.append(f"scale=w='if(gte(iw,ih),-2,2*trunc(min(iw,{short})/2))'"
                         f":h='if(gte(iw,ih),2*trunc(min(ih,{short})/2),-2)':flags=lanczos")
    if spec["fps"] != "source":
        parts.append(f"fps={FPS_EXPR.get(spec['fps'], spec['fps'])}")
    return ",".join(parts)


def _rate_args(spec, codec):
    if spec["rate"] == "crf":
        crf = codec[3][[k for k, _l, _v in QUALITIES].index(spec["quality"])]
        args = ["-crf", str(crf)]
        return args + ["-b:v", "0"] if spec["vcodec"] == "vp9" else args  # VP9 要 -b:v 0 才是純 CRF
    target = _mbps(spec["vbitrate"])
    if spec["rate"] == "cbr":
        return ["-b:v", target, "-minrate", target, "-maxrate", target, "-bufsize", target]
    if spec["vcodec"] == "av1":
        return ["-b:v", target]  # SVT-AV1 的 VBR 不收最高位元率
    return ["-b:v", target, "-maxrate", _mbps(spec["vmaxrate"]), "-bufsize", _mbps(spec["vmaxrate"] * 2)]


def _speed_args(spec):
    _k, _l, svt, cpu = _row(SPEEDS, spec["speed"])
    if spec["vcodec"] == "av1":
        return ["-preset", str(svt)]
    if spec["vcodec"] == "vp9":
        return ["-deadline", "good", "-cpu-used", str(cpu), "-row-mt", "1"]
    return ["-preset", spec["speed"]]


def video_args(spec):
    """畫面的編碼參數（預設＝現在的 libx264 medium CRF 20）；只有聲音回傳空的。"""
    spec = full(spec)
    if not has_video(spec):
        return []
    codec = _row(VIDEO_CODECS, spec["vcodec"])
    args = ["-c:v", codec[2]]
    if spec["vcodec"] == "prores":
        args += ["-profile:v", str(_row(PRORES_PROFILES, spec["prores"])[2]), "-vendor", "apl0"]
    else:
        args += _speed_args(spec) + _rate_args(spec, codec)
    if spec["vcodec"] == "h264":
        if spec["profile"] != "auto":
            args += ["-profile:v", spec["profile"]]
        if spec["level"] != "auto":
            args += ["-level:v", spec["level"]]
    if spec["vcodec"] == "h265":
        if spec["bitdepth"] == "10":
            args += ["-profile:v", "main10"]
        if spec["level"] != "auto":
            args += ["-x265-params", f"level-idc={spec['level']}"]
        if spec["container"] in ("mp4", "mov"):
            args += ["-tag:v", "hvc1"]  # Apple 的播放器要這個標記才認得 HEVC
    if spec["keyint"] != "auto" and spec["vcodec"] != "prores":  # ProRes 每一格都是關鍵影格
        args += ["-force_key_frames", f"expr:gte(t,n_forced*{spec['keyint']})"]
    return args


def pix_fmt(spec):
    """畫面的像素格式（預設 yuv420p）；只有聲音回傳 None。"""
    spec = full(spec)
    if not has_video(spec):
        return None
    if spec["vcodec"] == "prores":
        return "yuv444p10le" if spec["prores"] == "4444" else "yuv422p10le"
    if spec["vcodec"] in ("h265", "av1", "vp9") and spec["bitdepth"] == "10":
        return "yuv420p10le"
    return "yuv420p"


def audio_args(spec):
    """聲音的編碼參數（預設＝現在的 AAC 192k）：編碼器、採樣率、聲道、位元深度，位元率放最後。"""
    spec = full(spec)
    key, _label, encoder, lossless, _rates, _max = _row(AUDIO_CODECS, spec["acodec"])
    if key == "pcm":
        encoder = "pcm_s24le" if spec["abits"] == "24" else "pcm_s16le"
    args = ["-c:a", encoder]
    if spec["samplerate"] != "source":
        args += ["-ar", spec["samplerate"]]
    if spec["channels"] != "source":
        args += ["-ac", spec["channels"]]
    if key == "flac":
        args += ["-sample_fmt", "s32", "-bits_per_raw_sample", "24"] if spec["abits"] == "24" \
            else ["-sample_fmt", "s16"]
    if not lossless:
        args += ["-b:a", _value("audio", spec["audio"])]
    return args


def encoders(spec):
    """這個規格要用到的 ffmpeg 編碼器名稱（給輸出前檢查用）。"""
    spec = full(spec)
    video = video_args(spec)
    return ([video[1]] if video else []) + [audio_args(spec)[1]]


def missing_encoders(spec, available):
    """available（ffmpeg 有的編碼器名稱集合）裡沒有的 → 回傳缺的那幾個的選單文字；available 是 None 不檢查。"""
    if available is None:
        return []
    labels = {row[2]: row[1] for row in VIDEO_CODECS}
    labels.update({row[2]: row[1] for row in AUDIO_CODECS if row[2]})
    labels.update({"pcm_s16le": "PCM", "pcm_s24le": "PCM"})
    return [labels.get(name, name) for name in encoders(spec) if name not in available]


def output_size(width, height, spec):
    """照規格算輸出尺寸（給說明文字與測試用）：(寬, 高)；不知道原尺寸回傳 None。"""
    spec = full(spec)
    if spec["resolution"] == "custom":
        return spec["width"], spec["height"]
    if not width or not height:
        return None
    short = _value("resolution", spec["resolution"])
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


def estimate_bytes(spec, seconds, source_rate=48000, source_channels=2):
    """
    預估檔案大小（位元組）：位元率固定得出來的才算（VBR／CBR 的畫面、有損或 PCM 的聲音）；
    固定品質（CRF）、ProRes、FLAC 要看內容，回傳 None。
    """
    spec = full(spec)
    if not seconds or seconds <= 0:
        return None
    bits = 0.0
    if has_video(spec):
        if spec["vcodec"] == "prores" or spec["rate"] == "crf":
            return None
        bits += spec["vbitrate"] * 1_000_000
    key, _l, _e, lossless, _r, _m = _row(AUDIO_CODECS, spec["acodec"])
    if key == "flac":
        return None
    if lossless:
        rate = source_rate if spec["samplerate"] == "source" else int(spec["samplerate"])
        channels = source_channels if spec["channels"] == "source" else int(spec["channels"])
        bits += rate * channels * int(spec["abits"])
    else:
        bits += int(spec["audio"]) * 1000
    return int(bits * seconds / 8)


def _video_summary(spec):
    parts = []
    if spec["resolution"] == "custom":
        parts.append(f"{spec['width']}×{spec['height']}")
    else:
        parts.append(_label("resolution", spec["resolution"]))
    parts.append("原本的幀率" if spec["fps"] == "source" else f"{_label('fps', spec['fps'])} 格／秒")
    if spec["vcodec"] == "prores":
        parts.append(choice_label("prores", spec["prores"]))
    elif spec["rate"] == "crf":
        parts.append(f"品質{_label('quality', spec['quality'])}")
    elif spec["rate"] == "vbr":
        parts.append(f"平均 {spec['vbitrate']:g} Mbps")
    else:
        parts.append(f"固定 {spec['vbitrate']:g} Mbps")
    return parts


def _audio_summary(spec, plain):
    if plain:  # 預設的 AAC、照原片採樣率與聲道：照 E-11f 的寫法
        return f"聲音 {_label('audio', spec['audio'])}"
    text = f"聲音 {choice_label('acodec', spec['acodec']).split('（')[0]}"
    if is_lossless_audio(spec):
        text += f" {spec['abits']} 位元"
    else:
        text += f" {_label('audio', spec['audio'])}"
    if spec["samplerate"] != "source":
        text += f" {choice_label('samplerate', spec['samplerate'])}"
    if spec["channels"] != "source":
        text += f" {choice_label('channels', spec['channels'])}"
    return text


def summary(spec):
    """
    一行講現在的規格：「1080p、30 格／秒、品質高、聲音 256k」；預設回傳「照原片（品質標準、聲音 192k）」。
    進階欄位不是預設時寫在前面：「MOV、Apple ProRes、1080p、原本的幀率、ProRes 422 HQ、聲音 PCM 24 位元」。
    """
    norm = normalize(spec)
    if norm == DEFAULT:
        return "照原片（品質標準、聲音 192k）"
    spec = full(spec)
    audio_plain = (spec["acodec"], spec["samplerate"], spec["channels"]) == ("aac", "source", "source")
    if not has_video(spec):
        return f"{choice_label('container', spec['container'])}、{_audio_summary(spec, False)}"
    parts = []
    if spec["container"] != "mp4" or spec["vcodec"] != "h264":
        parts.append(f"{spec['container'].upper()}、{choice_label('vcodec', spec['vcodec'])}")
    parts += _video_summary(spec)
    parts.append(_audio_summary(spec, audio_plain))
    return "、".join(parts)

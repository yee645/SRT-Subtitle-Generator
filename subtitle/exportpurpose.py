# -*- coding: utf-8 -*-
"""
剪輯器 E-19a：匯出依用途預設。

第三次群體試用評估（2026-12-13）票數最高的一項：匯出視窗只有尺寸、幀率、品質、聲音四個獨立欄位與
SRT／燒錄等勾選，新手看不出「傳 LINE 給手機看」該勾哪些。這裡定義幾種常見用途，每一種對應一組
輸出規格（`subtitle/outputspec.py` 的格式）＋字幕要不要壓進畫面＋要不要另存 SRT。

- `apply(key)`：選了某個用途，回傳要套用的設定。
- `match(spec, burn, srt)`：畫面上目前的設定剛好等於哪一個用途；都不是回傳 CUSTOM（「自訂」）。
  使用者手動改任何一個欄位，選單就跟著變成「自訂」，不會出現選單跟實際設定不一致的情況。

只放資料與純計算（零 GUI 依賴、不 import config）；選單在 `gui_qt/export_purpose.py`。
"""

from subtitle import outputspec

CUSTOM = "custom"
CUSTOM_LABEL = "自訂（照下面的設定）"
CUSTOM_NOTE = "照下面各欄自己選；改任何一欄，這裡就會變成「自訂」。"

# (代碼, 選單文字, 白話說明, 輸出規格, 字幕壓進畫面, 另存 SRT)
PURPOSES = (
    ("youtube", "上傳 YouTube 等影音平台",
     "1080p、標準品質；字幕另存成 SRT 上傳到平台，觀眾可以自己開關字幕。",
     {"resolution": "1080p", "fps": "source", "quality": "standard", "audio": "192"}, False, True),
    ("social", "社群短影音（IG、TikTok、Shorts）",
     "1080p、標準品質；字幕直接壓進畫面，因為這些平台大多不讀字幕檔。",
     {"resolution": "1080p", "fps": "source", "quality": "standard", "audio": "192"}, True, False),
    ("phone", "傳 LINE 或給手機看",
     "720p、檔案小，傳得快；字幕直接壓進畫面，打開就看得到。",
     {"resolution": "720p", "fps": "source", "quality": "small", "audio": "128"}, True, False),
    ("archive", "自己留存（高畫質）",
     "原尺寸、高品質、聲音 256k，檔案比較大；字幕另存成 SRT，影片畫面保持乾淨。",
     {"resolution": "source", "fps": "source", "quality": "high", "audio": "256"}, False, True),
)
KEYS = tuple(p[0] for p in PURPOSES) + (CUSTOM,)


def choices():
    """選單用：[(代碼, 文字)]，「自訂」放最後。"""
    return [(key, label) for key, label, *_rest in PURPOSES] + [(CUSTOM, CUSTOM_LABEL)]


def _find(key):
    return next((p for p in PURPOSES if p[0] == key), None)


def note(key):
    """這個用途的一句白話說明（不認得的代碼當「自訂」）。"""
    found = _find(key)
    return found[2] if found else CUSTOM_NOTE


def apply(key):
    """選了某個用途要套的設定：{"spec", "burn", "srt"}；「自訂」或不認得的代碼回傳 None（什麼都不改）。"""
    found = _find(key)
    if not found:
        return None
    _key, _label, _note, spec, burn, srt = found
    return {"spec": outputspec.normalize(spec), "burn": bool(burn), "srt": bool(srt)}


def match(spec, burn, srt):
    """目前的設定（規格、字幕壓不壓進畫面、要不要另存 SRT）對到哪一個用途；都不是回傳 CUSTOM。"""
    spec = outputspec.normalize(spec)
    for key, _label, _note, preset, p_burn, p_srt in PURPOSES:
        if spec == outputspec.normalize(preset) and bool(burn) == p_burn and bool(srt) == p_srt:
            return key
    return CUSTOM

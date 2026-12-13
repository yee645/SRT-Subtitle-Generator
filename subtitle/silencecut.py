# -*- coding: utf-8 -*-
"""
剪輯器 E-19b1：用聲音偵測停頓（ffmpeg silencedetect）。

第三次群體試用評估（2026-12-13）：停頓跳剪只看字幕與字幕之間的空檔，Whisper 沒寫出來的空白、
句子中間 1～2 秒的停頓都剪不到。這裡改聽聲音：音量低於門檻（noise_db）持續夠久（沿用停頓跳剪的
「最短停頓秒數」）就算一段靜音；兩側各留緩衝（沿用停頓跳剪的 pad），剩下的中段就是可以剪的地方。

- `resolve_settings(config)`：門檻設定（noise_db 自己一個區塊 "silence"，其他沿用 "jumpcut"）。
- `command(media, settings)`：ffmpeg 指令（只讀聲音、輸出丟掉，不寫任何檔案）；一律用最短可設的停頓秒數偵測，
  結果可以快取，改「最短停頓秒數」時只重新篩選。
- `parse(text, duration)`：讀 silencedetect 寫在 stderr 的 silence_start／silence_end。
  片尾還在靜音、沒有 silence_end 時，用片長收尾；負的開始時間（ffmpeg 偶爾會寫）當 0。
- `detect(media, settings)`：真的跑一次；沒有 ffmpeg 或失敗回傳 None（介面講原因，不當成「沒有停頓」）。
- `cut_plan(silences, duration, settings)`：夠長的靜音 → 要保留的片段、剪掉的區間、每段的原因文字；
  保留片段的算法跟停頓跳剪是同一個函式（`jumpcut.compute_keep_segments`）。

只放資料與純計算＋一次 ffmpeg 呼叫（零 GUI 依賴、不 import config）；剪點來源接在 `subtitle/cutmarks.py`（E-19b2）。
"""
import re
import shutil
import subprocess
import sys

from . import jumpcut

DEFAULT_SILENCE = {"noise_db": -35.0}
NOISE_RANGE = (-60.0, -20.0)  # 再低幾乎什麼都不算靜音，再高連小聲講話都會被當成靜音
# ffmpeg 一律用最短可設的停頓秒數偵測一次，之後改「最短停頓秒數」只重新篩選、不必再聽一次整支片
DETECT_MIN_GAP = jumpcut.MIN_GAP_RANGE[0]
DETECT_TIMEOUT = 3600  # 秒；長片（2～3 小時）只解碼聲音，一般幾分鐘內跑完

_START_RE = re.compile(r"silence_start:\s*(-?[\d.]+)")
_END_RE = re.compile(r"silence_end:\s*(-?[\d.]+)")


def _clamp(value, low, high, fallback):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    if number != number:  # NaN
        return fallback
    return min(max(number, low), high)


def resolve_settings(config=None):
    """{"noise_db", "min_gap", "pad", "max_cut_ratio"}：noise_db 來自 "silence" 區塊，其他照停頓跳剪。"""
    raw = dict(DEFAULT_SILENCE)
    section = (config or {}).get("silence") if isinstance(config, dict) else None
    if isinstance(section, dict):
        raw.update({k: v for k, v in section.items() if v is not None})
    settings = dict(jumpcut.resolve_jumpcut_settings(config))
    settings["noise_db"] = _clamp(raw.get("noise_db"), *NOISE_RANGE, DEFAULT_SILENCE["noise_db"])
    return settings


def command(media, settings):
    """
    silencedetect 的 ffmpeg 指令：只解碼聲音（-vn），結果寫在 stderr，不產生任何檔案。
    最短秒數用 DETECT_MIN_GAP（不是設定的 min_gap）：結果可以留著，改門檻時由 cut_plan 重新篩選。
    """
    return ["ffmpeg", "-hide_banner", "-nostats", "-i", str(media), "-vn",
            "-af", f"silencedetect=noise={settings['noise_db']:g}dB:d={DETECT_MIN_GAP:g}",
            "-f", "null", "-"]


def parse(text, duration=None):
    """
    silencedetect 的輸出 → [(開始, 結束)]，依時間排序、重疊的合併。
    只有開始沒有結束（片尾一直沒聲音）：有片長就收到片長，沒有就丟掉這段。
    """
    spans, pending = [], None
    for line in str(text or "").splitlines():
        start = _START_RE.search(line)
        if start:
            pending = max(0.0, float(start.group(1)))
            continue
        end = _END_RE.search(line)
        if end and pending is not None:
            stop = float(end.group(1))
            if stop > pending:
                spans.append((pending, stop))
            pending = None
    if pending is not None and duration and float(duration) > pending:
        spans.append((pending, float(duration)))
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return [(round(s, 3), round(e, 3)) for s, e in merged]


def _no_window():
    """Windows 上不要閃一個黑色主控台視窗。"""
    if sys.platform.startswith("win"):  # pragma: no cover - 非 Windows 驗不到
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if flags:
            return {"creationflags": flags}
    return {}


def detect(media, settings, duration=None, timeout=DETECT_TIMEOUT):
    """跑一次 silencedetect：回傳 [(開始, 結束)]；沒有 ffmpeg、執行失敗或逾時回傳 None。"""
    if not shutil.which("ffmpeg"):
        return None
    try:
        done = subprocess.run(command(media, settings), capture_output=True, timeout=timeout, **_no_window())
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return parse((done.stderr or b"").decode("utf-8", errors="ignore"), duration)


def cut_plan(silences, duration, settings):
    """
    夠長的靜音（≥ min_gap）→ {"keep": 保留片段, "spans": 剪掉的區間, "reasons": [(開始, 結束, 說明)],
    "found": 夠長的靜音段數}。兩側各留 pad 秒；扣掉緩衝不夠剪的不剪（同停頓跳剪）。
    """
    duration = float(duration or 0.0)
    long_enough = [(s, min(e, duration) if duration else e) for s, e in silences or ()
                   if e - s >= settings["min_gap"] - 1e-6]
    long_enough = [(s, e) for s, e in long_enough if e > s]
    if not duration:
        duration = max((e for _s, e in long_enough), default=0.0)
    keep, _count = jumpcut.compute_keep_segments(duration, long_enough, settings["pad"])
    spans = []
    cursor = 0.0
    for start, end in keep:
        if start - cursor > 0.001:
            spans.append((round(cursor, 3), round(start, 3)))
        cursor = max(cursor, end)
    if duration - cursor > 0.001:
        spans.append((round(cursor, 3), round(duration, 3)))
    if not long_enough:
        spans = []
    reasons = [(s, e, f"沒有聲音 {e - s:.1f} 秒") for s, e in long_enough]
    return {"keep": keep, "spans": spans, "reasons": reasons, "found": len(long_enough)}

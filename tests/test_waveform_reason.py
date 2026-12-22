# -*- coding: utf-8 -*-
"""
E-29a：解不出波形時給使用者看的原因只寫白話（`subtitle/waveform.py` 的 decode_failure、NO_AUDIO、UNREADABLE）。

1. decode_failure：ffmpeg 說沒有可輸出的串流 → 「沒有聲音軌」、no_audio；其他錯誤 → 「檔案無法讀取」；
   兩種的訊息都不含 ffmpeg 原文，原文留在 detail（最後一行）。
2. 實際的片子：只有畫面的影片 → NO_AUDIO；壞掉的檔案 → UNREADABLE；有聲音的照常算出峰值。
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import waveform  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
no_stream = ("[out#0/s16le @ 0x55d5] Output file does not contain any stream\n"
             "Error opening output file -.\nError opening output files: Invalid argument\n")
err = waveform.decode_failure(no_stream)
check("沒有串流 → 沒有聲音軌", str(err) == waveform.NO_AUDIO and err.no_audio)
check("沒有串流 → 原文留在 detail（最後一行）", err.detail == "Error opening output files: Invalid argument")
check("訊息不含 ffmpeg 原文", "Error" not in str(err) and "Invalid" not in str(err))
err = waveform.decode_failure("Stream map '0:a' matches no streams.\n")
check("map 對不到串流 → 也是沒有聲音軌", err.no_audio and str(err) == waveform.NO_AUDIO)
bad = ("[in#0 @ 0x5621] Error opening input: Invalid data found when processing input\n"
       "Error opening input file x.mp4.\nError opening input files: Invalid data found when processing input\n")
err = waveform.decode_failure(bad)
check("壞檔 → 檔案無法讀取", str(err) == waveform.UNREADABLE and not err.no_audio)
check("壞檔 → 訊息不含原文、detail 有", "Invalid" not in str(err) and "Invalid data" in err.detail)
err = waveform.decode_failure("")
check("沒有任何輸出 → 檔案無法讀取、detail 空白", str(err) == waveform.UNREADABLE and err.detail == "")
check("是 WaveformError", isinstance(err, waveform.WaveformError))

# ----- 2 -----
if shutil.which("ffmpeg") is None:
    print("SKIP 沒有 ffmpeg")
else:
    tmp = tempfile.mkdtemp()
    silent = os.path.join(tmp, "只有畫面.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=64x64:d=1", "-an", silent],
                   check=True)
    try:
        waveform.compute_peaks(silent)
        got = None
    except waveform.WaveformError as exc:
        got = exc
    check("只有畫面的影片 → 沒有聲音軌", got is not None and got.no_audio and str(got) == waveform.NO_AUDIO,
          str(got))
    broken = os.path.join(tmp, "壞掉.mp4")
    with open(broken, "wb") as fh:
        fh.write(b"not a video at all" * 10)
    try:
        waveform.compute_peaks(broken)
        got = None
    except waveform.WaveformError as exc:
        got = exc
    check("壞掉的檔案 → 檔案無法讀取", got is not None and not got.no_audio and str(got) == waveform.UNREADABLE,
          str(got))
    sound = os.path.join(tmp, "有聲音.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=1", sound], check=True)
    check("有聲音的照常算出峰值", abs(waveform.compute_peaks(sound).duration - 1.0) < 0.05)

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

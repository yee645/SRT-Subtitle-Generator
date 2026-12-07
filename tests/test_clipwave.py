# -*- coding: utf-8 -*-
"""
剪輯器 E-12k：音樂塊上的波形（`subtitle/clipwave.py`）。

1. source_time：照 at、in 對到音樂檔的位置；還沒開始、放完了是 None；循環在 in～out 之間重複；沒給 out 到檔尾。
2. clip_columns：每一欄取對到的那一段；進點、循環、放完就沒聲音；照音量放大縮小、超過夾在最大值。
   clip_levels：塊上畫多高（以檔裡最大聲為 1、乘音量、夾在 1）。
3. 真的音樂檔：前一秒有聲、後一秒安靜，塊上的波形也是前段高、後段平。
"""
import array
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import clipwave, waveform  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# 10 格／秒、4 秒：第 i 格的大小是 1000 × (i // 10 + 1)（第 0 秒 1000、第 1 秒 2000……）
rate = 10
levels = [1000 * (i // 10 + 1) for i in range(40)]
peaks = waveform.Peaks(rate, array.array("h", [-v for v in levels]), array.array("h", levels))
check("（準備）峰值表 4 秒", abs(peaks.duration - 4.0) < 1e-9)

# ----- 1 -----
item = {"at": 2.0, "in": 1.0, "out": 3.0, "volume": 1.0}
st = clipwave.source_time
check("還沒開始：None", st(item, peaks, 1.9) is None)
check("開頭：對到進點", abs(st(item, peaks, 2.0) - 1.0) < 1e-9)
check("中間：進點加經過的秒數", abs(st(item, peaks, 3.5) - 2.5) < 1e-9)
check("放完（過了 out）：None", st(item, peaks, 4.0) is None and st(item, peaks, 9.0) is None)
loop = dict(item, loop=True)
check("循環：放完從進點再來", abs(st(loop, peaks, 4.0) - 1.0) < 1e-9 and abs(st(loop, peaks, 5.5) - 2.5) < 1e-9)
check("沒給 out：到檔尾", abs(st({"at": 0.0}, peaks, 3.9) - 3.9) < 1e-9 and st({"at": 0.0}, peaks, 4.0) is None)
check("out 超過檔尾：照檔尾算", st({"at": 0.0, "out": 99.0}, peaks, 4.5) is None)
check("沒給 out 的循環：整個檔重複", abs(st({"at": 0.0, "loop": True}, peaks, 5.0) - 1.0) < 1e-9)
check("進點超過檔尾：一直沒聲音", st({"at": 0.0, "in": 5.0, "loop": True}, peaks, 1.0) is None)

# ----- 2 -----
cols = clipwave.clip_columns(peaks, item, 2.0, 4.0, 4)  # 每欄半秒
check("每欄取對到的那一段（第 1 秒 2000、第 2 秒 3000）", cols == [(-2000, 2000), (-2000, 2000), (-3000, 3000), (-3000, 3000)],
      cols)
cols = clipwave.clip_columns(peaks, item, 0.0, 6.0, 6)
check("還沒開始、放完的欄是 (0, 0)", cols[0] == cols[1] == (0, 0) and cols[4] == cols[5] == (0, 0)
      and cols[2] == (-2000, 2000), cols)
cols = clipwave.clip_columns(peaks, loop, 2.0, 6.0, 4)
check("循環：接縫之後從進點再來", cols == [(-2000, 2000), (-3000, 3000), (-2000, 2000), (-3000, 3000)], cols)
cols = clipwave.clip_columns(peaks, dict(item, volume=0.5), 2.0, 4.0, 2)
check("音量 50%：波形一半", cols == [(-1000, 1000), (-1500, 1500)], cols)
cols = clipwave.clip_columns(peaks, {"at": 0.0, "in": 3.0, "volume": 20.0}, 0.0, 1.0, 1)
check("太大聲：夾在最大值", cols == [(-clipwave.FULL, clipwave.FULL)], cols)
cols = clipwave.clip_columns(peaks, {"at": 0.0, "volume": 0.0}, 0.0, 1.0, 2)
check("音量 0：平的", cols == [(0, 0), (0, 0)], cols)
check("沒給 volume：照原本大小", clipwave.clip_columns(peaks, {"at": 0.0}, 0.0, 1.0, 1) == [(-1000, 1000)])
check("欄數 0、區間空的、空峰值表：空清單", clipwave.clip_columns(peaks, item, 0, 1, 0) == []
      and clipwave.clip_columns(peaks, item, 2, 2, 5) == []
      and clipwave.clip_columns(waveform.Peaks(rate), item, 0, 1, 3) == [])
check("一欄裡跨兩秒：取大的（尖峰不被平均掉）", clipwave.clip_columns(peaks, {"at": 0.0}, 0.0, 4.0, 1) == [(-4000, 4000)])

# ----- 2b：塊上畫多高（從底部往上，0～1） -----
check("最大聲那一格", clipwave.loudest(peaks) == 4000 and clipwave.loudest(waveform.Peaks(rate)) == 0)
lv = clipwave.clip_levels(peaks, {"at": 0.0, "volume": 1.0}, 0.0, 4.0, 4)
check("以檔裡最大聲為 1", lv == [0.25, 0.5, 0.75, 1.0], lv)
lv = clipwave.clip_levels(peaks, {"at": 0.0, "volume": 0.5}, 0.0, 4.0, 4)
check("音量 50%：一半", lv == [0.125, 0.25, 0.375, 0.5], lv)
lv = clipwave.clip_levels(peaks, {"at": 0.0, "volume": 2.0}, 0.0, 4.0, 4)
check("音量 200%：超過 1 夾在 1", lv == [0.5, 1.0, 1.0, 1.0], lv)
lv = clipwave.clip_levels(peaks, dict(item, volume=1.0), 0.0, 6.0, 6)
check("沒聲音的欄是 0、進點照算", lv[:2] == [0.0, 0.0] and lv[2] == 0.5 and lv[4:] == [0.0, 0.0], lv)
lv = clipwave.clip_levels(peaks, {"at": 0.0}, 0.0, 1.0, 1)
check("沒給 volume：照原本大小", lv == [0.25], lv)
silent = waveform.Peaks(rate, array.array("h", [0] * 10), array.array("h", [0] * 10))
check("全是安靜的檔：每欄 0（不除以 0）", clipwave.clip_levels(silent, {"at": 0.0}, 0.0, 1.0, 3) == [0.0, 0.0, 0.0])
check("欄數 0、空峰值表：空清單", clipwave.clip_levels(peaks, item, 0, 1, 0) == []
      and clipwave.clip_levels(waveform.Peaks(rate), item, 0, 1, 3) == [])

# ----- 3 -----
if not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 ffmpeg：略過真的音樂檔")
else:
    tmp = tempfile.mkdtemp()
    song = os.path.join(tmp, "歌.m4a")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                    "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-filter_complex",
                    "[1]atrim=0:1[s];[0][s]concat=n=2:v=0:a=1", song], check=True)
    real = waveform.load_peaks(song, cache_dir=os.path.join(tmp, "cache"))
    cols = clipwave.clip_columns(real, {"at": 5.0, "volume": 1.0}, 5.0, 7.0, 20)
    loud, quiet = max(h for _l, h in cols[1:9]), max(h for _l, h in cols[11:19])
    check("真的音樂檔：前一秒有聲（sine 預設振幅 1/8）、後一秒平", loud > 3000 and quiet < 200, (loud, quiet))
    cols = clipwave.clip_columns(real, {"at": 5.0, "in": 1.0, "volume": 1.0}, 5.0, 6.0, 10)
    check("真的音樂檔：進點 1 秒＝從安靜那段開始", max(h for _l, h in cols[1:-1]) < 200, cols)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

# -*- coding: utf-8 -*-
"""
剪輯器 E-19b1：用聲音偵測停頓（`subtitle/silencecut.py`）。

1. 設定：noise_db 預設 -35、夾在 -60～-20，壞值用預設；最短停頓與緩衝沿用停頓跳剪的設定。
2. 指令：只讀聲音（-vn）、輸出丟掉（-f null -），門檻寫進 silencedetect，最短秒數用最短可設的值（結果可快取）。
3. 解析：成對的 start／end；負的開始當 0；片尾沒有 end 用片長收尾、沒片長就丟掉；重疊合併；亂行忽略。
4. 剪點：短於最短停頓的不剪；兩側各留緩衝；緩衝後不夠剪的不剪；每段附「沒有聲音 X 秒」；片頭片尾的靜音也剪得到。
5. 真的跑 ffmpeg（有的話）：1 秒聲音＋2 秒無聲＋1 秒聲音，偵測到約 1～3 秒的一段，剪點在緩衝之內。
6. 沒有 ffmpeg 時 detect 回傳 None（不當成沒有停頓）。
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import jumpcut  # noqa: E402
from subtitle import silencecut as sc  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
s = sc.resolve_settings(None)
check("預設門檻 -35 dB", s["noise_db"] == -35.0, s)
check("最短停頓沿用停頓跳剪", s["min_gap"] == jumpcut.DEFAULT_JUMPCUT["min_gap"], s)
check("緩衝沿用停頓跳剪", s["pad"] == jumpcut.DEFAULT_JUMPCUT["pad"], s)
check("門檻太低夾到 -60", sc.resolve_settings({"silence": {"noise_db": -99}})["noise_db"] == -60.0)
check("門檻太高夾到 -20", sc.resolve_settings({"silence": {"noise_db": 0}})["noise_db"] == -20.0)
check("壞值用預設", sc.resolve_settings({"silence": {"noise_db": "abc"}})["noise_db"] == -35.0)
check("NaN 用預設", sc.resolve_settings({"silence": {"noise_db": float("nan")}})["noise_db"] == -35.0)
check("區塊壞掉用預設", sc.resolve_settings({"silence": "x"})["noise_db"] == -35.0)
s2 = sc.resolve_settings({"jumpcut": {"min_gap": 2.0, "pad": 0.3}, "silence": {"noise_db": -40}})
check("跟著停頓跳剪的設定", (s2["min_gap"], s2["pad"], s2["noise_db"]) == (2.0, 0.3, -40.0), s2)

# ----- 2 -----
cmd = sc.command("a.mp4", s2)
check("只讀聲音", "-vn" in cmd, cmd)
check("輸出丟掉", cmd[-3:] == ["-f", "null", "-"], cmd)
check("門檻寫進濾鏡、用最短可設的秒數偵測（改門檻不必重聽）",
      f"silencedetect=noise=-40dB:d={jumpcut.MIN_GAP_RANGE[0]:g}" in cmd, cmd)

# ----- 3 -----
TEXT = """[silencedetect @ 0x1] silence_start: -0.01
[silencedetect @ 0x1] silence_end: 0.8 | silence_duration: 0.81
size=N/A time=00:00:03.00 bitrate=N/A
[silencedetect @ 0x1] silence_start: 5.25
[silencedetect @ 0x1] silence_end: 7.5 | silence_duration: 2.25
[silencedetect @ 0x1] silence_start: 7.4
[silencedetect @ 0x1] silence_end: 8.0 | silence_duration: 0.6
[silencedetect @ 0x1] silence_start: 12.0
"""
check("解析：負的開始當 0、重疊合併、片尾收到片長",
      sc.parse(TEXT, 15.0) == [(0.0, 0.8), (5.25, 8.0), (12.0, 15.0)], sc.parse(TEXT, 15.0))
check("解析：沒片長就丟掉片尾那段", sc.parse(TEXT) == [(0.0, 0.8), (5.25, 8.0)], sc.parse(TEXT))
check("解析：空的", sc.parse("") == [] and sc.parse(None) == [])
check("解析：只有 end 沒有 start 忽略", sc.parse("silence_end: 3.0") == [])

# ----- 4 -----
st = {"min_gap": 1.2, "pad": 0.15, "noise_db": -35.0, "max_cut_ratio": 0.6}
plan = sc.cut_plan([(0.0, 0.8), (2.0, 3.0), (5.0, 7.0), (18.0, 20.0)], 20.0, st)
check("短於最短停頓的不剪", plan["found"] == 2, plan)
check("中間那段兩側各留緩衝", (5.15, 6.85) in plan["spans"], plan["spans"])
check("片尾的靜音剪得到（片尾留緩衝）", (18.15, 20.0) in plan["spans"] or (18.15, 19.85) in plan["spans"], plan["spans"])
check("剪掉的區間都在靜音裡面", all(any(a <= x and y <= b for a, b in [(5.0, 7.0), (18.0, 20.0)])
                                    for x, y in plan["spans"]), plan["spans"])
check("每段附原因", [r[2] for r in plan["reasons"]] == ["沒有聲音 2.0 秒", "沒有聲音 2.0 秒"], plan["reasons"])
head = sc.cut_plan([(0.0, 3.0)], 10.0, st)
check("片頭的靜音剪得到", head["spans"] == [(0.15, 2.85)], head["spans"])
tight = sc.cut_plan([(1.0, 2.2)], 10.0, dict(st, pad=0.6))
check("緩衝後不夠剪的不剪", tight["spans"] == [] and tight["found"] == 1, tight)
none = sc.cut_plan([], 10.0, st)
check("沒有靜音：沒有剪點、保留整支", none["spans"] == [] and none["keep"] == [(0.0, 10.0)], none)
check("沒有片長也不出錯", sc.cut_plan([(1.0, 4.0)], 0, st)["found"] == 1)
check("超出片長的靜音裁到片長", all(e <= 6.0 for _s, e in sc.cut_plan([(4.0, 9.0)], 6.0, st)["spans"]))

# ----- 5 -----
if shutil.which("ffmpeg"):
    tmp = tempfile.mkdtemp()
    wav = os.path.join(tmp, "a.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "aevalsrc='if(between(t,1,3),0,0.5*sin(2*PI*440*t))':d=4:s=16000", wav], check=True)
    found = sc.detect(wav, st, duration=4.0)
    check("真的偵測到一段", found is not None and len(found) == 1, found)
    if found:
        a, b = found[0]
        check("那段約在 1～3 秒", abs(a - 1.0) < 0.1 and abs(b - 3.0) < 0.1, found)
        real = sc.cut_plan(found, 4.0, st)
        check("剪點在緩衝之內", len(real["spans"]) == 1 and real["spans"][0][0] >= a + 0.14
              and real["spans"][0][1] <= b - 0.14, real["spans"])
    check("壞檔回傳 None", sc.detect(os.path.join(tmp, "nope.wav"), st) is None)
else:
    print("SKIP 沒有 ffmpeg：略過實際偵測")

# ----- 6 -----
saved = shutil.which
shutil.which = lambda name: None
try:
    check("沒有 ffmpeg 回傳 None", sc.detect("a.wav", st) is None)
finally:
    shutil.which = saved

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("聲音偵測停頓（E-19b1）測試全數通過。")

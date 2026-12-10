# -*- coding: utf-8 -*-
"""
剪輯器 E-13g1：關鍵影格核心（subtitle/keyframes.py）。

1. 整理：照時間排、同一時間留最後一個、夾範圍、超出這一段的丟掉、不合理的擋掉。
2. 某一刻的值：前後夾住、直線、緩入緩出。
3. 打、刪、拖。
4. ffmpeg 運算式：真的丟給 ffmpeg（aevalsrc）算，每 0.01 秒都跟 value_at 一樣；offset 對得上。
5. 真的濾鏡：volume eval=frame 的音量跟著變；疊加的 x 跟著動；geq 的不透明度跟著變。
"""
import os
import shutil
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import keyframes as kf  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def raises(fn):
    try:
        fn()
    except kf.KeyframeError:
        return True
    return False


# ----- 1 -----
keys = kf.normalize([{"t": 2, "v": 0.8}, {"t": 0, "v": 0.2}, {"t": 2.004, "v": 0.9, "ease": "ease"}], "x")
check("照時間排、0.01 秒內留最後一個", keys == [{"t": 0.0, "v": 0.2, "ease": "linear"},
                                       {"t": 2.004, "v": 0.9, "ease": "ease"}], str(keys))
check("夾範圍", kf.normalize([{"t": 0, "v": 9}], "opacity")[0]["v"] == 1.0
      and kf.normalize([{"t": 0, "v": 0.2}], "zoom")[0]["v"] == 1.0)
check("超出這一段的丟掉", kf.normalize([{"t": 1, "v": 0.5}, {"t": 5, "v": 0.5}], "x", length=3) == [{"t": 1.0, "v": 0.5, "ease": "linear"}])
check("沒有＝空", kf.normalize(None, "x") == [] and kf.normalize([], "volume") == [])
for bad in ([{"t": -1, "v": 0}], [{"t": "a", "v": 0}], [{"t": 0, "v": float("nan")}], [{"t": 0, "v": 0, "ease": "bounce"}],
            {"t": 0}, [3], [{"t": n, "v": 0} for n in range(kf.MAX_KEYS + 1)]):
    check(f"擋掉：{str(bad)[:30]}", raises(lambda b=bad: kf.normalize(b, "x")))
check("不認得的值擋掉", raises(lambda: kf.normalize([], "rotation")))
check("剛好 MAX_KEYS 個可以", len(kf.normalize([{"t": n, "v": 0} for n in range(kf.MAX_KEYS)], "x")) == kf.MAX_KEYS)

# ----- 2 -----
lin = kf.normalize([{"t": 1, "v": 0}, {"t": 3, "v": 1}], "x")
check("第一個之前＝第一個", kf.value_at(lin, 0) == 0 and kf.value_at(lin, 1) == 0)
check("直線：中間一半", abs(kf.value_at(lin, 2) - 0.5) < 1e-9 and abs(kf.value_at(lin, 1.5) - 0.25) < 1e-9)
check("最後一個之後＝最後一個", kf.value_at(lin, 3) == 1 and kf.value_at(lin, 99) == 1)
ease = kf.normalize([{"t": 1, "v": 0, "ease": "ease"}, {"t": 3, "v": 1}], "x")
check("緩入緩出：中間一半、四分之一處比直線慢", abs(kf.value_at(ease, 2) - 0.5) < 1e-9
      and abs(kf.value_at(ease, 1.5) - 0.15625) < 1e-9)
check("補間看前一個的 ease", abs(kf.value_at(kf.normalize([{"t": 0, "v": 0}, {"t": 2, "v": 1, "ease": "ease"}], "x"), 0.5) - 0.25) < 1e-9)
check("沒有關鍵影格：default", kf.value_at([], 1, default=0.7) == 0.7)
check("一個：一直是那個值", kf.value_at(kf.normalize([{"t": 2, "v": 0.3}], "x"), 0) == 0.3)

# ----- 3 -----
k = kf.set_key([], 1.0, 0.5, "x")
k = kf.set_key(k, 0.0, 0.1, "x", ease="ease")
check("打兩個", [(i["t"], i["v"], i["ease"]) for i in k] == [(0.0, 0.1, "ease"), (1.0, 0.5, "linear")])
k2 = kf.set_key(k, 1.005, 0.9, "x")
check("打在同一格：改值、沿用補間", len(k2) == 2 and k2[1]["v"] == 0.9 and k2[1]["ease"] == "linear"
      and k[1]["v"] == 0.5, str(k2))
check("沒有改原本的", k[1]["t"] == 1.0)
check("打在有緩入緩出的那格：沿用緩入緩出", kf.set_key(k, 0.0, 0.3, "x")[0] == {"t": 0.0, "v": 0.3, "ease": "ease"})
check("刪", kf.remove_key(k, 0.004) == [{"t": 1.0, "v": 0.5, "ease": "linear"}] and len(k) == 2)
m = kf.move_key(k, 0.0, 2.0, "x")
check("拖：時間換、重排", [(i["t"], i["v"]) for i in m] == [(1.0, 0.5), (2.0, 0.1)], str(m))
check("拖過頭夾住", kf.move_key(k, 1.0, 9, "x", length=4)[-1]["t"] == 4.0 and kf.move_key(k, 1.0, -3, "x")[0]["t"] == 0.0)
check("拖到別的上面：蓋掉那一個", [(i["t"], i["v"]) for i in kf.move_key(k, 0.0, 1.0, "x")] == [(1.0, 0.1)])
check("拖不存在的：不變", kf.move_key(k, 7, 8, "x") == k)

# ----- 3b：修頭、分割（E-13g2）-----
k3 = kf.normalize([{"t": 0, "v": 0}, {"t": 2, "v": 1, "ease": "ease"}, {"t": 4, "v": 0}], "x")
head, tail = kf.split(k3, 1.0)
check("切在中間：前段尾巴補那一刻的值", head == [{"t": 0.0, "v": 0.0, "ease": "linear"}, {"t": 1.0, "v": 0.5, "ease": "linear"}], str(head))
check("切在中間：後段從 0 秒、那一刻的值開始，後面的往前移", tail == [{"t": 0.0, "v": 0.5, "ease": "linear"},
      {"t": 1.0, "v": 1.0, "ease": "ease"}, {"t": 3.0, "v": 0.0, "ease": "linear"}], str(tail))
ok = all(abs(kf.value_at(head, t / 10) - kf.value_at(k3, t / 10)) < 1e-9 for t in range(0, 11)) and \
    all(abs(kf.value_at(tail, t / 10) - kf.value_at(k3, 1 + t / 10)) < 1e-9 for t in range(0, 30))
check("切開之後兩段接起來跟原本一樣（直線的地方）", ok)
h2, t2 = kf.split(k3, 2.0)
check("切在關鍵影格上：不重複補", [k["t"] for k in h2] == [0.0, 2.0] and [k["t"] for k in t2] == [0.0, 2.0]
      and t2[0]["ease"] == "ease", str((h2, t2)))
check("切在最後一個之後：後段只剩那一刻的值", kf.split(k3, 5.0)[1] == [{"t": 0.0, "v": 0.0, "ease": "linear"}])
check("沒有關鍵影格：切開都是空的", kf.split([], 1) == ([], []))
sh = kf.shift(k3, 1.0)
check("修頭 1 秒：跟著內容走、0 秒補值", sh[0] == {"t": 0.0, "v": 0.5, "ease": "linear"} and [k["t"] for k in sh] == [0.0, 1.0, 3.0], str(sh))
check("修頭剛好到關鍵影格：不補", [k["t"] for k in kf.shift(k3, 2.0)] == [0.0, 2.0])
check("往左拉長（負的）：整串往後", [k["t"] for k in kf.shift(k3, -1.0)] == [1.0, 3.0, 5.0])
check("不改原本的", k3[0] == {"t": 0.0, "v": 0.0, "ease": "linear"})

# ----- 4 -----
check("說明", kf.describe(lin, "x") == "左右位置 2 個關鍵影格（1～3 秒）" and kf.describe([], "x") == ""
      and kf.describe(kf.normalize([{"t": 0.5, "v": 1}], "volume"), "volume") == "音量 1 個關鍵影格（0.5 秒）")
check("沒有關鍵影格不能轉", raises(lambda: kf.expr([])))
check("一個：常數", kf.expr(kf.normalize([{"t": 2, "v": 0.3}], "x")) == "0.3")
check("運算式有 offset", "(t-1.5)" in kf.expr(lin, 1.5) and "(T-1.5)" in kf.alpha_filter(lin, 1.5))
check("單引號包起來", kf.quoted("if(a,b)") == "'if(a,b)'")

ffmpeg = shutil.which("ffmpeg")
if not ffmpeg:
    print("SKIP 沒有 ffmpeg：運算式只比字串")
else:
    def evaluate(keys, offset=0.0, seconds=5.0, rate=100):
        e = kf.expr(keys, offset)
        out = subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i",
                              f"aevalsrc={kf.quoted(e)}:s={rate}:d={seconds}", "-f", "f32le", "-"],
                             capture_output=True, check=False)
        n = len(out.stdout) // 4
        return list(struct.unpack(f"<{n}f", out.stdout[:n * 4])) if out.returncode == 0 else None

    mixed = kf.normalize([{"t": 0.5, "v": 0.2, "ease": "ease"}, {"t": 1.5, "v": 0.9}, {"t": 2.0, "v": 0.9, "ease": "ease"},
                          {"t": 3.25, "v": 0.0}], "opacity")
    got = evaluate(mixed)
    worst = max(abs(got[i] - kf.value_at(mixed, i / 100)) for i in range(len(got))) if got else 9
    check("ffmpeg 算的跟 value_at 一樣（每 0.01 秒，直線＋緩入緩出＋平的一段）", got is not None and len(got) == 500
          and worst < 1e-4, str(worst))
    got = evaluate(lin, offset=1.0)
    worst = max(abs(got[i] - kf.value_at(lin, i / 100 - 1.0)) for i in range(len(got))) if got else 9
    check("offset：輸出第 1 秒＝這一段的第 0 秒", got is not None and worst < 1e-4, str(worst))
    many = kf.normalize([{"t": n * 0.1, "v": (n % 7) / 7, "ease": "ease" if n % 2 else "linear"} for n in range(kf.MAX_KEYS)], "x")
    got = evaluate(many, seconds=5.5)
    worst = max(abs(got[i] - kf.value_at(many, i / 100)) for i in range(len(got))) if got else 9
    check("MAX_KEYS 個也算得動、算得對", got is not None and worst < 1e-4, str(worst))

    # ----- 5 -----
    vol = kf.normalize([{"t": 0, "v": 0.0}, {"t": 2, "v": 1.0}], "volume")
    out = subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=f=440:r=8000:d=2",
                          "-af", f"volume={kf.quoted(kf.expr(vol))}:eval=frame,"
                          "astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-",
                          "-f", "null", "-"], capture_output=True, text=True, check=False)
    levels = [float(line.split("=")[1]) for line in out.stdout.splitlines()
              if "RMS_level=" in line and "inf" not in line]
    check("volume eval=frame：音量照關鍵影格越來越大", len(levels) > 5 and levels[-1] - levels[1] > 15
          and levels == sorted(levels), str(levels[:3] + levels[-3:]))
    move = "if(lt(t,1),0+(100)*clip((t-0)/1,0,1),100)"
    out = subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=black:s=200x20:r=10:d=1.5",
                          "-f", "lavfi", "-i", "color=white:s=10x20:r=10:d=1.5",
                          "-filter_complex", f"[0][1]overlay=x={kf.quoted(move)}:y=0,format=gray",
                          "-f", "rawvideo", "-"], capture_output=True, check=False)
    frames = [out.stdout[i:i + 200] for i in range(0, len(out.stdout), 4000)]
    lefts = [next((n for n, b in enumerate(f) if b > 128), -1) for f in frames]
    check("疊加 x 吃時間運算式：照著移", len(lefts) == 15 and lefts[0] == 0 and abs(lefts[5] - 50) <= 1
          and lefts[-1] == 100, str(lefts))
    fade = kf.normalize([{"t": 0, "v": 1.0}, {"t": 1, "v": 0.0}], "opacity")
    out = subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=black:s=16x16:r=10:d=1",
                          "-f", "lavfi", "-i", "color=white:s=16x16:r=10:d=1",
                          "-filter_complex", f"[1]format=yuva420p,{kf.alpha_filter(fade)}[a];[0][a]overlay,format=gray",
                          "-f", "rawvideo", "-"], capture_output=True, check=False)
    lum = [out.stdout[i * 256 + 136] for i in range(len(out.stdout) // 256)]
    check("geq 不透明度照關鍵影格變淡", len(lum) == 10 and lum[0] > 220 and lum[-1] < 60 and lum == sorted(lum, reverse=True),
          str(lum))
    keep = kf.normalize([{"t": 0, "v": 1.0}], "opacity")
    out = subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=black:s=16x16:r=10:d=0.3",
                          "-f", "lavfi", "-i", "color=white:s=16x16:r=10:d=0.3",
                          "-filter_complex", "[1]format=yuva420p,colorchannelmixer=aa=0.5,"
                          f"{kf.alpha_filter(keep, 0.0)}[a];[0][a]overlay,format=gray",
                          "-f", "rawvideo", "-"], capture_output=True, check=False)
    lum = [out.stdout[i * 256 + 136] for i in range(len(out.stdout) // 256)]
    check("geq 乘上素材本來的透明度（半透明的素材不會變不透明）", lum and all(90 < v < 170 for v in lum), str(lum))

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("關鍵影格核心（E-13g1）測試全數通過。")

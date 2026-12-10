# -*- coding: utf-8 -*-
"""
剪輯器 E-15c1：遊戲錄影的音量觸發（subtitle/gameloud.py）。

1. 分貝：0、負的、壞值當很安靜；1.0 是 0 dB；超過 1 夾住。
2. 設定：開關只認 True；敏感度不認得回一般；上限夾在範圍內、壞值用預設。
3. 觸發：樣本不夠不判；安靜背景裡突然大聲＝觸發；本身太小聲不算；冷卻時間內不再觸發；過了冷卻再觸發；
   每場上限；大叫那幾格不算進基準（一直叫也叫得動）；基準只留最近 N 秒；敏感度越高越容易觸發。
4. 量一小段：時間加上那一段的開頭；量不到回空的；真的用 ffmpeg 量 lavfi 假聲音，大聲那一段比較大。
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import gameloud as gl  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ---- 1 ----
check("分貝：0 與壞值很安靜", gl.to_db(0) == gl.SILENCE_DB and gl.to_db(-1) == gl.SILENCE_DB
      and gl.to_db(float("nan")) == gl.SILENCE_DB and gl.to_db(None) == gl.SILENCE_DB and gl.to_db(True) == gl.SILENCE_DB)
check("分貝：1.0 是 0、超過夾住、0.1 是 -20", gl.to_db(1.0) == 0.0 and gl.to_db(5) == 0.0 and abs(gl.to_db(0.1) + 20) < 1e-9)
check("分貝：極小夾在底", gl.to_db(1e-12) == gl.SILENCE_DB)

# ---- 2 ----
check("設定預設", gl.normalize(None) == {"loud": False, "loud_level": "normal", "loud_cap": 20, "loud_visual": False})
n = gl.normalize({"loud": 1, "loud_level": "x", "loud_cap": 0, "loud_visual": 1})
check("設定壞值", n == {"loud": False, "loud_level": "normal", "loud_cap": 1, "loud_visual": False}, str(n))
check("設定好值", gl.normalize({"loud": True, "loud_level": "low", "loud_cap": 7.4, "loud_visual": True})
      == {"loud": True, "loud_level": "low", "loud_cap": 7, "loud_visual": True})
check("上限布林、NaN 用預設", gl.normalize({"loud_cap": True})["loud_cap"] == 20
      and gl.normalize({"loud_cap": float("nan")})["loud_cap"] == 20)


def quiet(t0, seconds, db=-50.0, wobble=2.0):
    """安靜背景：每 0.5 秒一格、上下小起伏。"""
    out, t = [], t0
    i = 0
    while t < t0 + seconds - 1e-9:
        out.append((t, db + (wobble if i % 2 else -wobble)))
        t += gl.HOP
        i += 1
    return out


# ---- 3 ----
tr = gl.LoudTrigger(z=3.5, cap=3, cooldown=20)
check("樣本不夠不判（一開始就大聲也不算）", tr.feed([(0, -5.0)]) == [] and tr.score(-5) is None)
tr = gl.LoudTrigger(z=3.5, cap=3, cooldown=20)
check("安靜背景不觸發", tr.feed(quiet(0, 30)) == [])
check("突然大聲：觸發", tr.feed([(30.0, -10.0)]) == [30.0])
check("冷卻時間內不再觸發", tr.feed([(31.0, -10.0), (45.0, -8.0)]) == [])
check("過了冷卻再觸發", tr.feed([(50.5, -9.0)]) == [50.5])
check("大叫那幾格不算進基準", all(db < -40 for _t, db in tr.history), str(max(db for _t, db in tr.history)))
tr.feed(quiet(51, 30))
check("第三次", tr.feed([(81.0, -10.0)]) == [81.0])
tr.feed(quiet(82, 30))
check("每場上限", tr.feed([(112.0, -5.0)]) == [] and tr.remaining == 0 and tr.fired == [30.0, 50.5, 81.0])

tr = gl.LoudTrigger(z=3.5, floor=-40)
tr.feed(quiet(0, 30, db=-80, wobble=1))
check("本身太小聲不算（安靜房間的小聲音）", tr.feed([(30.0, -55.0)]) == [] and tr.score(-55) > 3.5)

tr = gl.LoudTrigger(baseline=10)
tr.feed(quiet(0, 60))
check("基準只留最近 N 秒", tr.history[0][0] >= 60 - 10 - gl.HOP and len(tr.history) <= 10 / gl.HOP + 1,
      str(tr.history[0]))

tr = gl.LoudTrigger(z=3.5)
tr.feed(quiet(0, 30, db=-30, wobble=0))
check("基準沒變化：最少當 1 dB", abs(tr.score(-27) - 3.0) < 1e-9, str(tr.score(-27)))

hi, lo = gl.LoudTrigger(z=gl.SENSITIVITY_Z["high"]), gl.LoudTrigger(z=gl.SENSITIVITY_Z["low"])
for t in (hi, lo):
    t.feed(quiet(0, 30, db=-45))  # 平均 -45、標準差 2：-38 dB 的 z 分數是 3.5
check("敏感的觸發、不敏感的不觸發（同樣的聲音）", hi.feed([(30.0, -38.0)]) == [30.0] and lo.feed([(30.0, -38.0)]) == [])
check("敏感度三級、由敏感到不敏感", [c for c, _n, _z in gl.SENSITIVITY] == ["high", "normal", "low"]
      and gl.SENSITIVITY_Z["high"] < gl.SENSITIVITY_Z["normal"] < gl.SENSITIVITY_Z["low"])

# ---- 4 ----
levels = gl.segment_levels("x.ts", 100.0, compute=lambda p, hop: [(0.0, 0.1), (0.5, 0.0)])
check("時間加上段落開頭、換成分貝", levels == [(100.0, -20.0), (100.5, gl.SILENCE_DB)], str(levels))


def broken(p, hop):
    raise OSError("no ffmpeg")


check("量不到回空的", gl.segment_levels("x.ts", 0, compute=broken) == [])
ffmpeg = shutil.which("ffmpeg")
if not ffmpeg:
    print("SKIP 沒有 ffmpeg：真的量音量")
else:
    tmp = tempfile.mkdtemp()
    try:
        paths = {}
        for name, amp in (("quiet", 0.01), ("loud", 0.8)):
            paths[name] = os.path.join(tmp, f"{name}.ts")
            subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i",
                            f"aevalsrc={amp}*sin(2*PI*440*t):s=48000:d=2", "-c:a", "aac", "-f", "mpegts",
                            paths[name]], check=True)
        q = gl.segment_levels(paths["quiet"], 0)
        loud = gl.segment_levels(paths["loud"], 0)
        check("真的量：每 0.5 秒一格", 3 <= len(q) <= 5 and len(loud) == len(q), f"{len(q)} {len(loud)}")
        check("真的量：大聲那一段大很多", min(db for _t, db in loud) > max(db for _t, db in q) + 20,
              f"{q} {loud}")
        bass = os.path.join(tmp, "bass.ts")  # 爆炸聲那種低音（30 Hz）：不加人聲帶通才量得到原本的大小
        subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "aevalsrc=0.5*sin(2*PI*30*t):s=48000:d=2",
                        "-c:a", "aac", "-f", "mpegts", bass], check=True)
        low = gl.segment_levels(bass, 0)
        check("真的量：低音照原本的大小算（0.5 振幅約 -9 dB，不加人聲帶通）", low and min(db for _t, db in low[1:]) > -12,
              str(low))
        silent = os.path.join(tmp, "silent.ts")
        subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=64x64:rate=10:d=2",
                        "-c:v", "libx264", "-f", "mpegts", silent], check=True)
        check("沒有聲音軌：回空的", gl.segment_levels(silent, 0) == [])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("遊戲錄影音量觸發（E-15c1）測試全數通過。")

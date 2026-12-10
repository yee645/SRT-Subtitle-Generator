# -*- coding: utf-8 -*-
"""
剪輯器 E-15h1：畫面活躍度觸發的核心（subtitle/gamevisual.py）。

1. 指令：只要畫面、縮小再算、signalstats 逐格印出。
2. 解析：逐格的 YAVG／YDIF、缺數字的略過、壞數字不收。
3. 每格：時間從第一格算起；第一格的 YDIF 不算；閃光（變亮）、切畫面。
4. 真的 ffmpeg：灰畫面接白畫面 → 那一格有閃光與切畫面，其他格平靜。
5. 畫面觸發器：樣本不夠不判；動得比平常多很多、閃光、切畫面算激烈；激烈的不算進基準。
6. 投票：聲音與畫面在幾秒內都有才成立；只有一邊不算；跨批次也配得上；冷卻、上限。
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import gamevisual as gv  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
cmd = gv.activity_command("ffmpeg", "seg001.ts")
vf = cmd[cmd.index("-vf") + 1]
check("指令：只要畫面、縮小、signalstats 印到 stdout", "-an" in cmd and vf.startswith(f"scale={gv.SCALE_WIDTH}:-2,signalstats")
      and "metadata=mode=print:file=-" in vf and cmd[-3:] == ["-f", "null", "-"] and "-nostdin" in cmd)

# ----- 2 -----
TEXT = """frame:0    pts:126000  pts_time:1.4
lavfi.signalstats.YAVG=100.5
lavfi.signalstats.YDIF=0
frame:1    pts:135000  pts_time:1.5
lavfi.signalstats.YAVG=101
lavfi.signalstats.YDIF=2.5
frame:2    pts:144000  pts_time:1.6
lavfi.signalstats.YAVG=102
frame:3    pts:153000  pts_time:1.7
lavfi.signalstats.YAVG=nan
lavfi.signalstats.YDIF=3
frame:4    pts:162000  pts_time:1.95
lavfi.signalstats.YAVG=180
lavfi.signalstats.YDIF=60
"""
frames = gv.parse_frames(TEXT)
check("解析：缺 YDIF、YAVG 不是數字的那一格略過", frames == [(1.4, 100.5, 0.0), (1.5, 101.0, 2.5), (1.95, 180.0, 60.0)], str(frames))
check("解析：空的", gv.parse_frames("") == [] and gv.parse_frames(None) == [])

# ----- 3 -----
cells = gv.to_cells(frames, hop=0.5)
check("每格：時間從第一格算起、第一格 YDIF 不算", len(cells) == 2 and cells[0][0] == 0.0 and cells[0][1] == 2.5, str(cells))
check("每格：變亮算閃光、差很多算切畫面", cells[1] == (0.5, 60.0, 79.0, True), str(cells))
check("每格：只有第一格（沒有能比的）不出格", gv.to_cells([(0.0, 50.0, 0.0)]) == [] and gv.to_cells([]) == [])
check("每格：變暗不算閃光", gv.to_cells([(0, 200, 0), (0.1, 20, 10)])[0][2] == 0.0)

# ----- 4 -----
ffmpeg = shutil.which("ffmpeg")
if ffmpeg:
    tmp = tempfile.mkdtemp()
    try:
        path = os.path.join(tmp, "seg000.ts")
        subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:size=160x90:rate=10:duration=2",
                        "-f", "lavfi", "-i", "color=c=white:size=160x90:rate=10:duration=1",
                        "-filter_complex", "[0][1]concat=n=2:v=1", "-c:v", "libx264", "-f", "mpegts", path], check=True)
        got = gv.segment_activity(ffmpeg, path, 100.0)
        busy = [c for c in got if c[3] or c[2] >= gv.FLASH_DELTA]
        check("真的 ffmpeg：時間加上開始秒、每半秒一格", len(got) >= 5 and got[0][0] == 100.0
              and all(abs(b[0] - a[0] - 0.5) < 1e-6 for a, b in zip(got, got[1:])), str(got))
        check("真的 ffmpeg：變白那一格有閃光與切畫面、其他格平靜",
              [c[0] for c in busy] == [102.0] and all(c[1] < 1 for c in got if c[0] != 102.0), str(got))
        check("讀不到的檔：空清單", gv.segment_activity(ffmpeg, os.path.join(tmp, "nope.ts"), 0) == [])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
else:
    print("SKIP 沒有 ffmpeg")
check("指令失敗：空清單", gv.segment_activity("ffmpeg", "x", 0, run=lambda c: (1, TEXT)) == [])
check("開不了 ffmpeg：空清單", gv.segment_activity("ffmpeg", "x", 0, run=lambda c: (_ for _ in ()).throw(OSError())) == [])
check("換掉 runner：照解析", gv.segment_activity("ffmpeg", "x", 10, run=lambda c: (0, TEXT))[1][0] == 10.5)

# ----- 5 -----
vt = gv.VisualTrigger(z=3.0, min_samples=4)
calm = [(t * 0.5, 5.0 + (t % 2), 0.0, False) for t in range(4)]
check("樣本不夠：不判（就算動很大）", vt.feed(calm[:3]) == []
      and gv.VisualTrigger(min_samples=4).feed([(0, 99.0, 0.0, False)]) == [])
few = gv.VisualTrigger(z=3.0, min_samples=4)
few.feed(calm[:3])
check("樣本還差一個：動很大也不判", few.feed([(9.0, 99.0, 0.0, False)]) == [])
vt.feed(calm[3:])
check("動得比平常多很多：激烈", vt.feed([(2.0, 30.0, 0.0, False)]) == [2.0])
check("激烈的不算進基準", len(vt.history) == 4)
check("平常的動：不算", vt.feed([(2.5, 6.0, 0.0, False)]) == [])
check("閃光：算（就算動得不多）", vt.feed([(3.0, 5.0, gv.FLASH_DELTA, False)]) == [3.0])
check("差一點的閃光：不算", vt.feed([(3.5, 5.0, gv.FLASH_DELTA - 1, False)]) == [])
check("切畫面：算", vt.feed([(4.0, 5.0, 0.0, True)]) == [4.0])
still = gv.VisualTrigger(min_samples=4)
still.feed([(t, 0.0, 0.0, False) for t in range(4)])
check("一直不動的畫面：一點點動不算（標準差有下限）", still.feed([(5, 1.0, 0.0, False)]) == []
      and still.feed([(6, 2.0, 0.0, False)]) == [6])
old = gv.VisualTrigger(min_samples=1, baseline=10)
old.feed([(0, 1.0, 0, False), (20, 1.0, 0, False)])
check("基準只留最近的", [t for t, _ in old.history] == [20])

# ----- 6 -----
v = gv.Vote(window=3.0, cooldown=20.0, cap=2)
check("只有聲音：不成立", v.feed([10.0], []) == [])
check("畫面在 3 秒內：成立，時間取晚的", v.feed([], [12.0]) == [12.0])
check("同一聲不再配下一個畫面", v.feed([], [12.5]) == [])
check("冷卻中：不成立", v.feed([20.0], [20.5]) == [])
check("只有畫面：不成立", v.feed([], [40.0]) == [])
check("離太遠：不成立", v.feed([44.0], []) == [] and v.feed([], [47.5]) == [])
check("冷卻過了：成立", v.feed([50.0], [49.0]) == [50.0] and v.remaining == 0)
check("到上限：不再成立", v.feed([80.0], [80.0]) == [])
w = gv.Vote(window=3.0, cooldown=0.0, cap=9)
check("同一批、多組：各自成立", w.feed([1.0, 30.0], [2.0, 31.0]) == [2.0, 31.0])
check("舊的會丟掉（不會留著跟很久以後的配）", w.feed([100.0], []) == [] and w.loud == [100.0] and w.visual == [])

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("畫面活躍度觸發核心（E-15h1）測試全數通過。")

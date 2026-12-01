# -*- coding: utf-8 -*-
"""
剪輯器 E-11j1：預覽上的 9:16 直式框（`subtitle/verticalframe.py`）。

1. 框的位置跟真的輸出同一套算法：16:9 的框寬 = 高×9/16、焦點 0 貼左、1 貼右、0.5 置中；直的片子整個畫面都在框裡。
2. 拖曳：拖了多少（原畫面寬的比例）換算成焦點、夾在 0～1、兩位小數；框不能動（直的片子）時焦點不變。
3. 畫面調整動到形狀（裁切、旋轉、翻轉）就不畫框，只動顏色照畫；讀不懂的調整也不畫。
4. **真的輸出**：左半紅、右半藍的橫片，用 `shorts.cut_vertical_clip` 照焦點 0／1／0.5 輸出，
   輸出畫面的顏色跟框框住的那一段一樣（焦點 0 全紅、1 全藍、0.5 左紅右藍，分界在框算出來的位置）。
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import verticalframe as vf  # noqa: E402

failures = []


def check(name, cond, detail=""):
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        failures.append(name)


def near(a, b, tol=1e-3):
    return abs(a - b) <= tol


print("1. 框的位置")
f = vf.frame(1920, 1080, 0.5)
check("16:9 框寬＝高×9/16", near(f[2], 608 / 1920), f)
check("16:9 框高整個畫面", f[1] == 0 and f[3] == 1.0, f)
check("焦點 0.5 置中", near(f[0] + f[2] / 2, 0.5, 2e-3), f)
check("焦點 0 貼左", vf.frame(1920, 1080, 0)[0] == 0)
f1 = vf.frame(1920, 1080, 1)
check("焦點 1 貼右", near(f1[0] + f1[2], 1.0), f1)
check("超過 1 夾回 1", vf.frame(1920, 1080, 7) == f1)
check("不是數字當 0.5", vf.frame(1920, 1080, "abc") == f)
fv = vf.frame(1080, 1920, 0.0)
check("直的片子整個畫面", fv == (0.0, 0.0, 1.0, 1.0), fv)
fw = vf.frame(720, 1920, 0.3)
check("更窄長：寬吃滿、上下置中", fw[0] == 0 and fw[2] == 1.0 and near(fw[1] + fw[3] / 2, 0.5, 2e-3), fw)
check("量不到尺寸 None", vf.frame(0, 1080, 0.5) is None and vf.frame(None, 1080, 0.5) is None)

print("2. 拖曳")
room = vf.movable(1920, 1080)
check("可移範圍＝1－框寬", near(room, 1 - 608 / 1920), room)
check("直的片子不能移", vf.movable(1080, 1920) == 0.0)
check("往右拖半個可移範圍：0.5→1.0", vf.drag(0.5, room / 2, 1920, 1080) == 1.0)
check("往左拖四分之一：0.5→0.25", vf.drag(0.5, -room / 4, 1920, 1080) == 0.25)
check("拖過頭夾在 0", vf.drag(0.2, -5, 1920, 1080) == 0.0)
check("兩位小數", vf.drag(0.5, 0.0123, 1920, 1080) == round(0.5 + 0.0123 / room, 2))
check("直的片子拖了不變", vf.drag(0.37, 0.4, 1080, 1920) == 0.37)
check("字：偏左", vf.label(0.1) == "直式 9:16｜偏左（焦點 0.10）", vf.label(0.1))
check("字：置中", "置中" in vf.label(0.5) and "偏右" in vf.label(0.9))

print("3. 畫面調整過不畫")
check("沒調整照畫", vf.hidden_reason({}) == "" and vf.hidden_reason(None) == "")
check("只調亮度照畫", vf.hidden_reason({"brightness": 0.3, "saturation": 1.5}) == "")
for adj in ({"crop": [0.1, 0, 0.8, 1]}, {"rotate": 90}, {"flip_h": True}, {"flip_v": True}):
    check(f"{list(adj)[0]} 不畫", "不畫直式框" in vf.hidden_reason(adj), vf.hidden_reason(adj))
check("讀不懂的調整不畫", "不畫直式框" in vf.hidden_reason({"brightness": "x"}))

print("4. 真的輸出跟框對得上")
ffmpeg = shutil.which("ffmpeg")
if not ffmpeg:
    check("要有 ffmpeg", False)
else:
    from subtitle import shorts
    tmp = tempfile.mkdtemp(prefix="vf_")
    src = os.path.join(tmp, "src.mp4")
    subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=640x360:d=1:r=10",
                    "-f", "lavfi", "-i", "color=c=blue:s=320x360:d=1:r=10",
                    "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                    "-filter_complex", "[0][1]overlay=x=320:y=0,format=yuv420p[v]", "-map", "[v]", "-map", "2",
                    "-t", "1", "-c:v", "libx264", "-c:a", "aac", src], check=True)

    def column_colors(path, xs):
        """輸出畫面 0.5 秒那一格，指定橫向比例上的顏色（r, g, b）。"""
        raw = subprocess.run([ffmpeg, "-v", "error", "-ss", "0.5", "-i", path, "-frames:v", "1",
                              "-vf", "scale=100:16,format=rgb24", "-f", "rawvideo", "-"],
                             capture_output=True, check=True).stdout
        row = 8 * 100 * 3
        return [tuple(raw[row + int(x * 99) * 3: row + int(x * 99) * 3 + 3]) for x in xs]

    def red(c):
        return c[0] > 150 and c[2] < 100

    def blue(c):
        return c[2] > 150 and c[0] < 100

    for focus in (0.0, 1.0, 0.5):
        out = os.path.join(tmp, f"v{focus}.mp4")
        shorts.cut_vertical_clip(src, 0.0, 1.0, out, mode="crop", focus_x=focus)
        x, _y, w, _h = vf.frame(640, 360, focus)
        # 原畫面 0.5 的分界落在輸出的哪裡
        seam = (0.5 - x) / w
        xs = (0.05, 0.3, 0.7, 0.95)
        colors = column_colors(out, xs)
        want = ["red" if p < seam else "blue" for p in xs]
        got = ["red" if red(c) else "blue" if blue(c) else str(c) for c in colors]
        check(f"焦點 {focus}：輸出顏色跟框一樣 {want}", got == want, got)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

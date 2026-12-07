# -*- coding: utf-8 -*-
"""
剪輯器 E-13c1：轉場種類從兩種加到八種（subtitle/assemble.py 的 TRANSITIONS）——**真的用 ffmpeg 輸出**看每一種長得對不對。

紅 2 秒 →（轉場 1 秒）→ 藍 2 秒，片長 3 秒；轉場正中間（1.5 秒）那一格：
1. 每一種都輸出得出來、片長 3 秒（重疊算法跟溶接一樣）；每一種都有說明。
2. 白場：中間接近全白。
3. 擦除、左推、右推、柔和擦除：中間那一格左右兩半一紅一藍（方向對）；圓形展開：中間是藍、四個角還是紅。
4. 舊的兩種照舊（溶接中間紅藍各半、黑場的名稱與 ffmpeg 種類不變）；專案檔認得新的種類。
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble, project  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


W, H = 160, 90

if not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 ffmpeg：略過轉場種類的實際輸出")
else:
    tmp = tempfile.mkdtemp()

    def run(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    def frame(path, seconds):
        """第 seconds 秒那一格：W×H 的 [(r, g, b)]。"""
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{seconds:.3f}", "-i", path, "-frames:v", "1",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        return [tuple(raw[i:i + 3]) for i in range(0, W * H * 3, 3)]

    def at(pixels, x, y):
        return pixels[y * W + x]

    def red(c):
        return c[0] > 170 and c[2] < 90

    def blue(c):
        return c[2] > 170 and c[0] < 90

    for name, color in (("r.mp4", "red"), ("b.mp4", "blue")):
        run("-f", "lavfi", "-i", f"color=c={color}:size={W}x{H}:rate=30:d=2", "-f", "lavfi",
            "-i", "sine=frequency=440:d=2", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", os.path.join(tmp, name))

    def render(kind):
        out = os.path.join(tmp, f"{kind}.mp4")
        result = assemble.render({"main": [
            {"path": os.path.join(tmp, "r.mp4"), "out": 2},
            {"path": os.path.join(tmp, "b.mp4"), "out": 2, "transition": {"type": kind, "duration": 1}}]}, out)
        return out, result

    # ----- 1 -----
    check("八種", len(assemble.TRANSITIONS) == 8 and set(assemble.TRANSITION_TIPS) == set(assemble.TRANSITIONS))
    check("每一種的說明都有寫（不是空的、也不只是名稱）",
          all(len(assemble.TRANSITION_TIPS[k]) >= 6 and assemble.TRANSITION_TIPS[k] != v[0]
              for k, v in assemble.TRANSITIONS.items()))
    mids = {}
    for kind in assemble.TRANSITIONS:
        try:
            out, result = render(kind)
            length = assemble.probe_seconds(out)
            ok = result["duration"] == 3.0 and length is not None and abs(length - 3.0) < 0.1
            mids[kind] = frame(out, 1.5)
            before, after = frame(out, 0.3), frame(out, 2.7)
            ok = ok and red(at(before, 80, 45)) and blue(at(after, 80, 45))
            check(f"{assemble.TRANSITIONS[kind][0]}：輸出得出來、片長 3 秒、前紅後藍", ok, f"{result} {length}")
        except (assemble.AssembleError, subprocess.CalledProcessError) as exc:
            check(f"{assemble.TRANSITIONS[kind][0]}：輸出得出來", False, str(exc))

    # ----- 2 -----
    if "fadewhite" in mids:
        c = at(mids["fadewhite"], 80, 45)
        brightest = c
        check("白場：中間接近全白（或比紅藍都亮得多）", min(brightest) > 150, str(c))

    # ----- 3 -----
    def halves(kind):
        px = mids.get(kind)
        return (at(px, 20, 45), at(px, 140, 45)) if px else (None, None)

    left, right = halves("wipeleft")
    check("擦除：下一段（藍）從右往左擦進來：左紅右藍", left and red(left) and blue(right), f"{left} {right}")
    left, right = halves("slideleft")
    check("左推：左紅右藍", left and red(left) and blue(right), f"{left} {right}")
    left, right = halves("slideright")
    check("右推：方向相反，左藍右紅", left and blue(left) and red(right), f"{left} {right}")
    left, right = halves("smoothleft")
    check("柔和擦除：左紅右藍", left and red(left) and blue(right), f"{left} {right}")
    px = mids.get("circleopen")
    check("圓形展開：中間藍、四個角紅", px and blue(at(px, 80, 45)) and all(red(at(px, x, y)) for x, y in
                                                                    ((2, 2), (157, 2), (2, 87), (157, 87))),
          px and str([at(px, 80, 45), at(px, 2, 2)]))

    # ----- 4 -----
    mid = at(mids.get("dissolve", [(0, 0, 0)] * (W * H)), 80, 45)
    check("溶接照舊：中間紅藍各半", 90 < mid[0] < 170 and 90 < mid[2] < 170, str(mid))
    check("舊的名稱與 ffmpeg 種類不變", assemble.TRANSITIONS["dissolve"] == ("溶接", "fade")
          and assemble.TRANSITIONS["fadeblack"] == ("黑場", "fadeblack"))
    check("專案檔認得新的種類", all(k in project.SEAM_TYPES for k in assemble.TRANSITIONS))
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("轉場種類（E-13c1）測試全數通過。")

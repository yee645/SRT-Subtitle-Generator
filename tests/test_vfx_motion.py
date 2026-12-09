# -*- coding: utf-8 -*-
"""
剪輯器 E-13e3：會動的畫面特效——鏡頭推近（Ken Burns）、晃動（subtitle/vfx.py 與 assemble 輸出）。

黑底正中間一塊白方塊（320×180 裡的 80×44）。

1. 濾鏡：推近照這一段的長度與起點算（沒給長度就不套）；晃動先放大再照正弦裁；兩種都不預覽。
2. 真的輸出（ffmpeg）量畫面：
   * 推近 100：第一格跟原本一樣；最後一格白方塊放大到約 1.3 倍；畫面大小不變。
   * 推近照這一段算：疊加素材從第 2 秒才開始，那時候還是原本大小（不是從整支片的 0 秒算起）。
   * 晃動：不同時間的白方塊位置不一樣、偏移不超過 3%×2；畫面大小不變。關掉：不動。
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble, vfx  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
z = vfx.filters([{"kind": "zoom", "amount": 100}], 1080, 4.0, 2.0)
check("推近：每一格照時間放大、從中間裁回原本大小", z == [
    "scale=w='trunc(iw*(1+0.3*clip((t-2)/4,0,1))/2)*2':h='trunc(ih*(1+0.3*clip((t-2)/4,0,1))/2)*2':eval=frame",
    "crop=w=iw:h=ih:x='(trunc(out_w*(1+0.3*clip((t-2)/4,0,1))/2)*2-out_w)/2'"
    ":y='(trunc(out_h*(1+0.3*clip((t-2)/4,0,1))/2)*2-out_h)/2'"], z)
check("推近：沒給長度就不套", vfx.filters([{"kind": "zoom"}], 1080) == []
      and vfx.filters([{"kind": "zoom"}], 1080, 0) == [])
s = vfx.filters([{"kind": "shake", "amount": 50}], 1080, 3.0)
check("晃動：放大 1.03 倍、照正弦裁", len(s) == 2 and s[0].startswith("scale=w='trunc(iw*1.03/2)*2'")
      and "sin(2*PI*1.7*t)" in s[1] and "cos(2*PI*2.3*t)" in s[1], s)
check("名稱、提示、預設強度", vfx.KINDS["zoom"] == "鏡頭推近" and vfx.KINDS["shake"] == "晃動"
      and "Ken Burns" in vfx.TIPS["zoom"] and vfx.DEFAULT_AMOUNT["zoom"] == 50)
check("兩種都不預覽（要照時間動）", {"zoom", "shake"} <= set(vfx.NOT_PREVIEWED))
cmd = " ".join(assemble.build_command(assemble.normalize({"main": [{"path": "a.mp4", "in": 1, "out": 4,
                                                                    "effects": [{"kind": "zoom"}]}]}),
                                      "o.mp4", {"a.mp4": {"video": True, "audio": False}}, canvas=(640, 360, 30)))
check("主片：照這一段的長度（3 秒）、從 0 起算", "clip((t-0)/3,0,1)" in cmd, cmd[:400])

# ----- 2 -----
if not shutil.which("ffmpeg"):
    print("SKIP 沒有 ffmpeg：略過真的輸出")
else:
    tmp = tempfile.mkdtemp()
    W, H = 320, 180
    src = os.path.join(tmp, "box.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"color=c=black:size={W}x{H}:r=25:d=4,drawbox=x=120:y=68:w=80:h=44:color=white:t=fill",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv444p", "-crf", "0", src], check=True)

    def render(timeline):
        out = os.path.join(tmp, "out.mp4")
        assemble.render(assemble.normalize(dict({"width": W, "height": H, "fps": 25}, **timeline)), out)
        return out

    def frame(path, sec):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(sec), "-i", path, "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
        return raw

    def box(raw):
        """白方塊的左右上下邊（亮度 > 128 的範圍）。"""
        xs = [i % W for i, v in enumerate(raw) if v > 128]
        ys = [i // W for i, v in enumerate(raw) if v > 128]
        return (min(xs), max(xs), min(ys), max(ys)) if xs else None

    def size(path):
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0",
                              path], capture_output=True, text=True).stdout.strip()
        return out

    plain = render({"main": [{"path": src, "in": 0, "out": 4}]})
    b0 = box(frame(plain, 2.0))
    check("（準備）白方塊在正中間、80 寬", b0 and abs((b0[1] - b0[0] + 1) - 80) <= 2, b0)
    zoom = render({"main": [{"path": src, "in": 0, "out": 4, "effects": [{"kind": "zoom", "amount": 100}]}]})
    first, last = box(frame(zoom, 0.0)), box(frame(zoom, 3.95))
    check("推近：第一格跟原本一樣大", first and abs((first[1] - first[0]) - (b0[1] - b0[0])) <= 2, (first, b0))
    width = last[1] - last[0] + 1 if last else 0
    check("推近：最後一格放大到約 1.3 倍、還在正中間", last and 98 <= width <= 108
          and abs((last[0] + last[1]) / 2 - (b0[0] + b0[1]) / 2) <= 2, (last, width))
    check("推近：畫面大小不變", size(zoom) == f"{W},{H}", size(zoom))
    # 疊加：同一支片從第 2 秒放上去、2 秒長；推近照這一段算，第 2 秒時還是原本大小
    over = render({"main": [{"path": src, "in": 0, "out": 4, "effects": [{"kind": "mono"}]}],
                   "overlays": [{"path": src, "at": 2.0, "in": 0, "out": 2, "rect": [0, 0, 1, 1],
                                 "effects": [{"kind": "zoom", "amount": 100}]}]})
    o_start, o_end = box(frame(over, 2.02)), box(frame(over, 3.95))
    check("疊加的推近照這一段：剛放上去時還是原本大小", o_start and abs((o_start[1] - o_start[0]) - (b0[1] - b0[0])) <= 3,
          o_start)
    check("疊加的推近：這一段結束時放大", o_end and (o_end[1] - o_end[0]) >= (b0[1] - b0[0]) + 15, o_end)
    shake = render({"main": [{"path": src, "in": 0, "out": 4, "effects": [{"kind": "shake", "amount": 100}]}]})
    spots = [box(frame(shake, t)) for t in (0.3, 0.7, 1.1, 1.5, 1.9)]
    centers = [((s[0] + s[1]) / 2, (s[2] + s[3]) / 2) for s in spots]
    moved = max(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a in centers for b in centers)
    check("晃動：不同時間的位置不一樣", moved >= 4, centers)
    check("晃動：偏移不大（3%×2 以內，放大 1.06 倍）", all(abs(c[0] - W / 2) <= W * 0.06 + 2
                                                    and abs(c[1] - H / 2) <= H * 0.06 + 2 for c in centers), centers)
    check("晃動：畫面大小不變", size(shake) == f"{W},{H}")
    still = render({"main": [{"path": src, "in": 0, "out": 4, "effects": [{"kind": "shake", "on": False}]}]})
    check("關掉：不動", box(frame(still, 0.3)) == box(frame(still, 1.1)) == b0)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("會動的畫面特效（E-13e3）測試全數通過。")

# -*- coding: utf-8 -*-
"""
剪輯器 E-13c3b2b：〔預覽這個轉場〕的核心（subtitle/seampreview.py）。介面在 test_qt_seam_preview.py。

1. preview_keep：前一段的尾巴、下一段的開頭各 2×長度＋PAD 秒，不超出原本那段；接縫編號不對拋錯。
2. preview_plan：種類與長度照那個接縫自己的（個別長度、整支長度）；長度照輸出時一樣縮到放得下，
   而且預覽裡不會再被縮；片長＝兩段加起來減掉轉場；轉場從第幾秒開始。
3. 硬切的接縫、放不下轉場的、接縫不存在拋 SeamPreviewError（是 ValueError）。
4. 真的產生：片長對、轉場正中間顏色是前後兩種各半。
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import assemble, seampreview  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def raises(fn, error=seampreview.SeamPreviewError):
    try:
        fn()
    except error:
        return True
    return False


keep = [(0.0, 4.0), (5.0, 9.0), (10.0, 14.0), (15.0, 15.15)]
main = {"main": [{"path": "x.mp4", "in": 0.0, "out": 20.0}]}

# ----- 1 -----
check("各 2×長度＋PAD 秒", seampreview.preview_keep(keep, 1, 0.5) == [(2.0, 4.0), (5.0, 7.0)],
      str(seampreview.preview_keep(keep, 1, 0.5)))
check("不超出原本那段", seampreview.preview_keep(keep, 2, 2.0, pad=1.0) == [(5.0, 9.0), (10.0, 14.0)])
check("pad 可以改", seampreview.preview_keep(keep, 1, 0.5, pad=0.5) == [(2.5, 4.0), (5.0, 6.5)])
check("接縫編號不對拋錯", raises(lambda: seampreview.preview_keep(keep, 0, 0.5))
      and raises(lambda: seampreview.preview_keep(keep, 4, 0.5))
      and raises(lambda: seampreview.preview_keep(keep, True, 0.5))
      and raises(lambda: seampreview.preview_keep(keep, 1.0, 0.5)))
check("SeamPreviewError 是 ValueError", issubclass(seampreview.SeamPreviewError, ValueError))

# ----- 2 -----
mixed = {"type": "dissolve", "duration": 0.5, "seams": [{"at": 10.0, "type": "wipeleft", "duration": 1.2}]}
info = seampreview.preview_plan(main, keep, mixed, 2)
check("種類與長度照那個接縫自己的", info["type"] == "wipeleft" and info["seconds"] == 1.2, str(info))
check("預覽的時間軸：兩段、第二段帶轉場",
      len(info["timeline"]["main"]) == 2 and info["timeline"]["main"][1]["transition"] == {"type": "wipeleft",
                                                                                          "duration": 1.2},
      str(info["timeline"]["main"]))
check("片長＝兩段加起來減掉轉場", abs(info["length"] - (3.4 + 3.4 - 1.2)) < 1e-6
      and abs(assemble.main_duration(info["timeline"]) - info["length"]) < 1e-6, str(info["length"]))
check("轉場從第幾秒開始", abs(info["at"] - (3.4 - 1.2)) < 1e-6, str(info["at"]))
whole = seampreview.preview_plan(main, keep, mixed, 1)
check("沒個別設定的照整支", whole["type"] == "dissolve" and whole["seconds"] == 0.5)
check("normalize 過（有 width／height 之類的欄位也不怕）", info["timeline"]["main"][0]["path"] == "x.mp4")
tight = [(0.0, 1.5), (5.0, 9.0)]
small = seampreview.preview_plan(main, tight, {"type": "dissolve", "duration": 2.0}, 1)
want = int((1.5 - assemble.MIN_CLIP) / 2 * 1000) / 1000
check("長度照輸出時一樣縮到放得下", small["seconds"] == want
      and assemble.seam_durations(main, tight, {"type": "dissolve", "duration": 2.0})[1] == want, str(small))
long = seampreview.preview_plan(main, [(0.0, 9.0), (10.0, 19.0)], {"type": "dissolve", "duration": 2.0}, 1)
check("夠長的時候預覽裡不會再被縮", long["seconds"] == 2.0, str(long))

# ----- 3 -----
def message(fn):
    try:
        fn()
    except seampreview.SeamPreviewError as exc:
        return str(exc)
    return ""


check("硬切的接縫：原因寫硬切", "硬切" in message(lambda: seampreview.preview_plan(main, keep, {"type": "", "duration": 0.5}, 1))
      and "硬切，沒有轉場" in message(lambda: seampreview.preview_plan(main, keep, {
          "type": "dissolve", "duration": 0.5, "seams": [{"at": 5.0, "type": ""}]}, 1)))
check("硬切的接縫拋錯", raises(lambda: seampreview.preview_plan(main, keep, {"type": "", "duration": 0.5}, 1))
      and raises(lambda: seampreview.preview_plan(main, keep, None, 1))
      and raises(lambda: seampreview.preview_plan(main, keep, {"type": "dissolve", "duration": 0.5,
                                                               "seams": [{"at": 5.0, "type": ""}]}, 1)))
check("放不下轉場拋錯", raises(lambda: seampreview.preview_plan(main, keep, {"type": "dissolve", "duration": 0.5}, 3)))
check("接縫不存在拋錯", raises(lambda: seampreview.preview_plan(main, keep, mixed, 0))
      and raises(lambda: seampreview.preview_plan(main, keep, mixed, 9)))

# ----- 4 -----
if not shutil.which("ffmpeg"):
    print("SKIP 沒有 ffmpeg：略過真的產生")
else:
    tmp = tempfile.mkdtemp()
    src = os.path.join(tmp, "src.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:size=320x180:rate=30:d=4",
                    "-f", "lavfi", "-i", "color=c=0x00ff00:size=320x180:rate=30:d=4",
                    "-f", "lavfi", "-i", "sine=frequency=150:sample_rate=48000:d=8",
                    "-filter_complex", "[0:v][1:v]concat=n=2:v=1[v]", "-map", "[v]", "-map", "2:a",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", src], check=True)
    real = {"main": [{"path": src, "in": 0.0, "out": 8.0}]}
    info = seampreview.preview_plan(real, [(0.0, 3.5), (4.5, 8.0)], {"type": "dissolve", "duration": 0.6}, 1)
    out = os.path.join(tmp, "p.mp4")
    assemble.render(info["timeline"], out)
    got = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out],
                               capture_output=True, text=True).stdout.strip() or 0)
    check("真的產生：片長對", abs(got - info["length"]) < 0.1, f"{got} {info['length']}")
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(info["at"] + info["seconds"] / 2), "-i", out,
                          "-frames:v", "1", "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True).stdout
    color = tuple(raw[:3])
    check("轉場正中間紅綠各半", len(color) == 3 and abs(color[0] - 128) < 45 and abs(color[1] - 128) < 45, str(color))
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("〔預覽這個轉場〕（E-13c3b2b）核心測試全數通過。")

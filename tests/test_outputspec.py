# -*- coding: utf-8 -*-
"""
剪輯器 E-11f：輸出規格（`subtitle/outputspec.py`）與 `assemble.render(spec=…)`。
1. normalize：不認得、沒給、不是 dict 都用預設；預設＝原尺寸、原本幀率、標準、192k。
2. 預設不改任何 ffmpeg 參數：build_command 給 spec=None 與給預設，指令跟以前一模一樣（CRF 20、192k、沒有縮放）。
3. 參數：品質 → CRF 18／20／26；聲音 → 128k／192k／256k；縮放（短邊、不放大、取偶數）＋幀率放在最後。
4. output_size：橫的、直的、比目標小不放大、奇數取偶數；不知道原尺寸 None。
5. summary：預設講「照原片」；其他寫齊四項。
6. 真的輸出（有 ffmpeg 時）：1920x1080 → 720p、30 格；直的 1080x1920 → 寬 720；小的 640x360 → 照原尺寸；
   render 回傳的尺寸、幀率跟檔案一致。
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble  # noqa: E402
from subtitle import outputspec as os_  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
check("預設", os_.normalize(None) == {"resolution": "source", "fps": "source", "quality": "standard", "audio": "192"})
check("不認得的、型別不對的用預設", os_.normalize({"resolution": "4k", "fps": 30, "quality": "high", "audio": None})
      == {"resolution": "source", "fps": "30", "quality": "high", "audio": "192"})
check("is_default", os_.is_default({}) and not os_.is_default({"quality": "small"}))

# ----- 2 -----
tl = assemble.normalize({"main": [{"path": "/m.mp4", "in": 0, "out": 2}]})
media = {"/m.mp4": {"video": True, "audio": True}}
old = assemble.build_command(tl, "o.mp4", media, (640, 360, 30))
check("預設：spec=None 跟給預設的指令一樣", old == assemble.build_command(tl, "o.mp4", media, (640, 360, 30), spec=os_.DEFAULT))
check("預設：CRF 20、192k、沒有縮放、沒有改幀率（照以前）", "-crf" in old and old[old.index("-crf") + 1] == "20"
      and old[old.index("-b:a") + 1] == "192k" and "vspec" not in " ".join(old))

# ----- 3 -----
cmd = assemble.build_command(tl, "o.mp4", media, (640, 360, 30),
                             spec={"resolution": "720p", "fps": "60", "quality": "high", "audio": "256"})
graph = cmd[cmd.index("-filter_complex") + 1]
check("品質高：CRF 18；聲音 256k", cmd[cmd.index("-crf") + 1] == "18" and cmd[cmd.index("-b:a") + 1] == "256k")
check("縮放＋幀率放在最後、輸出用它", graph.endswith(",fps=60[vspec]") and "scale=" in graph.split(";")[-1]
      and cmd[cmd.index("-map") + 1] == "[vspec]", graph[-200:])
check("CRF 對照", [os_.video_args({"quality": q})[-1] for q in ("high", "standard", "small")] == ["18", "20", "26"])
check("聲音對照", [os_.audio_args({"audio": a})[-1] for a in ("128", "192", "256")] == ["128k", "192k", "256k"])
check("只改幀率：不縮放", os_.video_filter({"fps": "30"}) == "fps=30")
check("縮放式子：短邊、不放大（min）、取偶數（2*trunc）", "min(ih,1080)" in os_.video_filter({"resolution": "1080p"})
      and "2*trunc" in os_.video_filter({"resolution": "1080p"}))

# ----- 4 -----
r720 = {"resolution": "720p"}
check("橫的 1920x1080 → 1280x720", os_.output_size(1920, 1080, r720) == (1280, 720))
check("直的 1080x1920 → 720x1280（短邊是寬）", os_.output_size(1080, 1920, r720) == (720, 1280))
check("比目標小：不放大", os_.output_size(640, 360, {"resolution": "1080p"}) == (640, 360))
check("取偶數", os_.output_size(1366, 768, r720) == (1280, 720) and os_.output_size(721, 1001, r720)[0] % 2 == 0)
check("高是奇數：取偶數", os_.output_size(1001, 721, {"resolution": "1080p"}) == (1000, 720),
      str(os_.output_size(1001, 721, {"resolution": "1080p"})))
check("原尺寸：照原片", os_.output_size(1918, 1080, {}) == (1918, 1080))
check("不知道原尺寸：None", os_.output_size(0, 1080, r720) is None)

# ----- 5 -----
check("summary：預設講照原片", "照原片" in os_.summary({}))
check("summary：寫齊四項", os_.summary({"resolution": "1080p", "fps": "60", "quality": "small", "audio": "128"})
      == "1080p、60 格／秒、品質檔案小、聲音 128k")
check("summary：只改品質時講原本的幀率", os_.summary({"quality": "high"}) == "原尺寸、原本的幀率、品質高、聲音 192k")

# ----- 6 -----
if shutil.which("ffmpeg"):
    tmp = tempfile.mkdtemp()

    def make(name, size):
        path = os.path.join(tmp, name)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={size}:r=25:d=1.5",
                        "-f", "lavfi", "-i", "sine=duration=1.5", "-c:v", "libx264", "-preset", "ultrafast",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path], check=True)
        return path

    def probe(path):
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=width,height,r_frame_rate", "-of", "csv=p=0", path],
                             capture_output=True, text=True).stdout.strip().split(",")
        return int(out[0]), int(out[1]), out[2]

    spec = {"resolution": "720p", "fps": "30", "quality": "small", "audio": "128"}
    for name, size, want in (("wide.mp4", "1920x1080", (1280, 720)), ("tall.mp4", "1080x1920", (720, 1280)),
                             ("small.mp4", "640x360", (640, 360)), ("smalltall.mp4", "540x960", (540, 960))):
        src = make(name, size)
        out = os.path.join(tmp, "out_" + name)
        result = assemble.render({"main": [{"path": src, "in": 0, "out": 1.5}]}, out, spec=spec)
        got = probe(out)
        check(f"真的輸出 {size}：尺寸 {want[0]}x{want[1]}、30 格", got == (want[0], want[1], "30/1"), str(got))
        check(f"真的輸出 {size}：回傳的尺寸、幀率跟檔案一致", (result["width"], result["height"], result["fps"])
              == (want[0], want[1], 30), str(result))
else:
    print("SKIP 真的輸出（沒有 ffmpeg）")

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

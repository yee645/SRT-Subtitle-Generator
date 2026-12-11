# -*- coding: utf-8 -*-
"""
剪輯器 E-13h2b1：專案畫面比例的核心（subtitle/canvasaspect.py、subtitle/project.py 的 "aspect"）。

1. 代號：不認得的、沒給的都是照原片；名字。
2. 畫布大小：短邊跟原片一樣、取偶數；橫的片子換 9:16／1:1／4:5，直的片子換 16:9；照原片、量不到尺寸回傳 None。
3. 主片在畫布裡的位置：縮進去、置中、不裁切（上下或左右補黑邊）。
4. 時間軸加 width／height（照原片不動）；assemble 收 aspect（不認得拋錯、剪完照帶）。
5. 專案存讀：照原片不寫、其他的存得回來；不認得的拋錯。
6. 真的輸出（有 ffmpeg 時）：320×180 換 9:16 → 180×320，中間是畫面、上下是黑邊；白方塊在預覽算的位置。
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import assemble, canvasaspect, project  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def error_of(fn, *a, **k):
    try:
        fn(*a, **k)
    except Exception as exc:  # noqa: BLE001
        return exc
    return None


ca = canvasaspect

# ----- 1 -----
check("代號照原樣", [ca.normalize(k) for k, _n, _r in ca.ASPECTS] == ["source", "16:9", "9:16", "1:1", "4:5"])
check("不認得的、沒給的照原片", ca.normalize("21:9") == "source" and ca.normalize(None) == "source"
      and ca.normalize(916) == "source" and ca.normalize(["9:16"]) == "source")
check("名字", ca.label("9:16") == "9:16 直式" and ca.label("亂寫") == "照原片")

# ----- 2 -----
check("橫的換 9:16：短邊一樣", ca.canvas_size(1920, 1080, "9:16") == (1080, 1920))
check("橫的換 1:1", ca.canvas_size(1920, 1080, "1:1") == (1080, 1080))
check("橫的換 4:5", ca.canvas_size(1920, 1080, "4:5") == (1080, 1350))
check("橫的換 16:9 是自己", ca.canvas_size(1920, 1080, "16:9") == (1920, 1080))
check("直的換 16:9", ca.canvas_size(1080, 1920, "16:9") == (1920, 1080))
check("4:3 換 16:9：高是短邊", ca.canvas_size(640, 480, "16:9") == (852, 480), str(ca.canvas_size(640, 480, "16:9")))
check("取偶數", all(v % 2 == 0 for v in ca.canvas_size(1281, 721, "9:16")), str(ca.canvas_size(1281, 721, "9:16")))
check("照原片：None", ca.canvas_size(1920, 1080, "source") is None and ca.canvas_size(1920, 1080, "亂寫") is None)
check("量不到尺寸：None", ca.canvas_size(None, 1080, "9:16") is None and ca.canvas_size(0, 1080, "1:1") is None
      and ca.canvas_size("x", 1, "1:1") is None)

# ----- 3 -----
x, y, w, h = ca.video_rect(1920, 1080, 1080, 1920)
check("橫片進直畫布：寬滿、高置中", (x, w) == (0.0, 1.0) and abs(h - 0.31640625) < 1e-6 and abs(y - (1 - h) / 2) < 1e-6,
      str((x, y, w, h)))
x, y, w, h = ca.video_rect(1080, 1920, 1920, 1080)
check("直片進橫畫布：高滿、寬置中", (y, h) == (0.0, 1.0) and abs(w - 0.31640625) < 1e-6 and abs(x - (1 - w) / 2) < 1e-6,
      str((x, y, w, h)))
check("同比例：整個畫布", ca.video_rect(1920, 1080, 1280, 720) == (0.0, 0.0, 1.0, 1.0))
check("量不到：整個畫布", ca.video_rect(0, 1080, 1080, 1920) == (0.0, 0.0, 1.0, 1.0)
      and ca.video_rect(None, 1, 1, 1) == (0.0, 0.0, 1.0, 1.0))

# ----- 4 -----
tl = {"main": [{"path": "a.mp4", "out": 3.0}]}
check("加 width／height、不動原本", ca.with_canvas(tl, 1920, 1080, "1:1") == dict(tl, width=1080, height=1080)
      and "width" not in tl)
check("照原片不動", ca.with_canvas(tl, 1920, 1080, "source") is tl)
check("assemble 收這個畫布", assemble.canvas_size(assemble.normalize(ca.with_canvas(tl, 1920, 1080, "9:16")))[:2]
      == (1080, 1920))

check("assemble 留著 aspect、照原片不留", assemble.normalize(dict(tl, aspect="9:16"))["aspect"] == "9:16"
      and "aspect" not in assemble.normalize(dict(tl, aspect="source")) and "aspect" not in assemble.normalize(tl))
check("assemble 不認得的 aspect 拋錯", isinstance(error_of(assemble.normalize, dict(tl, aspect="21:9")), assemble.AssembleError))
check("剪完照樣帶 aspect", assemble.apply_cuts(assemble.normalize(dict(tl, aspect="4:5")), [(0.0, 1.0), (2.0, 3.0)])
      .get("aspect") == "4:5")

# ----- 5 -----
state = project.new_state()
check("沒寫：照原片", "aspect" not in project.normalize_state(state))
check("照原片不寫", "aspect" not in project.normalize_state(dict(state, aspect="source")))
check("9:16 留著", project.normalize_state(dict(state, aspect="9:16"))["aspect"] == "9:16")
check("不認得的拋錯", isinstance(error_of(project.normalize_state, dict(state, aspect="21:9")), project.ProjectError)
      and isinstance(error_of(project.normalize_state, dict(state, aspect=1.0)), project.ProjectError))
tmp = tempfile.mkdtemp()
path = os.path.join(tmp, "專案.srtproj")
doc = project.to_document(dict(state, aspect="4:5"), path)
check("存進檔案", doc.get("aspect") == "4:5")
back, _missing = project.from_document(doc, path)
check("讀回來", back.get("aspect") == "4:5")
plain = project.to_document(state, path)
check("照原片：檔案裡沒有這一項（舊程式照開）", "aspect" not in plain
      and "aspect" not in project.from_document(plain, path)[0])
shutil.rmtree(tmp, ignore_errors=True)

# ----- 6 -----
if not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 ffmpeg：略過真的輸出")
else:
    tmp = tempfile.mkdtemp()
    src = os.path.join(tmp, "base.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=gray:size=320x180:rate=30,drawbox=x=150:y=80:w=20:h=20:c=white:t=fill", "-t", "1",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", src], check=True)
    out = os.path.join(tmp, "out.mp4")
    result = assemble.render(ca.with_canvas({"main": [{"path": src, "out": 1.0}]}, 320, 180, "9:16"), out)
    check("真的輸出：180×320", (result["width"], result["height"]) == (180, 320), str(result))
    out2 = os.path.join(tmp, "out2.mp4")
    result2 = assemble.render({"main": [{"path": src, "out": 1.0}], "aspect": "1:1"}, out2)
    check("時間軸帶 aspect：assemble 自己照第一段算畫布（180×180）", (result2["width"], result2["height"]) == (180, 180),
          str(result2))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "0.5", "-i", out, "-frames:v", "1", "-f", "rawvideo",
                          "-pix_fmt", "gray", "pipe:1"], capture_output=True, check=True).stdout
    W, H = 180, 320

    def px(x, y):
        return raw[y * W + x]

    rx, ry, rw, rh = ca.video_rect(320, 180, W, H)
    top, bottom = int(ry * H), int((ry + rh) * H)
    check("上下是黑邊", px(90, 5) < 30 and px(90, H - 5) < 30 and px(90, top - 4) < 30, str((px(90, 5), px(90, top - 4))))
    check("中間是畫面（灰）", 90 < px(10, (top + bottom) // 2) < 160, str(px(10, (top + bottom) // 2)))
    whites = [y for y in range(H) if px(90, y) > 200]
    want = ry * H + rh * H * 90 / 180  # 原片白方塊中心在 y=90（高 180）
    check("白方塊在預覽算的位置（差 3 像素內）", whites and abs((whites[0] + whites[-1]) / 2 - want) <= 3,
          str((whites[:1], whites[-1:], want)))
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("專案畫面比例（E-13h2b1）核心測試全數通過。")

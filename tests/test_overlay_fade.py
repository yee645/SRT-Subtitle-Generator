# -*- coding: utf-8 -*-
"""
剪輯器 E-12c：疊加畫面每段自己的淡入淡出（`assemble` 的 `fade_in`／`fade_out`）。

1. normalize：0～MAX_FADE 秒收下；0 或省略不記；負的、太長、不是數字說清楚；加起來比這段長時照比例縮到剛好。
2. overlay_fades：壞掉的值當 0、照長度縮。
3. overlay_alpha（預覽用）：開頭透明、淡入一半是一半、中間是不透明度、淡出到尾巴歸零；乘上不透明度。
4. 分割：前段留淡入、後段留淡出（切開的地方不淡）。
5. 指令：有淡入淡出才多 fade 濾鏡（alpha、輸出的時間）；片尾剪掉的照剪完的長度算。
6. 真的輸出：藍底蓋紅、淡入 1 秒 → 一半時是紅藍各半、淡完是紅、淡出完是藍。
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def error_of(fn, *a, **k):
    try:
        fn(*a, **k)
    except Exception as exc:  # noqa: BLE001
        return str(exc)
    return None


def tl(*overlays, total=10.0):
    return {"main": [{"path": "a.mp4", "out": total}],
            "overlays": [dict({"path": "o.png", "at": 1.0, "duration": 4.0}, **o) for o in overlays]}


# ----- 1 -----
ov = assemble.normalize(tl({"fade_in": 0.5, "fade_out": "1.25"}, {}, {"fade_in": 0, "fade_out": 0.0}))["overlays"]
check("淡入淡出收下（字串也收）", (ov[0].get("fade_in"), ov[0].get("fade_out")) == (0.5, 1.25), ov[0])
check("省略：不記", "fade_in" not in ov[1] and "fade_out" not in ov[1], ov[1])
check("0：不記", "fade_in" not in ov[2] and "fade_out" not in ov[2], ov[2])
for key, label in (("fade_in", "淡入"), ("fade_out", "淡出")):
    for bad in (-0.1, assemble.MAX_FADE + 0.1):
        err = error_of(assemble.normalize, tl({key: bad}))
        check(f"{label} {bad}：說要在範圍裡", err is not None and label in err and f"{assemble.MAX_FADE:g}" in err, err)
    err = error_of(assemble.normalize, tl({key: "慢慢"}))
    check(f"{label}不是數字：說清楚", err is not None and key in err, err)
ov = assemble.normalize(tl({"fade_in": 3.0, "fade_out": 3.0}))["overlays"][0]
check("加起來比這段長：照比例縮到剛好（4 秒 → 2＋2）", (ov["fade_in"], ov["fade_out"]) == (2.0, 2.0), ov)

# ----- 2 -----
check("overlay_fades：壞掉的值當 0", assemble.overlay_fades({"fade_in": "x", "fade_out": float("nan")}, 5) == {})
check("overlay_fades：負的當 0、太長夾到 MAX_FADE", assemble.overlay_fades({"fade_in": -1, "fade_out": 99}, 100)
      == {"fade_out": assemble.MAX_FADE})
check("overlay_fades：照長度照比例縮", assemble.overlay_fades({"fade_in": 1, "fade_out": 3}, 2) == {"fade_in": 0.5,
                                                                                         "fade_out": 1.5})

# ----- 3 -----
item = {"path": "o.png", "at": 1.0, "duration": 4.0, "fade_in": 1.0, "fade_out": 2.0}
alpha = [assemble.overlay_alpha(item, t, 10) for t in (0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 4.5, 5.0)]
check("overlay_alpha：前後 0、淡入一半 0.5、中間 1、淡出一路降", alpha == [0.0, 0.0, 0.5, 1.0, 1.0, 0.5, 0.25, 0.0],
      alpha)
check("overlay_alpha：乘上不透明度", assemble.overlay_alpha(dict(item, opacity=0.4), 1.5, 10) == 0.2)
check("overlay_alpha：沒淡入淡出＝不透明度", assemble.overlay_alpha({"path": "o.png", "at": 0, "opacity": 0.6}, 1, 10)
      == 0.6)
check("overlay_alpha：片尾剪掉的照剪完的長度淡出", assemble.overlay_alpha(item, 3.0, 4.0) == 0.5)

# ----- 4 -----
head, tail = assemble.split_item("overlays", item, 3.0, 10)
check("分割：前段留淡入、沒有淡出", head.get("fade_in") == 1.0 and "fade_out" not in head, head)
check("分割：後段留淡出、沒有淡入", tail.get("fade_out") == 2.0 and "fade_in" not in tail, tail)
check("分割：原本的不動", item.get("fade_in") == 1.0 and item.get("fade_out") == 2.0)

# ----- 5 -----
media = {"a.mp4": {"video": True, "audio": False}}


def graph(timeline):
    cmd = assemble.build_command(assemble.normalize(timeline), "o.mp4", media, (640, 360, 30))
    return cmd[cmd.index("-filter_complex") + 1]


g = graph(tl({"fade_in": 0.5, "fade_out": 1.0}, {}))
check("指令：淡入從 at 開始、淡出到這段的尾巴，都只動 alpha",
      "[ov0]format=yuva420p,fade=t=in:st=1:d=0.5:alpha=1,fade=t=out:st=4:d=1:alpha=1[ovo0]" in g, g)
check("指令：沒淡的那段照舊", "[base1][ov1]overlay=" in g and "ovo1" not in g, g)
g = graph(tl({"opacity": 0.5, "fade_in": 0.5}))
check("指令：不透明度與淡入接在同一串", "format=yuva420p,colorchannelmixer=aa=0.5,fade=t=in:st=1:d=0.5:alpha=1" in g, g)
g = graph(tl({"at": 8.0, "fade_out": 1.0}))
check("指令：片尾剪掉的（10 秒片、8 秒開始的 4 秒圖）淡出照剪完的 2 秒算", "fade=t=out:st=9:d=1:alpha=1" in g, g)
check("指令：都沒淡：沒有 fade 濾鏡", "alpha=1" not in graph(tl({}, {})))

# ----- 6 -----
if not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 ffmpeg：略過真的輸出")
else:
    tmp = tempfile.mkdtemp()

    def run(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    def p(name):
        return os.path.join(tmp, name)

    run("-f", "lavfi", "-i", "color=c=blue:size=320x180:rate=30", "-t", "5", "-c:v", "libx264",
        "-preset", "ultrafast", "-pix_fmt", "yuv420p", p("base.mp4"))
    run("-f", "lavfi", "-i", "color=c=red:size=64x64", "-frames:v", "1", p("red.png"))

    def pixel(path, t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
                             capture_output=True, check=True).stdout
        i = (90 * 320 + 160) * 3
        return tuple(raw[i:i + 3])

    out = p("out.mp4")
    assemble.render({"main": [{"path": p("base.mp4"), "out": 5.0}],
                     "overlays": [{"path": p("red.png"), "at": 1.0, "duration": 3.0, "fade_in": 1.0,
                                   "fade_out": 1.0}]}, out)
    half, full, gone = pixel(out, 1.5), pixel(out, 2.5), pixel(out, 4.5)
    check("真的輸出：淡入一半是紅藍各半", 90 <= half[0] <= 165 and 90 <= half[2] <= 165, half)
    check("真的輸出：淡完是紅", full[0] > 200 and full[2] < 60, full)
    check("真的輸出：淡出完回到藍", gone[2] > 200 and gone[0] < 60, gone)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

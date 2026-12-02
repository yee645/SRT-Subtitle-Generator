# -*- coding: utf-8 -*-
"""
剪輯器 E-12b：疊加畫面的不透明度（`assemble` 的 `opacity`）。

1. normalize：0.1～1 收下（四捨五入到兩位）；1 或省略不記（以前的專案一模一樣）；超出範圍、不是數字說清楚。
2. overlay_opacity：給預覽與屬性面板用，壞掉的值當 1、夾在 0.1～1。
3. 指令：有調的那段才多一段 colorchannelmixer（整個框變淡），沒調的照舊。
4. 真的輸出：藍底上蓋滿紅色、不透明度 50% → 畫面是紅藍各半的紫；100% 是紅；另一段沒調的照舊不透明。
5. 專案：存進去讀回來一樣；不合理的值讀不進來。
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


def error_of(fn, *a, **k):
    try:
        fn(*a, **k)
    except Exception as exc:  # noqa: BLE001
        return str(exc)
    return None


def tl(*overlays):
    return {"main": [{"path": "a.mp4", "out": 10.0}],
            "overlays": [dict({"path": "o.png", "at": 1.0}, **o) for o in overlays]}


# ----- 1 -----
n = assemble.normalize(tl({"opacity": 0.456}, {}, {"opacity": 1.0}, {"opacity": "0.3"}))
ov = n["overlays"]
check("0.456 收下、四捨五入到兩位", ov[0].get("opacity") == 0.46, ov[0])
check("省略：不記", "opacity" not in ov[1], ov[1])
check("1：不記（跟以前一模一樣）", "opacity" not in ov[2], ov[2])
check("字串的數字也收", ov[3].get("opacity") == 0.3, ov[3])
check("最淡 10% 收", assemble.normalize(tl({"opacity": 0.1}))["overlays"][0]["opacity"] == 0.1)
for bad in (0.05, 0.0, -1, 1.5):
    err = error_of(assemble.normalize, tl({"opacity": bad}))
    check(f"{bad}：說不透明度要在範圍裡", err is not None and "不透明度" in err and "10%" in err, err)
err = error_of(assemble.normalize, tl({"opacity": "半透明"}))
check("不是數字：說清楚", err is not None and "opacity" in err, err)

# ----- 2 -----
check("overlay_opacity：沒給是 1", assemble.overlay_opacity({}) == 1.0)
check("overlay_opacity：照給的", assemble.overlay_opacity({"opacity": 0.35}) == 0.35)
check("overlay_opacity：壞掉的當 1", all(assemble.overlay_opacity({"opacity": v}) == 1.0
                                       for v in ("x", None, float("nan"))))
check("overlay_opacity：夾在 0.1～1", assemble.overlay_opacity({"opacity": 0.01}) == assemble.OPACITY_MIN
      and assemble.overlay_opacity({"opacity": 3}) == 1.0)

# ----- 3 -----
media = {"a.mp4": {"video": True, "audio": False}}


def graph(timeline):
    cmd = assemble.build_command(assemble.normalize(timeline), "o.mp4", media, (640, 360, 30))
    return cmd[cmd.index("-filter_complex") + 1]


g = graph(tl({"opacity": 0.5}, {}))
check("調了的那段：整個框變淡", "[ov0]format=yuva420p,colorchannelmixer=aa=0.5[ovo0]" in g
      and "[base0][ovo0]overlay=" in g, g)
check("沒調的那段照舊", "[base1][ov1]overlay=" in g and "ovo1" not in g, g)
check("都沒調：沒有 colorchannelmixer", "colorchannelmixer" not in graph(tl({}, {})))

# ----- 5 -----
state = project.new_state()
state["media"] = os.path.join(tempfile.gettempdir(), "a.mp4")
state["tracks"]["overlays"] = [{"path": "o.png", "at": 1.0, "opacity": 0.4}]
proj = os.path.join(tempfile.gettempdir(), "p.srtproj")
back = project.from_document(project.to_document(project.normalize_state(state), proj), proj)
back = back[0] if isinstance(back, tuple) else back
check("專案：存進去讀回來不透明度一樣", back["tracks"]["overlays"][0].get("opacity") == 0.4, back["tracks"])
state["tracks"]["overlays"][0]["opacity"] = 2
err = error_of(project.normalize_state, state)
check("專案：不合理的不透明度擋下", err is not None and "不透明度" in err, err)

# ----- 4 -----
if not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 ffmpeg：略過真的輸出")
else:
    tmp = tempfile.mkdtemp()

    def run(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    def p(name):
        return os.path.join(tmp, name)

    run("-f", "lavfi", "-i", "color=c=blue:size=320x180:rate=30", "-t", "4", "-c:v", "libx264",
        "-preset", "ultrafast", "-pix_fmt", "yuv420p", p("base.mp4"))
    run("-f", "lavfi", "-i", "color=c=red:size=64x64", "-frames:v", "1", p("red.png"))

    def pixel(path, t, x, y):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
                             capture_output=True, check=True).stdout
        i = (y * 320 + x) * 3
        return tuple(raw[i:i + 3])

    timeline = {"main": [{"path": p("base.mp4"), "out": 4.0}],
                "overlays": [{"path": p("red.png"), "at": 0.5, "duration": 1.0, "opacity": 0.5},
                             {"path": p("red.png"), "at": 2.0, "duration": 1.0}]}
    out = p("out.mp4")
    assemble.render(timeline, out)
    half = pixel(out, 1.0, 160, 90)
    full = pixel(out, 2.5, 160, 90)
    after = pixel(out, 3.5, 160, 90)
    check("真的輸出：50% 是紅藍各半的紫", 90 <= half[0] <= 165 and half[1] < 50 and 90 <= half[2] <= 165, half)
    check("真的輸出：沒調的那段是紅", full[0] > 200 and full[2] < 60, full)
    check("真的輸出：疊加結束後回到藍", after[2] > 200 and after[0] < 60, after)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

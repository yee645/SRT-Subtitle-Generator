# -*- coding: utf-8 -*-
"""
剪輯器 E-13g2：疊加的關鍵影格（`assemble` 的 `keys`：位置 x／y、不透明度）。

1. normalize：整理、位置夾在畫布裡、超出這一段的丟掉、不認得的值與壞掉的說清楚；沒有不記。
2. 預覽用：overlay_rect_at、overlay_alpha 照補間（不透明度 × 淡入淡出）。
3. 指令：x／y 換成時間運算式、不透明度換成 geq；沒打的照舊。
4. 修頭、分割：關鍵影格跟著內容走、切點補值。
5. 專案：存進去讀回來一樣。
6. 真的輸出：紅框從左移到右；不透明度從 100% 淡到 0%。
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble, keyframes, project  # noqa: E402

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
            "overlays": [dict({"path": "o.png", "at": 1.0, "duration": 4.0}, **o) for o in overlays]}


small = [0.0, 0.0, 0.25, 0.25]
move = {"x": [{"t": 3, "v": 0.9}, {"t": 0, "v": 0.0}], "y": [{"t": 0, "v": 0.5}]}

# ----- 1 -----
ov = assemble.normalize(tl({"rect": small, "keys": move}, {}))["overlays"]
check("整理：照時間排、補 ease", ov[0]["keys"]["x"] == [{"t": 0.0, "v": 0.0, "ease": "linear"},
                                                 {"t": 3.0, "v": 0.75, "ease": "linear"}], str(ov[0].get("keys")))
check("位置夾在畫布裡（x ≤ 1−寬）", ov[0]["keys"]["x"][1]["v"] == 0.75 and ov[0]["keys"]["y"][0]["v"] == 0.5)
check("沒有：不記", "keys" not in ov[1])
check("空的：不記", "keys" not in assemble.normalize(tl({"keys": {"x": []}}))["overlays"][0])
check("超出這一段的丟掉", assemble.normalize(tl({"keys": {"opacity": [{"t": 9, "v": 0.5}]}}))["overlays"][0].get("keys") is None)
for bad, word in (({"zoom": [{"t": 0, "v": 1}]}, "zoom"), ({"x": [{"t": -1, "v": 0}]}, "≥ 0"),
                  ({"x": "abc"}, "清單"), ([1, 2], "{值")):
    err = error_of(assemble.normalize, tl({"keys": bad}))
    check(f"擋掉並說清楚：{str(bad)[:24]}", err is not None and "疊加軌第 1 段的關鍵影格" in err and word in err, err)

# ----- 2 -----
item = {"path": "o.png", "at": 1.0, "duration": 4.0, "rect": small, "keys": move}
check("rect_at：開始前（這段之外）照第一個", assemble.overlay_rect_at(item, 0.0, 10)[:2] == [0.0, 0.5])
check("rect_at：中間照補間、大小不變", assemble.overlay_rect_at(item, 2.5, 10) == [0.375, 0.5, 0.25, 0.25],
      str(assemble.overlay_rect_at(item, 2.5, 10)))
check("rect_at：最後之後停在最後", assemble.overlay_rect_at(item, 4.9, 10)[0] == 0.75)
check("rect_at：沒有關鍵影格＝rect", assemble.overlay_rect_at({"rect": small, "at": 0, "duration": 1}, 0.5, 10) == small)
check("rect_at：壞掉的關鍵影格當沒有", assemble.overlay_rect_at(dict(item, keys={"x": "?"}), 2.5, 10) == small)
fade = dict(item, keys={"opacity": [{"t": 0, "v": 1.0}, {"t": 2, "v": 0.0}]}, fade_out=1.0)
check("alpha：照不透明度關鍵影格", assemble.overlay_alpha(fade, 2.0, 10) == 0.5)
check("alpha：再乘淡出", assemble.overlay_alpha(dict(fade, keys={"opacity": [{"t": 0, "v": 0.8}]}), 4.5, 10) == 0.4)
check("alpha：關鍵影格可以到 0（全透明）", assemble.overlay_alpha(fade, 3.5, 10) == 0.0)
check("opacity_at：沒有關鍵影格＝固定的", assemble.overlay_opacity_at({"opacity": 0.4}, 1) == 0.4)

# ----- 3 -----
media = {"a.mp4": {"video": True, "audio": False}}


def graph(timeline):
    cmd = assemble.build_command(assemble.normalize(timeline), "o.mp4", media, (640, 360, 30))
    return cmd[cmd.index("-filter_complex") + 1]


g = graph(tl({"rect": small, "keys": move}, {}))
check("x 換成運算式（乘畫布寬、從 1 秒起算）", "overlay='640*(if(lt((t-1),3)" in g, g)
check("y 一個關鍵影格：常數乘高", ":'360*(0.5)':eof_action" in g, g)
check("沒打的那段照舊", "[base1][ov1]overlay=0:0:eof_action" in g, g)
g = graph(tl({"opacity": 0.5, "keys": {"opacity": [{"t": 0, "v": 1}, {"t": 2, "v": 0.2}]}}))
check("不透明度：geq 取代 colorchannelmixer", "geq=" in g and "colorchannelmixer" not in g and "(T-1)" in g, g)
check("沒有關鍵影格：不用 geq", "geq" not in graph(tl({"opacity": 0.5})))

# ----- 4 -----
it = {"path": "o.png", "at": 1.0, "duration": 4.0, "rect": small,
      "keys": {"x": [{"t": 0, "v": 0.0}, {"t": 2, "v": 0.5}], "opacity": [{"t": 3, "v": 0.2}]}}
trimmed = assemble.trim_item("overlays", it, "start", 2.0, 10)
check("修頭 1 秒：關鍵影格跟著內容往前、0 秒補值", trimmed["keys"]["x"] == [{"t": 0.0, "v": 0.25, "ease": "linear"},
      {"t": 1.0, "v": 0.5, "ease": "linear"}] and trimmed["keys"]["opacity"] == [{"t": 2.0, "v": 0.2, "ease": "linear"}],
      str(trimmed["keys"]))
check("修頭：畫面上同一刻的位置不變", abs(assemble.overlay_rect_at(trimmed, 2.5, 10)[0] - assemble.overlay_rect_at(it, 2.5, 10)[0]) < 1e-9)
check("修尾：關鍵影格不動", assemble.trim_item("overlays", it, "end", 3.0, 10)["keys"] == it["keys"])
head, tail = assemble.split_item("overlays", it, 2.0, 10)
check("分割：前段在切點補值、後段從那一刻開始", head["keys"]["x"][-1] == {"t": 1.0, "v": 0.25, "ease": "linear"}
      and tail["keys"]["x"][0] == {"t": 0.0, "v": 0.25, "ease": "linear"}, str((head["keys"], tail["keys"])))
check("分割：兩段畫面上的位置都接得上", all(abs(assemble.overlay_rect_at(tail if s >= 2 else head, s, 10)[0]
                                              - assemble.overlay_rect_at(it, s, 10)[0]) < 1e-9
                                          for s in (1.2, 1.9, 2.0, 2.6, 3.5)))
check("分割：不透明度的關鍵影格在後段（前段只補切點的值）", tail["keys"]["opacity"] == [{"t": 2.0, "v": 0.2, "ease": "linear"}]
      and head["keys"]["opacity"] == [{"t": 1.0, "v": 0.2, "ease": "linear"}], str((head["keys"], tail["keys"])))
check("沒有關鍵影格：分割、修頭不多出 keys", "keys" not in assemble.split_item("overlays", {"path": "o.png", "at": 0, "duration": 2}, 1, 10)[0]
      and "keys" not in assemble.trim_item("overlays", {"path": "o.png", "at": 0, "duration": 2}, "start", 1, 10))

# ----- 5 -----
state = project.new_state()
state["media"] = os.path.join(tempfile.gettempdir(), "a.mp4")
state["tracks"]["overlays"] = [dict(item)]
proj = os.path.join(tempfile.gettempdir(), "kf.srtproj")
back = project.from_document(project.to_document(project.normalize_state(state), proj), proj)
back = back[0] if isinstance(back, tuple) else back
check("專案：存進去讀回來關鍵影格一樣", back["tracks"]["overlays"][0].get("keys") == move, str(back["tracks"]["overlays"][0]))

# ----- 6a：大小（E-13g4a）-----
big = {"path": "o.png", "at": 1.0, "duration": 4.0, "rect": [0.25, 0.25, 0.5, 0.5],
       "keys": {"scale": [{"t": 0, "v": 0.5}, {"t": 2, "v": 1.5}]}}
check("大小：以中心放大縮小（開始一半大）", assemble.overlay_rect_at(big, 1.0, 10) == [0.375, 0.375, 0.25, 0.25],
      str(assemble.overlay_rect_at(big, 1.0, 10)))
check("大小：中間正常大小、最後 1.5 倍（可以超出畫布）", assemble.overlay_rect_at(big, 2.0, 10) == [0.25, 0.25, 0.5, 0.5]
      and assemble.overlay_rect_at(big, 4.0, 10) == [0.125, 0.125, 0.75, 0.75])
both = dict(big, keys={"scale": [{"t": 0, "v": 2.0}], "x": [{"t": 0, "v": 0.0}, {"t": 2, "v": 0.5}]})
check("大小＋位置：先照位置、再以那個中心放大", assemble.overlay_rect_at(both, 2.0, 10) == [-0.0, 0.0, 1.0, 1.0]
      or assemble.overlay_rect_at(both, 2.0, 10) == [0.0, 0.0, 1.0, 1.0], str(assemble.overlay_rect_at(both, 2.0, 10)))
check("大小夾在 0.05～4 倍", assemble.normalize(tl({"keys": {"scale": [{"t": 0, "v": 9}]}}))["overlays"][0]["keys"]["scale"][0]["v"] == 4.0)
g = graph(tl({"rect": [0.25, 0.25, 0.5, 0.5], "keys": {"scale": [{"t": 0, "v": 0.5}, {"t": 2, "v": 1.5}]}}))
check("指令：scale eval=frame、x／y 照這一格的大小置中", ":eval=frame[ovs0]" in g and "overlay='160+(320-w)/2':'90+(180-h)/2'" in g
      and "max(2,2*trunc(320*(" in g, g)
g = graph(tl({"rect": [0.25, 0.25, 0.5, 0.5], "opacity": 0.5, "keys": {"scale": [{"t": 0, "v": 0.5}], "x": [{"t": 0, "v": 0.1}]}}))
check("指令：先淡化再縮放；位置運算式也置中", "[ovo0]scale=" in g and "overlay='640*(0.1)+(320-w)/2'" in g, g)

# ----- 6 -----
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

    def row(path, t, y=90):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
                             capture_output=True, check=True).stdout
        return [tuple(raw[(y * 320 + x) * 3:(y * 320 + x) * 3 + 3]) for x in range(320)]

    def red_left(path, t):
        return next((x for x, c in enumerate(row(path, t)) if c[0] > 150 and c[2] < 100), -1)

    timeline = {"main": [{"path": p("base.mp4"), "out": 4.0}],
                "overlays": [{"path": p("red.png"), "at": 0.5, "duration": 3.0, "rect": [0.0, 0.25, 0.2, 0.5],
                              "keys": {"x": [{"t": 0, "v": 0.0}, {"t": 2, "v": 0.8}]}}]}
    out = p("move.mp4")
    assemble.render(timeline, out)
    lefts = [red_left(out, t) for t in (0.6, 1.5, 2.5, 3.2)]
    want = [int(round(320 * assemble.overlay_rect_at(timeline["overlays"][0], t, 4)[0])) for t in (0.6, 1.5, 2.5, 3.2)]
    check("真的輸出：紅框照關鍵影格從左移到右（跟預覽算的一樣，差 6 像素內）",
          all(abs(a - b) <= 6 for a, b in zip(lefts, want)) and lefts[0] < lefts[1] < lefts[2], str((lefts, want)))
    timeline["overlays"][0].update(rect=[0.0, 0.0, 1.0, 1.0], keys={"opacity": [{"t": 0, "v": 1.0}, {"t": 2, "v": 0.0}]})
    out = p("fade.mp4")
    assemble.render(timeline, out)
    reds = [row(out, t)[160][0] for t in (0.6, 1.5, 2.6)]
    check("真的輸出：不透明度照關鍵影格淡掉", reds[0] > 200 and 80 < reds[1] < 180 and reds[2] < 40, str(reds))
    run("-f", "lavfi", "-i", "color=c=red:size=320x180", "-frames:v", "1", p("red169.png"))  # 跟框一樣比例：紅色填滿框
    timeline["overlays"][0].update(path=p("red169.png"), rect=[0.25, 0.25, 0.5, 0.5],
                                   keys={"scale": [{"t": 0, "v": 0.5}, {"t": 2, "v": 1.0}]})
    out = p("size.mp4")
    assemble.render(timeline, out)

    def red_span(t):
        xs = [x for x, c in enumerate(row(out, t)) if c[0] > 150 and c[2] < 100]
        return (xs[0], xs[-1]) if xs else None
    spans = [red_span(t) for t in (0.6, 1.5, 2.6)]
    want = []
    for t in (0.6, 1.5, 2.6):
        r = assemble.overlay_rect_at(timeline["overlays"][0], t, 4)
        want.append((int(round(320 * r[0])), int(round(320 * (r[0] + r[2]))) - 1))
    check("真的輸出：紅框照關鍵影格從中心放大（跟預覽一樣，差 6 像素內）",
          all(s and abs(s[0] - w[0]) <= 6 and abs(s[1] - w[1]) <= 6 for s, w in zip(spans, want))
          and spans[0][1] - spans[0][0] < spans[2][1] - spans[2][0], str((spans, want)))
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("疊加關鍵影格（E-13g2）核心測試全數通過。")

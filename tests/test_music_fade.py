# -*- coding: utf-8 -*-
"""
剪輯器 E-12f：音樂段自己的淡入淡出（`assemble` 音樂軌的 `fade_in`／`fade_out`）。

1. normalize：跟疊加一樣收下、0 或省略不記、範圍外說清楚；長度照時間軸上這段的長度縮（循環的到片尾）。
2. 指令：有淡才多 afade（接在音量後面、adelay 前面，時間從這段開頭算）；片尾剪掉的照剪完的長度算。
3. drag_fade(kind="music")：夾在這段的長度裡。
4. 分割：前段留淡入、後段留淡出。
5. 真的輸出：一段 4 秒的正弦波淡入 1 秒、淡出 1 秒 → 開頭小聲、中間大聲、結尾又小聲；沒淡的一樣大聲。
"""
import array
import math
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


def tl(*music, total=10.0):
    return {"main": [{"path": "a.mp4", "out": total}],
            "music": [dict({"path": "m.mp3", "at": 1.0, "in": 0.0, "out": 4.0}, **m) for m in music]}


# ----- 1 -----
mu = assemble.normalize(tl({"fade_in": 0.5, "fade_out": "1.25"}, {}, {"fade_in": 0, "fade_out": 0.0}))["music"]
check("淡入淡出收下（字串也收）", (mu[0].get("fade_in"), mu[0].get("fade_out")) == (0.5, 1.25), mu[0])
check("省略：不記", "fade_in" not in mu[1] and "fade_out" not in mu[1], mu[1])
check("0：不記", "fade_in" not in mu[2] and "fade_out" not in mu[2], mu[2])
for key, label in (("fade_in", "淡入"), ("fade_out", "淡出")):
    for bad in (-0.1, assemble.MAX_FADE + 0.1):
        err = error_of(assemble.normalize, tl({key: bad}))
        check(f"{label} {bad}：說要在範圍裡、說是音樂軌", err is not None and label in err and "音樂軌第 1 段" in err
              and f"{assemble.MAX_FADE:g}" in err, err)
    err = error_of(assemble.normalize, tl({key: "慢慢"}))
    check(f"{label}不是數字：說清楚", err is not None and key in err, err)
m = assemble.normalize(tl({"fade_in": 3.0, "fade_out": 3.0}))["music"][0]
check("加起來比這段長：照比例縮（4 秒 → 2＋2）", (m["fade_in"], m["fade_out"]) == (2.0, 2.0), m)
m = assemble.normalize(tl({"at": 8.0, "fade_in": 3.0, "fade_out": 3.0}))["music"][0]
check("片尾剪掉的（10 秒片、8 秒開始）照聽得到的 2 秒縮成 1＋1", (m["fade_in"], m["fade_out"]) == (1.0, 1.0), m)
m = assemble.normalize(tl({"loop": True, "fade_in": 3.0, "fade_out": 3.0}))["music"][0]
check("循環的照到片尾的 9 秒算（不縮）", (m["fade_in"], m["fade_out"]) == (3.0, 3.0), m)
m = assemble.normalize(tl({"volume": 0.5, "loop": True, "duck": True}))["music"][0]
check("其他欄位照舊", (m["volume"], m["loop"], m["duck"]) == (0.5, True, True), m)

# ----- 2 -----
media = {"a.mp4": {"video": True, "audio": True}, "m.mp3": {"video": False, "audio": True}}


def graph(timeline):
    cmd = assemble.build_command(assemble.normalize(timeline), "o.mp4", media, (640, 360, 30))
    return cmd[cmd.index("-filter_complex") + 1]


g = graph(tl({"fade_in": 0.5, "fade_out": 1.0}, {}))
check("指令：淡入從這段開頭、淡出到這段的尾巴（4 秒的第 3 秒），在音量後面、adelay 前面",
      ",afade=t=in:st=0:d=0.5,afade=t=out:st=3:d=1,adelay=1000|1000[mu0]" in g, g)
check("指令：沒淡的那段照舊", "afade" not in g.split("[mu0]")[1].split("[mu1]")[0], g)
g = graph(tl({"at": 8.0, "fade_out": 1.0}))
check("指令：片尾剪掉的淡出照剪完的 2 秒算", "afade=t=out:st=1:d=1,adelay=8000|8000" in g, g)
g = graph(tl({"loop": True, "fade_out": 2.0}))
check("指令：循環的淡出在片尾（9 秒的第 7 秒）", "afade=t=out:st=7:d=2,adelay" in g, g)
check("指令：都沒淡：沒有 afade", "afade" not in graph(tl({}, {})))

# ----- 3 -----
item = {"path": "m.mp3", "at": 1.0, "in": 0.0, "out": 4.0, "fade_out": 1.0}
check("drag_fade 音樂：夾在 4 秒減淡出 1 秒", assemble.drag_fade(item, "fade_in", 9, 10, kind="music")
      .get("fade_in") == 3.0)
check("drag_fade 音樂：循環的照到片尾算", assemble.drag_fade(dict(item, loop=True), "fade_in", 9, 10, kind="music")
      .get("fade_in") == 8.0)
check("drag_fade 預設照疊加算（不破壞 E-12e）", assemble.drag_fade(
    {"path": "o.png", "at": 1.0, "duration": 2.0}, "fade_in", 9, 10).get("fade_in") == 2.0)

# ----- 4 -----
head, tail = assemble.split_item("music", dict(item, fade_in=0.5), 3.0, 10)
check("分割：前段留淡入、後段留淡出", head.get("fade_in") == 0.5 and "fade_out" not in head
      and tail.get("fade_out") == 1.0 and "fade_in" not in tail, (head, tail))

# ----- 5 -----
if not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 ffmpeg：略過真的輸出")
else:
    tmp = tempfile.mkdtemp()

    def run(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    def p(name):
        return os.path.join(tmp, name)

    # 主軌：沒有聲音的 6 秒畫面（補靜音），聽到的就只有音樂
    run("-f", "lavfi", "-i", "color=c=blue:size=160x90:rate=15", "-t", "6", "-c:v", "libx264",
        "-preset", "ultrafast", "-pix_fmt", "yuv420p", p("base.mp4"))
    run("-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100", "-t", "4", p("tone.wav"))

    def levels(path, spots):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "8000",
                              "-f", "s16le", "pipe:1"], capture_output=True, check=True).stdout
        pcm = array.array("h", raw)
        out = []
        for t in spots:  # 那一刻前後 0.1 秒的 RMS
            part = pcm[int((t - 0.05) * 8000):int((t + 0.05) * 8000)]
            out.append(math.sqrt(sum(v * v for v in part) / max(len(part), 1)))
        return out

    def render(**fades):
        out = p("out.mp4")
        assemble.render({"main": [{"path": p("base.mp4"), "out": 6.0}],
                         "music": [dict({"path": p("tone.wav"), "at": 1.0, "in": 0.0, "out": 4.0,
                                         "volume": 1.0}, **fades)]}, out)
        return levels(out, (1.25, 3.0, 4.75))

    flat = render()
    faded = render(fade_in=1.0, fade_out=1.0)
    check("真的輸出：沒淡的頭中尾一樣大聲", flat[1] > 1000 and min(flat) > 0.8 * flat[1], flat)
    check("真的輸出：淡入時（第 0.25 秒）小聲", faded[0] < 0.4 * flat[0], (faded, flat))
    check("真的輸出：中間跟沒淡的一樣大聲", abs(faded[1] - flat[1]) < 0.1 * flat[1], (faded, flat))
    check("真的輸出：淡出時（剩 0.25 秒）小聲", faded[2] < 0.4 * flat[2], (faded, flat))
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

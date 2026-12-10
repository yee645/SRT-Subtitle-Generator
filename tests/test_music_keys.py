# -*- coding: utf-8 -*-
"""
剪輯器 E-13g3：音樂的音量關鍵影格（`assemble` 音樂段的 `keys`）。

1. normalize：整理、音量夾在 0～2、超出這一段的丟掉、不認得的值說清楚；沒有不記。
2. music_volume_at：照補間；沒有關鍵影格＝固定的 volume。
3. 指令：volume 換成時間運算式（eval=frame，時間從這段開頭算）；沒打的照舊。
4. 修頭、分割：跟著內容走。
5. 真的輸出：音樂從無聲慢慢變大（每 0.5 秒量一次，越來越大）。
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


def tl(*music):
    return {"main": [{"path": "a.mp4", "out": 10.0}],
            "music": [dict({"path": "m.mp3", "at": 2.0, "in": 0.0, "out": 6.0}, **m) for m in music]}


ramp = {"volume": [{"t": 4, "v": 1.0}, {"t": 0, "v": 0.0}]}

# ----- 1 -----
mu = assemble.normalize(tl({"keys": ramp}, {}))["music"]
check("整理：照時間排", mu[0]["keys"]["volume"] == [{"t": 0.0, "v": 0.0, "ease": "linear"}, {"t": 4.0, "v": 1.0, "ease": "linear"}],
      str(mu[0].get("keys")))
check("沒有：不記", "keys" not in mu[1])
check("音量夾在 2 以下", assemble.normalize(tl({"keys": {"volume": [{"t": 0, "v": 3.5}]}}))["music"][0]["keys"]["volume"][0]["v"] == 2.0)
check("超出這一段的丟掉", "keys" not in assemble.normalize(tl({"keys": {"volume": [{"t": 7, "v": 1}]}}))["music"][0])
for bad, word in (({"x": [{"t": 0, "v": 0}]}, "x"), ({"volume": "abc"}, "清單"), ([1], "{值")):
    err = error_of(assemble.normalize, tl({"keys": bad}))
    check(f"擋掉並說清楚：{str(bad)[:20]}", err is not None and "音樂軌第 1 段的關鍵影格" in err and word in err, err)

# ----- 2 -----
item = {"path": "m.mp3", "at": 2.0, "in": 0.0, "out": 6.0, "volume": 0.35, "keys": ramp}
check("音量照補間", assemble.music_volume_at(item, 2.0) == 0.5 and assemble.music_volume_at(item, 9) == 1.0)
check("沒有關鍵影格＝固定的", assemble.music_volume_at({"volume": 0.6}, 1) == 0.6
      and assemble.music_volume_at({}, 1) == assemble.DEFAULT_MUSIC_VOLUME)
check("壞掉的當沒有", assemble.music_volume_at(dict(item, keys={"volume": "?"}), 1) == 0.35)
check("track_keys_safe：音樂、疊加分開認", assemble.track_keys_safe("music", item)["volume"][1]["v"] == 1.0
      and assemble.track_keys_safe("overlays", item) == {} and assemble.track_keys_safe("texts", item) == {})

# ----- 3 -----
media = {"a.mp4": {"video": True, "audio": True}, "m.mp3": {"video": False, "audio": True}}


def graph(timeline):
    cmd = assemble.build_command(assemble.normalize(timeline), "o.mp4", media, (640, 360, 30))
    return cmd[cmd.index("-filter_complex") + 1]


g = graph(tl({"keys": ramp}, {"volume": 0.5}))
check("音量換成運算式（eval=frame、時間從這段開頭）", "volume='if(lt(t,4)" in g and ":eval=frame" in g, g)
check("沒打的那段照舊", "volume=0.5," in g, g)

# ----- 4 -----
trimmed = assemble.trim_item("music", item, "start", 3.0, 10)
check("修頭 1 秒：跟著內容走、0 秒補值", trimmed["keys"]["volume"][0] == {"t": 0.0, "v": 0.25, "ease": "linear"}
      and trimmed["keys"]["volume"][1]["t"] == 3.0, str(trimmed.get("keys")))
head, tail = assemble.split_item("music", item, 4.0, 10)
check("分割：前後兩段接得上", head["keys"]["volume"][-1] == {"t": 2.0, "v": 0.5, "ease": "linear"}
      and tail["keys"]["volume"][0] == {"t": 0.0, "v": 0.5, "ease": "linear"}, str((head.get("keys"), tail.get("keys"))))

# ----- 5 -----
if not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 ffmpeg：略過真的輸出")
else:
    tmp = tempfile.mkdtemp()

    def run(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    def p(name):
        return os.path.join(tmp, name)

    run("-f", "lavfi", "-i", "color=c=black:size=160x90:rate=25", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
        "-t", "5", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
        p("base.mp4"))
    run("-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=6", p("tone.wav"))
    timeline = {"main": [{"path": p("base.mp4"), "out": 5.0}],
                "music": [{"path": p("tone.wav"), "at": 0.5, "in": 0.0, "out": 4.5, "volume": 1.0,
                           "keys": {"volume": [{"t": 0, "v": 0.0}, {"t": 4, "v": 1.0}]}}]}
    out = p("out.mp4")
    assemble.render(timeline, out)
    levels = []
    for start in (1.0, 2.0, 3.0, 4.0):
        res = subprocess.run(["ffmpeg", "-v", "info", "-ss", str(start), "-t", "0.4", "-i", out, "-vn",
                              "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True)
        line = next((x for x in res.stderr.splitlines() if "mean_volume:" in x), "")
        levels.append(float(line.split("mean_volume:")[1].split()[0]) if line else -99.0)
    check("真的輸出：音樂照關鍵影格越來越大", levels == sorted(levels) and levels[-1] - levels[0] > 8, str(levels))
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("音樂音量關鍵影格（E-13g3）核心測試全數通過。")

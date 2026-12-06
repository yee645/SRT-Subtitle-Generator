# -*- coding: utf-8 -*-
"""
剪輯器 E-12i：單聲道的片走多軌輸出不再小聲 3dB。

1. media.audio_channels：單聲道 1、立體聲 2；沒有聲音、讀不到回傳 None。probe_media 帶上 channels。
2. 指令：單聲道的素材（主軌、疊加帶的聲音、音樂）在轉立體聲之前先 pan 成兩邊一樣大；立體聲、量不到的照舊。
3. 真的輸出：單聲道的主片、單聲道的配樂，輸出的左右聲道都跟原本一樣大（以前每邊 0.707）；立體聲的照舊。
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

from subtitle import assemble, media as media_mod  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


PAN = "pan=stereo|c0=c0|c1=c0,aformat"

# ----- 2 -----
tl = {"main": [{"path": "a.mp4", "out": 5}],
      "overlays": [{"path": "b.mp4", "at": 1, "in": 0, "out": 2, "audio": True}],
      "music": [{"path": "m.mp3", "at": 0, "in": 0, "out": 3}]}


def graph(channels):
    media = {p: {"video": p != "m.mp3", "audio": True, **({"channels": channels} if channels else {})}
             for p in ("a.mp4", "b.mp4", "m.mp3")}
    cmd = assemble.build_command(assemble.normalize(tl), "o.mp4", media, (640, 360, 30))
    return cmd[cmd.index("-filter_complex") + 1]


g = graph(1)
check("單聲道：主軌先 pan", "[0:a]asetpts=PTS-STARTPTS," + PAN in g, g)
check("單聲道：疊加帶的聲音先 pan", "[1:a]asetpts=PTS-STARTPTS," + PAN in g, g)
music_chain = next(part for part in g.split(";") if part.startswith("[2:a]"))
check("單聲道：音樂先 pan", "asetpts=PTS-STARTPTS," + PAN in music_chain, music_chain)
check("單聲道：三處都有", g.count(PAN) == 3, g.count(PAN))
check("立體聲：沒有 pan", "pan=" not in graph(2))
check("量不到聲道數：照舊（沒有 pan）", "pan=" not in graph(None))

# ----- 1、3 -----
if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
    print("SKIP 這個環境沒有 ffmpeg／ffprobe：略過真的量與真的輸出")
else:
    tmp = tempfile.mkdtemp()

    def run(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    def p(name):
        return os.path.join(tmp, name)

    for name, ch in (("mono.mp4", 1), ("stereo.mp4", 2)):
        run("-f", "lavfi", "-i", "color=c=blue:size=160x90:rate=15", "-f", "lavfi", "-i",
            "sine=frequency=440:sample_rate=48000", "-t", "3", "-c:v", "libx264", "-preset", "ultrafast",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", str(ch), "-shortest", p(name))
    run("-f", "lavfi", "-i", "color=c=blue:size=160x90:rate=15", "-t", "3", "-c:v", "libx264", "-preset",
        "ultrafast", "-pix_fmt", "yuv420p", p("silent.mp4"))
    run("-f", "lavfi", "-i", "sine=frequency=660:sample_rate=48000", "-t", "3", "-ac", "1", p("mono.wav"))

    check("audio_channels：單聲道 1", media_mod.audio_channels(p("mono.mp4")) == 1)
    check("audio_channels：立體聲 2", media_mod.audio_channels(p("stereo.mp4")) == 2)
    check("audio_channels：沒有聲音 None", media_mod.audio_channels(p("silent.mp4")) is None)
    check("audio_channels：檔案不在 None", media_mod.audio_channels(p("沒有這個.mp4")) is None)
    check("probe_media 帶上 channels", assemble.probe_media(p("mono.mp4")).get("channels") == 1
          and assemble.probe_media(p("stereo.mp4")).get("channels") == 2
          and "channels" not in assemble.probe_media(p("silent.mp4")))

    def channel_rms(path, start=0.5, end=2.5):
        """每個聲道的 RMS（原本是幾聲道就讀幾聲道，不讓 ffmpeg 再混一次）。"""
        n = media_mod.audio_channels(path)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ar", "8000", "-f", "s16le", "pipe:1"],
                             capture_output=True, check=True).stdout
        pcm = array.array("h", raw)
        out = []
        for c in range(n):
            part = pcm[c::n][int(start * 8000):int(end * 8000)]
            out.append(math.sqrt(sum(v * v for v in part) / max(len(part), 1)))
        return out

    src = channel_rms(p("mono.mp4"))[0]
    out = p("out.mp4")
    assemble.render({"main": [{"path": p("mono.mp4"), "out": 3.0}]}, out)
    left, right = channel_rms(out)
    check("真的輸出：單聲道主片的左右聲道都跟原本一樣大（不是 0.707）", src > 1000 and abs(left - src) < 0.08 * src
          and abs(right - src) < 0.08 * src, (left, right, src))
    st = channel_rms(p("stereo.mp4"))
    assemble.render({"main": [{"path": p("stereo.mp4"), "out": 3.0}]}, out)
    sl, sr = channel_rms(out)
    check("真的輸出：立體聲的照舊", abs(sl - st[0]) < 0.08 * st[0] and abs(sr - st[1]) < 0.08 * st[1], (sl, sr, st))
    music_src = channel_rms(p("mono.wav"))[0]
    assemble.render({"main": [{"path": p("silent.mp4"), "out": 3.0}],
                     "music": [{"path": p("mono.wav"), "at": 0.0, "in": 0.0, "out": 3.0, "volume": 1.0}]}, out)
    ml, mr = channel_rms(out)
    check("真的輸出：單聲道配樂的左右聲道都跟原本一樣大", abs(ml - music_src) < 0.08 * music_src
          and abs(mr - music_src) < 0.08 * music_src, (ml, mr, music_src))
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

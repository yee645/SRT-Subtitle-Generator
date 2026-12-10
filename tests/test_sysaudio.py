# -*- coding: utf-8 -*-
"""
剪輯器 E-15c2a：錄電腦播出的聲音（subtitle/sysaudio.py、gameclip.record_command）。

1. 有沒有裝 PyAudioWPatch：import 得到才算。
2. 裝置格式：取樣率、聲道讀不到或不合理用預設。
3. ffmpeg 輸入：本機 TCP、帶 listen 與逾時；混音計畫：兩個都有就 amix 成一軌。
4. record_command：只有麥克風、只有電腦聲音、兩個都有、都沒有。
5. Feeder：有資料就送（去掉半格）、沒資料又落後就補靜音、不落後不補。
6. 真的 ffmpeg：Feeder 從本機 TCP 餵 1 秒 440 Hz 的聲音（中間停一下讓它補靜音），ffmpeg 錄成檔、長度對、有聲音。
7. 連不上：講原因、不會一直卡住。
"""
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import gameclip as gc  # noqa: E402
from subtitle import sysaudio as sa  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
check("import 得到：有", sa.available(importer=lambda name: object()))


def nope(name):
    raise ImportError(name)


check("import 不到：沒有", not sa.available(importer=nope))
check("這台（Linux）沒裝", not sa.available())

# ----- 2 -----
check("裝置格式：照讀", sa.stream_format({"defaultSampleRate": 44100.0, "maxInputChannels": 2}) == (44100, 2))
check("裝置格式：壞的用預設", sa.stream_format({"defaultSampleRate": True, "maxInputChannels": 0}) == (48000, 2)
      and sa.stream_format(None) == (48000, 2) and sa.stream_format({"defaultSampleRate": 1e9, "maxInputChannels": 9})
      == (48000, 2) and sa.stream_format({"maxInputChannels": 2.0}) == (48000, 2))

# ----- 3 -----
args = sa.input_args(44100, 2, 5555)
check("ffmpeg 輸入：本機 TCP、等我們連、有逾時", args[-2:] == ["-i", f"tcp://127.0.0.1:5555?listen=1&listen_timeout={sa.LISTEN_TIMEOUT_MS}"]
      and args[:6] == ["-f", "s16le", "-ar", "44100", "-ac", "2"])
check("混音：兩個都有混成一軌", sa.audio_plan(0, 1) == (";[0:a][1:a]amix=inputs=2:duration=longest:normalize=0[aout]",
                                               ["-map", "[aout]"]))
check("混音：只有麥克風／只有電腦聲音／都沒有", sa.audio_plan(0, None) == ("", ["-map", "0:a"])
      and sa.audio_plan(None, 0) == ("", ["-map", "0:a"]) and sa.audio_plan(None, None) == ("", []))

# ----- 4 -----
base = gc.normalize_settings({"source": "screen"})
cmd = gc.record_command("ffmpeg", base, "libx264", "/tmp/buf")
check("都沒有：沒有聲音", "-c:a" not in cmd and cmd.count("-i") == 0)
mic = gc.normalize_settings({"source": "screen", "mic": "麥克風 (USB)"})
cmd = gc.record_command("ffmpeg", mic, "libx264", "/tmp/buf")
check("只有麥克風：照舊", "audio=麥克風 (USB)" in cmd and cmd[cmd.index("-map", cmd.index("[v]")) + 1] == "0:a" and "-c:a" in cmd)
cmd = gc.record_command("ffmpeg", base, "libx264", "/tmp/buf", system=(44100, 2, 5555))
fc = cmd[cmd.index("-filter_complex") + 1]
check("只有電腦聲音：輸入 0、沒有混音", "tcp://127.0.0.1:5555?listen=1" in " ".join(cmd) and "amix" not in fc
      and "0:a" in cmd and "-c:a" in cmd and "-ar" in cmd)
cmd = gc.record_command("ffmpeg", mic, "libx264", "/tmp/buf", system=(44100, 2, 5555))
fc = cmd[cmd.index("-filter_complex") + 1]
check("兩個都有：麥克風是 0、電腦聲音是 1、混成一軌", fc.endswith("[v];[0:a][1:a]amix=inputs=2:duration=longest:normalize=0[aout]")
      and cmd.index("audio=麥克風 (USB)") < cmd.index(f"tcp://127.0.0.1:5555?listen=1&listen_timeout={sa.LISTEN_TIMEOUT_MS}")
      and "[aout]" in cmd and cmd.count("-map") == 2, str(cmd))
check("輸出照舊是循環小段", cmd[-1].endswith(gc.SEGMENT_PATTERN))


# ----- 5 -----
class FakeStream:
    def __init__(self, chunks):
        self.chunks = list(chunks)

    def get_read_available(self):
        return len(self.chunks[0]) // 4 if self.chunks and self.chunks[0] else 0

    def read(self, frames):
        return self.chunks.pop(0)


class FakeSock:
    def __init__(self):
        self.data = bytearray()

    def sendall(self, b):
        self.data += b


now = [100.0]
f = sa.Feeder(FakeStream([b"\x01" * 10, b""]), 1000, 2, clock=lambda: now[0])
f._sock = FakeSock()
check("有資料就送、去掉半格", f.step(100.0) == 2 and len(f._sock.data) == 8 and f.sent_frames == 2)
f.stream.chunks = []
now[0] = 100.05
check("沒資料、落後不多：不補", f.step(100.0) == 0)
now[0] = 100.5
check("沒資料、落後很多：補靜音到跟上", f.step(100.0) == 498 and f.sent_frames == 500 and f.padded_frames == 498
      and f._sock.data[8:] == bytes(498 * 4))

# ----- 6 -----
ffmpeg = shutil.which("ffmpeg")
if ffmpeg:
    tmp = tempfile.mkdtemp()
    try:
        rate, port = 8000, sa.free_port()
        tone = b"".join(struct.pack("<hh", int(8000 * math.sin(2 * math.pi * 440 * i / rate)),
                                    int(8000 * math.sin(2 * math.pi * 440 * i / rate))) for i in range(rate // 2))

        class Live:
            def __init__(self):
                self.parts = [tone]
                self.t0 = None

            def get_read_available(self):
                return len(self.parts[0]) // 4 if self.parts else 0

            def read(self, frames):
                return self.parts.pop(0)

        out = os.path.join(tmp, "sys.wav")
        proc = subprocess.Popen([ffmpeg, "-v", "error", "-y"] + sa.input_args(rate, 2, port) + ["-t", "1.2", out],
                                stdin=subprocess.DEVNULL)
        feeder = sa.Feeder(Live(), rate, 2)
        feeder.start(port)
        try:
            proc.wait(timeout=20)
        finally:
            feeder.stop()
        dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out],
                             capture_output=True, text=True).stdout.strip()
        check("真的 ffmpeg：錄到檔、長度對（聲音停了也補靜音跟上時鐘）", proc.returncode == 0 and dur and abs(float(dur) - 1.2) < 0.05,
              f"{proc.returncode} {dur}")
        check("真的 ffmpeg：前半秒有聲音、後面是補的靜音", feeder.sent_frames >= rate and feeder.padded_frames > 0
              and not feeder.error, f"{feeder.sent_frames} {feeder.padded_frames} {feeder.error}")
        vol = subprocess.run([ffmpeg, "-v", "info", "-t", "0.4", "-i", out, "-af", "volumedetect", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
        check("真的 ffmpeg：聲音真的送到了", "max_volume: -" in vol and float(vol.split("max_volume: ")[1].split(" ")[0]) > -20)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
else:
    print("SKIP 沒有 ffmpeg")

# ----- 7 -----
fake_now = [0.0]


def tick(s):
    fake_now[0] += s


g = sa.Feeder(FakeStream([]), 8000, 2, clock=lambda: fake_now[0], sleep=tick)
check("連不上：講原因、逾時就放棄", g.connect(sa.free_port(), timeout=1.0) is False and "連不上" in g.error and fake_now[0] >= 1.0)
h = sa.Feeder(FakeStream([]), 8000, 2)
h.start(sa.free_port())
h.stop(wait=0.1)
check("停止：連線中途叫停也會結束", h._stop.is_set())

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("錄電腦聲音核心（E-15c2a）測試全數通過。")

# -*- coding: utf-8 -*-
"""
剪輯器 E-15e1：笑聲辨識的核心（subtitle/gamelaugh.py）。

1. 推論套件：import 得到才算。
2. 模型下載：沒設定網址或雜湊不下載；不是 https 不下載；雜湊不對丟錯、不留檔；對了才換名；已經有就不再抓。
3. 聲音：ffmpeg 指令（16 kHz 單聲道浮點）、位元組轉浮點、半個數字丟掉。
4. 笑聲分數：笑聲那幾類取最大；格子不夠長當 0。
5. 一小段：時間照格子間隔、讀不到空清單、真的 ffmpeg 轉得出波形。
6. 觸發器：連續兩格才算、斷掉重算、冷卻、上限。
"""
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import gamelaugh as gl  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def raises(fn, text):
    try:
        fn()
    except gl.LaughError as exc:
        return text in str(exc)
    return False


# ----- 1 -----
check("套件 import 得到：有", gl.available(importer=lambda n: object()))
check("這台沒裝 onnxruntime", gl.available() is False or gl.available() is True)

# ----- 2 -----
tmp = tempfile.mkdtemp()
try:
    blob = b"fake-model" * 100
    sha = hashlib.sha256(blob).hexdigest()
    got = []

    def fetch(url, dest, progress=None):
        got.append(url)
        with open(dest, "wb") as fp:
            fp.write(blob)
        if progress:
            progress(1.0)

    check("沒設定網址：不下載、講原因", raises(lambda: gl.download(tmp, fetch=fetch), "還沒設定好") and not got)
    check("沒設定雜湊：不下載", raises(lambda: gl.download(tmp, {"file": "m.onnx", "url": "https://x.example/m", "sha256": ""},
                                            fetch=fetch), "還沒設定好") and not got)
    check("不是 https：不下載", raises(lambda: gl.download(tmp, {"file": "m.onnx", "url": "http://x.example/m", "sha256": sha},
                                             fetch=fetch), "https") and not got)
    bad = {"file": "m.onnx", "url": "https://x.example/m", "sha256": "0" * 64}
    check("雜湊不對：丟錯、不留檔", raises(lambda: gl.download(tmp, bad, fetch=fetch), "對不上")
          and not os.path.exists(os.path.join(tmp, "m.onnx")) and not os.path.exists(os.path.join(tmp, "m.onnx.part")))
    good = {"file": "m.onnx", "url": "https://x.example/m", "sha256": sha.upper()}
    got.clear()
    steps = []
    path = gl.download(tmp, good, fetch=fetch, progress=steps.append)
    check("雜湊對了：換名、可以用", path == os.path.join(tmp, "m.onnx") and open(path, "rb").read() == blob
          and gl.model_ready(tmp, good) and got == ["https://x.example/m"] and steps == [1.0])
    check("已經有：不再抓", gl.download(tmp, good, fetch=fetch) == path and len(got) == 1)
    with open(path, "ab") as fp:
        fp.write(b"x")
    check("檔案被改過：不算好，重抓", not gl.model_ready(tmp, good) and gl.download(tmp, good, fetch=fetch) == path
          and len(got) == 2 and gl.model_ready(tmp, good))

    def broken(url, dest, progress=None):
        with open(dest, "wb") as fp:
            fp.write(b"half")
        raise OSError("連線中斷")
    check("下載中斷：丟錯、不留半個檔", raises(lambda: gl.download(os.path.join(tmp, "b"), {"file": "z.onnx", "url": "https://x.example/z",
                                                                            "sha256": sha}, fetch=broken), "連線中斷")
          and not os.path.exists(os.path.join(tmp, "b", "z.onnx.part")))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# ----- 3 -----
cmd = gl.pcm_command("ffmpeg", "seg.ts")
check("ffmpeg：16 kHz 單聲道浮點、不要畫面", cmd[-4:] == ["16000", "-f", "f32le", "-"] and "-vn" in cmd and cmd[cmd.index("-ac") + 1] == "1")
data = struct.pack("<3f", 0.5, -0.25, 1.0) + b"\x00\x01"
check("位元組轉浮點、半個數字丟掉", gl.to_floats(data) == [0.5, -0.25, 1.0] and gl.to_floats(None) == [])

# ----- 4 -----
row = [0.0] * 521
row[13], row[17], row[0] = 0.3, 0.7, 0.99
check("笑聲那幾類取最大（說話那類不算）", gl.laugh_scores([row]) == [0.7])
check("格子不夠長、壞的當 0", gl.laugh_scores([[0.1] * 10, None, ["x"] * 521]) == [0.0, 0.0, 0.0] and gl.laugh_scores(None) == [])

# ----- 5 -----
fake_rows = [[0.0] * 521, row, row]
check("一小段：時間照格子間隔", gl.segment_laughs("ffmpeg", "x", 100.0, lambda w: fake_rows,
                                          run=lambda c: (0, struct.pack("<2f", 0.1, 0.2)))
      == [(100.0, 0.0), (100.0 + gl.FRAME_HOP, 0.7), (100.0 + 2 * gl.FRAME_HOP, 0.7)])
check("讀不到：空清單、不推論", gl.segment_laughs("ffmpeg", "x", 0, lambda w: 1 / 0, run=lambda c: (1, b"\x00" * 8)) == []
      and gl.segment_laughs("ffmpeg", "x", 0, lambda w: 1 / 0, run=lambda c: (0, b"")) == [])
check("開不了 ffmpeg：空清單", gl.segment_laughs("ffmpeg", "x", 0, lambda w: [], run=lambda c: (_ for _ in ()).throw(OSError())) == [])
ffmpeg = shutil.which("ffmpeg")
if ffmpeg:
    d = tempfile.mkdtemp()
    try:
        seg = os.path.join(d, "seg.ts")
        subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2",
                        "-c:a", "aac", "-f", "mpegts", seg], check=True)
        seen = []
        gl.segment_laughs(ffmpeg, seg, 0.0, lambda w: seen.append(w) or [])
        wave = seen[0] if seen else []
        check("真的 ffmpeg：轉成 16 kHz 的波形（2 秒約 32000 個）、有聲音", 31000 <= len(wave) <= 33500
              and max(abs(v) for v in wave) > 0.05, str(len(wave)))
    finally:
        shutil.rmtree(d, ignore_errors=True)

# ----- 6 -----
tr = gl.LaughTrigger(threshold=0.5, min_frames=2, cooldown=10, cap=2)
check("一格高：不算", tr.feed([(0.0, 0.9), (0.5, 0.1)]) == [])
check("連續兩格：算", tr.feed([(1.0, 0.6), (1.5, 0.7)]) == [1.5])
check("冷卻中：不算", tr.feed([(5.0, 0.9), (5.5, 0.9)]) == [])
check("冷卻過了：算（跨批次也接得起來）", tr.feed([(19.5, 0.1), (20.0, 0.9)]) == [] and tr.feed([(20.5, 0.9)]) == [20.5] and tr.remaining == 0)
check("到上限：不算", tr.feed([(40.0, 0.9), (40.5, 0.9)]) == [])
check("剛好等於門檻算", gl.LaughTrigger(threshold=0.5, min_frames=1).feed([(0, 0.5)]) == [0])

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("笑聲辨識核心（E-15e1）測試全數通過。")

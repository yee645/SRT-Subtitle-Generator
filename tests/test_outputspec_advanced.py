# -*- coding: utf-8 -*-
"""
剪輯器 E-22a：進階匯出設定（`subtitle/outputspec.py` 的進階欄位）。
1. 相容：預設、只改基本四項的規格，normalize 結果與參數跟 E-11f 一模一樣（進階欄位不出現）。
2. 搭配規則：容器不收的編碼器換成容器的第一個；只有聲音時視訊欄位不留；Opus 只收 48 kHz、MP3 最多兩聲道；
   AV1 沒有 CBR；最高位元率不小於目標；數字超出範圍夾住、寬高取偶數、壞值用預設。
3. 參數：各編碼器的 CRF、VBR／CBR、編碼速度、設定檔、層級、10 位元、ProRes、關鍵影格、採樣率、聲道、位元深度。
4. 副檔名、存檔篩選、預估大小、缺編碼器、摘要。
5. assemble.build_command：只有聲音時 nullsink＋-vn、不 map 畫面；像素格式照規格。
6. 真的輸出（有 ffmpeg 時）：每一種檔案類型各做一支，ffprobe 看格式、編碼器、採樣率、聲道、像素格式。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble, burner  # noqa: E402
from subtitle import outputspec as o  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
check("預設：normalize 只有四個基本欄位", o.normalize({}) == o.DEFAULT)
basic = {"resolution": "720p", "fps": "30", "quality": "high", "audio": "256"}
check("只改基本四項：不多出進階欄位", o.normalize(basic) == basic)
check("寫成預設值的進階欄位不留", o.normalize({"container": "mp4", "vcodec": "h264", "acodec": "aac",
                                            "vbitrate": 10, "samplerate": "source"}) == o.DEFAULT)
check("預設的參數跟 E-11f 一樣", o.video_args({}) == ["-c:v", "libx264", "-preset", "medium", "-crf", "20"]
      and o.audio_args({}) == ["-c:a", "aac", "-b:a", "192k"] and o.pix_fmt({}) == "yuv420p", str(o.video_args({})))
check("FIELDS 仍是基本四項", list(o.FIELDS) == ["resolution", "fps", "quality", "audio"])

# ----- 2 -----
webm = o.normalize({"container": "webm", "vcodec": "h264", "acodec": "aac"})
check("WebM：H.264 換成 VP9、AAC 換成 Opus", webm.get("vcodec") == "vp9" and webm.get("acodec") == "opus", str(webm))
mp3 = o.normalize({"container": "mp3", "vcodec": "h265", "rate": "vbr"})
check("只有聲音：視訊編碼器不留", "vcodec" not in mp3 and mp3["acodec"] == "mp3", str(mp3))
check("Opus 只收 48 kHz", o.full({"container": "webm", "samplerate": "44100"})["samplerate"] == "48000")
check("MP3 最多兩聲道、96 kHz 換成 48 kHz",
      o.full({"container": "mp3", "channels": "6", "samplerate": "96000"})[("channels")] == "2"
      and o.full({"container": "mp3", "samplerate": "96000"})["samplerate"] == "48000")
check("AAC 收 5.1、96 kHz", o.full({"channels": "6", "samplerate": "96000"})["channels"] == "6"
      and o.full({"samplerate": "96000"})["samplerate"] == "96000")
check("AV1 沒有 CBR：改成 VBR", o.full({"vcodec": "av1", "rate": "cbr"})["rate"] == "vbr")
check("最高位元率不小於目標", o.full({"rate": "vbr", "vbitrate": 20, "vmaxrate": 5})["vmaxrate"] == 20)
check("數字超出範圍夾住", o.full({"vbitrate": 99999})["vbitrate"] == 800.0 and o.full({"vbitrate": -1})["vbitrate"] == 0.1)
check("寬高取偶數、夾住", o.full({"width": 1281, "height": 3})["width"] == 1280
      and o.full({"width": 1281, "height": 3})["height"] == 16)
check("壞值用預設", o.full({"vbitrate": "abc", "width": None, "container": "avi", "vcodec": 3})
      == o.full({}), str(o.normalize({"vbitrate": "abc", "width": None, "container": "avi", "vcodec": 3})))
check("不是 dict 當預設", o.normalize("壞掉") == o.DEFAULT and o.normalize(None) == o.DEFAULT)
check("容器收的編碼器清單", [k for k, _l in o.video_codecs("mov")] == ["h264", "h265", "prores"]
      and o.video_codecs("wav") == [] and [k for k, _l in o.audio_codecs("webm")] == ["opus"])

# ----- 3 -----
crf = {c: o.video_args({"vcodec": c, "container": "mkv", "quality": "high"}) for c in ("h264", "h265", "av1", "vp9")}
check("各編碼器的 CRF（高）", [a[a.index("-crf") + 1] for a in crf.values()] == ["18", "20", "24", "24"], str(crf))
check("VP9 的 CRF 帶 -b:v 0", crf["vp9"][-2:] == ["-b:v", "0"])
vbr = o.video_args({"rate": "vbr", "vbitrate": 8, "vmaxrate": 12})
check("VBR：目標、最高、緩衝", vbr[vbr.index("-b:v") + 1] == "8M" and vbr[vbr.index("-maxrate") + 1] == "12M"
      and vbr[vbr.index("-bufsize") + 1] == "24M" and "-crf" not in vbr, str(vbr))
cbr = o.video_args({"rate": "cbr", "vbitrate": 2.5})
check("CBR：最低＝最高＝目標", cbr[cbr.index("-minrate") + 1] == "2.5M" == cbr[cbr.index("-maxrate") + 1], str(cbr))
check("編碼速度：x264 preset、AV1 數字、VP9 cpu-used",
      o.video_args({"speed": "slow"})[3] == "slow"
      and o.video_args({"vcodec": "av1", "container": "mkv", "speed": "veryslow"})[3] == "2"
      and "-cpu-used" in o.video_args({"container": "webm"}))
h264 = o.video_args({"profile": "high", "level": "4.1", "keyint": "2"})
check("H.264 設定檔、層級、關鍵影格", h264[h264.index("-profile:v") + 1] == "high"
      and h264[h264.index("-level:v") + 1] == "4.1"
      and h264[h264.index("-force_key_frames") + 1] == "expr:gte(t,n_forced*2)", str(h264))
h265 = o.video_args({"vcodec": "h265", "bitdepth": "10", "level": "5.1"})
check("H.265 10 位元：main10、yuv420p10le、hvc1 標記、層級", "main10" in h265 and "hvc1" in h265
      and "level-idc=5.1" in h265 and o.pix_fmt({"vcodec": "h265", "bitdepth": "10"}) == "yuv420p10le", str(h265))
check("H.264 不收 10 位元（像素格式照 8 位元）", o.pix_fmt({"bitdepth": "10"}) == "yuv420p")
pr = o.video_args({"container": "mov", "vcodec": "prores", "prores": "lt", "keyint": "2", "rate": "vbr"})
check("ProRes：設定檔數字、沒有位元率與關鍵影格", pr[pr.index("-profile:v") + 1] == "1" and "-b:v" not in pr
      and "-force_key_frames" not in pr and "-crf" not in pr, str(pr))
check("ProRes 像素格式：422 10 位元、4444", o.pix_fmt({"container": "mov", "vcodec": "prores"}) == "yuv422p10le"
      and o.pix_fmt({"container": "mov", "vcodec": "prores", "prores": "4444"}) == "yuv444p10le")
aud = o.audio_args({"samplerate": "44100", "channels": "1", "audio": "320"})
check("採樣率、聲道；位元率放最後", aud == ["-c:a", "aac", "-ar", "44100", "-ac", "1", "-b:a", "320k"], str(aud))
check("PCM 24 位元、不帶位元率", o.audio_args({"container": "wav", "abits": "24"}) == ["-c:a", "pcm_s24le"])
check("FLAC 24 位元", o.audio_args({"container": "flac", "abits": "24"})[-4:]
      == ["-sample_fmt", "s32", "-bits_per_raw_sample", "24"])
check("只有聲音：沒有視訊參數與像素格式", o.video_args({"container": "m4a"}) == [] and o.pix_fmt({"container": "m4a"}) is None)

# ----- 4 -----
check("副檔名", [o.extension({"container": c}) for c in ("mp4", "mov", "mkv", "webm", "m4a", "mp3", "wav", "flac")]
      == [".mp4", ".mov", ".mkv", ".webm", ".m4a", ".mp3", ".wav", ".flac"])
check("換副檔名", o.with_extension("/a/影片_剪輯.mov", {"container": "mkv"}) == "/a/影片_剪輯.mkv")
check("存檔篩選", o.file_filter({"container": "wav"}).startswith("WAV 聲音 (*.wav)")
      and o.file_filter({}).startswith("MP4 影片 (*.mp4)"))
check("預估大小：VBR 10 Mbps＋192k、60 秒", o.estimate_bytes({"rate": "vbr"}, 60) == int((10e6 + 192e3) * 60 / 8))
check("預估大小：WAV 48 kHz 立體聲 16 位元", o.estimate_bytes({"container": "wav"}, 10) == 48000 * 2 * 16 * 10 // 8)
check("預估大小：CRF、ProRes、FLAC、沒有長度 → None",
      o.estimate_bytes({}, 60) is None and o.estimate_bytes({"container": "mov", "vcodec": "prores"}, 60) is None
      and o.estimate_bytes({"container": "flac"}, 60) is None and o.estimate_bytes({"rate": "vbr"}, 0) is None)
check("缺編碼器：講選單文字；None 不檢查", o.missing_encoders({"container": "webm"}, {"aac", "libx264"})
      == ["VP9", "Opus"] and o.missing_encoders({"container": "webm"}, None) == [])
check("encoders", o.encoders({}) == ["libx264", "aac"] and o.encoders({"container": "wav"}) == ["pcm_s16le"])
check("摘要：預設與基本四項照舊", o.summary({}) == "照原片（品質標準、聲音 192k）"
      and o.summary(basic) == "720p、30 格／秒、品質高、聲音 256k")
check("摘要：進階", o.summary({"container": "mov", "vcodec": "prores", "acodec": "pcm", "abits": "24"})
      == "MOV、Apple ProRes、原尺寸、原本的幀率、ProRes 422 HQ、聲音 PCM 24 位元",
      o.summary({"container": "mov", "vcodec": "prores", "acodec": "pcm", "abits": "24"}))
check("摘要：只有聲音", o.summary({"container": "mp3", "audio": "320"}) == "只有聲音：MP3、聲音 MP3 320k")
check("摘要：自訂寬高、VBR、48 kHz", o.summary({"resolution": "custom", "width": 1080, "height": 1350, "rate": "vbr",
                                           "vbitrate": 6, "samplerate": "48000"})
      == "1080×1350、原本的幀率、平均 6 Mbps、聲音 AAC 192k 48 kHz")
check("自訂寬高：縮進去補黑邊、輸出尺寸", "pad=1080:1350" in o.video_filter({"resolution": "custom", "width": 1080,
                                                                     "height": 1350})
      and o.output_size(1920, 1080, {"resolution": "custom", "width": 1080, "height": 1350}) == (1080, 1350))
check("幀率 29.97 用分數", o.video_filter({"fps": "29.97"}) == "fps=30000/1001" and o.video_filter({"fps": "25"}) == "fps=25")

# ----- 5 -----
tl = assemble.normalize({"main": [{"path": "/m.mp4", "in": 0, "out": 2}]})
media = {"/m.mp4": {"video": True, "audio": True}}
cmd = assemble.build_command(tl, "o.wav", media, (640, 360, 30), spec={"container": "wav"})
graph = cmd[cmd.index("-filter_complex") + 1]
maps = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-map"]
check("只有聲音：畫面接 nullsink、只 map 聲音、-vn", graph.endswith("nullsink") and len(maps) == 1 and "-vn" in cmd
      and "-c:v" not in cmd and "-pix_fmt" not in cmd, str(maps))
cmd = assemble.build_command(tl, "o.mov", media, (640, 360, 30), spec={"container": "mov", "vcodec": "prores"})
check("像素格式照規格", cmd[cmd.index("-pix_fmt") + 1] == "yuv422p10le")

# ----- 6 -----
if shutil.which("ffmpeg") and shutil.which("ffprobe"):
    tmp = tempfile.mkdtemp()
    src = os.path.join(tmp, "src.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=1",
                    "-f", "lavfi", "-i", "sine=duration=1:sample_rate=44100", "-c:v", "libx264", "-preset",
                    "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", src], check=True)
    available = burner.ffmpeg_encoders()
    check("讀得到 ffmpeg 的編碼器", available is not None and "libx264" in available and "aac" in available)
    cases = (
        ("h265.mp4", {"vcodec": "h265", "bitdepth": "10", "speed": "ultrafast"}, "mov,mp4",
         {"hevc": {"pix_fmt": "yuv420p10le"}, "aac": {}}),
        ("vp9.webm", {"container": "webm", "speed": "ultrafast"}, "matroska,webm",
         {"vp9": {}, "opus": {"sample_rate": "48000"}}),
        ("prores.mov", {"container": "mov", "vcodec": "prores", "acodec": "pcm", "abits": "24"}, "mov,mp4",
         {"prores": {"pix_fmt": "yuv422p10le"}, "pcm_s24le": {}}),
        ("cbr.mkv", {"container": "mkv", "rate": "cbr", "vbitrate": 1, "speed": "ultrafast", "acodec": "ac3",
                     "channels": "1", "resolution": "custom", "width": 320, "height": 320, "fps": "29.97"},
         "matroska,webm", {"h264": {"width": 320, "height": 320, "r_frame_rate": "30000/1001"},
                           "ac3": {"channels": 1}}),
        ("a.mp3", {"container": "mp3", "samplerate": "44100", "audio": "128"}, "mp3",
         {"mp3": {"sample_rate": "44100"}}),
        ("a.wav", {"container": "wav", "samplerate": "96000"}, "wav", {"pcm_s16le": {"sample_rate": "96000"}}),
        ("a.flac", {"container": "flac", "channels": "1"}, "flac", {"flac": {"channels": 1}}),
        ("a.m4a", {"container": "m4a"}, "mov,mp4", {"aac": {}}),
    )
    for name, spec, fmt, want in cases:
        if o.missing_encoders(spec, available):
            print("SKIP", name, "（這個 ffmpeg 沒有", o.missing_encoders(spec, available), "）")
            continue
        out = os.path.join(tmp, "out_" + name)
        try:
            assemble.render({"main": [{"path": src, "in": 0, "out": 1}]}, out, spec=spec)
        except (RuntimeError, ValueError) as exc:
            check(f"真的輸出 {name}", False, str(exc))
            continue
        info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height,"
                                          "pix_fmt,sample_rate,channels,r_frame_rate", "-show_entries",
                                          "format=format_name", "-of", "json", out],
                                         capture_output=True, text=True).stdout)
        streams = {s["codec_name"]: s for s in info["streams"]}
        ok = info["format"]["format_name"].startswith(fmt) and set(streams) == set(want) and all(
            streams[c].get(k) == v for c, attrs in want.items() for k, v in attrs.items())
        check(f"真的輸出 {name}：格式、編碼器與細節", ok, json.dumps(info, ensure_ascii=False)[:400])
    # 缺編碼器：先講清楚、不跑 ffmpeg
    saved = burner._ENCODERS_CACHE.copy()
    burner._ENCODERS_CACHE[shutil.which("ffmpeg")] = frozenset({"libx264", "aac"})
    try:
        assemble.render({"main": [{"path": src, "in": 0, "out": 1}]}, os.path.join(tmp, "x.webm"),
                        spec={"container": "webm"})
        check("缺編碼器：拋錯", False)
    except assemble.AssembleError as exc:
        check("缺編碼器：拋錯、講缺哪個", "VP9" in str(exc) and "Opus" in str(exc), str(exc))
    finally:
        burner._ENCODERS_CACHE.clear()
        burner._ENCODERS_CACHE.update(saved)
    check("缺編碼器：沒留下檔案", not any(n.startswith("x.") for n in os.listdir(tmp)))
    shutil.rmtree(tmp, ignore_errors=True)
else:
    print("SKIP 真的輸出（沒有 ffmpeg）")

print()
print("FAIL:", len(failures)) if failures else print("進階匯出設定（E-22a）核心測試全數通過。")
sys.exit(1 if failures else 0)

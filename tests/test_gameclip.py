# -*- coding: utf-8 -*-
"""
剪輯器 E-15a1：遊戲精彩片段核心（subtitle/gameclip.py）。

1. 設定：壞掉、型別不對、出界的欄位回到預設或夾在範圍內；fps 只收 30／60。
2. 編碼器：照偏好排（NVIDIA → AMD → Intel → CPU），libx264 一定在；試壓失敗就換下一個，都不行用 libx264；
   參數的關鍵格間隔＝每段秒數。
3. 錄影命令：視窗用 gfxcapture＋執行檔正規式（跳脫、不分大小寫）、螢幕用 ddagrab；CPU 編碼器先 hwdownload；
   有麥克風才加 dshow 與 AAC；segment 循環緩衝的段數涵蓋要存的秒數。沒選遊戲拋錯。
4. 緩衝：只認 segNNN.ts、照時間排；plan_clip 不拿還在寫的最後一段、不拿空檔、往前數到夠、遇到斷點停。
5. merge_windows：重疊、相接的併成一段，分開的不併。
6. 檔名與清單：不能放進檔名的字換掉、撞名加編號；清單檔路徑跳脫單引號。
7. 真的跑一次（有 ffmpeg 才跑）：lavfi 假畫面錄進循環緩衝 → 檔案數不超過循環段數 → 存剛剛 6 秒成 mp4、
   長度對、有聲音；接失敗時不留半支檔案；放進全域素材庫分類是「遊戲精彩」。
8. 麥克風清單：從 dshow 的輸出抓出 (audio) 的名稱。
"""
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assetlib  # noqa: E402
from subtitle import gameclip as gc  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def raises(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except gc.GameClipError as exc:
        return str(exc)
    return None


# ---- 1. 設定 ----
d = gc.normalize_settings(None)
check("沒有設定：全部預設", d == gc.SETTINGS_DEFAULTS)
s = gc.normalize_settings({"source": "x", "fps": 45, "keep": 9999, "monitor": -3, "mic": 5, "hotkey": "  ",
                           "encoder": "bogus", "window_exe": " game.exe "})
check("壞的來源回預設", s["source"] == "window")
check("fps 只收 30／60", s["fps"] == gc.DEFAULT_FPS and gc.normalize_settings({"fps": 30})["fps"] == 30)
check("秒數夾在範圍內", s["keep"] == gc.KEEP_RANGE[1] and gc.normalize_settings({"keep": 1})["keep"] == gc.KEEP_RANGE[0])
check("螢幕編號不小於 0", s["monitor"] == 0)
check("型別不對的字串欄位回預設", s["mic"] == "" and s["hotkey"] == gc.DEFAULT_HOTKEY and s["encoder"] == "")
check("字串去頭尾空白", s["window_exe"] == "game.exe")
check("布林、NaN 不當數字", gc.normalize_settings({"keep": True, "fps": float("nan")})["keep"] == gc.KEEP_SECONDS
      and gc.normalize_settings({"fps": float("nan")})["fps"] == gc.DEFAULT_FPS)
check("自動錄：只認 True", gc.normalize_settings({"auto": True})["auto"] is True
      and gc.normalize_settings({"auto": 1})["auto"] is False and d["auto"] is False)
check("縮到系統匣：預設開、只有 False 才關", d["tray"] is True and gc.normalize_settings({"tray": False})["tray"] is False
      and gc.normalize_settings({"tray": 0})["tray"] is True)
check("音量觸發欄位：預設與壞值", d["loud"] is False and d["loud_level"] == "normal" and d["loud_cap"] == 20
      and gc.normalize_settings({"loud": True, "loud_level": "x", "loud_cap": 999})["loud_cap"] == 100
      and gc.normalize_settings({"loud": True, "loud_level": "high"})["loud_level"] == "high")
check("認得的編碼器留著", gc.normalize_settings({"encoder": "h264_amf"})["encoder"] == "h264_amf")
check("循環段數涵蓋秒數", gc.wrap_count(30) * gc.SEGMENT_SECONDS >= 30 + 2 * gc.SEGMENT_SECONDS
      and gc.wrap_count(31) == 16 + gc.EXTRA_SEGMENTS)

# ---- 2. 編碼器 ----
listing = """Encoders:
 V....D libx264              libx264 H.264
 V....D h264_qsv             H.264 QSV
 V....D h264_nvenc           NVIDIA NVENC H.264 encoder
 A....D aac                  AAC
 V....D h264_amf_fake        not real
"""
check("照偏好排", gc.encoder_candidates(listing) == ["h264_nvenc", "h264_qsv", "libx264"])
check("沒列出也有 libx264", gc.encoder_candidates("") == ["libx264"])
check("聲音編碼器不算", "aac" not in gc.encoder_candidates(" A....D h264_nvenc x"))
tried = []


def fake_run(ok):
    def run(cmd):
        enc = cmd[cmd.index("-c:v") + 1]
        tried.append(enc)
        if enc == "boom":
            raise OSError("no")
        return (0 if enc in ok else 1, "")
    return run


check("第一個失敗換下一個", gc.pick_encoder("ffmpeg", ["h264_nvenc", "h264_qsv", "libx264"],
                                    fake_run({"h264_qsv", "libx264"})) == "h264_qsv" and tried == ["h264_nvenc", "h264_qsv"])
check("跑不起來（OSError）也換下一個", gc.pick_encoder("ffmpeg", ["boom", "h264_amf"], fake_run({"h264_amf"})) == "h264_amf")
check("都不行用 libx264", gc.pick_encoder("ffmpeg", ["h264_nvenc"], fake_run(set())) == "libx264")
tried.clear()


def listing_run(c):
    if c[-1] == "-encoders":
        return 0, listing
    return fake_run({"h264_qsv", "libx264"})(c)


check("偵測：先列再試", gc.detect_encoder("ffmpeg", listing_run) == "h264_qsv" and tried == ["h264_nvenc", "h264_qsv"])


def broken(c):
    raise OSError("no ffmpeg")


check("偵測：ffmpeg 跑不起來用 libx264", gc.detect_encoder("ffmpeg", broken) == "libx264")
check("麥克風清單命令", gc.mics_command("ff")[-4:] == ["-f", "dshow", "-i", "dummy"])
check("試壓命令只壓一格", "-frames:v" in gc.probe_command("ffmpeg", "x") and gc.probe_command("f", "x")[0] == "f")
for enc in ("h264_nvenc", "h264_amf", "h264_qsv", "libx264"):
    args = gc.encoder_args(enc, 60)
    check(f"{enc}：關鍵格間隔＝每段秒數", args[args.index("-g") + 1] == str(60 * gc.SEGMENT_SECONDS)
          and args[args.index("-c:v") + 1] == enc
          and f"n_forced*{gc.SEGMENT_SECONDS}" in args[args.index("-force_key_frames") + 1])

# ---- 3. 錄影命令 ----
check("沒選遊戲拋錯", raises(gc.exe_pattern, "  ") is not None)
pat = gc.exe_pattern(r"C:\Games\My.Game (x64).exe")
check("執行檔正規式：只取檔名、跳脫、不分大小寫", pat == r"(?i)^My\.Game\ \(x64\)\.exe$", pat)
win = gc.normalize_settings({"source": "window", "window_exe": "it's.exe", "fps": 30})
vf = gc.video_filter(win, "h264_nvenc")
check("視窗：gfxcapture、單引號跳脫、幀率", vf.startswith("gfxcapture=window_exe='") and "\\'" in vf
      and "max_framerate=30" in vf and "hwdownload" not in vf, vf)
check("CPU 編碼器先搬回記憶體", gc.video_filter(win, "libx264").endswith(",hwdownload,format=bgra,format=yuv420p"))
check("Intel 用 nv12", gc.video_filter(win, "h264_qsv").endswith("format=nv12"))
scr = gc.normalize_settings({"source": "screen", "monitor": 1})
check("螢幕：ddagrab 第幾個螢幕", gc.video_filter(scr, "h264_amf").startswith("ddagrab=output_idx=1:framerate=60"))
check("視窗沒選遊戲：組命令拋錯", raises(gc.record_command, "ffmpeg", gc.normalize_settings({}), "libx264", "/b") is not None)
cmd = gc.record_command("ffmpeg", scr, "h264_nvenc", "/buf")
check("沒麥克風：不加 dshow、不加聲音", "dshow" not in cmd and "-c:a" not in cmd and cmd.count("-map") == 1)
check("循環緩衝參數", cmd[cmd.index("-segment_wrap") + 1] == str(gc.wrap_count(scr["keep"]))
      and cmd[cmd.index("-segment_time") + 1] == str(gc.SEGMENT_SECONDS) and cmd[-1].endswith("seg%03d.ts"))
mic = gc.normalize_settings({"source": "screen", "mic": "麥克風 (USB)"})
cmd = gc.record_command("ffmpeg", mic, "libx264", "/buf")
check("有麥克風：dshow＋AAC＋對到第 0 個輸入", "audio=麥克風 (USB)" in cmd and "aac" in cmd
      and cmd[cmd.index("-map", cmd.index("-map") + 1) + 1] == "0:a")

# ---- 4. 緩衝 ----
tmp = tempfile.mkdtemp(prefix="gameclip_")
try:
    buf = os.path.join(tmp, "buf")
    os.makedirs(buf)
    now = time.time()
    # seg 檔名循環：時間決定先後，不是檔名
    for i, (name, age, size) in enumerate([("seg002.ts", 10, 5), ("seg000.ts", 8, 5), ("seg001.ts", 6, 0),
                                           ("seg003.ts", 4, 5), ("seg004.ts", 2, 5), ("seg005.ts", 0, 3)]):
        p = os.path.join(buf, name)
        with open(p, "wb") as f:
            f.write(b"x" * size)
        os.utime(p, (now - age, now - age))
    with open(os.path.join(buf, "notes.txt"), "w") as f:
        f.write("keep")
    segs = gc.segments(buf)
    check("只認 segNNN.ts、照時間排", [os.path.basename(s[0]) for s in segs]
          == ["seg002.ts", "seg000.ts", "seg001.ts", "seg003.ts", "seg004.ts", "seg005.ts"])
    names = [os.path.basename(p) for p in gc.plan_clip(segs, 4)]
    check("不拿還在寫的、往前數到夠", names == ["seg003.ts", "seg004.ts"], names)
    names = [os.path.basename(p) for p in gc.plan_clip(segs, 60)]
    check("不拿空檔", names == ["seg002.ts", "seg000.ts", "seg003.ts", "seg004.ts"], names)
    gap = [("/a", 0.0, 1), ("/b", 2.0, 1), ("/c", 20.0, 1), ("/d", 22.0, 1), ("/e", 24.0, 1)]
    check("遇到斷點停（停過又重錄）", gc.plan_clip(gap, 60) == ["/c", "/d"])
    check("至少一段", gc.plan_clip(gap, 0) == ["/d"])
    check("只有一段（還在寫）拋錯", raises(gc.plan_clip, [("/a", 0, 9)], 30) is not None)
    check("沒有東西拋錯", raises(gc.plan_clip, [], 30) is not None)
    check("資料夾不在回空的", gc.segments(os.path.join(tmp, "nope")) == [])
    check("清緩衝只刪 seg 檔", gc.clear_buffer(buf) == 6 and os.listdir(buf) == ["notes.txt"])
    check("等目前這段寫完", gc.ready_delay() > gc.SEGMENT_SECONDS)

    # ---- 5. merge_windows ----
    check("重疊的併", gc.merge_windows([40, 50], 30) == [(10, 50)])
    check("相接的併、分開的不併", gc.merge_windows([30, 60, 200], 30) == [(0.0, 60), (170, 200)])
    check("往後也算、不小於 0、亂序也行", gc.merge_windows([10, 5], 30, 2) == [(0.0, 12)])

    # ---- 6. 檔名與清單 ----
    when = datetime.datetime(2026, 12, 9, 23, 14, 5)
    check("檔名", gc.clip_name(when, r"C:\g\Apex:Legends?.exe") == "遊戲精彩_Apex_Legends_2026-12-09_23-14-05.mp4",
          gc.clip_name(when, "Apex:Legends?.exe"))
    check("沒遊戲名", gc.clip_name(when) == "遊戲精彩_2026-12-09_23-14-05.mp4")
    out = os.path.join(tmp, "out")
    os.makedirs(out)
    open(os.path.join(out, "a.mp4"), "w").close()
    check("撞名加編號", gc.free_path(out, "a.mp4") == os.path.join(out, "a (2).mp4")
          and gc.free_path(out, "b.mp4") == os.path.join(out, "b.mp4"))
    lst = gc.concat_list(["/x/it's.ts"])
    check("清單跳脫單引號", lst == "file '/x/it'\\''s.ts'\n", lst)
    cc = gc.concat_command("ffmpeg", "/l.txt", "/o.mp4.part")
    check("接片段不重新壓縮、指定 mp4", cc[cc.index("-c") + 1] == "copy" and cc[cc.index("-f", cc.index("-c")) + 1] == "mp4")

    # ---- 場次與觸發方式（E-15d1）----
    check("場次標籤：沒有空白", gc.session_tag(when) == "場次12/09-23:14:05" and " " not in gc.session_tag(when))
    check("遊戲標籤：拿掉路徑與 .exe、空白換底線", gc.game_tag(r"C:\Games\Apex Legends.EXE") == "Apex_Legends"
          and gc.game_tag("") == "")
    check("觸發方式：照順序、不重複、不認得的略過", gc.clip_tags("場次x", "a.exe", ["loud", "hotkey", "loud", "?"])
          == ["場次x", "a", "聲音變大", "熱鍵"])
    check("什麼都沒有：空的", gc.clip_tags() == [])
    fake = [{"id": "2", "category": gc.CATEGORY, "tags": ["場次X"], "added": "2026-12-09", "name": "b"},
            {"id": "1", "category": gc.CATEGORY, "tags": ["場次x"], "added": "2026-12-09", "name": "a"},
            {"id": "3", "category": "video", "tags": ["場次x"], "added": "2026-12-09", "name": "c"},
            {"id": "4", "category": gc.CATEGORY, "tags": ["場次xy"], "added": "2026-12-09", "name": "d"}]
    check("這一場：不分大小寫、要完全相同、只算遊戲精彩、照順序", [i["id"] for i in gc.session_items(fake, "場次x")] == ["1", "2"])

    # ---- 8. 麥克風清單 ----
    dshow = '''[dshow @ 0x1] "HD Webcam" (video)
[dshow @ 0x1]   Alternative name "@device_pnp_x"
[dshow @ 0x1] "麥克風 (Realtek(R) Audio)" (audio)
[dshow @ 0x1] "Line In" (audio)
[dshow @ 0x1] "Line In" (audio)'''
    check("麥克風清單", gc.dshow_audio_devices(dshow) == ["麥克風 (Realtek(R) Audio)", "Line In"])
    check("沒輸出回空的", gc.dshow_audio_devices(None) == [])

    # ---- 7. 真的跑一次 ----
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        print("SKIP 沒有 ffmpeg：真的錄與接片段")
    else:
        def run(c):
            p = subprocess.run(c, capture_output=True, text=True, encoding="utf-8", errors="replace")
            return p.returncode, p.stderr

        def probe(path):
            p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
                                "-of", "json", path], capture_output=True, text=True)
            return json.loads(p.stdout or "{}")

        live = os.path.join(tmp, "live")
        os.makedirs(live)
        keep = 6
        c = gc.test_command(ffmpeg, live, keep=keep, fps=15, seconds=19)
        rec = subprocess.Popen(c, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        _, err = rec.communicate(timeout=120)
        check("假畫面錄進緩衝", rec.returncode == 0, err.decode("utf-8", "replace")[-300:])
        segs = gc.segments(live)
        check("檔案數不超過循環段數（硬碟不會越長越大）", 0 < len(segs) <= gc.wrap_count(keep), str(len(segs)))
        # 錄完了：最後一段也寫完，但 plan_clip 照樣當它還在寫（真的錄的時候就是這樣）
        clip = gc.save_clip(ffmpeg, live, out, when, run, seconds=keep, game="test.exe")
        info = probe(clip)
        dur = float(info.get("format", {}).get("duration", 0))
        kinds = sorted(s.get("codec_type") for s in info.get("streams", []))
        check("存成 mp4、名字對", os.path.basename(clip) == "遊戲精彩_test_2026-12-09_23-14-05.mp4")
        check("長度約等於要的秒數", keep - 0.5 <= dur <= keep + gc.SEGMENT_SECONDS + 0.5, str(dur))
        check("有畫面有聲音", kinds == ["audio", "video"], str(kinds))
        check("沒留暫存與清單", not any(n.endswith(".part") for n in os.listdir(out))
              and "clip_list.txt" not in os.listdir(live))
        again = gc.save_clip(ffmpeg, live, out, when, run, seconds=keep, game="test.exe")
        check("同一秒再存不蓋掉", again != clip and os.path.isfile(clip) and again.endswith("(2).mp4"))

        before = sorted(os.listdir(out))
        msg = raises(gc.save_clip, ffmpeg, live, out, when, lambda c: (1, "x\nInvalid data found"), seconds=keep)
        check("接失敗：拋錯講原因", msg is not None and "Invalid data found" in msg, str(msg))
        check("接失敗：不留半支檔案", sorted(os.listdir(out)) == before)

        def half(c):
            with open(c[-1], "wb") as f:
                f.write(b"")
            return 0, ""
        check("接出空檔也算失敗", raises(gc.save_clip, ffmpeg, live, out, when, half) is not None
              and sorted(os.listdir(out)) == before)

        lib = os.path.join(tmp, "lib")
        items, item, why = gc.add_to_library(lib, [], clip, "2026-12-09", info_of=lambda p: {"seconds": dur})
        check("放進素材庫：分類是遊戲精彩、來源是遊戲錄影", item is not None and item["category"] == gc.CATEGORY
              and item["source"] == gc.SOURCE and os.path.isfile(assetlib.path_of(lib, item)), why)
        check("分類名稱就是遊戲精彩", assetlib.category_name(item["category"]) == "遊戲精彩")
        check("暫存資料夾名稱不當標籤", os.path.basename(out) not in item["tags"], str(item["tags"]))
        lib2 = os.path.join(tmp, "lib2")
        tags = gc.clip_tags(gc.session_tag(when), "C:\\g\\Apex Legends.exe", ["loud", "hotkey", "loud", "x"])
        items3, item3, _ = gc.add_to_library(lib2, [], again, "2026-12-09", tags=tags)
        check("加上場次、遊戲、觸發方式標籤", all(t in item3["tags"] for t in tags) and item3["category"] == gc.CATEGORY,
              str(item3["tags"]))
        found = assetlib.search(items3, gc.session_tag(when))
        check("搜尋框打場次找得到", [i["id"] for i in found] == [item3["id"]])
        check("這一場的片段", [i["id"] for i in gc.session_items(items3, gc.session_tag(when))] == [item3["id"]]
              and gc.session_items(items3, "場次01/01-00:00:00") == [] and gc.session_items(items3, "") == [])
        items2, item2, why2 = gc.add_to_library(lib, items, clip, "2026-12-09")
        check("同一支再放：不重複、講原因", item2 is None and "已經有" in why2 and len(items2) == len(items))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# ---- 精彩合輯（E-15d2）----
fake = [{"id": "1", "category": gc.CATEGORY, "tags": ["場次x", "熱鍵"], "added": "2026-12-10", "name": "a"},
        {"id": "2", "category": gc.CATEGORY, "tags": ["場次x", "精彩合輯"], "added": "2026-12-10", "name": "b"},
        {"id": "3", "category": gc.CATEGORY, "tags": ["場次x"], "added": "2026-12-10", "name": "c"},
        {"id": "4", "category": gc.CATEGORY, "tags": ["場次y"], "added": "2026-12-10", "name": "d"}]
check("合輯的來源：這一場的片段，做好的合輯不算", [i["id"] for i in gc.highlight_sources(fake, "場次x")] == ["1", "3"])
check("合輯檔名：場次換成能放進檔名的字", gc.highlight_name("場次12/10-21:05:33") == "精彩合輯_12-10-21-05-33.mp4",
      gc.highlight_name("場次12/10-21:05:33"))
check("合輯檔名：沒有場次", gc.highlight_name("") == "精彩合輯.mp4")
check("標籤裡的觸發方式照順序", gc.trigger_names(["場次x", "聲音變大", "Apex", "熱鍵"]) == ["聲音變大", "熱鍵"])
marks, total = gc.trigger_markers([(10.0, ["熱鍵"]), (8.0, ["聲音變大", "熱鍵"]), (0.5, [])], segment=2)
check("觸發點：每支結尾往前半段、照累計位置",
      [m["t"] for m in marks] == [9.0, 17.0, 18.0] and total == 18.5, str(marks))
check("觸發點的備註講第幾支、怎麼觸發",
      [m["note"] for m in marks] == ["第 1 支：熱鍵", "第 2 支：聲音變大、熱鍵", "第 3 支：觸發"], str(marks))
check("沒有片段：沒有標記", gc.trigger_markers([]) == ([], 0.0))
for bad in (None, -1, True, "3"):
    try:
        gc.trigger_markers([(5.0, []), (bad, [])])
        check(f"量不到長度要丟錯（{bad!r}）", False)
    except gc.GameClipError as exc:
        check(f"量不到長度要丟錯（{bad!r}）", "第 2 支" in str(exc))

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("遊戲精彩片段核心（E-15a1／d2）測試全數通過。")

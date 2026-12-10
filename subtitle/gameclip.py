# -*- coding: utf-8 -*-
"""
遊戲精彩片段（剪輯器 E-15a1）：邊玩邊錄、按熱鍵把「剛剛那幾十秒」存成一支 mp4。

做法（全部在本機）：

1. 一直開著一個 ffmpeg，把畫面（gfxcapture 錄單一視窗／ddagrab 錄整個螢幕）加麥克風壓成 H.264＋AAC，
   用 segment 輸出切成每段 `SEGMENT_SECONDS` 秒的小檔（mpegts），檔名循環使用（segment_wrap），
   所以緩衝資料夾裡永遠只有最近一兩分鐘，硬碟不會越長越大。
2. 按熱鍵時先等目前這一小段寫完（`ready_delay`），再挑出涵蓋最近 N 秒的那幾段（`plan_clip`），
   用 concat 無損接成 mp4（`concat_command`，不重新壓縮，一兩秒就好），先寫暫存名、成功才改名。
3. 片段放進全域素材庫的「遊戲精彩」分類（`add_to_library`）。

這裡只放資料與純計算＋組命令、寫清單檔、搬檔（零 GUI 依賴、不 import config）；真的去跑 ffmpeg 由外面
傳 `run(cmd) -> (returncode, 輸出文字)` 進來，測試可以用 lavfi 假畫面或假的 run。

顯示卡編碼器：`ffmpeg -encoders` 列出來的不代表這台電腦真的能用（沒有那張卡也會列），所以先
`encoder_candidates` 照偏好排好，再用 `probe_command` 逐一試壓一格，第一個成功的就用（`pick_encoder`）。
"""
import math
import os
import re

SEGMENT_SECONDS = 2           # 每一小段幾秒（也是關鍵格間隔：接起來不用重新壓縮）
KEEP_SECONDS = 30             # 預設存剛剛幾秒
KEEP_RANGE = (10, 120)
FPS_CHOICES = (30, 60)
DEFAULT_FPS = 60
EXTRA_SEGMENTS = 3            # 緩衝多留幾段：寫到一半的那段、邊界誤差、按熱鍵後等待那段
SEGMENT_PATTERN = "seg%03d.ts"
SEGMENT_RE = re.compile(r"^seg\d{3}\.ts$")
CATEGORY = "遊戲精彩"         # 全域素材庫裡的分類（自訂分類的代號就是名稱本身）
SOURCE = "遊戲錄影"
DEFAULT_HOTKEY = "Ctrl+Alt+F10"
SOURCES = (("window", "錄遊戲視窗"), ("screen", "錄整個螢幕"))
SOURCE_NAMES = dict(SOURCES)

# 偏好順序：NVIDIA → AMD → Intel → CPU（libx264 一定有，最後保底）
ENCODERS = (("h264_nvenc", "NVIDIA 顯示卡"), ("h264_amf", "AMD 顯示卡"), ("h264_qsv", "Intel 內顯"),
            ("libx264", "CPU（比較吃效能）"))
ENCODER_NAMES = dict(ENCODERS)
QUALITY = 23                  # 越小越清楚、檔案越大
# 顯示卡編碼器可以直接吃 D3D11 畫面；其他的要先搬回記憶體
D3D11_ENCODERS = ("h264_nvenc", "h264_amf")

SETTINGS_DEFAULTS = {"source": "window", "window_exe": "", "monitor": 0, "fps": DEFAULT_FPS,
                     "keep": KEEP_SECONDS, "mic": "", "hotkey": DEFAULT_HOTKEY, "encoder": "", "auto": False, "tray": True,
                     "loud": False, "loud_level": "normal", "loud_cap": 20, "loud_visual": False,
                     "events": False, "events_level": "big", "events_port": 37157, "events_token": "",
                     "highlight_rank": False, "system_audio": False, "system_audio_warned": False, "laugh": False}


class GameClipError(Exception):
    """錄影或存片段失敗；訊息是給使用者看的中文。"""


# ---- 設定 -------------------------------------------------------------------------------------------

def _int(value, default, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return default
    return max(low, min(high, int(round(value))))


def normalize_settings(raw):
    """設定檔讀進來的 → 乾淨的設定（壞掉、型別不對的欄位用預設值，不丟例外）。"""
    raw = raw if isinstance(raw, dict) else {}
    out = dict(SETTINGS_DEFAULTS)
    if raw.get("source") in SOURCE_NAMES:
        out["source"] = raw["source"]
    for key in ("window_exe", "mic", "hotkey"):
        if isinstance(raw.get(key), str):
            out[key] = raw[key].strip()
    if not out["hotkey"]:
        out["hotkey"] = DEFAULT_HOTKEY
    out["monitor"] = _int(raw.get("monitor"), 0, 0, 15)
    fps = _int(raw.get("fps"), DEFAULT_FPS, 1, 240)
    out["fps"] = fps if fps in FPS_CHOICES else DEFAULT_FPS
    out["keep"] = _int(raw.get("keep"), KEEP_SECONDS, *KEEP_RANGE)
    out["auto"] = raw.get("auto") is True  # E-15b1：遊戲在前景就自動開始錄
    out["tray"] = raw.get("tray") is not False  # E-15b2：關剪輯器時縮到系統匣繼續（預設開）
    out["highlight_rank"] = raw.get("highlight_rank") is True  # E-15i2：精彩合輯照興奮程度排
    out["system_audio"] = raw.get("system_audio") is True  # E-15c2b：錄電腦播出的聲音
    out["system_audio_warned"] = raw.get("system_audio_warned") is True  # 提醒過會錄到別人的聲音
    out["laugh"] = raw.get("laugh") is True  # E-15e2：有人笑就存
    from subtitle import gameloud  # noqa: PLC0415 — E-15c1：音量觸發的三個欄位
    out.update(gameloud.normalize(raw))
    from subtitle import gamestate  # noqa: PLC0415 — E-15f1：遊戲事件的四個欄位
    out.update(gamestate.normalize(raw))
    if raw.get("encoder") in ENCODER_NAMES:
        out["encoder"] = raw["encoder"]
    return out


def wrap_count(keep, segment=SEGMENT_SECONDS):
    """緩衝要循環幾個小檔：涵蓋 keep 秒再多留幾段。"""
    return int(math.ceil(keep / float(segment))) + EXTRA_SEGMENTS


# ---- 編碼器 -----------------------------------------------------------------------------------------

def encoder_candidates(encoders_text):
    """`ffmpeg -hide_banner -encoders` 的輸出 → 照偏好排好、這版 ffmpeg 有的 H.264 編碼器（libx264 保底）。"""
    listed = set()
    for line in str(encoders_text or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].startswith("V"):
            listed.add(parts[1])
    found = [code for code, _ in ENCODERS if code in listed]
    if "libx264" not in found:
        found.append("libx264")
    return found


def encoders_command(ffmpeg):
    return [ffmpeg, "-hide_banner", "-encoders"]


def detect_encoder(ffmpeg, run):
    """列出這版 ffmpeg 有的 → 逐一試壓 → 第一個能用的（都不行或列不出來就 libx264）。"""
    try:
        listing = run(encoders_command(ffmpeg))[1]
    except OSError:
        listing = ""
    return pick_encoder(ffmpeg, encoder_candidates(listing), run)


def probe_command(ffmpeg, encoder):
    """試壓一格的命令：成功（returncode 0）就表示這台電腦真的能用這個編碼器。"""
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
            "color=c=black:size=256x256:rate=30", "-frames:v", "1", "-c:v", encoder, "-f", "null", "-"]


def pick_encoder(ffmpeg, candidates, run):
    """照順序試，回傳第一個能用的；都不行回傳 libx264（CPU 壓，慢但一定能壓）。"""
    for code in candidates:
        try:
            code_ok = run(probe_command(ffmpeg, code))[0] == 0
        except OSError:
            code_ok = False
        if code_ok:
            return code
    return "libx264"


def encoder_args(encoder, fps):
    """編碼器參數：固定品質、關鍵格對齊每一小段（接片段時才能無損直接接）。"""
    gop = str(int(fps) * SEGMENT_SECONDS)
    keys = ["-g", gop, "-force_key_frames", f"expr:gte(t,n_forced*{SEGMENT_SECONDS})"]
    q = str(QUALITY)
    if encoder == "h264_nvenc":
        return ["-c:v", encoder, "-preset", "p4", "-rc", "vbr", "-cq", q, "-b:v", "0"] + keys
    if encoder == "h264_amf":
        return ["-c:v", encoder, "-quality", "speed", "-rc", "cqp", "-qp_i", q, "-qp_p", q] + keys
    if encoder == "h264_qsv":
        return ["-c:v", encoder, "-preset", "veryfast", "-global_quality", q] + keys
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", q, "-pix_fmt", "yuv420p"] + keys


# ---- 組錄影命令 --------------------------------------------------------------------------------------

def _filter_value(text):
    """放進濾鏡參數的字串：用單引號包起來，裡面的單引號與反斜線跳脫。"""
    text = str(text).replace("\\", "\\\\").replace("'", "\\'")
    return f"'{text}'"


def _base(path):
    """只取檔名（Windows 的 \\ 與 / 都當分隔，在哪個系統跑結果都一樣）。"""
    return re.split(r"[\\/]", str(path or "").strip())[-1].strip()


def exe_pattern(exe):
    """執行檔名 → gfxcapture 的 window_exe 正規式（整個檔名、不分大小寫，點與特殊字元跳脫）。"""
    exe = _base(exe)
    if not exe:
        raise GameClipError("還沒選要錄哪個遊戲（執行檔名）")
    return "(?i)^" + re.escape(exe) + "$"


def video_filter(settings, encoder):
    """畫面來源濾鏡（filter_complex 用）：視窗 gfxcapture／螢幕 ddagrab；CPU 編碼器要先搬回記憶體。"""
    fps = settings["fps"]
    if settings["source"] == "window":
        src = (f"gfxcapture=window_exe={_filter_value(exe_pattern(settings['window_exe']))}"
               f":max_framerate={fps}:capture_cursor=0")
    else:
        src = f"ddagrab=output_idx={settings['monitor']}:framerate={fps}:draw_mouse=0"
    if encoder in D3D11_ENCODERS:
        return src
    fmt = "nv12" if encoder == "h264_qsv" else "yuv420p"
    return f"{src},hwdownload,format=bgra,format={fmt}"


def segment_output(folder, keep):
    """segment 輸出：每段固定秒數、檔名循環、每段時間從 0 起（接起來時間軸才連續）。"""
    return ["-f", "segment", "-segment_time", str(SEGMENT_SECONDS), "-segment_wrap", str(wrap_count(keep)),
            "-reset_timestamps", "1", "-segment_format", "mpegts", os.path.join(folder, SEGMENT_PATTERN)]


def record_command(ffmpeg, settings, encoder, folder, system=None):
    """
    真的錄：畫面＋（有選的話）麥克風＋（E-15c2a，system＝(取樣率, 聲道, 埠)）電腦播出的聲音。
    兩種聲音都有就混成一軌（見 `sysaudio.audio_plan`）。settings 先過 normalize_settings。
    """
    from subtitle import sysaudio  # noqa: PLC0415
    inputs, mic_index, system_index = [], None, None
    if settings["mic"]:
        inputs += ["-f", "dshow", "-audio_buffer_size", "50", "-i", "audio=" + settings["mic"]]
        mic_index = 0
    if system:
        inputs += sysaudio.input_args(*system)
        system_index = 1 if mic_index is not None else 0
    mix, audio_maps = sysaudio.audio_plan(mic_index, system_index)
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-filter_complex",
           video_filter(settings, encoder) + "[v]" + mix] + inputs
    cmd += ["-map", "[v]"] + audio_maps + encoder_args(encoder, settings["fps"])
    if audio_maps:
        cmd += ["-c:a", "aac", "-b:a", "160k", "-ar", "48000"]
    return cmd + segment_output(folder, settings["keep"])


def test_command(ffmpeg, folder, keep=KEEP_SECONDS, fps=30, size="320x180", seconds=None, audio=True):
    """測試用：lavfi 假畫面（＋假聲音）走跟真的一樣的 segment 循環緩衝（雲端沒有螢幕可錄）。"""
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-re", "-f", "lavfi", "-i",
           f"testsrc2=size={size}:rate={fps}"]
    if audio:
        cmd += ["-re", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000"]
    if seconds:
        cmd += ["-t", str(seconds)]
    cmd += encoder_args("libx264", fps)
    if audio:
        cmd += ["-c:a", "aac", "-b:a", "96k"]
    return cmd + segment_output(folder, keep)


def mics_command(ffmpeg):
    """列出 Windows 的錄音裝置（名稱在 stderr，returncode 不是 0 是正常的：dummy 本來就開不起來）。"""
    return [ffmpeg, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"]


def dshow_audio_devices(text):
    """`ffmpeg -list_devices true -f dshow -i dummy` 的輸出 → 麥克風名稱清單（照出現順序、不重複）。"""
    names = []
    for line in str(text or "").splitlines():
        m = re.search(r'"([^"]+)"\s*\(audio\)', line)
        if m and m.group(1) not in names:
            names.append(m.group(1))
    return names


# ---- 緩衝與存片段 ------------------------------------------------------------------------------------

def segments(folder):
    """緩衝資料夾裡的小檔 → [(路徑, 修改時間, 大小)]，照寫入先後排（檔名循環使用，只能看時間）。"""
    out = []
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    for name in names:
        if not SEGMENT_RE.match(name):
            continue
        path = os.path.join(folder, name)
        try:
            st = os.stat(path)
        except OSError:
            continue
        out.append((path, st.st_mtime, st.st_size))
    out.sort(key=lambda s: (s[1], s[0]))
    return out


def clear_buffer(folder):
    """開始錄之前清掉上一次留下的小檔（只刪 segNNN.ts，別的檔案不碰）。回傳刪了幾個。"""
    removed = 0
    for path, _, _ in segments(folder):
        try:
            os.remove(path)
            removed += 1
        except OSError:
            pass
    return removed


def ready_delay(segment=SEGMENT_SECONDS):
    """按下熱鍵後要等幾秒再接片段：讓按下去那一刻所在的那一小段寫完。"""
    return segment + 0.5


def plan_clip(segs, seconds, segment=SEGMENT_SECONDS):
    """
    從 segments() 的結果挑出要接的小檔（照時間先後）：最後一個還在寫、不要；空的不要；
    往前數到夠 seconds 秒為止，中間如果斷掉（兩段時間差太多＝停過又重錄）就只取斷點之後。
    一段都沒有就丟 GameClipError。
    """
    done = [s for s in segs[:-1] if s[2] > 0]
    if not done:
        raise GameClipError("緩衝裡還沒有錄好的畫面（剛開始錄要等幾秒）")
    need = max(1, int(math.ceil(seconds / float(segment))))
    picked = [done[-1]]
    for seg in reversed(done[:-1]):
        if len(picked) >= need:
            break
        if picked[0][1] - seg[1] > segment * 2.5:
            break
        picked.insert(0, seg)
    return [s[0] for s in picked]


def merge_windows(triggers, before, after=0.0):
    """
    觸發時間（秒）→ 要存的時間範圍 [(起, 迄)]：每個觸發往前 before 秒、往後 after 秒，重疊或相接的併成一段
    （連按好幾下熱鍵只存一支、不存好幾支內容重複的）。
    """
    spans = sorted((max(0.0, t - before), t + after) for t in triggers)
    out = []
    for start, end in spans:
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out


def concat_list(paths):
    """concat 清單檔內容（路徑用單引號包、裡面的單引號跳脫）。"""
    lines = []
    for path in paths:
        path = os.path.abspath(path).replace("\\", "/").replace("'", "'\\''")
        lines.append(f"file '{path}'")
    return "\n".join(lines) + "\n"


def concat_command(ffmpeg, list_path, out_path):
    """無損接起來：不重新壓縮，只換成 mp4（AAC 要換封裝格式、moov 放前面方便直接播）。"""
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", list_path,
            "-map", "0", "-c", "copy", "-bsf:a", "aac_adtstoasc", "-movflags", "+faststart", "-f", "mp4", out_path]


def _safe(text):
    text = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", str(text or "")).strip(" ._")
    return text[:40]


def clip_name(when, game=""):
    """片段檔名：遊戲精彩_遊戲名_2026-12-09_23-14-05.mp4（when 是 datetime；不能放進檔名的字換掉）。"""
    stamp = when.strftime("%Y-%m-%d_%H-%M-%S")
    game = _safe(os.path.splitext(_base(game))[0])
    return "_".join(p for p in (CATEGORY, game, stamp) if p) + ".mp4"


def free_path(folder, name):
    """folder 裡不跟別人撞名的路徑（撞到就加 (2)、(3)…）。"""
    base, ext = os.path.splitext(name)
    path, n = os.path.join(folder, name), 2
    while os.path.exists(path):
        path = os.path.join(folder, f"{base} ({n}){ext}")
        n += 1
    return path


def save_clip(ffmpeg, buffer_folder, out_folder, when, run, seconds=KEEP_SECONDS, game=""):
    """
    存剛剛 seconds 秒：挑小檔 → 寫清單 → 無損接成暫存 mp4 → 成功才改成正式檔名。回傳片段路徑。
    run(cmd) -> (returncode, 輸出文字)。失敗丟 GameClipError（不留下半支的檔案）。
    """
    paths = plan_clip(segments(buffer_folder), seconds)
    try:
        os.makedirs(out_folder, exist_ok=True)
    except OSError as exc:
        raise GameClipError(f"建不了片段資料夾（{exc}）") from exc
    final = free_path(out_folder, clip_name(when, game))
    tmp = final + ".part"
    list_path = os.path.join(buffer_folder, "clip_list.txt")
    try:
        with open(list_path, "w", encoding="utf-8") as f:
            f.write(concat_list(paths))
        code, output = run(concat_command(ffmpeg, list_path, tmp))
        if code != 0 or not os.path.isfile(tmp) or os.path.getsize(tmp) == 0:
            raise GameClipError("接片段失敗：" + (str(output or "").strip().splitlines() or ["ffmpeg 沒有說原因"])[-1])
        os.replace(tmp, final)
    except OSError as exc:
        raise GameClipError(f"存片段失敗（{exc}）") from exc
    finally:
        for leftover in (tmp, list_path):
            try:
                if os.path.exists(leftover):
                    os.remove(leftover)
            except OSError:
                pass
    return final


# ---- 場次與觸發方式（E-15d1）-------------------------------------------------------------------------
TRIGGERS = (("hotkey", "熱鍵"), ("loud", "聲音變大"), ("button", "手動存"), ("event", "遊戲事件"), ("laugh", "有人笑"))
TRIGGER_NAMES = dict(TRIGGERS)
SESSION_PREFIX = "場次"


def session_tag(started):
    """一場錄影的標籤：場次12/10-21:05:33（沒有空白：搜尋框照空白拆詞，整個標籤才找得到；到秒，連著兩場不會撞）。"""
    return f"{SESSION_PREFIX}{started.strftime('%m/%d-%H:%M:%S')}"


def game_tag(game):
    """遊戲名稱的標籤（執行檔名就拿掉 .exe；空白換底線）。"""
    name = re.split(r"[\\/]", str(game or "").strip())[-1]
    if name.lower().endswith(".exe"):
        name = name[:-4]
    return re.sub(r"\s+", "_", name.strip())[:40]


def clip_tags(session="", game="", triggers=()):
    """片段要加的標籤：場次、遊戲、觸發方式（照第一次出現的順序、不重複；不認得的觸發方式略過）。"""
    tags = [t for t in (session, game_tag(game)) if t]
    for kind in triggers:
        name = TRIGGER_NAMES.get(kind)
        if name and name not in tags:
            tags.append(name)
    return tags


def session_items(items, tag):
    """素材庫裡這一場的片段（標籤完全相同、不分大小寫），照加進來的順序（檔名有時間，同一天照名稱排）。"""
    key = str(tag or "").strip().lower()
    if not key:
        return []
    hits = [i for i in items if i.get("category") == CATEGORY and key in [t.lower() for t in i.get("tags", ())]]
    return sorted(hits, key=lambda i: (i.get("added", ""), i.get("name", "")))


def add_to_library(root, items, path, today, info_of=None, tags=()):
    """
    片段放進全域素材庫、分類設成「遊戲精彩」、加上 tags（場次、遊戲、觸發方式；E-15d1）；暫存資料夾的名稱
    不當標籤。回傳 (新的清單, 那一筆或 None, 略過原因或 "")。
    """
    from subtitle import assetlib
    items, added, skipped = assetlib.import_files(root, items, [path], today, info_of=info_of, source=SOURCE)
    if not added:
        return items, None, (skipped[0][1] if skipped else "沒有加進去")
    items, _ = assetlib.set_category(items, [added[0]["id"]], CATEGORY)
    staging = os.path.basename(os.path.dirname(os.path.abspath(path)))
    items, _ = assetlib.edit_tags(items, [added[0]["id"]], add=list(tags), remove=[staging] if staging else [])
    item = next(i for i in items if i["id"] == added[0]["id"])
    return items, item, ""


# ---- 精彩合輯（E-15d2）-------------------------------------------------------------------------------
HIGHLIGHT_TAG = "精彩合輯"


def highlight_sources(items, tag):
    """要接成合輯的片段：這一場的片段（session_items），已經做好的合輯不算。"""
    return [i for i in session_items(items, tag) if HIGHLIGHT_TAG not in i.get("tags", ())]


def highlight_name(tag):
    """合輯檔名：場次12/10-21:05:33 → 精彩合輯_12-10-21-05-33.mp4（不能放進檔名的字換掉）。"""
    text = str(tag or "").strip()
    if text.startswith(SESSION_PREFIX):
        text = text[len(SESSION_PREFIX):]
    text = _safe(text.replace("/", "-").replace(":", "-"))
    return "_".join(p for p in (HIGHLIGHT_TAG, text) if p) + ".mp4"


def trigger_names(tags):
    """標籤裡的觸發方式（熱鍵／聲音變大／手動存），照標籤的順序。"""
    known = set(TRIGGER_NAMES.values())
    return [t for t in tags if t in known]


def trigger_markers(clips, segment=SEGMENT_SECONDS):
    """
    合輯上的觸發點標記。clips：[(秒數, [觸發方式名稱…])]，照接的順序。
    觸發那一刻落在每支最後一小段裡（存檔會等那一段寫完、再往前取），所以標在每支結尾往前半段的地方。
    回傳 ([{"t", "note"}…], 總長)。秒數量不到（None、負的）丟 GameClipError——位置會整串跑掉，不如不標。
    """
    markers, offset = [], 0.0
    for n, (seconds, names) in enumerate(clips, 1):
        if not isinstance(seconds, (int, float)) or isinstance(seconds, bool) or seconds < 0:
            raise GameClipError(f"第 {n} 支量不到長度")
        t = offset + max(0.0, float(seconds) - segment / 2.0)
        how = "、".join(names) if names else "觸發"
        markers.append({"t": round(t, 3), "note": f"第 {n} 支：{how}"})
        offset += float(seconds)
    return markers, round(offset, 3)

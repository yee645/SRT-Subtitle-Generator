# -*- coding: utf-8 -*-
"""
剪輯器 E-11i：品牌套版接了片頭，附的字幕跟著往後推片頭的長度。

Joyce：套版（片頭）之後，整支字幕提早片頭的長度。原因：套版只動影片，旁邊附的 .srt（照剪點輸出時
放的那一份、或②開著的字幕）還是照沒有片頭的時間。這裡算要推多少、字幕從哪裡來、存到哪裡：

- `intro_length(settings, probe)`：片頭多長（秒）；沒設片頭 0；量不到（沒有 ffprobe、片頭壞掉）None——
  **量不到就不寫**，寧可不附也不附一份時間錯的。
- `sidecar_of(video, exists)`：影片旁邊同名的 .srt／.vtt（照剪點輸出、燒錄都會放一份）。
- `plan(...)`：要不要寫、字幕從哪來（旁邊的字幕檔優先；來源就是②開著的影片時用②的字幕）、
  存到套版影片旁邊同名的哪個檔、推幾秒。
- `shift(cues, seconds)`：整份往後推（沿用 `insertclip.shift_cues`，插入點 0），逐字時間一起推。

燒進畫面的字幕不受影響：建議順序是燒錄→套版，片頭接在燒好的畫面前面，字幕本來就跟著畫面走。

只放純計算（零 GUI 依賴、不 import config）；讀寫檔與介面在 `gui_qt/branding_box.py`。
"""
import os
import shutil
import subprocess

from subtitle import insertclip

SIDECAR_EXTS = (".srt", ".vtt")


def probe_seconds(path, run=subprocess.run, which=shutil.which):
    """
    片頭的畫面有多長（秒）：先看影片軌的長度（套版照影片軌接主片），沒有再看整個檔；
    量不到一律回傳 None——**不用 media.probe_duration**，它失敗時回傳保底的 60 秒，會把字幕推錯。
    """
    if not path or not which("ffprobe") or not os.path.exists(path):
        return None
    for args in (["-select_streams", "v:0", "-show_entries", "stream=duration"],
                 ["-show_entries", "format=duration"]):
        try:
            done = run(["ffprobe", "-v", "error", *args, "-of", "default=noprint_wrappers=1:nokey=1", path],
                       capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return None
        text = (done.stdout or b"").decode("utf-8", errors="ignore").strip().splitlines()
        try:
            seconds = float(text[0]) if done.returncode == 0 and text else 0.0
        except ValueError:
            seconds = 0.0
        if seconds > 0:
            return seconds
    return None


def intro_length(settings, probe=probe_seconds):
    """片頭長度（秒）：沒設片頭 0；probe 量不到（None、0、負的）回傳 None。"""
    path = str((settings or {}).get("intro_path") or "").strip()
    if not path:
        return 0.0
    try:
        seconds = probe(path)
    except Exception:  # noqa: BLE001 —— 量不到一律當不知道
        return None
    try:
        seconds = float(seconds)
    except (TypeError, ValueError):
        return None
    return round(seconds, 3) if seconds > 0 else None


def sidecar_of(video, exists=os.path.exists):
    """影片旁邊同名的字幕檔（.srt 優先）；沒有回傳空字串。"""
    if not video:
        return ""
    base = os.path.splitext(video)[0]
    for ext in SIDECAR_EXTS:
        if exists(base + ext):
            return base + ext
    return ""


def output_path(output_video, ext=".srt"):
    """套版影片旁邊同名的字幕檔。"""
    return os.path.splitext(output_video)[0] + (ext if ext in SIDECAR_EXTS else ".srt")


def plan(source, output_video, offset, player_media="", has_player_cues=False, exists=os.path.exists):
    """
    套版完要不要附字幕：回傳 {"write": bool, "from": "sidecar"／"player"／"", "input": 檔案或空字串,
    "output": 要寫的檔, "offset": 秒, "reason": 不寫的原因（白話）}。
    """
    out = {"write": False, "from": "", "input": "", "output": "", "offset": offset, "reason": ""}
    if offset is None:
        out["reason"] = "量不到片頭多長，沒有附字幕（免得附一份時間不對的）。"
        return out
    side = sidecar_of(source, exists)
    same_as_player = bool(player_media) and os.path.normcase(os.path.abspath(source)) == \
        os.path.normcase(os.path.abspath(player_media))
    if side:
        out.update({"write": True, "from": "sidecar", "input": side,
                    "output": output_path(output_video, os.path.splitext(side)[1])})
    elif same_as_player and has_player_cues:
        out.update({"write": True, "from": "player", "output": output_path(output_video, ".srt")})
    else:
        out["reason"] = "來源影片旁邊沒有字幕檔，也不是②開著的那一支，沒有附字幕。"
    return out


def shift(cues, seconds):
    """整份字幕往後推 seconds 秒（0 或負的原樣複製）。"""
    seconds = float(seconds or 0)
    if seconds <= 0:
        return [dict(c) for c in cues or []]
    return insertclip.shift_cues(list(cues or []), 0.0, seconds)


def summary(info):
    """套版完那一行講附的字幕。"""
    if not info.get("write"):
        return info.get("reason", "")
    name = os.path.basename(info["output"])
    if info["offset"]:
        return f"附的字幕照片頭往後推 {info['offset']:.2f} 秒，存成「{name}」。"
    return f"附的字幕照原本的時間，存成「{name}」（沒有片頭，不用推）。"

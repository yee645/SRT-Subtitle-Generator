# -*- coding: utf-8 -*-
"""
剪輯器 E-11d3：接片不重新壓縮。

接片（E-11d1／d2）原本一律交給 `assemble.render` 整支重新壓縮：長片要等很久、畫質多損一次。主片跟要接的每一支
如果是同一台機器、同一個設定拍的（串流規格一模一樣），用 ffmpeg 的 concat demuxer 直接複製串流就好——幾秒鐘、
畫質不變。規格不一樣（尺寸、影格率、編碼、聲音格式、有的沒聲音）或直接接失敗，呼叫端照舊重新壓縮。

插入（E-10f2）不走這條：要在播放頭切開主片，直接複製串流只能切在關鍵格上，切點會偏。

零 GUI 依賴、不 import config。真的跑 ffprobe／ffmpeg 的地方可以換掉 runner（測試用）。
"""
import json
import os
import subprocess
import tempfile

# 這些都一樣才敢直接接（不一樣的話 concat demuxer 接出來的片會花掉、不同步或播不了）
VIDEO_KEYS = ("codec_name", "profile", "width", "height", "pix_fmt", "r_frame_rate", "time_base", "field_order")
AUDIO_KEYS = ("codec_name", "profile", "sample_rate", "channels", "channel_layout", "time_base")


def signature(path, runner=subprocess.run):
    """
    ffprobe 讀出串流規格：{"video": (…), "audio": (…) 或 None（沒有聲音）}。
    讀不到、或不是剛好一條畫面加最多一條聲音（多音軌、字幕軌之類）：None——這種不直接接。
    """
    keys = sorted(set(VIDEO_KEYS + AUDIO_KEYS))
    cmd = ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type," + ",".join(keys), "-of", "json", path]
    try:
        done = runner(cmd, capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if getattr(done, "returncode", 1) != 0:
        return None
    try:
        streams = json.loads(done.stdout or b"{}").get("streams") or []
    except (ValueError, AttributeError):
        return None
    video = [s for s in streams if s.get("codec_type") == "video"]
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    others = [s for s in streams if s.get("codec_type") not in ("video", "audio")]
    if len(video) != 1 or len(audio) > 1 or others:
        return None
    return {"video": tuple(video[0].get(k) for k in VIDEO_KEYS),
            "audio": tuple(audio[0].get(k) for k in AUDIO_KEYS) if audio else None}


def compatible(signatures):
    """全部讀得到、而且一模一樣（聲音也要一樣：都有或都沒有）才直接接。回傳 (能不能, 不能的原因)。"""
    signatures = list(signatures)
    if len(signatures) < 2:
        return False, "至少要兩支"
    if any(s is None for s in signatures):
        return False, "有一支讀不到串流規格（或有多條音軌、字幕軌）"
    first = signatures[0]
    for sig in signatures[1:]:
        if sig["video"] != first["video"]:
            return False, "畫面規格不一樣（編碼、尺寸、影格率…）"
        if sig["audio"] != first["audio"]:
            return False, "聲音規格不一樣（或有的沒有聲音）"
    return True, ""


def list_text(paths):
    """concat demuxer 的清單：一行一個 file '絕對路徑'（路徑裡的單引號照 ffmpeg 的規則跳脫）。"""
    lines = []
    for path in paths:
        escaped = os.path.abspath(path).replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
    return "\n".join(lines) + "\n"


def command(list_path, output_path):
    """
    直接複製串流的 ffmpeg 指令：只取畫面與聲音（沒有聲音也行），不重新壓縮。
    不加 -xerror：AAC 接縫的「Non-monotonic DTS」也會被它當成致命錯誤。少接的情況由 `concat` 量長度抓。
    """
    return ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", list_path,
            "-map", "0:v", "-map", "0:a?", "-c", "copy", "-movflags", "+faststart", output_path]


TOLERANCE = 0.5  # 接好的長度跟預期差超過這麼多秒，就當作有一支沒接上


def duration(path, runner=subprocess.run):
    """ffprobe 量長度（秒）；量不到是 None。"""
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path]
    try:
        done = runner(cmd, capture_output=True, timeout=30, check=False)
        return float((done.stdout or b"").decode().strip())
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return None


def concat(paths, output_path, expected=None, runner=subprocess.run):
    """
    直接複製串流，把 paths 依序接成 output_path。失敗丟 RuntimeError（輸出到一半的檔刪掉），呼叫端改用重新壓縮。
    expected：預期的總長度（秒）。有一支讀不出來時 ffmpeg 照樣結束碼 0、只接讀得到的那幾支，
    所以接完量長度：差超過 TOLERANCE 就當失敗，不會悄悄少接。清單檔放在輸出檔旁邊的暫存檔，做完就刪。
    """
    folder = os.path.dirname(os.path.abspath(output_path))
    fd, list_path = tempfile.mkstemp(suffix=".txt", prefix=".concat-", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            fp.write(list_text(paths))
        try:
            done = runner(command(list_path, output_path), capture_output=True, check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            done, error = None, str(exc)
        if done is not None and done.returncode == 0 and os.path.isfile(output_path) and expected is not None:
            got = duration(output_path, runner)
            if got is None or abs(got - float(expected)) > TOLERANCE:
                done, error = None, f"接好的長度 {got} 秒，跟預期的 {float(expected):.2f} 秒差太多（有一支沒接上）"
        if done is None or done.returncode != 0 or not os.path.isfile(output_path):
            if done is not None:
                error = (done.stderr or b"").decode("utf-8", "replace").strip()[-300:] or "ffmpeg 沒有輸出"
            if os.path.isfile(output_path):
                os.remove(output_path)
            raise RuntimeError(f"直接接失敗：{error}")
    finally:
        if os.path.exists(list_path):
            os.remove(list_path)
    return output_path

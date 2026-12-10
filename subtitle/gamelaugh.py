# -*- coding: utf-8 -*-
"""
笑聲辨識（剪輯器 E-15e1）：遊戲錄影時有人在笑（爆笑、竊笑）就自動存剛剛那段。

用本機的小型聲音分類模型（YAMNet 一類、AudioSet 的 521 類，ONNX 格式）：每一小段寫完，ffmpeg 把聲音轉成
16 kHz 單聲道浮點數，丟給模型，拿「笑聲」那幾類的分數（取最大的）。連續幾格都超過門檻才算笑，
觸發後冷卻一陣子、每場有上限，跟音量觸發一樣。

- 模型**第一次開這個功能時才下載**，只從 `MODEL` 寫的確切網址抓、下載完要對得上 sha256 才用；
  網址或 sha256 還沒填（2026-12-10：開發環境擋 huggingface.co，抓不到模型、驗不了雜湊）就講清楚、不下載。
- 推論套件（onnxruntime）是選用的；沒裝就不能開。
- 聲音只在這台電腦算，不送出去。

只放資料與純計算（零 GUI 依賴、不 import config）；推論、下載、ffmpeg 都可以換掉（測試用）。
"""
import array
import hashlib
import os
import subprocess
import urllib.request

SAMPLE_RATE = 16000
FRAME_HOP = 0.48               # YAMNet 一格的間隔（秒）
THRESHOLD = 0.4                # 笑聲類分數超過這個算笑
MIN_FRAMES = 2                 # 連續這麼多格才算（約 1 秒）
COOLDOWN = 20.0
# AudioSet（YAMNet 的類別順序）裡跟笑有關的：Laughter、Baby laughter、Giggle、Snicker、Belly laugh、Chuckle/chortle
LAUGH_CLASSES = (13, 14, 15, 16, 17, 18)
PACKAGE = "onnxruntime"
INSTALL_HINT = "要用笑聲辨識，請先安裝 onnxruntime：pip install onnxruntime"
# 模型來源：確切網址與 sha256 要在能連到模型主機的電腦上確認後才填（不填就不下載）
MODEL = {"file": "laugh-yamnet.onnx", "url": "", "sha256": ""}
NOT_CONFIGURED = "笑聲辨識的模型來源還沒設定好（要確認下載網址與檔案雜湊），先不能用。"


class LaughError(Exception):
    """給使用者看的中文。"""


def available(importer=None):
    """裝了推論套件嗎。"""
    try:
        (importer or __import__)(PACKAGE)
    except Exception:  # noqa: BLE001
        return False
    return True


def model_path(folder, model=None):
    return os.path.join(folder, (model or MODEL)["file"])


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fp:
        for block in iter(lambda: fp.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def model_ready(folder, model=None):
    """模型已經下載好、而且雜湊對得上？"""
    model = model or MODEL
    path = model_path(folder, model)
    return bool(model["sha256"]) and os.path.isfile(path) and sha256_of(path) == model["sha256"].lower()


def _fetch(url, dest, progress=None):
    with urllib.request.urlopen(url, timeout=60) as resp, open(dest, "wb") as out:  # noqa: S310 —— 只有 https 的確切網址
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while True:
            block = resp.read(1 << 16)
            if not block:
                break
            out.write(block)
            done += len(block)
            if progress and total:
                progress(done / total)


def download(folder, model=None, fetch=None, progress=None):
    """
    第一次用：下載模型到 folder（先寫 .part，雜湊對了才換名）。已經有就直接回傳路徑。
    網址或雜湊沒填、不是 https、雜湊不對：丟 LaughError，不留半個檔。
    """
    model = model or MODEL
    if not model.get("url") or not model.get("sha256"):
        raise LaughError(NOT_CONFIGURED)
    if not model["url"].startswith("https://"):
        raise LaughError("模型網址要是 https")
    path = model_path(folder, model)
    if model_ready(folder, model):
        return path
    os.makedirs(folder, exist_ok=True)
    tmp = path + ".part"
    try:
        (fetch or _fetch)(model["url"], tmp, progress)
        if sha256_of(tmp) != model["sha256"].lower():
            raise LaughError("下載的模型檔案對不上（可能下載壞了或被換掉），沒有使用")
        os.replace(tmp, path)
    except OSError as exc:
        raise LaughError(f"下載模型失敗（{exc}）") from exc
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return path


def pcm_command(ffmpeg, path):
    """一小段的聲音 → 16 kHz 單聲道 32 位元浮點數（stdout）。"""
    return [ffmpeg, "-v", "error", "-nostdin", "-i", path, "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE),
            "-f", "f32le", "-"]


def to_floats(data):
    """f32le 位元組 → list[float]（不用 numpy；多出來的不滿 4 位元組丟掉）。"""
    data = bytes(data or b"")
    data = data[: len(data) - len(data) % 4]
    values = array.array("f")
    values.frombytes(data)
    if values.itemsize != 4:  # pragma: no cover —— 所有常見平台 float 都是 4 位元組
        raise LaughError("這台電腦的浮點數格式不支援")
    return list(values)


def laugh_scores(rows, classes=LAUGH_CLASSES):
    """模型每一格的 521 類分數 → 每格笑聲分數（笑聲那幾類取最大）。分數不夠長的那格當 0。"""
    out = []
    for row in rows or ():
        try:
            out.append(max(float(row[c]) for c in classes))
        except (IndexError, TypeError, ValueError):
            out.append(0.0)
    return out


def segment_laughs(ffmpeg, path, start, infer, run=None):
    """
    一小段 → [(start＋第幾格×FRAME_HOP, 笑聲分數)]。infer(waveform) → 每格分數的 rows（模型）。
    run(cmd) → (結束碼, stdout 位元組)。讀不到、沒有聲音：空清單。
    """
    if run is None:
        def run(cmd):
            done = subprocess.run(cmd, capture_output=True, timeout=30, check=False)
            return done.returncode, done.stdout or b""
    try:
        code, data = run(pcm_command(ffmpeg, path))
    except (OSError, subprocess.SubprocessError):
        return []
    wave = to_floats(data) if code == 0 else []
    if not wave:
        return []
    return [(start + n * FRAME_HOP, p) for n, p in enumerate(laugh_scores(infer(wave)))]


class LaughTrigger:
    """feed([(時間, 笑聲分數)]) → 這一批裡觸發的時間（連續 MIN_FRAMES 格超過門檻；冷卻、上限）。"""

    def __init__(self, threshold=THRESHOLD, min_frames=MIN_FRAMES, cooldown=COOLDOWN, cap=20):
        self.threshold = float(threshold)
        self.min_frames = int(min_frames)
        self.cooldown = float(cooldown)
        self.cap = int(cap)
        self.run = 0
        self.fired = []

    @property
    def remaining(self):
        return max(0, self.cap - len(self.fired))

    def feed(self, frames):
        hits = []
        for t, p in frames:
            self.run = self.run + 1 if p >= self.threshold else 0
            if self.run >= self.min_frames and len(self.fired) < self.cap \
                    and (not self.fired or t - self.fired[-1] >= self.cooldown):
                self.fired.append(t)
                hits.append(t)
        return hits


def onnx_infer(model_file):
    """
    真的推論：onnxruntime 開模型，回傳 infer(waveform) → rows。模型輸入是一維波形、第一個輸出是每格分數
    （YAMNet 的 ONNX 版就是這樣）。沒裝套件丟 LaughError。
    """
    try:
        import numpy  # noqa: PLC0415 —— onnxruntime 本來就帶 numpy
        import onnxruntime  # noqa: PLC0415
    except Exception as exc:  # noqa: BLE001
        raise LaughError(INSTALL_HINT) from exc
    session = onnxruntime.InferenceSession(model_file, providers=["CPUExecutionProvider"])
    name = session.get_inputs()[0].name

    def infer(wave):
        return session.run(None, {name: numpy.asarray(wave, dtype=numpy.float32)})[0].tolist()
    return infer

# -*- coding: utf-8 -*-
"""
音量觸發（剪輯器 E-15c1）：遊戲錄影時聲音突然變大（大叫、爆笑）就自動存剛剛那段。

做法：循環緩衝每寫完一小段（`gameclip.SEGMENT_SECONDS` 秒），把那一段的聲音每 `HOP` 秒算一次音量（RMS，
沿用審片助手的 `review.compute_loudness`，不加人聲帶通：遊戲裡大叫、笑聲都要算），換成分貝餵進
`LoudTrigger`：跟最近 `BASELINE_SECONDS` 秒比 z 分數，超過門檻、而且本身夠大聲（`FLOOR_DB`）就觸發。

- 剛開始錄、樣本不夠（`MIN_SAMPLES`）不觸發：基準還沒穩。
- 觸發後 `COOLDOWN` 秒內不再觸發（同一段大叫只存一支），每場最多 `cap` 支（設定可調）。
- 觸發的那一格不算進基準（不然一直大叫基準會被拉高，後面就叫不動）。

只放資料與純計算（零 GUI 依賴、不 import config）；量音量要 ffmpeg，由 `segment_levels` 呼叫，測試可以換掉。
"""
import collections
import math
import statistics

HOP = 0.5                    # 每幾秒算一次音量
BASELINE_SECONDS = 120.0     # 跟最近這麼久比
MIN_SAMPLES = 20             # 至少這麼多格（10 秒）才開始判
FLOOR_DB = -40.0             # 本身要比這大聲才算（太安靜的房間，小聲咳嗽 z 分數也會很高）
COOLDOWN = 20.0              # 觸發後這麼久不再觸發
SENSITIVITY = (("high", "敏感", 2.5), ("normal", "一般", 3.5), ("low", "不敏感", 4.5))
SENSITIVITY_Z = {code: z for code, _name, z in SENSITIVITY}
DEFAULT_SENSITIVITY = "normal"
CAP_RANGE = (1, 100)
DEFAULT_CAP = 20
SILENCE_DB = -90.0


def to_db(rms):
    """RMS（0～1）→ dBFS；0 或壞值當成很安靜。"""
    if not isinstance(rms, (int, float)) or isinstance(rms, bool) or not math.isfinite(rms) or rms <= 0:
        return SILENCE_DB
    return max(SILENCE_DB, 20.0 * math.log10(min(1.0, rms)))


def normalize(raw):
    """
    設定裡音量觸發的欄位（`gameclip.normalize_settings` 叫）：loud（開關）、loud_level（敏感度）、loud_cap，
    以及 E-15h2 的 loud_visual（畫面也要很激烈才存）。
    """
    raw = raw if isinstance(raw, dict) else {}
    level = raw.get("loud_level")
    cap = raw.get("loud_cap")
    if isinstance(cap, bool) or not isinstance(cap, (int, float)) or not math.isfinite(cap):
        cap = DEFAULT_CAP
    return {"loud": raw.get("loud") is True,
            "loud_level": level if level in SENSITIVITY_Z else DEFAULT_SENSITIVITY,
            "loud_cap": max(CAP_RANGE[0], min(CAP_RANGE[1], int(round(cap)))),
            "loud_visual": raw.get("loud_visual") is True}


class LoudTrigger:
    """
    feed([(時間秒, dB), ...]) → 這一批裡觸發的時間（照順序）。時間要一直往前（同一場錄影的時鐘）。
    """

    def __init__(self, z=SENSITIVITY_Z[DEFAULT_SENSITIVITY], cap=DEFAULT_CAP, baseline=BASELINE_SECONDS,
                 min_samples=MIN_SAMPLES, floor=FLOOR_DB, cooldown=COOLDOWN):
        self.z = float(z)
        self.cap = int(cap)
        self.baseline = float(baseline)
        self.min_samples = int(min_samples)
        self.floor = float(floor)
        self.cooldown = float(cooldown)
        self.history = collections.deque()   # (時間, dB)，只留最近 baseline 秒
        self.fired = []                      # 這一場觸發過的時間

    @property
    def remaining(self):
        return max(0, self.cap - len(self.fired))

    def score(self, db):
        """這一格跟基準比的 z 分數；樣本不夠或基準沒有變化回傳 None。"""
        if len(self.history) < self.min_samples:
            return None
        values = [v for _t, v in self.history]
        stdev = statistics.pstdev(values)
        if stdev < 1.0:
            stdev = 1.0  # 基準幾乎沒變化（一直很安靜或一直很吵）：至少 1 dB，不然一點點起伏就爆表
        return (db - statistics.fmean(values)) / stdev

    def feed(self, samples):
        hits = []
        for t, db in samples:
            z = self.score(db)
            loud = z is not None and z >= self.z and db >= self.floor
            if loud and len(self.fired) < self.cap and (not self.fired or t - self.fired[-1] >= self.cooldown):
                self.fired.append(t)
                hits.append(t)
            if not loud:  # 大叫那一格不算進基準
                self.history.append((t, db))
                while self.history and t - self.history[0][0] > self.baseline:
                    self.history.popleft()
        return hits


def segment_levels(path, start, compute=None):
    """
    一小段的音量 → [(start＋段內秒數, dB)]。compute(path, hop) 回傳 [(段內秒數, rms)]；預設用
    review.compute_loudness（不加人聲帶通）。量不到（沒有聲音軌、沒有 ffmpeg）回傳空清單。
    """
    if compute is None:
        from subtitle import review  # noqa: PLC0415 — 用到才載入

        def compute(p, hop):
            return review.compute_loudness(p, hop=hop, voice_band=False)
    try:
        values = compute(path, HOP)
    except OSError:
        return []
    return [(start + t, to_db(rms)) for t, rms in values]

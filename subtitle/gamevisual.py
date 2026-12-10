# -*- coding: utf-8 -*-
"""
畫面活躍度觸發（剪輯器 E-15h1）：遊戲錄影時畫面突然很激烈（大量動作、閃光、切畫面）。

單靠音量（E-15c1）容易誤觸發：有人在講話、背景音樂突然大聲都會算。這裡量畫面，再跟音量「投票」：
聲音與畫面在 `VOTE_WINDOW` 秒內都觸發才存。

做法：每寫完一小段，用 ffmpeg 的 `signalstats` 濾鏡逐格算亮度（YAVG）與跟上一格的差（YDIF），
Python 只讀數字（不用 numpy）。每 `HOP` 秒整理成一格：
- 動態＝YDIF 的平均（畫面動得多大）；跟最近 `BASELINE_SECONDS` 秒比 z 分數，超過門檻算激烈。
- 閃光＝這一格裡亮度一下子變亮多少（YAVG 往上跳）；超過 `FLASH_DELTA` 算激烈（爆炸、閃光彈、技能特效）。
- 切畫面＝這一格裡有一格 YDIF 超過 `CUT_YDIF`（擊殺鏡頭、死亡畫面）。

只放資料與純計算（零 GUI 依賴、不 import config）；真的跑 ffmpeg 的地方可以換掉 runner（測試用）。
"""
import collections
import math
import re
import statistics
import subprocess

HOP = 0.5                 # 跟音量觸發同一個格子大小，投票才對得上
BASELINE_SECONDS = 120.0
MIN_SAMPLES = 20
Z = 3.0                   # 動態比平常高這麼多個標準差算激烈
MIN_STDEV = 0.5           # 基準幾乎不動（選單、暫停畫面）：至少這麼多，不然一點點動就爆表
FLASH_DELTA = 40.0        # 亮度（0～255）一下子變亮這麼多算閃光
CUT_YDIF = 45.0           # 跟上一格差這麼多算切畫面
VOTE_WINDOW = 3.0         # 聲音與畫面在這麼多秒內都觸發才算
SCALE_WIDTH = 96          # 先縮小再算：快、而且雜訊少


def activity_command(ffmpeg, path):
    """逐格印出 signalstats 的數字（只要畫面，縮小再算）。"""
    return [ffmpeg, "-v", "error", "-nostdin", "-i", path, "-an",
            "-vf", f"scale={SCALE_WIDTH}:-2,signalstats,metadata=mode=print:file=-", "-f", "null", "-"]


_FRAME = re.compile(r"pts_time:\s*(-?[0-9.]+)")
_STAT = re.compile(r"lavfi\.signalstats\.(YAVG|YDIF)=(-?[0-9.]+)")


def parse_frames(text):
    """ffmpeg 印出來的 → [(秒, YAVG, YDIF)]（照時間）；缺數字的那一格略過。"""
    frames, cur = [], None
    for line in str(text or "").splitlines():
        m = _FRAME.search(line)
        if m and line.startswith("frame:"):
            if cur is not None and "YAVG" in cur and "YDIF" in cur:
                frames.append((cur["t"], cur["YAVG"], cur["YDIF"]))
            try:
                cur = {"t": float(m.group(1))}
            except ValueError:
                cur = None
            continue
        m = _STAT.search(line)
        if m and cur is not None:
            try:
                value = float(m.group(2))
            except ValueError:
                continue
            cur[m.group(1)] = value
    if cur is not None and "YAVG" in cur and "YDIF" in cur:
        frames.append((cur["t"], cur["YAVG"], cur["YDIF"]))
    return sorted(frames)


def to_cells(frames, hop=HOP):
    """
    逐格的數字 → 每 hop 秒一格 [(格子開始秒, 動態, 閃光, 有沒有切畫面)]。
    時間從第一格算起（mpegts 小段的時間戳常常不是從 0 開始）。
    第一格的 YDIF 沒有上一格可比（ffmpeg 給 0），不算進動態。閃光看同一格裡、以及跨到這一格的亮度上升。
    """
    cells = collections.OrderedDict()
    prev_avg = None
    t0 = frames[0][0] if frames else 0.0
    for n, (t, avg, ydif) in enumerate(frames):
        key = math.floor((t - t0) / hop + 1e-9) * hop
        cell = cells.setdefault(key, {"dif": [], "flash": 0.0, "cut": False})
        if n > 0:
            cell["dif"].append(ydif)
            if ydif >= CUT_YDIF:
                cell["cut"] = True
        if prev_avg is not None:
            cell["flash"] = max(cell["flash"], avg - prev_avg)
        prev_avg = avg
    out = []
    for key, cell in cells.items():
        if not cell["dif"]:
            continue
        out.append((round(key, 3), statistics.fmean(cell["dif"]), round(cell["flash"], 3), cell["cut"]))
    return out


def segment_activity(ffmpeg, path, start, run=None):
    """
    一小段的畫面活躍度 → [(start＋段內秒數, 動態, 閃光, 切畫面)]。run(cmd) -> (結束碼, 輸出文字)；
    量不到（沒有 ffmpeg、檔案壞掉）回傳空清單。
    """
    if run is None:
        def run(cmd):
            done = subprocess.run(cmd, capture_output=True, timeout=30, check=False)
            return done.returncode, (done.stdout or b"").decode("utf-8", "replace")
    try:
        code, text = run(activity_command(ffmpeg, path))
    except (OSError, subprocess.SubprocessError):
        return []
    if code != 0:
        return []
    return [(start + t, motion, flash, cut) for t, motion, flash, cut in to_cells(parse_frames(text))]


class VisualTrigger:
    """
    feed([(時間, 動態, 閃光, 切畫面)]) → 這一批裡畫面激烈的時間。沒有冷卻與上限：那些由投票（`Vote`）管。
    激烈的那一格不算進基準（一直打架基準才不會被拉高）。
    """

    def __init__(self, z=Z, baseline=BASELINE_SECONDS, min_samples=MIN_SAMPLES):
        self.z = float(z)
        self.baseline = float(baseline)
        self.min_samples = int(min_samples)
        self.history = collections.deque()

    def score(self, motion):
        if len(self.history) < self.min_samples:
            return None
        values = [v for _t, v in self.history]
        stdev = max(MIN_STDEV, statistics.pstdev(values))
        return (motion - statistics.fmean(values)) / stdev

    def feed(self, cells):
        hits = []
        for t, motion, flash, cut in cells:
            z = self.score(motion)
            busy = (z is not None and z >= self.z) or flash >= FLASH_DELTA or bool(cut)
            if busy:
                hits.append(t)
            else:
                self.history.append((t, motion))
                while self.history and t - self.history[0][0] > self.baseline:
                    self.history.popleft()
        return hits


class Vote:
    """
    聲音與畫面一起投票：feed(聲音觸發的時間, 畫面激烈的時間) → 這次成立的時間（兩邊在 window 秒內都有）。
    成立的時間取兩個裡晚的那個。冷卻與每場上限在這裡管（音量觸發器用在投票時不設上限）。
    """

    def __init__(self, window=VOTE_WINDOW, cooldown=20.0, cap=20):
        self.window = float(window)
        self.cooldown = float(cooldown)
        self.cap = int(cap)
        self.loud = []
        self.visual = []
        self.fired = []

    @property
    def remaining(self):
        return max(0, self.cap - len(self.fired))

    def feed(self, loud_times, visual_times):
        self.loud.extend(loud_times)
        self.visual.extend(visual_times)
        hits = []
        for t in sorted(self.loud):
            match = [v for v in self.visual if abs(v - t) <= self.window]
            if not match:
                continue
            when = max(t, min(match, key=lambda v: abs(v - t)))
            if len(self.fired) >= self.cap or (self.fired and when - self.fired[-1] < self.cooldown):
                continue
            self.fired.append(when)
            hits.append(when)
        if hits:  # 成立過的聲音不再用（同一聲大叫不會配上後面的畫面又存一次）
            self.loud = [t for t in self.loud if t > hits[-1]]
        latest = max(self.loud + self.visual, default=0.0)
        self.loud = [t for t in self.loud if latest - t <= self.window]
        self.visual = [t for t in self.visual if latest - t <= self.window]
        return hits

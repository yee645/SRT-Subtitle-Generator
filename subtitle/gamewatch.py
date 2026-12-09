# -*- coding: utf-8 -*-
"""
遊戲對照表與前景偵測（剪輯器 E-15b1）：遊戲在前景就自動開始錄、離開一陣子就自動停。

- **對照表**：執行檔名 → 遊戲名稱。內建幾個常見的（`BUILTIN`），使用者錄過的遊戲自己加進來（設定 `CONFIG_KEY`）；
  比對不分大小寫、只看檔名。
- **自動開關**（`AutoRecord.step`）：每隔幾秒問一次前景是哪個程式，對照表裡有的 → 開始錄（記下是哪個遊戲）；
  自動開始的錄影，遊戲離開前景超過 `AWAY_SECONDS` 才停（切出去回個訊息不會斷）。使用者自己按開始的錄影不自動停。
- **前景是哪個程式**（`foreground_exe`）：Windows 用 user32／kernel32（ctypes，不需要權限）；其他系統回傳空字串。

只放資料與純計算（零 GUI 依賴、不 import config）；`foreground_exe` 是唯一碰作業系統的，測試換掉它。
"""
import re
import sys

CONFIG_KEY = "game_list"
MAX_USER = 200
POLL_SECONDS = 2.0          # 多久問一次前景
AWAY_SECONDS = 60.0         # 自動開始的錄影：遊戲離開前景這麼久才停
# 內建：常見遊戲的執行檔名（只拿來對前景程式，對到才錄；不連網、不掃硬碟）
BUILTIN = (("League of Legends.exe", "英雄聯盟"), ("VALORANT-Win64-Shipping.exe", "特戰英豪"),
           ("cs2.exe", "Counter-Strike 2"), ("dota2.exe", "Dota 2"), ("r5apex.exe", "Apex 英雄"),
           ("FortniteClient-Win64-Shipping.exe", "要塞英雄"), ("Overwatch.exe", "鬥陣特攻 2"),
           ("GenshinImpact.exe", "原神"), ("Minecraft.Windows.exe", "Minecraft"))
_BAD = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def exe_name(path):
    """路徑或檔名 → 只剩檔名（Windows 的 \\ 與 / 都當分隔）。"""
    return re.split(r"[\\/]", str(path or "").strip())[-1].strip()


def _key(exe):
    return exe_name(exe).lower()


def normalize_user(raw):
    """設定檔讀進來的使用者清單 → [{"exe", "name"}]：壞的、不是 .exe、重複的（不分大小寫）略過，最多 MAX_USER 個。"""
    out, seen = [], set()
    for entry in raw if isinstance(raw, list) else []:
        if not isinstance(entry, dict) or not isinstance(entry.get("exe"), str):
            continue
        exe = exe_name(entry["exe"])
        if not exe.lower().endswith(".exe") or _BAD.search(exe) or _key(exe) in seen:
            continue
        name = entry.get("name") if isinstance(entry.get("name"), str) else ""
        name = name.strip()[:60] or exe[:-4]
        out.append({"exe": exe, "name": name})
        seen.add(_key(exe))
        if len(out) >= MAX_USER:
            break
    return out


def all_games(user=()):
    """內建＋使用者的（同一個執行檔以使用者的名稱為準）→ [{"exe", "name", "builtin"}]，內建在前。"""
    mine = {_key(g["exe"]): g for g in normalize_user(list(user))}
    out = []
    for exe, name in BUILTIN:
        g = mine.pop(_key(exe), None)
        out.append({"exe": exe, "name": g["name"] if g else name, "builtin": True})
    out += [{"exe": g["exe"], "name": g["name"], "builtin": False} for g in mine.values()]
    return out


def match(exe, games):
    """前景程式的執行檔 → 對照表裡那一筆（不分大小寫、只看檔名）；不在表上回傳 None。"""
    key = _key(exe)
    if not key:
        return None
    return next((g for g in games if _key(g["exe"]) == key), None)


def remember(user, exe, name=""):
    """錄過的遊戲記進使用者清單（已經有的不重複、不改名；內建的不用記）。回傳 (新的清單, 有沒有加)。"""
    user = normalize_user(list(user))
    exe = exe_name(exe)
    if not exe.lower().endswith(".exe") or _BAD.search(exe):
        return user, False
    if match(exe, user) or any(_key(b) == _key(exe) for b, _ in BUILTIN):
        return user, False
    if len(user) >= MAX_USER:
        return user, False
    user.append({"exe": exe, "name": (name or "").strip()[:60] or exe[:-4]})
    return user, True


def label(game):
    """下拉選單上的字：遊戲名稱（執行檔）。"""
    return f"{game['name']}（{game['exe']}）"


class AutoRecord:
    """
    自動開關的狀態（純的，時間由外面傳）。step(前景執行檔, 現在, 是不是在錄) 回傳：
    ("start", 那一筆遊戲)、("stop", 原因)，或 None（什麼都不做）。
    """

    def __init__(self, games, away=AWAY_SECONDS):
        self.games = list(games)
        self.away = float(away)
        self.auto_exe = ""      # 自動開始的錄影是哪個遊戲；空的＝不是自動開始的（或沒在錄）
        self.away_since = None

    def started_by_user(self):
        """使用者自己按了開始：這次錄影不自動停。"""
        self.auto_exe = ""
        self.away_since = None

    def stopped(self):
        self.auto_exe = ""
        self.away_since = None

    def step(self, fg_exe, now, recording):
        game = match(fg_exe, self.games)
        if not recording:
            self.auto_exe, self.away_since = "", None
            if game:
                self.auto_exe = game["exe"]
                return ("start", game)
            return None
        if not self.auto_exe:
            return None
        if _key(fg_exe) == _key(self.auto_exe):
            self.away_since = None
            return None
        if self.away_since is None:
            self.away_since = now
            return None
        if now - self.away_since >= self.away:
            name = (match(self.auto_exe, self.games) or {"name": self.auto_exe})["name"]
            self.auto_exe, self.away_since = "", None
            return ("stop", f"{name} 離開前景超過 {int(self.away)} 秒，自動停止錄影")
        return None


def foreground_exe():
    """前景視窗是哪個程式的執行檔名；不是 Windows 或問不到回傳空字串。"""
    if sys.platform != "win32":
        return ""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        user32.GetForegroundWindow.restype = wintypes.HWND
        kernel32.OpenProcess.restype = wintypes.HANDLE
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return ""
        handle = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(len(buf))
            if not kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return ""
            return exe_name(buf.value)
        finally:
            kernel32.CloseHandle(handle)
    except (OSError, AttributeError, ValueError):
        return ""

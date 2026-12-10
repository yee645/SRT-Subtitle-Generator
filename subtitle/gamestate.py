# -*- coding: utf-8 -*-
"""
遊戲事件觸發（剪輯器 E-15f1）：CS2／Dota 2 的 Game State Integration（GSI）。

遊戲本身支援：在遊戲資料夾放一個 `gamestate_integration_*.cfg`，遊戲就會把自己的狀態（JSON）用 HTTP POST
推到設定檔寫的網址。我們只聽本機（127.0.0.1），設定檔裡放一組隨機驗證碼，收到的請求驗證碼不對就丟掉。
從前後兩次狀態的變化找出事件：

- CS2：自己這一回合的擊殺數變多 → 擊殺；到 3 殺、4 殺、5 殺 → 多殺；回合結束、贏的是自己這一隊 → 回合勝利。
  看別人（觀戰、死掉後看隊友）時的狀態不算：provider.steamid 跟 player.steamid 不同就略過。
- Dota 2：自己的擊殺數變多 → 擊殺；一次多 2 個以上 → 多殺；整場結束、贏的是自己這一隊 → 勝利。

事件分兩級（設定 events_level）：「大事件」只存多殺與勝利；「每次擊殺」連一般擊殺也存。

只放資料與純計算（零 GUI 依賴、不 import config）；真的開伺服器在 gui_qt/game_clip.py（E-15f2）。
"""
import hmac
import json
import os
import re
import secrets

APP_NAME = "srtclip"
DEFAULT_PORT = 37157
PORT_RANGE = (1024, 65535)
HOST = "127.0.0.1"
MAX_BODY = 512 * 1024          # GSI 一次推的狀態通常幾 KB；太大的不收

# 遊戲代號、名稱、Steam appid、設定檔放的資料夾（相對遊戲安裝資料夾）
GAMES = (("cs2", "CS2", 730, ("game", "csgo", "cfg")),
         ("dota2", "Dota 2", 570, ("game", "dota", "cfg", "gamestate_integration")))
GAME_NAMES = {code: name for code, name, _a, _d in GAMES}
APPIDS = {appid: code for code, _n, appid, _d in GAMES}
CFG_DIRS = {code: d for code, _n, _a, d in GAMES}

DATA = {"cs2": ("provider", "map", "round", "player_id", "player_state"),
        "dota2": ("provider", "map", "player")}

LEVELS = (("big", "多殺與勝利"), ("all", "每次擊殺"))
LEVEL_NAMES = dict(LEVELS)
DEFAULT_LEVEL = "big"

EVENTS = (("kill", "擊殺"), ("multikill", "多殺"), ("win", "勝利"))
EVENT_NAMES = dict(EVENTS)
BIG_EVENTS = ("multikill", "win")


class GameStateError(Exception):
    """裝設定檔失敗之類；訊息是給使用者看的中文。"""


# ---- 設定 ----
def normalize(raw):
    """設定裡遊戲事件的欄位（`gameclip.normalize_settings` 叫）：events、events_level、events_port、events_token。"""
    raw = raw if isinstance(raw, dict) else {}
    port = raw.get("events_port")
    if isinstance(port, bool) or not isinstance(port, int) or not PORT_RANGE[0] <= port <= PORT_RANGE[1]:
        port = DEFAULT_PORT
    token = raw.get("events_token")
    if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{32}", token):
        token = ""
    level = raw.get("events_level")
    return {"events": raw.get("events") is True,
            "events_level": level if level in LEVEL_NAMES else DEFAULT_LEVEL,
            "events_port": port, "events_token": token}


def new_token():
    """設定檔裡的驗證碼（32 個十六進位字）。"""
    return secrets.token_hex(16)


# ---- 設定檔 ----
def cfg_name():
    return f"gamestate_integration_{APP_NAME}.cfg"


def cfg_text(game, port, token):
    """
    遊戲的設定檔內容（Valve 的 KeyValues 格式，純 ASCII、不能有 BOM）。只推到本機；驗證碼放在 auth。
    """
    if game not in CFG_DIRS:
        raise GameStateError(f"不支援的遊戲：{game}")
    if not re.fullmatch(r"[0-9a-f]{32}", str(token or "")):
        raise GameStateError("驗證碼不對")
    lines = [f'"SRT Subtitle Generator game clips"', "{",
             f'    "uri"       "http://{HOST}:{int(port)}/{game}"',
             '    "timeout"   "2.0"', '    "buffer"    "0.1"', '    "throttle"  "0.5"', '    "heartbeat" "30.0"',
             '    "auth"', "    {", f'        "token" "{token}"', "    }",
             '    "data"', "    {"]
    lines += [f'        "{key}" "1"' for key in DATA[game]]
    lines += ["    }", "}"]
    return "\r\n".join(lines) + "\r\n"


def cfg_path(install_dir, game):
    """設定檔要放的位置（遊戲安裝資料夾底下）。"""
    if game not in CFG_DIRS:
        raise GameStateError(f"不支援的遊戲：{game}")
    return os.path.join(install_dir, *CFG_DIRS[game], cfg_name())


def guess_game(install_dir):
    """從使用者選的資料夾猜是哪個遊戲（看得到 game/csgo 或 game/dota）；猜不到回傳 ""。"""
    for code, _n, _a, parts in GAMES:
        if os.path.isdir(os.path.join(install_dir, parts[0], parts[1])):
            return code
    return ""


def install(install_dir, game, port, token):
    """把設定檔寫進遊戲資料夾（資料夾不在就建；先寫暫存再換名）。回傳路徑。失敗丟 GameStateError。"""
    if not os.path.isdir(os.path.join(install_dir, CFG_DIRS.get(game, ("?",))[0])):
        raise GameStateError("這個資料夾看起來不是遊戲的安裝資料夾（裡面沒有 game）")
    path = cfg_path(install_dir, game)
    tmp = path + ".part"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "w", encoding="ascii", newline="") as fp:
            fp.write(cfg_text(game, port, token))
        os.replace(tmp, path)
    except OSError as exc:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise GameStateError(f"設定檔寫不進去（{exc}）") from exc
    return path


# ---- 本機 HTTP ----
def parse_request(data):
    """
    讀到目前為止的請求位元組 → ("more", None)（還沒收完）、("bad", 原因) 或 ("ok", (路徑, 本文 bytes))。
    只收 POST、要有 Content-Length、本文不超過 MAX_BODY。
    """
    head, sep, rest = bytes(data).partition(b"\r\n\r\n")
    if not sep:
        return ("bad", "標頭太長") if len(data) > 16384 else ("more", None)
    lines = head.decode("latin-1").split("\r\n")
    parts = lines[0].split(" ")
    if len(parts) != 3 or parts[0] != "POST" or not parts[2].startswith("HTTP/1."):
        return "bad", "不是 POST"
    length = None
    for line in lines[1:]:
        name, _, value = line.partition(":")
        if name.strip().lower() == "content-length":
            try:
                length = int(value.strip())
            except ValueError:
                return "bad", "Content-Length 不對"
    if length is None or length < 0:
        return "bad", "沒有 Content-Length"
    if length > MAX_BODY:
        return "bad", "太大"
    if len(rest) < length:
        return "more", None
    return "ok", (parts[1], rest[:length])


def response(code=200):
    """回給遊戲的 HTTP 回應（遊戲要收到 2xx 才算送到）。"""
    reason = {200: "OK", 400: "Bad Request", 403: "Forbidden", 413: "Payload Too Large"}.get(code, "OK")
    return f"HTTP/1.1 {code} {reason}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode("ascii")


def read_payload(body, token):
    """本文 → 狀態 dict；JSON 壞掉或驗證碼不對回傳 None。"""
    try:
        payload = json.loads(bytes(body).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(payload, dict) or not token:
        return None
    auth = payload.get("auth")
    got = auth.get("token") if isinstance(auth, dict) else None
    if not isinstance(got, str) or not hmac.compare_digest(got.encode("utf-8"), str(token).encode("utf-8")):
        return None
    return payload


# ---- 從狀態找事件 ----
def _get(d, *keys):
    for key in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(key)
    return d


def _num(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def game_of(payload):
    """狀態是哪個遊戲推來的（看 provider.appid）；認不得回傳 ""。"""
    return APPIDS.get(_get(payload, "provider", "appid"), "")


class EventTracker:
    """
    feed(狀態) → 這一次新發生的事件 [(代號, 說明)]（照 level 篩過）。記住上一次的數字來比，
    第一次收到的狀態只當基準（開錄前就有的擊殺不算）。
    """

    def __init__(self, level=DEFAULT_LEVEL):
        self.level = level if level in LEVEL_NAMES else DEFAULT_LEVEL
        self.last = {}

    def reset(self):
        self.last = {}

    def feed(self, payload):
        game = game_of(payload)
        if game == "cs2":
            found = self._cs2(payload)
        elif game == "dota2":
            found = self._dota2(payload)
        else:
            found = []
        if self.level == "big":
            found = [e for e in found if e[0] in BIG_EVENTS]
        return found

    def _cs2(self, p):
        found = []
        me = _get(p, "provider", "steamid")
        own = me is not None and _get(p, "player", "steamid") == me
        rnd = _get(p, "map", "round")
        kills = _num(_get(p, "player", "state", "round_kills")) if own else None
        last = self.last
        if kills is not None:
            before = last.get("kills") if last.get("round") == rnd else 0
            if "kills" in last and before is not None and kills > before:
                found.append(("kill", f"擊殺（這回合第 {kills} 個）"))
                if kills >= 3:
                    found.append(("multikill", {3: "三殺", 4: "四殺"}.get(kills, "五殺")))
            last["kills"] = kills
        last["round"] = rnd
        phase = _get(p, "round", "phase")
        win = _get(p, "round", "win_team")
        if own and _get(p, "player", "team"):
            last["team"] = _get(p, "player", "team")  # 死掉在看隊友時 player 是別人：用記下來的隊伍
        team = last.get("team")
        key = (rnd, phase, win)
        if phase == "over" and win and team and win == team and last.get("win_key") != key and "seen" in last:
            found.append(("win", "回合勝利"))
        if phase == "over":
            last["win_key"] = key
        last["seen"] = True
        return found

    def _dota2(self, p):
        found = []
        last = self.last
        kills = _num(_get(p, "player", "kills"))
        match = _get(p, "map", "matchid")
        if kills is not None:
            before = last.get("kills") if last.get("match") == match else None
            if before is not None and kills > before:
                found.append(("kill", f"擊殺（第 {kills} 個）"))
                if kills - before >= 2:
                    found.append(("multikill", f"一次 {kills - before} 殺"))
            last["kills"] = kills
        last["match"] = match
        win = _get(p, "map", "win_team")
        team = _get(p, "player", "team_name")
        if win and team and win == team and ("won" not in last or last["won"] != match) and "seen" in last:
            found.append(("win", "勝利"))
            last["won"] = match
        last["seen"] = True
        return found

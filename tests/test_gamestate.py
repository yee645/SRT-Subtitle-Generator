# -*- coding: utf-8 -*-
"""
剪輯器 E-15f1：遊戲事件觸發的核心（subtitle/gamestate.py）。

1. 設定欄位：開關、等級、埠號、驗證碼，壞掉的用預設；gameclip.normalize_settings 也帶上。
2. 設定檔：只推到 127.0.0.1、帶驗證碼、純 ASCII 沒有 BOM；CS2／Dota 2 放的位置不同；裝進遊戲資料夾。
3. 本機 HTTP：分段收到、只收 POST、要 Content-Length、太大不收；回應是 2xx。
4. 驗證碼不對、JSON 壞掉：丟掉。
5. CS2：自己的擊殺、三殺／四殺／五殺、回合勝利（死掉在看隊友時也算）；看別人的擊殺不算；第一次只當基準。
6. Dota 2：擊殺、一次多殺、勝利只算一次。
7. 等級「多殺與勝利」不存一般擊殺。
"""
import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import gameclip as gc  # noqa: E402
from subtitle import gamestate as gs  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


TOKEN = "0123456789abcdef0123456789abcdef"

# ----- 1 -----
d = gs.normalize({})
check("預設：關、多殺與勝利、預設埠、沒有驗證碼",
      d == {"events": False, "events_level": "big", "events_port": gs.DEFAULT_PORT, "events_token": ""})
bad = gs.normalize({"events": 1, "events_level": "x", "events_port": True, "events_token": "abc"})
check("壞掉的欄位用預設（1 不是 True、True 不是埠號、驗證碼要 32 個十六進位字）",
      bad == gs.normalize({}), str(bad))
check("埠號範圍", gs.normalize({"events_port": 80})["events_port"] == gs.DEFAULT_PORT
      and gs.normalize({"events_port": 65536})["events_port"] == gs.DEFAULT_PORT
      and gs.normalize({"events_port": 40000})["events_port"] == 40000)
good = gs.normalize({"events": True, "events_level": "all", "events_token": TOKEN})
check("好的欄位照收", good["events"] is True and good["events_level"] == "all" and good["events_token"] == TOKEN)
check("驗證碼大寫不收", gs.normalize({"events_token": TOKEN.upper()})["events_token"] == "")
t1, t2 = gs.new_token(), gs.new_token()
check("新驗證碼：32 個十六進位字、每次不同", len(t1) == 32 and t1 != t2 and gs.normalize({"events_token": t1})["events_token"] == t1)
s = gc.normalize_settings({"events": True, "events_port": 40001})
check("遊戲錄影設定也帶上", s["events"] is True and s["events_port"] == 40001 and s["events_level"] == "big"
      and gc.normalize_settings({}) == gc.SETTINGS_DEFAULTS)

# ----- 2 -----
text = gs.cfg_text("cs2", 40001, TOKEN)
check("設定檔：只推到本機、帶埠號與遊戲", '"uri"       "http://127.0.0.1:40001/cs2"' in text)
check("設定檔：帶驗證碼", f'"token" "{TOKEN}"' in text)
check("設定檔：CS2 要回合與玩家狀態", '"round" "1"' in text and '"player_state" "1"' in text and '"player_id" "1"' in text)
check("設定檔：純 ASCII", text.isascii())
dota = gs.cfg_text("dota2", 40001, TOKEN)
check("Dota 2 設定檔：要玩家與地圖", '"player" "1"' in dota and '"map" "1"' in dota and "/dota2" in dota)
for args, why in ((("lol", 1, TOKEN), "不支援"), (("cs2", 1, "x\"; evil"), "驗證碼")):
    try:
        gs.cfg_text(*args)
        check(f"不合的參數要丟錯（{why}）", False)
    except gs.GameStateError as exc:
        check(f"不合的參數要丟錯（{why}）", why in str(exc))
check("CS2 設定檔位置", gs.cfg_path("C:/g", "cs2").replace("\\", "/") == "C:/g/game/csgo/cfg/gamestate_integration_srtclip.cfg")
check("Dota 2 設定檔位置",
      gs.cfg_path("C:/g", "dota2").replace("\\", "/") == "C:/g/game/dota/cfg/gamestate_integration/gamestate_integration_srtclip.cfg")

tmp = tempfile.mkdtemp()
try:
    cs = os.path.join(tmp, "cs")
    os.makedirs(os.path.join(cs, "game", "csgo", "cfg"))
    dt = os.path.join(tmp, "dota")
    os.makedirs(os.path.join(dt, "game", "dota"))
    check("猜遊戲", gs.guess_game(cs) == "cs2" and gs.guess_game(dt) == "dota2" and gs.guess_game(tmp) == "")
    path = gs.install(cs, "cs2", 40001, TOKEN)
    raw = open(path, "rb").read()
    check("裝進 CS2：檔案內容一樣、沒有 BOM", raw == gs.cfg_text("cs2", 40001, TOKEN).encode("ascii")
          and not raw.startswith(b"\xef\xbb\xbf"))
    check("沒留暫存檔", not os.path.exists(path + ".part"))
    path2 = gs.install(dt, "dota2", 40001, TOKEN)
    check("裝進 Dota 2：資料夾不在就建", os.path.isfile(path2) and path2.endswith(os.path.join("gamestate_integration", gs.cfg_name())))
    try:
        gs.install(tmp, "cs2", 40001, TOKEN)
        check("不是遊戲資料夾：丟錯", False)
    except gs.GameStateError as exc:
        check("不是遊戲資料夾：丟錯", "安裝資料夾" in str(exc) and not os.path.exists(os.path.join(tmp, "game")))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# ----- 3 -----
body = json.dumps({"a": 1}).encode()
req = b"POST /cs2 HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\ncontent-length: " + str(len(body)).encode() + b"\r\n\r\n" + body
check("收完整的請求", gs.parse_request(req) == ("ok", ("/cs2", body)))
check("本文還沒收完", gs.parse_request(req[:-3]) == ("more", None))
check("標頭還沒收完", gs.parse_request(req[:20]) == ("more", None))
check("多收的不算本文", gs.parse_request(req + b"xyz") == ("ok", ("/cs2", body)))
check("GET 不收", gs.parse_request(b"GET / HTTP/1.1\r\n\r\n")[0] == "bad")
check("GET 帶 Content-Length 也不收", gs.parse_request(b"GET / HTTP/1.1\r\nContent-Length: 0\r\n\r\n")[0] == "bad")
check("沒有 Content-Length 不收", gs.parse_request(b"POST / HTTP/1.1\r\n\r\n{}")[0] == "bad")
check("Content-Length 壞掉不收", gs.parse_request(b"POST / HTTP/1.1\r\nContent-Length: x\r\n\r\n")[0] == "bad")
check("太大不收", gs.parse_request(f"POST / HTTP/1.1\r\nContent-Length: {gs.MAX_BODY + 1}\r\n\r\n".encode())[0] == "bad")
check("標頭太長不收", gs.parse_request(b"POST / HTTP/1.1\r\n" + b"x" * 20000)[0] == "bad")
check("回應 200", gs.response().startswith(b"HTTP/1.1 200 OK\r\n") and gs.response(403).startswith(b"HTTP/1.1 403"))

# ----- 4 -----
ok = {"auth": {"token": TOKEN}, "provider": {"appid": 730}}
check("驗證碼對：收", gs.read_payload(json.dumps(ok).encode(), TOKEN) == ok)
check("驗證碼不對：丟掉", gs.read_payload(json.dumps({**ok, "auth": {"token": "f" * 32}}).encode(), TOKEN) is None)
check("沒有驗證碼：丟掉", gs.read_payload(json.dumps({"provider": {"appid": 730}}).encode(), TOKEN) is None)
check("我們沒有驗證碼：全部丟掉", gs.read_payload(json.dumps({**ok, "auth": {"token": ""}}).encode(), "") is None)
check("JSON 壞掉：丟掉", gs.read_payload(b"{x", TOKEN) is None and gs.read_payload(b"\xff", TOKEN) is None
      and gs.read_payload(b"[]", TOKEN) is None)


# ----- 5 -----
def cs(kills=0, rnd=1, phase="live", win=None, me="1", who="1", team="CT"):
    p = {"provider": {"appid": 730, "steamid": me}, "map": {"round": rnd},
         "player": {"steamid": who, "team": team, "state": {"round_kills": kills}}, "round": {"phase": phase}}
    if win:
        p["round"]["win_team"] = win
    return p


tr = gs.EventTracker("all")
check("第一次只當基準（開錄前的擊殺不算）", tr.feed(cs(kills=2)) == [])
check("擊殺", [e[0] for e in tr.feed(cs(kills=3))] == ["kill", "multikill"])
tr = gs.EventTracker("all")
tr.feed(cs(0))
check("一殺", tr.feed(cs(1)) == [("kill", "擊殺（這回合第 1 個）")])
check("沒變：沒事件", tr.feed(cs(1)) == [])
check("兩殺：不算多殺", [e[0] for e in tr.feed(cs(2))] == ["kill"])
check("三殺", tr.feed(cs(3))[1] == ("multikill", "三殺"))
check("四殺", tr.feed(cs(4))[1] == ("multikill", "四殺"))
check("五殺", tr.feed(cs(5))[1] == ("multikill", "五殺"))
check("回合勝利", tr.feed(cs(5, phase="over", win="CT")) == [("win", "回合勝利")])
check("同一回合結束推好幾次：只算一次", tr.feed(cs(5, phase="over", win="CT")) == [])
check("新回合擊殺數歸零：沒事件", tr.feed(cs(0, rnd=2)) == [])
check("新回合一殺", [e[0] for e in tr.feed(cs(1, rnd=2))] == ["kill"])
check("看隊友（別人的擊殺）：不算", tr.feed(cs(3, rnd=2, who="2")) == [])
check("輸了：不算勝利", tr.feed(cs(1, rnd=2, phase="over", win="T", who="2", team="T")) == [])
tr.feed(cs(0, rnd=3))
check("死掉在看隊友時贏了：照樣算（用記下來的隊伍）", tr.feed(cs(0, rnd=3, phase="over", win="CT", who="2", team="T"))
      == [("win", "回合勝利")])
check("新回合第一次就跳兩殺：算擊殺", [e[0] for e in tr.feed(cs(2, rnd=4))] == ["kill"])
check("下一回合第一次就一殺（上回合兩殺）：照樣算", [e[0] for e in tr.feed(cs(1, rnd=5))] == ["kill"])
odd = gs.EventTracker("all")
odd.feed(cs(0))
check("擊殺數是 True／負的：不算", odd.feed(cs(True)) == [] and odd.feed(cs(-1)) == [])
check("沒有 steamid：不算自己的", gs.EventTracker("all").feed(cs(0, me=None)) == [] and
      gs.EventTracker("all").feed(cs(0, me=None, who=None)) == [])
check("認不得的遊戲：沒事件", gs.EventTracker("all").feed({"provider": {"appid": 1}}) == []
      and gs.game_of({"provider": {"appid": 570}}) == "dota2" and gs.game_of([]) == "")


# ----- 6 -----
def dota(kills=0, match="m1", win=None, team="radiant"):
    p = {"provider": {"appid": 570}, "map": {"matchid": match}, "player": {"kills": kills, "team_name": team}}
    if win:
        p["map"]["win_team"] = win
    return p


tr = gs.EventTracker("all")
check("Dota 2 第一次只當基準", tr.feed(dota(3)) == [])
check("Dota 2 擊殺", tr.feed(dota(4)) == [("kill", "擊殺（第 4 個）")])
check("Dota 2 一次多殺", tr.feed(dota(7)) == [("kill", "擊殺（第 7 個）"), ("multikill", "一次 3 殺")])
check("Dota 2 勝利", tr.feed(dota(7, win="radiant")) == [("win", "勝利")])
check("Dota 2 勝利只算一次", tr.feed(dota(7, win="radiant")) == [])
check("Dota 2 新的一場：擊殺數重來不算", tr.feed(dota(0, match="m2")) == [] and tr.feed(dota(1, match="m2"))[0][0] == "kill")
check("Dota 2 輸了不算", tr.feed(dota(1, match="m2", win="dire")) == [])
tr2 = gs.EventTracker("all")
tr2.feed({"provider": {"appid": 570}, "player": {"kills": 0, "team_name": "dire"}, "map": {}})
check("Dota 2 沒有 matchid 也能算勝利",
      tr2.feed({"provider": {"appid": 570}, "player": {"kills": 0, "team_name": "dire"}, "map": {"win_team": "dire"}})
      == [("win", "勝利")])
check("Dota 2 開錄時已經在結算畫面：不算", gs.EventTracker("all").feed(dota(0, win="radiant")) == [])

# ----- 7 -----
big = gs.EventTracker()
big.feed(cs(0))
check("多殺與勝利：一般擊殺不存", big.feed(cs(1)) == [] and big.feed(cs(2)) == [])
check("多殺與勝利：三殺存", big.feed(cs(3)) == [("multikill", "三殺")])
check("多殺與勝利：勝利存", big.feed(cs(3, phase="over", win="CT")) == [("win", "回合勝利")])
big.reset()
check("重來：又是基準", big.feed(cs(4)) == [] and big.last != {})
check("不認得的等級用預設", gs.EventTracker("x").level == gs.DEFAULT_LEVEL)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("遊戲事件觸發核心（E-15f1）測試全數通過。")

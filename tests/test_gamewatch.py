# -*- coding: utf-8 -*-
"""
剪輯器 E-15b1：遊戲對照表與自動開關（subtitle/gamewatch.py）。

1. 使用者清單：壞的、不是 .exe、檔名有不能用的字、重複（不分大小寫）都略過；只留檔名；沒名稱用檔名；有上限。
2. 合併：內建在前、使用者改過名的內建以使用者為準、不重複。
3. 比對：不分大小寫、只看檔名；空的、不在表上回傳 None。
4. 記住錄過的：新的加、已經有的與內建的不加、壞的不加。
5. 自動開關：沒在錄時前景是遊戲 → 開始；不是 → 不動。自動開始的：切走不到 AWAY 秒不停、切回來重算、
   超過才停並講原因。使用者自己按開始的：不自動停。停了之後再看到遊戲又會開始。
6. 不是 Windows：前景程式回傳空字串。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import gamewatch as gw  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ---- 1 ----
raw = [{"exe": r"D:\Games\My Game.exe", "name": " 我的遊戲 "}, {"exe": "my game.EXE", "name": "重複"},
       {"exe": "notes.txt"}, {"exe": "bad|name.exe"}, "x", {"exe": 3}, {"exe": "solo.exe"}]
u = gw.normalize_user(raw)
check("使用者清單：只留好的、只留檔名、去空白", u == [{"exe": "My Game.exe", "name": "我的遊戲"},
                                          {"exe": "solo.exe", "name": "solo"}], str(u))
check("不是清單回空的", gw.normalize_user({"exe": "a.exe"}) == [] and gw.normalize_user(None) == [])
many = [{"exe": f"g{i}.exe"} for i in range(gw.MAX_USER + 5)]
check("有上限", len(gw.normalize_user(many)) == gw.MAX_USER)

# ---- 2 ----
games = gw.all_games([{"exe": "CS2.EXE", "name": "反恐"}, {"exe": "solo.exe"}])
check("內建在前、數量對", [g["builtin"] for g in games] == [True] * len(gw.BUILTIN) + [False])
check("使用者改過名的內建以使用者為準、不重複", gw.match("cs2.exe", games)["name"] == "反恐"
      and sum(1 for g in games if g["exe"].lower() == "cs2.exe") == 1)
check("沒有使用者的也行", len(gw.all_games()) == len(gw.BUILTIN))

# ---- 3 ----
check("比對：不分大小寫、只看檔名", gw.match(r"C:\Riot\league of legends.EXE", games)["name"] == "英雄聯盟")
check("不在表上、空的回 None", gw.match("explorer.exe", games) is None and gw.match("", games) is None)
check("下拉的字", gw.label({"exe": "a.exe", "name": "甲"}) == "甲（a.exe）")

# ---- 4 ----
u2, added = gw.remember(u, r"C:\x\New.exe", "新遊戲")
check("記住新的", added and u2[-1] == {"exe": "New.exe", "name": "新遊戲"} and len(u2) == 3)
check("已經有的不加", gw.remember(u2, "new.EXE")[1] is False)
check("內建的不加", gw.remember(u2, "dota2.exe")[1] is False)
check("壞的不加", gw.remember(u2, "x.txt")[1] is False and gw.remember(u2, "a:b.exe")[1] is False)
check("沒名稱用檔名", gw.remember([], "abc.exe")[0] == [{"exe": "abc.exe", "name": "abc"}])

# ---- 5 ----
auto = gw.AutoRecord(gw.all_games(), away=60)
check("沒在錄、前景不是遊戲：不動", auto.step("explorer.exe", 0, False) is None)
act = auto.step("cs2.exe", 1, False)
check("沒在錄、前景是遊戲：開始", act is not None and act[0] == "start" and act[1]["exe"] == "cs2.exe")
check("錄著、遊戲在前景：不動", auto.step("CS2.exe", 3, True) is None)
check("切走：先不停", auto.step("discord.exe", 10, True) is None)
check("切走不到 60 秒：不停", auto.step("discord.exe", 69, True) is None)
check("切回來：重算", auto.step("cs2.exe", 70, True) is None and auto.away_since is None)
auto.step("discord.exe", 100, True)
act = auto.step("discord.exe", 160, True)
check("超過 60 秒：停、講原因", act is not None and act[0] == "stop" and "Counter-Strike 2" in act[1]
      and "60 秒" in act[1], str(act))
check("停了之後：不再停", auto.step("discord.exe", 300, True) is None)
check("沒在錄又看到遊戲：再開始", auto.step("dota2.exe", 400, False)[0] == "start")
auto.started_by_user()
check("使用者自己按開始的：切走多久都不停", auto.step("discord.exe", 500, True) is None
      and auto.step("steam.exe", 9999, True) is None and auto.step("steam.exe", 99999, True) is None)
auto.stopped()
check("停止後狀態清掉", auto.auto_exe == "" and auto.away_since is None)

# ---- 6 ----
if sys.platform != "win32":
    check("不是 Windows：前景程式回空字串", gw.foreground_exe() == "")

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("遊戲對照表與自動開關（E-15b1）測試全數通過。")

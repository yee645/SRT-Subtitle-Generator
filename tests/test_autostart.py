# -*- coding: utf-8 -*-
"""
剪輯器 E-15b2：開機自動開好遊戲錄影（subtitle/autostart.py）。

1. 組命令：打包的 exe＝"exe" --game-clip；Python 跑的＝有 pythonw 用 pythonw、沒有用原本的，main.py 用完整路徑；
   路徑裡的雙引號拿掉；沒有進入點拋錯。
2. 開關：開＝寫入那一個值（已經有就換成新命令）、關＝刪掉；只碰自己的值；寫不進去拋 AutostartError 講原因；
   is_enabled 只認帶 --game-clip 的。
3. 判斷這次是不是開機叫起來的。
4. 這次執行的命令帶著 --game-clip 與 main.py。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import autostart as au  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ---- 1 ----
check("打包的 exe", au.launch_command(r"C:\App\SRT.exe", True) == r'"C:\App\SRT.exe" --game-clip')
cmd = au.launch_command(r"C:\Py\python.exe", False, "/x/main.py", exists=lambda p: p.endswith("pythonw.exe"))
check("有 pythonw 用 pythonw", cmd.startswith('"C:\\Py') and "pythonw.exe" in cmd and cmd.endswith(" --game-clip")
      and '"' + os.path.abspath("/x/main.py") + '"' in cmd, cmd)
cmd = au.launch_command(r"C:\Py\python.exe", False, "/x/main.py", exists=lambda p: False)
check("沒有 pythonw 用原本的", "python.exe" in cmd and "pythonw" not in cmd, cmd)
check("不是 python.exe 不換", "pythonw" not in au.launch_command("/usr/bin/python3", False, "/x/main.py",
                                                                  exists=lambda p: True))
check("雙引號拿掉", au.launch_command('C:\\A"B\\x.exe', True) == '"C:\\AB\\x.exe" --game-clip')
try:
    au.launch_command("python", False, "")
    check("沒有進入點拋錯", False)
except au.AutostartError as exc:
    check("沒有進入點拋錯", "main.py" in str(exc))


# ---- 2 ----
class FakeKey:
    def __init__(self, fail=False):
        self.values = {"Other": "other.exe"}
        self.fail = fail

    def get(self, name):
        return self.values.get(name)

    def set(self, name, value):
        if self.fail:
            raise PermissionError("拒絕存取")
        self.values[name] = value

    def delete(self, name):
        if self.fail:
            raise PermissionError("拒絕存取")
        self.values.pop(name, None)


key = FakeKey()
check("一開始沒開", not au.is_enabled(key))
check("開：寫入", au.set_enabled(key, True, '"a.exe" --game-clip') and au.is_enabled(key)
      and key.values[au.VALUE_NAME] == '"a.exe" --game-clip')
check("再開：換成新命令", au.set_enabled(key, True, '"b.exe" --game-clip') and key.values[au.VALUE_NAME].startswith('"b.exe"'))
check("關：刪掉、別人的值不碰", au.set_enabled(key, False, "") and not au.is_enabled(key)
      and au.VALUE_NAME not in key.values and key.values["Other"] == "other.exe")
check("關兩次也行", au.set_enabled(key, False, ""))
key.values[au.VALUE_NAME] = '"a.exe"'
check("沒帶旗標的不算開", not au.is_enabled(key))
key.values[au.VALUE_NAME] = 5
check("不是字串的不算開", not au.is_enabled(key))
try:
    au.set_enabled(FakeKey(fail=True), True, "x --game-clip")
    check("寫不進去拋錯", False)
except au.AutostartError as exc:
    check("寫不進去拋錯、講原因", "拒絕存取" in str(exc))

# ---- 3 ----
check("開機叫起來的", au.started_for_game_clip(["main.py", "--game-clip"]))
check("平常開的", not au.started_for_game_clip(["main.py"]) and not au.started_for_game_clip(None))

# ---- 4 ----
now = au.current_command()
check("這次執行的命令", now.endswith(" --game-clip") and "main.py" in now, now)
check("不是 Windows 不支援", au.supported() == (sys.platform == "win32"))

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("開機啟動（E-15b2）測試全數通過。")

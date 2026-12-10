# -*- coding: utf-8 -*-
"""
開機自動開好遊戲錄影（剪輯器 E-15b2）。

Windows 的做法：在「目前使用者」的 Run 機碼（`HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run`）放一個值，
登入時 Windows 會執行它；只寫自己的那一個值，不需要系統管理員權限，關掉就把那個值刪掉。
執行的命令是本程式加上 `FLAG`（`--game-clip`）：開剪輯器但不顯示視窗，縮在系統匣、遊戲在前景就錄。

機碼的讀寫包成一個小物件（`RunKey`：get／set／delete），測試換成假的；組命令（`launch_command`）是純的。
零 GUI 依賴、不 import config。
"""
import os
import re
import sys

FLAG = "--game-clip"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "SRT-Subtitle-Generator 遊戲錄影"


class AutostartError(Exception):
    """開關開機啟動失敗；訊息是給使用者看的中文。"""


def _quote(path):
    return '"' + str(path).replace('"', "") + '"'


def launch_command(executable, frozen, script="", exists=os.path.isfile):
    """
    登入時要執行的命令。打包好的 exe：`"exe" --game-clip`；用 Python 跑的：`"pythonw.exe" "main.py" --game-clip`
    （有 pythonw 就用它，開機時不會跳出黑色主控台視窗）。
    """
    if frozen:
        return f"{_quote(executable)} {FLAG}"
    if not script:
        raise AutostartError("找不到程式的進入點（main.py）")
    executable = str(executable)
    name = re.split(r"[\\/]", executable)[-1]
    if name.lower() == "python.exe":
        quiet = executable[: len(executable) - len(name)] + "pythonw.exe"  # 同一個資料夾（\ 與 / 都認）
        if exists(quiet):
            executable = quiet
    return f"{_quote(executable)} {_quote(os.path.abspath(script))} {FLAG}"


def current_command():
    """這次執行的本程式要怎麼再叫起來（打包的 exe 或 python main.py）。"""
    frozen = bool(getattr(sys, "frozen", False))
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")
    return launch_command(sys.executable, frozen, script)


class WindowsRunKey:
    """目前使用者的 Run 機碼（只碰 VALUE_NAME 那一個值）。"""

    def _open(self, write):
        import winreg  # noqa: PLC0415 — 只有 Windows 有
        access = winreg.KEY_SET_VALUE if write else winreg.KEY_QUERY_VALUE
        return winreg, winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, access)

    def get(self, name):
        try:
            winreg, key = self._open(False)
        except OSError:
            return None
        try:
            return winreg.QueryValueEx(key, name)[0]
        except OSError:
            return None
        finally:
            winreg.CloseKey(key)

    def set(self, name, value):
        winreg, key = self._open(True)
        try:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        finally:
            winreg.CloseKey(key)

    def delete(self, name):
        winreg, key = self._open(True)
        try:
            winreg.DeleteValue(key, name)
        except FileNotFoundError:
            pass
        finally:
            winreg.CloseKey(key)


def supported():
    return sys.platform == "win32"


def is_enabled(run_key):
    """有沒有開（Run 機碼裡有我們的值，而且是帶 FLAG 的命令）。"""
    value = run_key.get(VALUE_NAME)
    return isinstance(value, str) and FLAG in value


def set_enabled(run_key, on, command):
    """開／關開機啟動。開＝寫入（已經有就換成這次的命令，程式搬過位置也跟著改）；關＝刪掉那個值。"""
    try:
        if on:
            run_key.set(VALUE_NAME, command)
        else:
            run_key.delete(VALUE_NAME)
    except OSError as exc:
        raise AutostartError(f"改不了開機啟動的設定（{exc}）") from exc
    return is_enabled(run_key) == bool(on)


def started_for_game_clip(argv):
    """這次是不是開機自動叫起來的（帶 FLAG）。"""
    return FLAG in list(argv or [])

# -*- coding: utf-8 -*-
"""
E-11b：自動存檔的規則（subtitle/project.py，零 GUI）：
1. 放哪：專案旁邊「專案名.autosave.srtproj」；還沒存過專案時影片旁邊「影片名.autosave.srtproj」；開的就是自動存檔時存回它自己。
2. 要不要問還原：有、而且比專案檔（還沒存過專案：比影片）新才問；本身就是自動存檔、讀不到時間都不問。
3. 刪：刪掉自動存檔、本來就沒有不算錯；不會刪到原本的專案檔。
4. 自動存檔就是一般專案檔：project.load 打得開。
"""
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import project  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


tmp = tempfile.mkdtemp()
proj = os.path.join(tmp, "片子.srtproj")
media = os.path.join(tmp, "片子.mp4")

# ----- 1. 放哪 -----
check("專案旁邊", project.autosave_path(proj) == os.path.join(tmp, "片子.autosave.srtproj"))
check("有專案時照專案、不照影片", project.autosave_path(proj, media) == os.path.join(tmp, "片子.autosave.srtproj"))
check("還沒存過專案：影片旁邊", project.autosave_path("", media) == os.path.join(tmp, "片子.autosave.srtproj"))
other = os.path.join(tmp, "別名.srtproj")
check("專案跟影片不同名：照專案名", project.autosave_path(other, media) == os.path.join(tmp, "別名.autosave.srtproj"))
auto = os.path.join(tmp, "片子.autosave.srtproj")
check("開的就是自動存檔：存回它自己（不會變成 .autosave.autosave）", project.autosave_path(auto) == auto)
check("兩個都沒有：空字串", project.autosave_path() == "" and project.autosave_path("", "") == "")
check("副檔名照樣是 .srtproj（〔開專案〕的篩選看得到）", project.autosave_path(proj).endswith(project.SUFFIX))
check("認得出自動存檔", project.is_autosave(auto) and not project.is_autosave(proj) and not project.is_autosave(""))

# ----- 2. 要不要問 -----
open(media, "wb").close()
state = {"media": media, "cues": [{"start": 0.0, "end": 1.0, "text": "一"}]}
project.save(state, proj)
old = time.time() - 100
os.utime(proj, (old, old))
os.utime(media, (old, old))
check("沒有自動存檔：不問", project.newer_autosave(proj) == "")
project.save(dict(state, cues=[{"start": 0.0, "end": 1.0, "text": "改過"}]), auto)
check("自動存檔比專案新：問", project.newer_autosave(proj) == auto)
check("還沒存過專案：比影片新也問", project.newer_autosave("", media) == auto)
older = time.time() - 200
os.utime(auto, (older, older))
check("自動存檔比專案舊（之後又存過）：不問", project.newer_autosave(proj) == "")
os.utime(auto, None)
check("開的就是自動存檔：不問自己", project.newer_autosave(auto) == "")
check("什麼都沒有：不問", project.newer_autosave() == "")
check("專案檔不見了（讀不到時間）：不問", project.newer_autosave(os.path.join(tmp, "沒有.srtproj")) == "")

# ----- 4. 打得開 -----
loaded, _missing = project.load(auto)
check("自動存檔就是一般專案檔：打得開、內容是改過的", loaded["cues"][0]["text"] == "改過")

# ----- 3. 刪 -----
check("刪掉自動存檔", project.remove_autosave(proj) and not os.path.exists(auto))
check("本來就沒有：回 False、不出錯", project.remove_autosave(proj) is False)
check("原本的專案檔還在", os.path.exists(proj))
project.save(state, auto)
check("開的是自動存檔時，不會把它當『別的』刪掉自己", project.remove_autosave(auto) is False and os.path.exists(auto))
check("還沒存過專案：照影片名刪", project.remove_autosave("", media) and not os.path.exists(auto))
check("什麼都沒給：不刪", project.remove_autosave() is False)

print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
sys.exit(1 if failures else 0)

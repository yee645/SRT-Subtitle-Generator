# -*- coding: utf-8 -*-
"""
剪輯器 E-12j：軌道鎖定存進專案（`subtitle/project.py` 的 `tracks_locked`）。

1. 收下、照固定順序、不重複；都沒鎖不寫；舊專案（沒這個鍵）照舊。
2. 壞值說清楚（不是清單、不是字串、不認得的軌）。
3. 存了再讀回一樣；跟關掉的軌（tracks_off）各記各的。
"""
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import project  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def error_of(fn, *a, **k):
    try:
        fn(*a, **k)
    except Exception as exc:  # noqa: BLE001
        return str(exc)
    return None


state = dict(project.new_state(), media="/x/a.mp4")

# ----- 1 -----
check("收下、照固定順序、不重複", project.normalize_state(dict(state, tracks_locked=["music", "overlays", "music"]))
      .get("tracks_locked") == ["overlays", "music"])
check("只鎖音樂", project.normalize_state(dict(state, tracks_locked=("music",))).get("tracks_locked") == ["music"])
check("都沒鎖不寫", "tracks_locked" not in project.normalize_state(dict(state, tracks_locked=[])))
check("舊的（沒這個鍵）照舊", "tracks_locked" not in project.normalize_state(state))
check("new_state 不帶", "tracks_locked" not in project.new_state())

# ----- 2 -----
for bad, word in (("overlays", "清單"), ([1], "清單"), ({"music": 1}, "清單"), (["cues"], "cues"),
                  (["overlays", "main"], "main")):
    err = error_of(project.normalize_state, dict(state, tracks_locked=bad))
    check(f"{bad!r}：說清楚", err is not None and "鎖住的軌" in err and word in err, err)

# ----- 3 -----
tmp = tempfile.mkdtemp()
path = project.save(dict(state, tracks_locked=["music", "overlays"], tracks_off=["music"]), os.path.join(tmp, "p"))
back, _missing = project.load(path)
check("存了再讀回一樣", back.get("tracks_locked") == ["overlays", "music"], back.get("tracks_locked"))
check("跟關掉的軌各記各的", back.get("tracks_off") == ["music"], back.get("tracks_off"))
path = project.save(dict(state, tracks_off=["overlays"]), os.path.join(tmp, "q"))
with open(path, encoding="utf-8") as fh:
    text = fh.read()
check("都沒鎖不寫進檔案", "tracks_locked" not in text and "tracks_off" in text)
back, _missing = project.load(path)
check("讀回沒鎖", not back.get("tracks_locked"), back.get("tracks_locked"))
shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

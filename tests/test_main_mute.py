# -*- coding: utf-8 -*-
"""
剪輯器 E-12l：主片靜音存進專案（`subtitle/project.py` 的 `muted`）。

1. 靜音才寫（沒靜音不寫，舊專案照舊）；不是 true／false 說清楚；靜音卻沒有主片說清楚。
2. 存了再讀回一樣；音量另外記著（靜音 + 70% 讀回來兩個都對）；寫在 media 底下。
"""
import json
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
check("靜音：收下", project.normalize_state(dict(state, muted=True)).get("muted") is True)
check("沒靜音不寫", "muted" not in project.normalize_state(dict(state, muted=False)))
check("舊的（沒這個鍵）照舊", "muted" not in project.normalize_state(state))
check("new_state 不帶", "muted" not in project.new_state())
for bad in (1, "true", None, [True]):
    err = error_of(project.normalize_state, dict(state, muted=bad))
    check(f"{bad!r}：說清楚", err is not None and "靜音" in err, err)
err = error_of(project.normalize_state, dict(project.new_state(), muted=True))
check("靜音卻沒有主片：說清楚", err is not None and "主片" in err, err)

# ----- 2 -----
tmp = tempfile.mkdtemp()
path = project.save(dict(state, muted=True, volume=0.7), os.path.join(tmp, "p"))
with open(path, encoding="utf-8") as fh:
    doc = json.load(fh)
check("寫在 media 底下", doc["media"].get("muted") is True and doc["media"].get("volume") == 0.7, doc["media"])
back, _missing = project.load(path)
check("讀回：還是靜音、音量 70%", back.get("muted") is True and back.get("volume") == 0.7,
      (back.get("muted"), back.get("volume")))
path = project.save(state, os.path.join(tmp, "q"))
with open(path, encoding="utf-8") as fh:
    check("沒靜音不寫進檔案", "muted" not in fh.read())
back, _missing = project.load(path)
check("讀回沒靜音", not back.get("muted"))
doc["media"]["muted"] = "yes"
bad_path = os.path.join(tmp, "bad.srtproj")
with open(bad_path, "w", encoding="utf-8") as fh:
    json.dump(doc, fh)
err = error_of(project.load, bad_path)
check("檔案裡的壞值：讀的時候說清楚", err is not None and "靜音" in err, err)
shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

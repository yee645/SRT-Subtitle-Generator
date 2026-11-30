# -*- coding: utf-8 -*-
"""
剪輯器 E-10c：審片標記的規則（`subtitle/playhead.py`）與專案檔。介面的接線在 test_qt_markers.py。
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import playhead as ph  # noqa: E402
from subtitle import project  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1. 整理 -----
n = ph.normalize_markers
check("依時間排序、三位小數", n([{"t": 5}, {"t": 1.23456}]) == [{"t": 1.235, "note": ""}, {"t": 5.0, "note": ""}])
check("夾在 0～片長", n([{"t": -1}, {"t": 12}], 10) == [{"t": 0.0, "note": ""}, {"t": 10.0, "note": ""}])
check("相距不到 0.05 秒的併成一個、留有備註的", n([{"t": 2.0}, {"t": 2.03, "note": "這裡"}]) == [{"t": 2.0, "note": "這裡"}])
check("備註整理成一行", n([{"t": 1, "note": "  第一行\n第二行  "}])[0]["note"] == "第一行 第二行")
check("備註最多 200 字", len(n([{"t": 1, "note": "字" * 500}])[0]["note"]) == ph.MARKER_NOTE_MAX == 200)
check("不改傳進來的清單", (lambda src: (n(src), src)[1] == [{"t": 5}])([{"t": 5}]))

# ----- 2. 加、刪、改 -----
m, i = ph.add_marker([], 5, "講錯")
check("加一個：回傳它是第幾個", m == [{"t": 5.0, "note": "講錯"}] and i == 0)
m, i = ph.add_marker(m, 2)
check("加在前面：排在第一個", [x["t"] for x in m] == [2.0, 5.0] and i == 0)
m2, i2 = ph.add_marker(m, 5.02)
check("同一個地方再按一次：不重複加、備註不被清掉", m2 == m and i2 == 1)
m2, i2 = ph.add_marker(m, 5.0, "改成這個")
check("同一個地方給了新備註：換上", m2[1]["note"] == "改成這個" and len(m2) == 2)
check("片長之後的夾在片尾", ph.add_marker([], 12, duration=10)[0] == [{"t": 10.0, "note": ""}])
check("拿掉第幾個", ph.remove_marker(m, 0) == [{"t": 5.0, "note": "講錯"}] and ph.remove_marker(m, 9) == m)
check("改備註（整理成一行）", ph.set_marker_note(m, 0, "a\nb")[0]["note"] == "a b" and m[0]["note"] == "")

# ----- 3. 上一個／下一個 -----
m = n([{"t": 2}, {"t": 5}, {"t": 8}])
check("下一個：在標記上時跳下一個", ph.next_marker(m, 2.0) == 1 and ph.next_marker(m, 0) == 0)
check("下一個：最後一個之後沒有了", ph.next_marker(m, 8.0) == -1)
check("上一個：在標記上時跳上一個", ph.prev_marker(m, 5.0) == 0 and ph.prev_marker(m, 9) == 2)
check("上一個：第一個之前沒有了", ph.prev_marker(m, 2.0) == -1)
check("沒有標記：-1", ph.next_marker([], 1) == -1 and ph.prev_marker([], 1) == -1)
check("附近的標記", ph.marker_index_near(m, 5.03) == 1 and ph.marker_index_near(m, 6) == -1)

# ----- 4. 專案檔 -----
base = {"media": "/x/a.mp4"}
check("沒有標記：不寫這一項（舊格式逐字不變）", "markers" not in project.normalize_state(base))
state = project.normalize_state(dict(base, markers=[{"t": 5, "note": "b"}, {"t": 1}]))
check("有標記：整理過存進 markers", state["markers"] == [{"t": 1.0, "note": ""}, {"t": 5.0, "note": "b"}], str(state))
for bad, word in (("x", "要是清單"), ([{"t": -1}], "不能是負的"), ([{"note": "a"}], "審片標記要是"),
                  ([{"t": 1, "color": "r"}], "審片標記要是"), ([{"t": 1, "note": 3}], "備註要是文字"),
                  ([{"t": "a"}], "審片標記的時間")):
    try:
        project.normalize_state(dict(base, markers=bad))
        check(f"亂寫的標記拒收：{bad!r}", False)
    except project.ProjectError as exc:
        check(f"亂寫的標記拒收：{bad!r}（{word}）", word in str(exc), str(exc))
try:
    project.normalize_state(dict(base, magic=1))
    check("不認得的項目照樣拒收", False)
except project.ProjectError as exc:
    check("不認得的項目照樣拒收", "magic" in str(exc), str(exc))
tmp = tempfile.mkdtemp()
path = os.path.join(tmp, "a.srtproj")
project.save(dict(base, media=os.path.join(tmp, "a.mp4"), markers=[{"t": 3, "note": "看這裡"}]), path)
loaded = project.load(path)[0]
check("存了讀得回來", loaded.get("markers") == [{"t": 3.0, "note": "看這裡"}], str(loaded.get("markers")))
project.save(dict(base, media=os.path.join(tmp, "a.mp4")), path)
check("沒有標記存的檔：裡面沒有 markers", '"markers"' not in open(path, encoding="utf-8").read())

print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
sys.exit(1 if failures else 0)

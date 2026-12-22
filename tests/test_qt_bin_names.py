# -*- coding: utf-8 -*-
"""
E-29b：媒體區格子上的長檔名與長度（`subtitle/mediabin.py` 的 wrap_name、`gui_qt/media_bin.py` 的 tile_text、_fit_grid）。

1. wrap_name：放得下就照原樣；一個字一個字斷行，最多兩行；放不下時最後一行把中間換成「…」，開頭與副檔名都留著；
   每一行都不超過寬度；寬度極小也不會無限迴圈。
2. 剪輯器媒體區（標準、特大字級）：檔名很長時，格子上名字最多兩行、每行量起來不超過畫字的寬度，
   最後一行是長度；格子高度放得下三行字；換字級後格子跟著重算。
3. 同一批只有中間「第幾天」不同的長檔名，在標準字級的格子上看得出差別。
"""
import copy
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import mediabin  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def measure(text):  # 每個字寬 10
    return 10 * len(text)


# ----- 1 -----
check("放得下：照原樣一行", mediabin.wrap_name("短名字.mp4", measure, 100) == ["短名字.mp4"])
check("兩行剛好：照字斷行", mediabin.wrap_name("一二三四五六七八九十甲乙", measure, 100) == ["一二三四五六七八九十", "甲乙"])
long_name = "2026花蓮三天兩夜自由行第1天海邊日出縮時攝影_4K版本.mp4"
lines = mediabin.wrap_name(long_name, measure, 100)
check("太長：最多兩行", len(lines) == 2, str(lines))
check("太長：第一行是開頭", lines[0] == long_name[:10], str(lines))
check("太長：最後一行中間省略、留著副檔名", mediabin.ELLIPSIS in lines[1] and lines[1].endswith(".mp4"), str(lines))
check("太長：最後一行接著第一行的字開始", lines[1].startswith(long_name[10]), str(lines))
check("每一行都不超過寬度", all(measure(line) <= 100 for line in lines), str(lines))
check("可以指定行數", len(mediabin.wrap_name(long_name, measure, 100, 3)) == 3)
check("寬度極小：照樣回來、不超過兩行", len(mediabin.wrap_name(long_name, measure, 5)) <= 2)
check("空字串：沒有行", mediabin.wrap_name("", measure, 100) == [])

try:
    import PySide6  # noqa: F401
except ImportError:
    PySide6 = None

if PySide6 is None:
    print("SKIP 這個環境沒有 PySide6（畫面部分）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import media_bin as mb  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, timeout_ms=8000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(30)
            waited += 30
        return cond()

    paths = []
    for day in (1, 2, 3):
        path = os.path.join(tmp, f"2026花蓮三天兩夜自由行第{day}天海邊日出縮時攝影_4K版本.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=gray:s=160x90:r=10:d={day + 1}",
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", path], check=True)
        paths.append(path)

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1366, 768)
    win.show()
    win.show_section("media")
    wait(100)
    bin_ = win.media_bin
    lst = bin_.list
    bin_.add_files(paths)
    check("長度量好了", wait_until(lambda: all(bin_.info[p]["seconds"] for p in paths)))
    wait(100)

    def tiles_ok(scale):
        fm = lst.fontMetrics()
        room = lst.gridSize().width() - mb.TILE_TEXT_MARGIN
        texts = [lst.item(i).text() for i in range(lst.count())]
        for text in texts:
            rows = text.split("\n")
            check(f"{scale}：名字最多兩行＋長度一行", len(rows) == mb.NAME_LINES + 1, repr(text))
            check(f"{scale}：每行放得下", all(fm.horizontalAdvance(r) <= room for r in rows),
                  str([fm.horizontalAdvance(r) for r in rows]) + f" > {room}")
            check(f"{scale}：最後一行是長度", rows[-1] in {mediabin.duration_label(s) for s in (2, 3, 4)}, rows[-1])
            check(f"{scale}：留著副檔名", rows[-2].endswith("mp4"), rows[-2])
        need = mb.THUMB_SIZE.height() + 3 * fm.lineSpacing() + mb.TILE_PAD
        check(f"{scale}：格子高度放得下三行字", lst.gridSize().height() >= need, (lst.gridSize().height(), need))
        check(f"{scale}：清單至少放得下兩排", lst.minimumHeight() >= 2 * lst.gridSize().height())
        tips = [lst.item(i).toolTip() for i in range(lst.count())]
        check(f"{scale}：提示文字有完整檔名", all(os.path.basename(p) in "".join(tips) for p in paths))
        return texts

    standard = tiles_ok("標準")
    check("標準：三支看得出差別（第幾天）", len({"\n".join(t.split("\n")[:2]) for t in standard}) == 3, str(standard))
    small_grid = lst.gridSize().height()
    win.set_font_scale("xlarge")
    wait(200)
    check("特大：格子跟著變高", lst.gridSize().height() > small_grid, (lst.gridSize().height(), small_grid))
    tiles_ok("特大")
    win.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

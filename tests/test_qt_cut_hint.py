# -*- coding: utf-8 -*-
"""
剪輯器 E-19d：〔剪掉〕按不下去時，提示先講下一步。

第三次群體試用評估：新手不知道〔剪掉〕為什麼是灰的（要先標入點、出點）。
1. 還沒開影片：〔剪掉〕停用，提示開頭寫「先開影片」，後面照舊是原本的說明（含 X）。
2. 開了影片、還沒標入出點：停用，提示開頭寫先按〔入點〕（I）、〔出點〕（O）再按〔剪掉〕（X）。
3. 標了入點：可以按，提示只剩原本的說明（不再寫「還不能剪」）。
4. 清掉入出點：又回到第 2 點的提示。
5. 提示照舊補「入點／出點」的白話說明（E-11g），而且只補一次。
"""
import copy
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


try:
    import PySide6  # noqa: F401
except ImportError:
    PySide6 = None

if PySide6 is None or not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過〔剪掉〕的提示")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import plainterms  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, limit=20000):
        waited = 0
        while not cond() and waited < limit:
            wait(50)
            waited += 50
        return cond()

    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25", "-t", "6",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", main], check=True)

    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    tool = win.cut_range_tool

    # ----- 1 -----
    check("沒開影片：停用", not tool.isEnabled())
    check("沒開影片：提示開頭寫先開影片", tool.toolTip().startswith(ed.CUT_NEEDS_VIDEO), tool.toolTip())
    check("沒開影片：後面照舊是原本的說明", ed.CUT_RANGE_TIP in tool.toolTip() and "（X）" in tool.toolTip())

    # ----- 2 -----
    p.open_video(main)
    check("（準備）片子開了", wait_until(lambda: p.timeline.duration > 0))
    wait(50)
    check("沒標入出點：停用", not tool.isEnabled())
    tip = tool.toolTip()
    check("沒標入出點：提示開頭講步驟", tip.startswith(ed.CUT_NEEDS_MARKS), tip)
    check("步驟寫 I、O、X", all(k in ed.CUT_NEEDS_MARKS for k in ("〔入點〕（I）", "〔出點〕（O）", "〔剪掉〕（X）")))

    # ----- 3 -----
    p.player.setPosition(1000)
    wait(50)
    win.mark("in")
    wait(50)
    check("標了入點：可以按", tool.isEnabled())
    check("標了入點：提示只剩原本的說明", tool.toolTip().startswith(ed.CUT_RANGE_TIP)
          and "還不能剪" not in tool.toolTip(), tool.toolTip())

    # ----- 4 -----
    win.mark("clear")
    wait(50)
    check("清掉入出點：又講步驟", not tool.isEnabled() and tool.toolTip().startswith(ed.CUT_NEEDS_MARKS),
          tool.toolTip())

    # ----- 5 -----
    check("白話說明照補", plainterms.MARK in tool.toolTip(), tool.toolTip())
    check("只補一次（跟直接補一次的結果一樣）",
          tool.toolTip() == plainterms.annotate(ed.CUT_NEEDS_MARKS + ed.CUT_RANGE_TIP, "剪掉"), tool.toolTip())

    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p.shutdown()
    win.close()
    wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("〔剪掉〕的提示（E-19d）測試全數通過。")

# -*- coding: utf-8 -*-
"""
剪輯器版面 E-18a：空狀態收尾（editor-ui-review 清單第 6 條：空狀態的按鈕是不是正確地停用）。

1. 沒開影片：〔剪後檢視〕停用；屬性面板最下面「點時間軸上的字幕或素材…」那句藏起來。
2. 開了影片：〔剪後檢視〕能按，那句話出來；有剪點時按了真的換成剪後檢視。
3. 剪後檢視開著時片子沒了（片長變 0）：先切回原片、〔剪後檢視〕不再是按下去的樣子、停用；時間軸是空狀態。
4. 〔吸附〕是偏好設定，沒片子照樣能按（不被這次一起停用）。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過空狀態收尾")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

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

    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    hint = win.inspector_hint

    # ----- 1 -----
    check("（準備）那句話就是屬性面板最下面的提示", hint.text() == ed.INSPECTOR_HINT)
    check("沒開影片：〔剪後檢視〕看得到但停用", win.ripple_tool.isVisible() and not win.ripple_tool.isEnabled())
    check("沒開影片：「點時間軸上的…」藏起來", not hint.isVisible())
    check("沒開影片：〔開啟影片…〕還在（空狀態有下一步）", win.inspector_open_btn.isVisible())
    # ----- 4 -----
    check("〔吸附〕沒片子照樣能按", win.snap_tool.isEnabled())

    # ----- 2 -----
    p.open_video(main)
    check("（準備）片子開了", wait_until(lambda: p.timeline.duration > 0))
    wait(80)
    check("開了影片：〔剪後檢視〕能按", win.ripple_tool.isEnabled())
    check("開了影片：「點時間軸上的…」出來", hint.isVisible())
    p._set_manual_cuts([(1.0, 2.0)])
    wait(30)
    win.ripple_tool.click()
    wait(50)
    check("有剪點：按了換成剪後檢視", win.ripple_tool.isChecked() and win.timeline_stack.currentIndex() == 2,
          win.timeline_stack.currentIndex())

    # ----- 3 -----
    p.timeline.set_duration(0)
    wait(50)
    check("片子沒了：剪後檢視先切回、不再按下", not win.ripple_tool.isChecked())
    check("片子沒了：〔剪後檢視〕停用", not win.ripple_tool.isEnabled())
    check("片子沒了：時間軸是空狀態", win.timeline_stack.currentIndex() == 0, win.timeline_stack.currentIndex())
    check("片子沒了：「點時間軸上的…」又藏起來", not hint.isVisible())

    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p.shutdown()
    win.close()
    wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("空狀態收尾（E-18a）測試全數通過。")

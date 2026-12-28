# -*- coding: utf-8 -*-
"""
E-33e：素材庫常用按鈕不被捲走（`gui_qt/media_bin.py`）。

清單至少兩排高（E-29b），按鈕放在清單下面時，1440×900、1366×768 的視窗要把左側面板捲到底
才看得到〔加到播放頭〕〔接到主片後面〕這幾顆（第 5 次群體試用）。

1. 左側切到「媒體」、捲軸在最上面：七顆動作按鈕整顆都在看得到的範圍裡（標準與特大字級、兩種視窗大小）。
2. 按鈕在清單上面（工具列的位置）；清單照舊至少放得下兩排。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QRect, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    main = os.path.join(tmp, "demo.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=6",
                    "-f", "lavfi", "-i", "sine=d=6", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", main], check=True)

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def scroll_of(widget):
        w = widget.parentWidget()
        while w is not None and not isinstance(w, QScrollArea):
            w = w.parentWidget()
        return w

    def shown_in(widget, area):
        """元件整顆在捲動區域看得到的範圍裡。"""
        view = area.viewport()
        rect = QRect(widget.mapTo(view, widget.rect().topLeft()), widget.size())
        return widget.isVisible() and view.rect().contains(rect)

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    win = ed.EditorWindow(cfg)
    win.show()
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p.open_video(main)
    for _ in range(200):
        if p.media_duration() > 5:
            break
        wait(50)
    mb = win.media_bin
    mb.add_files([main])
    for _ in range(200):
        if all(v.get("seconds") or v.get("thumb") for v in mb.info.values()) and mb.info:
            break
        wait(50)
    check("素材庫有東西、清單顯示著", mb.list.count() == 1 and mb.list.isVisibleTo(mb))
    names = ("add_btn", "preview_btn", "main_btn", "remove_btn", "append_btn", "tag_btn", "free_btn")
    for scale in ("standard", "xlarge"):
        win.set_font_scale(scale)
        for size in ((1440, 900), (1366, 768)):
            win.resize(*size)
            win.show_section("media")
            wait(200)
            area = scroll_of(mb)
            tag = f"{scale} {size[0]}×{size[1]}"
            check(f"{tag}：媒體區在捲動區域裡", area is not None)
            area.verticalScrollBar().setValue(0)
            wait(50)
            used = [n for n in names if not getattr(mb, n).isHidden()]  # 〔標籤…〕這類有時藏起來的不算
            check(f"{tag}：至少六顆是顯示的", len(used) >= 6, str(used))
            hidden = [n for n in used if not shown_in(getattr(mb, n), area)]
            check(f"{tag}：捲軸在最上面時七顆按鈕都看得到", not hidden, str(hidden))
            top = mb.list.mapToGlobal(mb.list.rect().topLeft()).y()
            below = [n for n in used if getattr(mb, n).mapToGlobal(getattr(mb, n).rect().bottomLeft()).y() > top]
            check(f"{tag}：按鈕都在清單上面", not below, str(below))
            check(f"{tag}：清單照舊至少放得下兩排", mb.list.minimumHeight() >= 2 * mb.list.gridSize().height())
    win.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

# -*- coding: utf-8 -*-
"""
E-25b：剪輯器裡一小時以上的時間寫成「時:分:秒」。

1. 時間軸刻度：4002 秒 → 1:06:42；一秒以下的間距帶小數；一小時內照舊。
2. 字幕清單：一小時以上的句子寫 1:06:42.0 → 1:06:49.5。
3. 播放器時間（四頁籤版面）：一小時內 01:23.4（十分之一秒捨去）；一小時以上 1:06:42.9。
4. 審片清單的時間：MM:SS，一小時以上 H:MM:SS。
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def same(name, got, want):
    check(name, got == want, f"{got!r} != {want!r}")


try:
    import PySide6  # noqa: F401
except ImportError:
    PySide6 = None

if PySide6 is None:
    print("SKIP 這個環境沒有 PySide6")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import cue_panel, review_panel  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from gui_qt.player import format_clock  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    same("刻度：一小時內照舊", tl.tick_label(75, 5), "1:15")
    same("刻度：一秒以下帶小數", tl.tick_label(1.2, 0.2), "0:01.2")
    same("刻度：一小時以上加上小時", tl.tick_label(4002, 2), "1:06:42")
    same("刻度：一小時以上、一秒以下帶小數", tl.tick_label(4002.4, 0.2), "1:06:42.4")
    same("字幕清單的時間：一小時內照舊", cue_panel.format_seconds(2.5), "0:02.5")
    same("字幕清單的時間：一小時以上", cue_panel.format_seconds(4002), "1:06:42.0")
    same("播放器時間：一小時內照舊", format_clock(83456), "01:23.4")
    same("播放器時間：十分之一秒捨去", format_clock(83499), "01:23.4")
    same("播放器時間：一小時以上", format_clock(4002999), "1:06:42.9")
    same("審片清單：一小時內照舊", review_panel.clock(83.9), "01:23")
    same("審片清單：一小時以上", review_panel.clock(4002.9), "1:06:42")

    import copy  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.player_panel.set_cues([{"start": 1.0, "end": 2.0, "text": "開頭"},
                               {"start": 4002.0, "end": 4009.5, "text": "一小時以後"}])
    win.cue_panel.refresh()
    same("字幕清單那一列：一小時以上", win.cue_panel.table.item(1, 1).text(), "1:06:42.0 → 1:06:49.5")
    same("字幕清單那一列：一小時內照舊", win.cue_panel.table.item(0, 1).text(), "0:01.0 → 0:02.0")
    win.close()

print()
print("全部通過" if not failures else f"{len(failures)} 項失敗：{failures}")
sys.exit(1 if failures else 0)

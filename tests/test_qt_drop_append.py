# -*- coding: utf-8 -*-
"""
剪輯器 E-11d2：影片拖到時間軸「畫面」列＝接在主片後面。
1. 拖曳中：畫面列在主片片尾畫一個「＋N 支接到主片後面」的標籤（接受色），直線畫在片尾；提示寫「N 支影片接到主片後面」。
   同時拖圖片：圖片照舊放疊加（標籤在疊加列）。
2. 放下：影片照拖進來的順序接成新主片（`append_clips`，跟〔接到主片後面〕同一套）；圖片放疊加；
   回傳放了幾個（含接的）。
3. 拖到疊加列的影片照舊是疊加（不接）。
4. 深淺兩色的標籤都是接受色。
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
    from PySide6.QtCore import QEventLoop, QMimeData, QPointF, Qt, QTimer, QUrl  # noqa: E402
    from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent  # noqa: E402
    from PySide6.QtWidgets import QApplication, QGraphicsLineItem  # noqa: E402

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

    def wait_until(cond, timeout_ms=20000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    def run(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    main = os.path.join(tmp, "main.mp4")
    one = os.path.join(tmp, "one.mp4")
    two = os.path.join(tmp, "two.mp4")
    still = os.path.join(tmp, "logo.png")
    run("-f", "lavfi", "-i", "color=c=black:s=64x36:r=25:d=6", "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", main)
    run("-f", "lavfi", "-i", "color=c=red:s=64x36:r=25:d=2", "-c:v", "libx264", "-preset", "ultrafast",
        "-pix_fmt", "yuv420p", one)
    run("-f", "lavfi", "-i", "color=c=blue:s=64x36:r=25:d=1", "-c:v", "libx264", "-preset", "ultrafast",
        "-pix_fmt", "yuv420p", two)
    run("-f", "lavfi", "-i", "color=c=green:s=32x32", "-frames:v", "1", still)

    def rgb(path, t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        if not raw:
            return (0, 0, 0)
        n = len(raw) // 3
        return tuple(sum(raw[i::3]) // n for i in range(3))

    keep = []

    def mime(files):
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(f) for f in files])
        keep.append(data)
        return data

    def point(t, row, seconds):
        x = seconds * t.px_per_sec - t.horizontalScrollBar().value()
        y = t.row_y[row] + t.row_h[row] / 2 - t.verticalScrollBar().value()
        return QPointF(x, y)

    def drag(t, files, row, seconds):
        QApplication.sendEvent(t.viewport(), QDragEnterEvent(point(t, row, seconds).toPoint(), Qt.CopyAction,
                                                             mime(files), Qt.LeftButton, Qt.NoModifier))
        ev = QDragMoveEvent(point(t, row, seconds).toPoint(), Qt.CopyAction, mime(files), Qt.LeftButton,
                            Qt.NoModifier)
        QApplication.sendEvent(t.viewport(), ev)
        return ev.isAccepted()

    def drop(t, files, row, seconds):
        ev = QDropEvent(point(t, row, seconds), Qt.CopyAction, mime(files), Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(t.viewport(), ev)
        return ev.isAccepted()

    for theme in ("dark", "light"):
        cfg = copy.deepcopy(config.DEFAULT_CONFIG)
        cfg["theme"] = theme
        ed.apply_initial_theme(app, theme)
        win = ed.EditorWindow(cfg)
        win.resize(1440, 900)
        win.show()
        wait(80)
        p = win.player_panel
        p._ask_discard = lambda *a, **k: "discard"
        p._ask_project_discard = lambda *a, **k: "discard"
        errors = []
        p._show_track_error = errors.append
        p.open_video(main)
        wait_until(lambda: p.timeline.duration > 5.5)
        wait(100)
        t = p.timeline
        accent = ed.theme.tokens(theme)["accent"] if hasattr(ed, "theme") else None

        # ----- 1. 拖曳中 -----
        check(f"[{theme}] 影片拖到畫面列：接受", drag(t, [one, two], "thumbs", 2.0))
        chips = t.drop_chips()
        check(f"[{theme}] 畫面列有「＋2 支接到主片後面」的接受標籤", ("thumbs", "accept", "＋2 支接到主片後面") in chips,
              str(chips))
        check(f"[{theme}] 只有一個標籤（沒有放疊加）", len(chips) == 1, str(chips))
        lines = [i for i in t.drop_items if isinstance(i, QGraphicsLineItem)]
        end_x = t.duration * t.px_per_sec
        check(f"[{theme}] 直線畫在主片片尾（接在那裡），不是滑鼠那一秒",
              lines and abs(lines[0].line().x1() - end_x) < 1.0, f"{lines and lines[0].line().x1()} {end_x}")
        check(f"[{theme}] 提示寫 2 支影片接到主片後面", t.drop_hint == "2 支影片接到主片後面", t.drop_hint)
        if accent:
            chip = next(i for i in t.drop_items if not isinstance(i, QGraphicsLineItem))
            check(f"[{theme}] 標籤是接受色", chip.brush().color().name() == accent.lower(), chip.brush().color().name())
        check(f"[{theme}] 影片＋圖片拖到畫面列：影片接、圖片放疊加", drag(t, [one, still], "thumbs", 2.0)
              and sorted(c[0] for c in t.drop_chips()) == ["overlays", "thumbs"], str(t.drop_chips()))
        check(f"[{theme}] 提示：接片寫在前面", t.drop_hint == "1 支影片接到主片後面；放到疊加 1 個", t.drop_hint)
        check(f"[{theme}] 拖到疊加列的影片照舊放疊加", drag(t, [one], "overlays", 2.0)
              and [c[0] for c in t.drop_chips()] == ["overlays"], str(t.drop_chips()))
        if theme == "light":
            win.close()
            wait(60)
            break

        # ----- 2. 放下 -----
        check("放下：接受", drop(t, [two, one, still], "thumbs", 2.0))
        check("圖片放上疊加（照舊）", len(p.tracks["overlays"]) == 1 and p.tracks["overlays"][0]["path"].endswith("logo.png"),
              str(p.tracks["overlays"]))
        check("開始接片（背景）", p.appender.busy or p.media_path.endswith("_接片1.mp4"))
        new = os.path.join(tmp, "main_接片1.mp4")
        ok = wait_until(lambda: not p.appender.busy and p.media_path == new, 120000)
        wait(300)
        check("接好：主片換成 main_接片1.mp4", ok, f"{p.media_path} {errors}")
        wait_until(lambda: p.timeline.duration > 8.5, 20000)
        check("長度 9 秒（6＋1＋2）", abs(p.media_duration() - 9.0) < 0.15, str(p.media_duration()))
        check("照拖進來的順序：6～7 秒藍、7～9 秒紅", rgb(new, 6.5)[2] > 150 and rgb(new, 8.0)[0] > 150,
              f"{rgb(new, 6.5)} {rgb(new, 8.0)}")
        check("疊加照舊在（換主片之後還在）", len(p.tracks["overlays"]) == 1, str(p.tracks["overlays"]))
        check("沒有錯誤", not errors, str(errors))
        placed = p.drop_files([one], "thumbs", 0.0)
        check("drop_files 回傳含接的那幾支", placed == 1, str(placed))
        wait_until(lambda: not p.appender.busy, 120000)
        wait(200)
        win.close()
        wait(60)

    print()
    print("FAIL:", len(failures)) if failures else print("全部通過")
    sys.exit(1 if failures else 0)

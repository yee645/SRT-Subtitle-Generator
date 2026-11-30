# -*- coding: utf-8 -*-
"""
剪輯器 E-10b：主片在畫面軌切成片段（照剪映／Premiere 的片段剪法）。

規則在 test_mainsegments.py；這裡在剪輯器裡用真的滑鼠與按鍵：
1. 開片子：畫面軌上整支一段；點一下選那段（選取框、〔刪除〕〔分割〕能按、跟字幕的選取互斥）。
2. Ctrl+B：選著主片時在播放頭切開，選後半段。
3. Delete：刪掉選取的那段——變成手動剪點、預覽剪後自動勾上、時間軸上那段不是片段了。
4. 拖片段的邊：往裡縮多剪一截、往外拉恢復；Esc 反悔。
5. Ctrl+Z 一步一步退回（切、刪、修剪都記）。
6. 存專案重開：切點與剪點都在；換片子清掉。
7. 照剪點輸出：ffmpeg 真的剪，長度對。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過主片片段（規則本身在 test_mainsegments.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QPoint, Qt, QTimer  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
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

    def wait_until(cond, timeout_ms=20000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    def probe_duration(path):
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True).stdout.strip()
        return float(out or 0)

    video = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "10",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                    video], check=True)
    other = os.path.join(tmp, "other.mp4")
    shutil.copy(video, other)

    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    win.activateWindow()
    wait(100)
    p = win.player_panel
    tv = p.timeline

    def seek(seconds):
        p.player.setPosition(int(seconds * 1000))
        wait_until(lambda: abs(p.player.position() - seconds * 1000) < 50, 5000)
        tv.set_position(int(seconds * 1000), follow=False)
        wait(30)

    def view_point(seconds, row="thumbs"):
        y = tv.row_y[row] + tv.row_h[row] / 2
        pt = tv.mapFromScene(seconds * tv.px_per_sec, y)
        return QPoint(pt.x(), pt.y())

    def click(seconds, row="thumbs"):
        QTest.mouseClick(tv.viewport(), Qt.LeftButton, Qt.NoModifier, view_point(seconds, row))
        wait(30)

    def drag(from_s, to_s, escape=False):
        vp = tv.viewport()
        start, end = view_point(from_s), view_point(to_s)
        QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, start)
        for i in range(1, 7):
            QTest.mouseMove(vp, QPoint(start.x() + (end.x() - start.x()) * i // 6, start.y()))
            wait(10)
        if escape:
            QTest.keyClick(tv, Qt.Key_Escape)
            wait(20)
        QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, end)
        wait(50)

    def key(k, mod=Qt.NoModifier):
        QTest.keyClick(tv, k, mod)
        wait(40)

    p.open_video(video)
    wait_until(lambda: tv.duration > 9.5)
    wait(100)
    tv.set_zoom(60, 0, 0)
    wait(50)
    tv.setFocus()
    dur = round(p.media_duration(), 3)
    check("開片子：畫面軌上整支一段、沒選", tv.main_segments == [(0.0, dur)] and tv.main_selected == -1
          and len(tv.main_rects()) == 1, str(tv.main_segments))
    check("沒選任何東西：〔刪除〕不能按", not win.delete_tool.isEnabled())

    # ----- 1. 點選 -----
    click(4.0)
    check("點畫面軌：選那段、畫選取框", tv.main_selected == 0 and tv.main_rects()[0][1] and tv.last_pick == "main")
    check("點一下也照樣移播放頭", abs(p.player.position() - 4000) < 120 or abs(tv.position_ms - 4000) < 120,
          f"{p.player.position()} {tv.position_ms}")
    check("選了主片：〔刪除〕〔分割〕能按", win.delete_tool.isEnabled() and win.split_tool.isEnabled())
    p.set_cues([{"start": 1.0, "end": 2.0, "text": "一"}])
    tv.select_cue(0, seek=False)
    check("選字幕：主片的選取取消（一次只選一種）", tv.main_selected == -1 and tv.selected == 0)
    click(4.0)
    check("再點主片：字幕的選取取消", tv.main_selected == 0 and tv.selected == -1)

    # ----- 2. Ctrl+B -----
    seek(3.0)
    key(Qt.Key_B, Qt.ControlModifier)
    check("Ctrl+B：在播放頭切開、選後半段", tv.main_segments == [(0.0, 3.0), (3.0, dur)] and tv.main_selected == 1
          and p.main_splits == [3.0], f"{tv.main_segments} {tv.main_selected}")
    check("字幕沒被切（切的是主片）", len(p.cues) == 1)
    seek(6.0)
    key(Qt.Key_B, Qt.ControlModifier)
    check("再切一刀：三段", tv.main_segments == [(0.0, 3.0), (3.0, 6.0), (6.0, dur)] and tv.main_selected == 2)
    check("片段之間看得出切口（每段各一個框）", len(tv.main_rects()) == 3)
    check("狀態列講切了、怎麼刪", "主片" in win.statusBar().currentMessage()
          and "Delete" in win.statusBar().currentMessage(), win.statusBar().currentMessage())

    # ----- 3. Delete -----
    click(4.5)
    key(Qt.Key_Delete)
    check("Delete：中間那段刪掉 → 變成手動剪點", p.manual_cuts == [(3.0, 6.0)]
          and tv.main_segments == [(0.0, 3.0), (6.0, dur)] and tv.main_selected == -1, f"{p.manual_cuts} {tv.main_segments}")
    check("刪掉的那段：時間軸上畫剪點、預覽剪後自動勾上、保留片段扣掉",
          [(m["start"], m["end"]) for m in tv.cut_marks] == [(3.0, 6.0)] and p.preview_cut_box.isChecked()
          and p._preview_keep == [(0.0, 3.0), (6.0, dur)], str(p._preview_keep))
    check("字幕沒被刪", len(p.cues) == 1)
    click(4.5)
    check("點在剪掉的地方：沒選到片段", tv.main_selected == -1)

    # ----- 4. 拖邊 -----
    click(8.0)
    drag(6.0, 7.0)
    check("拖後段的頭往裡：多剪一截（剪點併成 3～7）", p.manual_cuts == [(3.0, 7.0)]
          and tv.main_segments == [(0.0, 3.0), (7.0, dur)] and tv.main_selected == 1,
          f"{p.manual_cuts} {tv.main_segments} {tv.main_selected}")
    drag(7.0, 5.0)
    check("往外拉：剪掉的恢復一截", p.manual_cuts == [(3.0, 5.0)] and tv.main_segments[1][0] == 5.0,
          f"{p.manual_cuts} {tv.main_segments}")
    drag(5.0, 1.0)
    check("往外拉不能蓋過前一段（停在它的結尾）；6 秒那刀還在", p.manual_cuts == []
          and tv.main_segments == [(0.0, 3.0), (3.0, 6.0), (6.0, dur)],
          f"{p.manual_cuts} {tv.main_segments}")
    click(1.0)
    drag(3.0, 2.0)
    check("拖前段的尾往裡：多剪一截", p.manual_cuts == [(2.0, 3.0)], str(p.manual_cuts))
    before = (list(p.manual_cuts), list(tv.main_segments))
    drag(2.0, 1.0, escape=True)
    check("拖到一半按 Esc：放回原樣、什麼都沒改", (p.manual_cuts, tv.main_segments) == before,
          f"{p.manual_cuts} {tv.main_segments}")

    # ----- 5. 復原 -----
    steps = []
    for _ in range(6):
        key(Qt.Key_Z, Qt.ControlModifier)
        steps.append((list(p.manual_cuts), list(p.main_splits)))
    check("Ctrl+Z 一步一步退：修尾、拉回、拉回、修頭、刪段、切兩刀",
          steps == [([], [3.0, 6.0]), ([(3.0, 5.0)], [3.0, 6.0]), ([(3.0, 7.0)], [3.0, 6.0]),
                    ([(3.0, 6.0)], [3.0, 6.0]), ([], [3.0, 6.0]), ([], [3.0])], str(steps))
    key(Qt.Key_Z, Qt.ControlModifier)
    check("退到底：一刀都沒切", p.main_splits == [] and tv.main_segments == [(0.0, dur)])
    for _ in range(3):  # 切、切、刪
        key(Qt.Key_Z, Qt.ControlModifier | Qt.ShiftModifier)
    check("重做回到刪掉中間那段之後", p.main_splits == [3.0, 6.0] and p.manual_cuts == [(3.0, 6.0)],
          f"{p.main_splits} {p.manual_cuts}")

    # ----- 6. 專案 -----
    proj = os.path.join(tmp, "a.srtproj")
    check("存專案", p.save_project(proj))
    p._ask_discard = lambda *a: "discard"
    p.open_video(other)
    wait_until(lambda: tv.duration > 9.5 and p.media_path == other)
    wait(100)
    check("換片子：切點、剪點清掉，整支一段", p.main_splits == [] and p.manual_cuts == []
          and len(tv.main_segments) == 1)
    p.open_project(proj)
    wait_until(lambda: tv.duration > 9.5 and p.media_path == video)
    wait(100)
    check("開專案：切點與剪點都回來", p.main_splits == [3.0, 6.0] and p.manual_cuts == [(3.0, 6.0)]
          and tv.main_segments == [(0.0, 3.0), (6.0, dur)], f"{p.main_splits} {tv.main_segments}")
    check("剛開的專案沒有變更", not p.project_changed())

    # ----- 7. 輸出 -----
    out = os.path.join(tmp, "out.mp4")
    p._ask_export_path = lambda _suggested: out
    errors = []
    p._show_export_error = errors.append
    check("照剪點輸出開始了", p.export_cuts())
    wait_until(lambda: p.last_export is not None or errors, 60000)
    wait(50)
    got = probe_duration(out) if os.path.isfile(out) else 0
    check("輸出的長度＝片長扣掉刪掉的 3 秒（誤差 0.2 秒）", not errors and abs(got - (dur - 3.0)) <= 0.2,
          f"{got} {errors}")
    win.close()

    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

# -*- coding: utf-8 -*-
"""
剪輯器 E-11d1：素材庫〔接到主片後面〕。
1. 按鈕在左側「媒體」（素材庫），FEATURE_MAP 有；沒開主片、選到聲音或圖片時不能按，選影片（一支或多支）可以按。
2. 按下去：背景輸出新主片「片名_接片1.mp4」（原本的不動）；好了主片換成新檔、長度＝加總；
   照素材庫的順序接（不是點選的順序）；畫面一前一後真的是那兩支；字幕、標記照舊；畫面軌多出兩段；
   狀態寫接了幾支、新檔名；還是同一個專案（算有變更）。
3. 同時只做一件：接片中再接、來源監看的插入都不開始；來源監看的插入中也不能接。
4. 輸出失敗：講原因、主片不變、可以再接。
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
    from PySide6.QtCore import QEventLoop, QItemSelectionModel, Qt, QTimer  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import media_bin as mb  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import assemble  # noqa: E402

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

    def make(name, *args):
        path = os.path.join(tmp, name)
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args, path], check=True)
        return path

    def color_clip(name, color, seconds, audio=True):
        args = ["-f", "lavfi", "-i", f"color=c={color}:s=64x36:r=25:d={seconds}"]
        if audio:
            args += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}"]
        args += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
        if audio:
            args += ["-c:a", "aac", "-shortest"]
        return make(name, *args)

    def rgb(path, t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        if not raw:
            return (0, 0, 0)
        n = len(raw) // 3
        return tuple(sum(raw[i::3]) // n for i in range(3))

    main = color_clip("main.mp4", "black", 4)
    red = color_clip("red.mp4", "red", 2, audio=False)
    blue = color_clip("blue.mp4", "blue", 1.5)
    song = make("song.m4a", "-f", "lavfi", "-i", "sine=frequency=220:duration=3", "-c:a", "aac")
    pic = make("pic.png", "-f", "lavfi", "-i", "color=c=green:s=32x32", "-frames:v", "1")

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    errors = []
    p._show_track_error = errors.append
    bin_ = win.media_bin
    btn = bin_.append_btn

    def select(*paths):
        bin_.list.clearSelection()
        for path in paths:
            for i in range(bin_.list.count()):
                if bin_.list.item(i).data(Qt.UserRole) == path:
                    bin_.list.setCurrentItem(bin_.list.item(i), QItemSelectionModel.Select)
        wait(20)

    # ----- 1. 按鈕 -----
    check("按鈕在左側「媒體」（素材庫）", win.section_pages["media"].isAncestorOf(btn)
          if hasattr(win, "section_pages") else bin_.isAncestorOf(btn))
    check("FEATURE_MAP：接到主片後面在媒體", any(path == "media_bin.append_btn" and where == "left:media"
                                           for _n, path, where in ed.FEATURE_MAP))
    check("提示講會輸出新主片、原本的不動、要一點時間", all(w in btn.toolTip() for w in ("新的主片", "原本的不動", "一點時間")))
    bin_.add_files([red, blue, song, pic])
    wait(100)
    select(red)
    check("沒開主片：不能按", not btn.isEnabled())
    check("沒開主片：直接叫也不接、講原因", not p.append_clips([red]) and errors and "先開啟影片" in errors[-1], str(errors))
    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 3.5)
    wait(100)
    p.set_cues([{"start": 1.0, "end": 2.0, "text": "前面"}, {"start": 2.5, "end": 3.5, "text": "後面"}])
    p.add_marker(3.0, "看這裡")
    select(red)
    check("開了主片、選一支影片：可以按", btn.isEnabled())
    select(red, song)
    check("選到聲音：不能按", not btn.isEnabled())
    select(pic)
    check("選到圖片：不能按", not btn.isEnabled())
    errors.clear()
    check("直接叫、只有聲音：不接、講主片後面只能接影片", not p.append_clips([song]) and errors
          and "只能接影片" in errors[-1], str(errors))

    # ----- 3（接片中） -----
    p.appender.busy = True
    select(red)
    bin_._update_buttons()
    check("接片中：按鈕停用", not btn.isEnabled())
    errors.clear()
    check("接片中：再接不開始、講原因", not p.append_clips([red]) and errors and "正在輸出" in errors[-1], str(errors))
    check("接片中：來源監看的插入也不開始", win.open_source_monitor(red))
    sm = win.source_monitor
    wait_until(lambda: sm.slider.maximum() > 1500, 10000)
    sm.seek(0.2)
    sm.set_mark("in")
    sm.seek(1.0)
    sm.set_mark("out")
    wait(60)
    check("（來源監看的插入登記在同一份清單）", sm._insert in p.main_rebuilders)
    check("接片中：來源監看的插入不開始", not sm.insert())
    p.appender.busy = False
    sm._insert.busy = True
    errors.clear()
    check("來源監看插入中：不能接", not p.append_clips([red]) and errors and "正在輸出" in errors[-1], str(errors))
    sm._insert.busy = False
    sm.hide()
    errors.clear()

    # ----- 2. 接 -----
    proj = os.path.join(tmp, "接片.srtproj")
    p.project_path = proj  # 當作剛存過這個專案：接完還是同一個專案、算有變更
    p._saved_project = p.project_state()
    select(blue, red)  # 點選順序跟素材庫相反：照素材庫（red 在前）
    QTest.mouseClick(btn, Qt.LeftButton)
    check("開始輸出：狀態寫進度", p.appender.busy and "正在接片" in p.track_label.text(), p.track_label.text())
    new = os.path.join(tmp, "main_接片1.mp4")
    ok = wait_until(lambda: not p.appender.busy and p.media_path == new, 120000)
    wait(300)
    check("輸出好、主片換成「main_接片1.mp4」", ok and os.path.exists(new), f"{p.media_path} {errors}")
    check("原本的主片沒動", os.path.exists(main) and abs(assemble.probe_seconds(main) - 4.0) < 0.1)
    wait_until(lambda: p.timeline.duration > 7.0, 20000)
    check("新主片長 7.5 秒（4＋2＋1.5）", abs(p.media_duration() - 7.5) < 0.15, str(p.media_duration()))
    check("照素材庫的順序：4～6 秒是紅的、6～7.5 是藍的", rgb(new, 5.0)[0] > 150 and rgb(new, 5.0)[2] < 80
          and rgb(new, 6.8)[2] > 150 and rgb(new, 6.8)[0] < 80, f"{rgb(new, 5.0)} {rgb(new, 6.8)}")
    check("前面還是原本的主片（黑的）", max(rgb(new, 1.0)) < 40, str(rgb(new, 1.0)))
    check("字幕照舊", [(c["start"], c["text"]) for c in p.cues] == [(1.0, "前面"), (2.5, "後面")], str(p.cues))
    check("標記照舊", [m["t"] for m in p.markers] == [3.0] if hasattr(p, "markers") else True)
    segs = [(round(a, 2), round(b, 2)) for a, b in p.main_segments()]
    check("畫面軌：原本一段＋接上來的兩支各自一段", segs == [(0.0, 4.0), (4.0, 6.0), (6.0, 7.5)], str(segs))
    note = win.statusBar().currentMessage()
    check("狀態列寫接了幾支、新檔名、原本的沒動", "接了 2 支" in note and "main_接片1.mp4" in note
          and "原本的主片沒動" in note and note == p.last_append_note, note)
    check("「正在接片」那一行收掉了", "正在接片" not in p.track_label.text(), p.track_label.text())
    check("還是同一個專案：專案檔路徑照舊、算有變更", p.project_path == proj and p._saved_project is not None
          and p.project_state() != p._saved_project, f"{p.project_path!r} {p._saved_project is None}")
    check("沒有錯誤訊息", not errors, str(errors))

    # ----- 4. 失敗 -----
    real_render = assemble.render

    def boom(*_a, **_k):
        raise RuntimeError("ffmpeg 爆了")
    assemble.render = boom
    errors.clear()
    select(blue)
    before = p.media_path
    check("（失敗那次照樣開始）", bin_.append_selected())
    wait_until(lambda: not p.appender.busy, 20000)
    wait(100)
    check("失敗：講原因", errors and "接片失敗" in errors[-1] and "ffmpeg 爆了" in errors[-1], str(errors))
    check("失敗：主片不變、可以再接", p.media_path == before and p._pending_append is None and btn.isEnabled())
    assemble.render = real_render
    check("APPEND_TIP 是素材庫的常數", btn.toolTip() == mb.APPEND_TIP)

    win.close()
    wait(60)

    print()
    print("FAIL:", len(failures)) if failures else print("全部通過")
    sys.exit(1 if failures else 0)

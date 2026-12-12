# -*- coding: utf-8 -*-
"""
剪輯器 E-17f：剪後檢視也有文字軌（原片時間軸有「文字」列，剪後檢視原本漏了，文字卡剪完跑到哪看不到）。
1. 剪後檢視有「文字」列，排在字幕與疊加之間（跟原片時間軸同一個順序），顏色用文字軌的色票。
2. 文字跨過剪掉的地方：剪後接成一塊（跟輸出同一套）；塊上寫文字內容。
3. 點文字塊：剪後檢視選取、時間軸那邊選了那段文字（屬性面板換成文字），播放頭不動。
4. 拖文字塊：放開時換算回原片寫回 at；Ctrl+Z 復原。
5. 時間軸那邊取消：剪後檢視也取消；畫面高度放得下五列。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過剪後檢視拖曳（換算規則在 test_cut_preview.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QPoint, Qt, QTimer  # noqa: E402
    from PySide6.QtGui import QColor  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import ripple_view as rvmod  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import designtokens  # noqa: E402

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

    video = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25", "-t", "10",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", video], check=True)
    logo = os.path.join(tmp, "logo.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=64x64", "-frames:v", "1", logo],
                   check=True)

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.apply_editor_theme("dark")
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    rv = win.ripple_view
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    errors = []
    p._show_track_error = errors.append

    p.open_video(video)
    wait_until(lambda: p.timeline.duration > 9.5)
    wait(100)
    p.set_cues([{"start": 4.0, "end": 5.0, "text": "第一句"}, {"start": 6.0, "end": 7.0, "text": "第二句"}])
    p._set_manual_cuts([(2.0, 3.5), (8.0, 9.0)])  # 剪後：0-2｜3.5-8 → 2-6.5｜9-10 → 6.5-7.5
    wait(60)
    win.ripple_tool.setChecked(True)
    wait(80)
    check("開剪後檢視", win.timeline_stack.currentWidget() is rv)
    p.player.setPosition(500)
    wait_until(lambda: abs(p.player.position() - 500) < 60, 5000)

    def px(seconds):  # 剪後幾秒＝幾像素
        return seconds * rv.area().width() / rv.model["length"]

    def cue_mid(i):
        a, b, _ = rv.model["cues"][i]
        return QPoint(int(rv.x_for((a + b) / 2)), int(rv.row_rect("cues").center().y()))

    def drag(start, dx, esc=False, steps=6):
        QTest.mousePress(rv, Qt.LeftButton, Qt.NoModifier, start)
        for i in range(1, steps + 1):
            QTest.mouseMove(rv, QPoint(int(start.x() + dx * i / steps), start.y()))
            wait(10)
        if esc:
            QTest.keyClick(rv, Qt.Key_Escape)
        QTest.mouseRelease(rv, Qt.LeftButton, Qt.NoModifier, QPoint(int(start.x() + dx), start.y()))
        wait(80)

    # ----- 1 -----
    names = [r[0] for r in rvmod.ROWS]
    check("剪後檢視有「文字」列，排在字幕與疊加之間", names.index("cues") < names.index("texts") < names.index("overlays"),
          names)
    check("文字列用文字軌的色票（跟原片時間軸同一個）", dict((r[0], r[2]) for r in rvmod.ROWS)["texts"] == "track.title")
    check("文字列可以選、可以拖", "texts" in rvmod.ITEM_ROWS)
    check("畫面高度放得下五列", rv.minimumHeight() >= rvmod.RULER + sum(r[3] for r in rvmod.ROWS))

    # ----- 2 -----
    p.add_text(at=1.0, text="大標題")  # 文字 1～? 秒，中間 2～3.5 被剪掉
    p.tracks["texts"][0]["duration"] = 3.0  # 1～4：剪後接成 1～2.5
    p.refresh_tracks()
    wait(80)
    check("文字跨過剪掉的地方：剪後接成一塊（1～2.5）", [t[:2] for t in rv.model["texts"]] == [(1.0, 2.5)]
          and rv.model["texts_index"] == [0], f"{rv.model.get('texts')} {rv.model.get('texts_index')}")
    check("塊上寫文字內容", "大標題" in str(rv.model["texts"][0][2]), rv.model["texts"])
    trow = rv.row_rect("texts")

    def text_mid():
        a, b, _ = rv.model["texts"][0]
        return QPoint(int(rv.x_for((a + b) / 2)), int(trow.center().y()))

    img = rv.grab().toImage()
    color = QColor(img.pixel(text_mid().x(), int(trow.center().y()))).name()
    check("文字塊畫成文字軌的顏色", color == designtokens.TOKENS["dark"]["track.title"].lower(), color)

    # ----- 3 -----
    pos_before = p.player.position()
    QTest.mouseClick(rv, Qt.LeftButton, Qt.NoModifier, text_mid())
    wait(60)
    check("點文字：剪後檢視選了第 0 段文字", rv.selected == ("texts", 0), str(rv.selected))
    check("時間軸那邊選了那段文字", p.timeline.track_selected == ("texts", 0), str(p.timeline.track_selected))
    check("點文字不跳播放頭", abs(p.player.position() - pos_before) < 60, f"{pos_before} {p.player.position()}")

    # ----- 4 -----
    drag(text_mid(), px(0.5))
    check("往右拖剪後 0.5 秒：at 1→1.5", abs(p.tracks["texts"][0]["at"] - 1.5) < 0.05, str(p.tracks["texts"]))
    check("狀態列講移了文字", "文字" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    p.undo()
    wait(60)
    check("文字的移動也能復原", abs(p.tracks["texts"][0]["at"] - 1.0) < 1e-6, str(p.tracks["texts"]))

    # ----- 5 -----
    QTest.mouseClick(rv, Qt.LeftButton, Qt.NoModifier, text_mid())
    wait(40)
    p.timeline.select_track_item("texts", -1, seek=False)
    wait(40)
    check("時間軸取消：剪後檢視也取消", rv.selected is None, str(rv.selected))
    check("沒有錯誤", not errors, str(errors))
    win.close()

    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

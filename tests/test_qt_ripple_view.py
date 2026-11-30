# -*- coding: utf-8 -*-
"""
剪輯器 E-10g：剪後檢視（時間軸工具列〔剪後檢視〕）。規則在 test_cut_preview.py；這裡在剪輯器裡真的按：
1. 沒有剪點：按了不換、講一聲。
2. 剪了：按了時間軸換成剪後檢視；畫面三段、字幕跟著位移；播放頭照剪後的位置。
3. 點剪後檢視：跳到對應的原片秒數。
4. 開著時改剪點、改字幕：跟著重算；剪點全清掉：自動換回原片時間軸、按鈕跳起來。
5. 再按一次：回原片時間軸。深淺兩色照色票。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過剪後檢視（規則本身在 test_cut_preview.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QPoint, Qt, QTimer  # noqa: E402
    from PySide6.QtGui import QColor  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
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

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.apply_editor_theme("dark")
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    rv = win.ripple_view
    tool = win.ripple_tool
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"

    p.open_video(video)
    wait_until(lambda: p.timeline.duration > 9.5)
    wait(100)
    p.set_cues([{"start": 4.0, "end": 5.0, "text": "這一句"}])

    # ----- 1. 沒有剪點 -----
    check("〔剪後檢視〕在時間軸工具列", tool.isVisibleTo(win) and tool.isCheckable() and tool.text() == "剪後檢視")
    QTest.mouseClick(tool, Qt.LeftButton)
    wait(40)
    check("沒有剪點：按了不換、講一聲", not tool.isChecked() and win.timeline_stack.currentWidget() is not rv
          and "還沒有剪點" in win.statusBar().currentMessage(), win.statusBar().currentMessage())

    # ----- 2. 剪了 -----
    p._set_manual_cuts([(2.0, 3.5), (8.0, 9.0)])
    wait(60)
    QTest.mouseClick(tool, Qt.LeftButton)
    wait(80)
    check("剪了：換成剪後檢視", tool.isChecked() and win.timeline_stack.currentWidget() is rv and rv.isVisible())
    check("畫面三段、接在一起", [x[:2] for x in rv.model["main"]] == [(0.0, 2.0), (2.0, 6.5), (6.5, 7.5)],
          str(rv.model["main"]))
    check("字幕跟著位移（原片 4 秒 → 剪後 2.5 秒）", rv.model["cues"] == [(2.5, 3.5, "這一句")], str(rv.model["cues"]))
    check("狀態列講只能看、怎麼回去", "回原片時間軸" in win.statusBar().currentMessage())
    p.player.setPosition(5000)
    wait_until(lambda: abs(p.player.position() - 5000) < 60, 5000)
    wait(40)
    check("播放頭照剪後的位置（原片 5 秒 → 剪後 3.5 秒）", rv.after_position() == 3.5, str(rv.after_position()))
    t = {k: QColor(v) for k, v in designtokens.TOKENS["dark"].items()}
    img = rv.grab().toImage()
    row = rv.row_rect("main")
    check("畫面列照色票畫（track.video）", QColor(img.pixel(int(rv.x_for(1.0)), int(row.center().y() + 8))).name()
          == t["track.video"].name())
    seam_x = int(rv.x_for(2.0))
    check("接點畫剪點紅（track.cut）", QColor(img.pixel(seam_x, int(row.center().y()))).name() == t["track.cut"].name())

    # ----- 3. 點了跳過去 -----
    QTest.mouseClick(rv, Qt.LeftButton, Qt.NoModifier, QPoint(int(rv.x_for(3.0)), int(row.center().y())))
    wait(80)
    check("點剪後 3 秒：跳到原片 4.5 秒", abs(p.player.position() - 4500) < 60, str(p.player.position()))
    QTest.mouseClick(rv, Qt.LeftButton, Qt.NoModifier, QPoint(10, int(row.center().y())))
    wait(40)
    check("點左邊的列名：不跳", abs(p.player.position() - 4500) < 60)

    # ----- 4. 跟著重算 -----
    p.set_cues([{"start": 9.2, "end": 9.8, "text": "最後"}])
    wait(40)
    check("改字幕：跟著重算", rv.model["cues"] == [(6.7, 7.3, "最後")], str(rv.model["cues"]))
    logo = os.path.join(tmp, "logo.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=64x64", "-frames:v", "1", logo],
                   check=True)
    p._show_track_error = lambda *a: None
    p.add_track("overlays", logo, at=4.0)
    wait(40)
    check("開著時加素材：跟著重算（原片 4 秒 → 剪後 2.5 秒）", [o[:1] for o in rv.model["overlays"]] == [(2.5,)],
          str(rv.model["overlays"]))
    p.undo()
    wait(40)
    check("復原拿掉素材：跟著重算", rv.model["overlays"] == [], str(rv.model["overlays"]))
    p.seam_combo.setCurrentIndex(1)
    wait(40)
    check("接縫改轉場：剪後變短（跟輸出一樣）", rv.model["length"] < 7.5, str(rv.model["length"]))
    p.seam_combo.setCurrentIndex(0)
    wait(40)
    p._set_manual_cuts([])
    wait(60)
    check("剪點全清掉：自動換回原片時間軸、按鈕跳起來", not tool.isChecked()
          and win.timeline_stack.currentWidget() is not rv and win.timeline_stack.currentIndex() == 1)

    # ----- 5. 再按一次、淺色 -----
    p._set_manual_cuts([(2.0, 3.5)])
    wait(40)
    tool.setChecked(True)
    wait(40)
    check("再開", win.timeline_stack.currentWidget() is rv)
    win.apply_editor_theme("light")
    wait(40)
    lt = {k: QColor(v) for k, v in designtokens.TOKENS["light"].items()}
    img = rv.grab().toImage()
    row = rv.row_rect("main")
    check("換淺色：照淺色色票", QColor(img.pixel(int(rv.x_for(1.0)), int(row.center().y() + 8))).name()
          == lt["track.video"].name())
    QTest.mouseClick(tool, Qt.LeftButton)
    wait(40)
    check("再按一次：回原片時間軸", not tool.isChecked() and win.timeline_stack.currentIndex() == 1)
    win.close()

    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

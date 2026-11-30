# -*- coding: utf-8 -*-
"""
剪輯器 E-10g2：剪後檢視裡選取、拖曳改時間。座標換算在 test_cut_preview.py；這裡在剪輯器裡真的點、真的拖：
1. 點字幕塊：剪後檢視選取（白框）、時間軸那邊跟著選，播放頭不動。
2. 拖字幕：放開時剪後移了幾秒換算回原片寫回；跨過剪掉的地方照剪後算（不是直接減）；Ctrl+Z 復原。
3. 拖到一半按 Esc：不改；只動一點點（沒過門檻）：不改；拖出片尾：夾在片長內。
4. 素材被剪成兩截：點哪一截都選同一段，拖了整段一起動（可以復原）。
5. 時間軸那邊選或取消：剪後檢視跟著。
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

    # ----- 1. 點選 -----
    QTest.mouseClick(rv, Qt.LeftButton, Qt.NoModifier, cue_mid(0))
    wait(60)
    check("點字幕塊：剪後檢視選了第 0 句", rv.selected == ("cues", 0), str(rv.selected))
    check("時間軸那邊跟著選", p.timeline.selected == 0, str(p.timeline.selected))
    check("點選不跳播放頭", abs(p.player.position() - 500) < 60, str(p.player.position()))
    t = {k: QColor(v) for k, v in designtokens.TOKENS["dark"].items()}
    img = rv.grab().toImage()
    a, b, _ = rv.model["cues"][0]
    row = rv.row_rect("cues")
    check("選取的那塊畫白框（text.primary）",
          QColor(img.pixel(int(rv.x_for((a + b) / 2)), int(row.top() + 3))).name()
          == t["text.primary"].name())

    # ----- 2. 拖字幕 -----
    drag(cue_mid(0), px(1.0))
    check("往右拖剪後 1 秒：原片也 +1 秒（4→5）", abs(p.cues[0]["start"] - 5.0) < 0.05
          and abs(p.cues[0]["end"] - 6.0) < 0.05, str(p.cues[0]))
    check("長度不變", abs((p.cues[0]["end"] - p.cues[0]["start"]) - 1.0) < 1e-6)
    check("剪後檢視跟著重算、還選著", abs(rv.model["cues"][0][0] - 3.5) < 0.05 and rv.selected == ("cues", 0),
          f"{rv.model['cues']} {rv.selected}")
    msg = win.statusBar().currentMessage()
    check("狀態列講往後移了幾秒", "往後移了" in msg and "Ctrl+Z" in msg, msg)
    p.undo()
    wait(60)
    check("Ctrl+Z 復原：回到 4 秒", abs(p.cues[0]["start"] - 4.0) < 1e-6, str(p.cues[0]))
    # 第二句在原片 6 秒＝剪後 4.5 秒；往左拖剪後 3 秒＝剪後 1.5 秒＝原片 1.5 秒（跨過剪掉的 1.5 秒）
    drag(cue_mid(1), -px(3.0))
    check("跨過剪掉的地方：照剪後換算（6→1.5，不是 6→3）", abs(p.cues[1]["start"] - 1.5) < 0.05, str(p.cues[1]))
    msg = win.statusBar().currentMessage()
    check("狀態列講往前移了", "往前移了" in msg, msg)
    p.undo()
    wait(60)
    check("復原", abs(p.cues[1]["start"] - 6.0) < 1e-6, str(p.cues[1]))

    # ----- 3. Esc、門檻、夾住 -----
    before = copy.deepcopy(p.cues)
    drag(cue_mid(0), px(1.0), esc=True)
    check("拖到一半按 Esc：不改", p.cues == before and rv.drag_dx == 0, str(p.cues))
    drag(cue_mid(0), rvmod.DRAG_PX - 1, steps=2)
    check("只動一點點（沒過門檻）：不改", p.cues == before, str(p.cues))
    drag(cue_mid(1), px(10.0))
    check("拖出片尾：夾在片長內（結束 = 片長）", abs(p.cues[1]["end"] - p.media_duration()) < 0.05
          and abs(p.cues[1]["end"] - p.cues[1]["start"] - 1.0) < 1e-6, f"{p.cues[1]} {p.media_duration()}")
    p.undo()
    wait(60)

    # ----- 4. 素材 -----
    p.add_track("overlays", logo, at=1.0)  # 圖片疊加 1～4 秒，中間 2～3.5 被剪掉：剪後接成 1～2.5
    wait(80)
    check("疊加跨過剪掉的地方：剪後接成一塊（1～2.5）", [o[:2] for o in rv.model["overlays"]] == [(1.0, 2.5)]
          and rv.model["overlays_index"] == [0], f"{rv.model['overlays']} {rv.model['overlays_index']}")
    orow = rv.row_rect("overlays")

    def overlay_mid(i):
        a, b, _ = rv.model["overlays"][i]
        return QPoint(int(rv.x_for((a + b) / 2)), int(orow.center().y()))

    pos_before = p.player.position()
    QTest.mouseClick(rv, Qt.LeftButton, Qt.NoModifier, overlay_mid(0))
    wait(60)
    check("點疊加：選的是第 0 段", rv.selected == ("overlays", 0), str(rv.selected))
    check("點素材不跳播放頭", abs(p.player.position() - pos_before) < 60, f"{pos_before} {p.player.position()}")
    check("時間軸那邊選了那段素材", p.timeline.track_selected == ("overlays", 0), str(p.timeline.track_selected))
    drag(overlay_mid(0), px(0.5))
    check("往右拖：at 1→1.5", abs(p.tracks["overlays"][0]["at"] - 1.5) < 0.05, str(p.tracks["overlays"]))
    p.undo()
    wait(60)
    check("素材的移動也能復原", abs(p.tracks["overlays"][0]["at"] - 1.0) < 1e-6, str(p.tracks["overlays"]))
    # 把最前面那段（0～2）搬到最後：疊加被拆成兩截（3.5～4 → 剪後 0～0.5；1～2 → 剪後 6.5～7.5）
    check("重排片段", p.move_segment(0, 2))
    wait(80)
    check("重排後疊加是兩截、同一段", len(rv.model["overlays"]) == 2 and rv.model["overlays_index"] == [0, 0],
          f"{rv.model['overlays']} {rv.model['overlays_index']}")
    second = overlay_mid(1)
    QTest.mouseClick(rv, Qt.LeftButton, Qt.NoModifier, second)
    wait(60)
    check("點後面那截：也是第 0 段", rv.selected == ("overlays", 0), str(rv.selected))
    img = rv.grab().toImage()
    check("兩截都畫選取框", all(QColor(img.pixel(overlay_mid(i).x(), int(orow.top() + 3))).name()
                              == t["text.primary"].name() for i in (0, 1)))
    drag(second, px(0.5))
    check("拖後面那截：整段一起往後（at 1→1.5）", abs(p.tracks["overlays"][0]["at"] - 1.5) < 0.05,
          str(p.tracks["overlays"]))
    check("沒有錯誤", not errors, str(errors))
    p.undo()
    wait(60)
    p.reset_order()
    wait(80)

    # ----- 5. 時間軸那邊選 → 剪後檢視跟著 -----
    p.timeline.select_cue(0, seek=False)
    wait(20)
    p.timeline.select_cue(1, seek=False)
    wait(40)
    check("時間軸選第二句：剪後檢視跟著", rv.selected == ("cues", 1), str(rv.selected))
    p.timeline.select_cue(-1, seek=False)
    wait(40)
    check("時間軸取消：剪後檢視也取消", rv.selected is None, str(rv.selected))
    QTest.mouseClick(rv, Qt.LeftButton, Qt.NoModifier, cue_mid(0))
    wait(40)
    check("再點字幕選起來", rv.selected == ("cues", 0), str(rv.selected))
    QTest.mouseClick(rv, Qt.LeftButton, Qt.NoModifier, QPoint(int(rv.x_for(1.0)), int(rv.row_rect("main").center().y())))
    wait(60)
    check("點畫面列：照舊跳過去（剪後 1 秒＝原片 1 秒）", abs(p.player.position() - 1000) < 60, str(p.player.position()))
    check("點畫面列不選東西", rv.selected is None, str(rv.selected))
    check("提示講可以拖", "拖" in win.ripple_tool.toolTip() and "拖" in rv.toolTip())
    win.close()

    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

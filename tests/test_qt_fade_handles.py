# -*- coding: utf-8 -*-
"""
剪輯器 E-12e：在時間軸上拖淡入淡出把手（照剪映／Premiere）。

1. 沒選取：塊上沒有把手、按上緣不會拖淡入淡出（照舊是選取／拖方塊）。
2. 選取後：左上、右上角各一個小圓把手（沒淡時就在角上）；滑過去游標變左右箭頭；提示講怎麼用。
3. 真的用滑鼠拖淡入把手往右 1.5 秒：拖的時候狀態列寫秒數、塊上的斜角跟著變；放開寫回 fade_in（四捨五入到 0.1）、
   屬性面板的淡入框跟著變、一筆復原（Ctrl+Z 回到沒淡）。
4. 淡出把手往左拖＝變長；拖回角上＝拿掉。
5. 拖到一半按 Esc：放回原本的、什麼都不送出、狀態列清掉。
6. 上緣以下照舊是修頭尾（把手不搶邊）。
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
    from PySide6.QtCore import QEventLoop, QPoint, QPointF, Qt, QTimer  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import player as player_mod  # noqa: E402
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

    def wait_until(cond, timeout_ms=30000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    main = os.path.join(tmp, "主片.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x0000ff:s=320x180:r=25:d=6",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-c:v", "libx264", "-preset",
                    "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", main], check=True)
    red = os.path.join(tmp, "紅.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=320x180", "-frames:v", "1",
                    red], check=True)
    music = os.path.join(tmp, "歌.m4a")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=660:duration=2", music],
                   check=True)

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p._show_project_message = lambda *a: None
    errors = []
    p._show_track_error = errors.append
    fin, fout, tv = p.fade_in_spin, p.fade_out_spin, p.timeline

    p.open_video(main)
    check("（準備）影片有畫面", wait_until(lambda: not p.video_item.nativeSize().isEmpty()))
    wait_until(lambda: p.media_duration() > 5.5)
    check("（準備）加入紅色圖片（蓋滿）與一段音樂", p.add_track("overlays", red, at=1.0)
          and p.add_track("music", music, at=0.0) and not errors, str(errors))
    p.player.setPosition(1000)
    wait(50)

    p.tracks["overlays"][0]["duration"] = 5.0
    p.refresh_tracks()
    wait(30)
    tv.select_track_item("", -1, seek=False)
    wait(20)

    def block():
        return tv.track_items["overlays"][0]

    def knobs():
        return {c.data(0) for c in block().childItems() if str(c.data(0)).startswith("knob_")}

    def view_point(scene_x, dy=2):
        """場景 x、疊加列上緣往下 dy 的視窗座標。"""
        pt = tv.mapFromScene(QPointF(scene_x, tv.row_y["overlays"] + 2 + dy))
        return QPoint(pt.x(), pt.y())

    def drag(start, end, release=True, steps=6):
        vp = tv.viewport()
        QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, start)
        for k in range(1, steps + 1):
            x = start.x() + (end.x() - start.x()) * k // steps
            QTest.mouseMove(vp, QPoint(x, end.y()))
            wait(10)
        if release:
            QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, end)
        wait(30)

    pps = tv.px_per_sec
    x0 = 1.0 * pps  # 塊的開頭（場景 x）
    x1 = 6.0 * pps  # 塊的結尾

    # ----- 1 -----
    check("沒選取：沒有把手", knobs() == set())
    check("沒選取：上緣不算把手", tv.fade_handle_at(view_point(x0 + 1)) is None)

    # ----- 2 -----
    tv.select_track_item("overlays", 0, seek=False)
    wait(30)
    check("選取後：兩個把手", knobs() == {"knob_fade_in", "knob_fade_out"}, knobs())
    check("把手在角上（沒淡）", tv.fade_handle_at(view_point(x0 + 1)) == (0, "fade_in")
          and tv.fade_handle_at(view_point(x1 - 1)) == (0, "fade_out"))
    QTest.mouseMove(tv.viewport(), view_point(x0 + 1))
    wait(20)
    check("滑過去：左右箭頭", tv.viewport().cursor().shape() == Qt.SizeHorCursor)
    check("提示講怎麼拖", "小圓點改頭尾的淡化秒數" in block().toolTip(), block().toolTip())

    # ----- 3 -----
    hints = []
    tv.fadeDragHint.connect(hints.append)
    depth = len(p.history._done)
    drag(view_point(x0 + 1), view_point(x0 + 1 + 1.5 * pps), release=False)
    check("拖的時候：狀態列寫秒數", hints and hints[-1].startswith("淡入 1.5 秒")
          and "淡入 1.5 秒" in win.statusBar().currentMessage(), (hints[-1:], win.statusBar().currentMessage()))
    check("拖的時候：斜角跟著變", block().data(0) == ("fade_in",), block().data(0))
    QTest.mouseRelease(tv.viewport(), Qt.LeftButton, Qt.NoModifier, view_point(x0 + 1 + 1.5 * pps))
    wait(40)
    check("放開：寫回 fade_in 1.5", p.tracks["overlays"][0].get("fade_in") == 1.5, p.tracks["overlays"][0])
    check("放開：狀態列清掉", hints[-1] == "" and win.statusBar().currentMessage() == "", hints[-1:])
    check("屬性面板的淡入框跟著變", fin.value() == 1.5, fin.value())
    check("記一筆復原", len(p.history._done) == depth + 1, (len(p.history._done), depth))
    p.undo()
    wait(30)
    check("Ctrl+Z：回到沒淡", "fade_in" not in p.tracks["overlays"][0], p.tracks["overlays"][0])
    p.redo()
    wait(30)
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)
    check("把手跟著到斜角的頂點", tv.fade_handle_at(view_point(x0 + 1.5 * pps)) == (0, "fade_in"))

    # ----- 4 -----
    drag(view_point(x1 - 1), view_point(x1 - 1 - 2.0 * pps))
    check("淡出把手往左拖 2 秒＝淡出 2.0", p.tracks["overlays"][0].get("fade_out") == 2.0, p.tracks["overlays"][0])
    drag(view_point(x1 - 2.0 * pps), view_point(x1 + 3 * pps))
    check("拖回角上（再往右也一樣）：拿掉 fade_out", "fade_out" not in p.tracks["overlays"][0], p.tracks["overlays"][0])

    # ----- 5 -----
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)
    before = dict(p.tracks["overlays"][0])
    depth = len(p.history._done)
    drag(view_point(x0 + 1.5 * pps), view_point(x0 + 3.0 * pps), release=False)
    check("（準備）拖到一半：時間軸上的變了（還沒寫回）", tv.tracks["overlays"][0].get("fade_in") == 3.0
          and p.tracks["overlays"][0].get("fade_in") == 1.5, (tv.tracks["overlays"][0], p.tracks["overlays"][0]))
    QTest.keyClick(tv, Qt.Key_Escape)
    wait(20)
    QTest.mouseRelease(tv.viewport(), Qt.LeftButton, Qt.NoModifier, view_point(x0 + 3.0 * pps))
    wait(30)
    check("Esc：放回原本的、不記復原", p.tracks["overlays"][0] == before and tv.tracks["overlays"][0] == before
          and len(p.history._done) == depth,
          (p.tracks["overlays"][0], before))
    check("Esc：狀態列清掉", hints[-1] == "")

    # ----- 6 -----
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)
    low = tv.row_h["overlays"] - 6
    check("上緣以下：不算把手", tv.fade_handle_at(view_point(x1 - 1, dy=low)) is None)
    drag(view_point(x1 - 1, dy=low), view_point(x1 - 1 - 1.0 * pps, dy=low))
    item = p.tracks["overlays"][0]
    start, end = assemble.item_span("overlays", item, p.media_duration())
    check("上緣以下照舊是修尾巴（短了 1 秒、淡入沒變）", abs(end - 5.0) < 0.06 and item.get("fade_in") == 1.5,
          (start, end, item))

    win.close()
    wait(50)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

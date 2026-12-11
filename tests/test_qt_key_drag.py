# -*- coding: utf-8 -*-
"""
剪輯器 E-13g5：時間軸上拖關鍵影格的小菱形（照 Premiere 的效果控制、剪映的關鍵影格）。

1. 沒選取：菱形抓不到（照舊是選取／拖方塊）；選取後游標在菱形上變左右箭頭。
2. 真的用滑鼠拖疊加的菱形往右 1 秒：拖的時候狀態列寫秒數、菱形跟著動；放開寫回（同一時間的位置與不透明度
   一起拖）、一筆復原（Ctrl+Z 回到原本的時間）。
3. 拖到一半按 Esc：放回原本的、什麼都不送出、狀態列清掉。
4. 拖過頭：夾在這一段的長度裡；撞到別的菱形：蓋掉那一個。
5. 音樂的音量菱形也能拖；鎖住的軌拖不動。
6. 主片縮放的菱形（E-13g6）：拖的時候狀態列寫秒數、放開才改主片的關鍵影格（值不變、預覽照新的時間）；Esc 放棄；
   撞到別的蓋掉；輸出中拖了不改、菱形回原位。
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
    ov = p.tracks["overlays"][0]
    ov["keys"] = {"x": [{"t": 1.0, "v": 0.1, "ease": "linear"}, {"t": 3.0, "v": 0.5, "ease": "linear"}],
                  "opacity": [{"t": 1.0, "v": 0.5, "ease": "linear"}]}
    p.refresh_tracks()
    wait(30)

    def key_point(kind, index, t):
        start, _end = tv.track_span(kind, index)
        r = tl.KEY_MARK_PX / 2.0
        y = tv.row_y[kind] + tv.row_h[kind] - 2 - r - 2
        pt = tv.mapFromScene(QPointF((start + t) * pps, y))
        return QPoint(pt.x(), pt.y())

    def times(kind="overlays", index=0):
        return assemble.key_times(kind, p.tracks[kind][index])

    hints = []
    tv.fadeDragHint.connect(hints.append)

    # ----- 1 -----
    tv.select_track_item("", -1, seek=False)
    wait(20)
    check("沒選取：菱形抓不到", tv.key_handle_at(key_point("overlays", 0, 1.0)) is None)
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)
    check("選取後：抓得到 1 秒那個", tv.key_handle_at(key_point("overlays", 0, 1.0)) == (0, 1.0))
    check("塊的上緣不算菱形", tv.key_handle_at(QPoint(key_point("overlays", 0, 1.0).x(),
                                                    tv.mapFromScene(QPointF(0, tv.row_y["overlays"] + 4)).y())) is None)
    QTest.mouseMove(tv.viewport(), key_point("overlays", 0, 3.0))
    wait(20)
    check("提示講可以拖菱形", "拖下緣的小菱形改關鍵影格的時間" in tv.track_items["overlays"][0].toolTip())
    check("滑過去游標變左右箭頭", tv.viewport().cursor().shape() == Qt.SizeHorCursor)

    # ----- 2 -----
    start = key_point("overlays", 0, 1.0)
    end = key_point("overlays", 0, 2.0)
    drag(start, end, release=False)
    check("拖的時候狀態列寫秒數", hints and hints[-1].startswith("關鍵影格 2.00 秒"), str(hints[-1:]))
    moving = assemble.key_times("overlays", tv.tracks["overlays"][0])
    check("拖的時候菱形跟著動（播放器那邊還沒改）", abs(moving[0] - 2.0) < 0.05 and times() == [1.0, 3.0], str(moving))
    QTest.mouseRelease(tv.viewport(), Qt.LeftButton, Qt.NoModifier, end)
    wait(30)
    keys = p.tracks["overlays"][0]["keys"]
    check("放開寫回：位置與不透明度一起拖", abs(keys["x"][0]["t"] - 2.0) < 0.05 and abs(keys["opacity"][0]["t"] - 2.0) < 0.05
          and keys["x"][1]["t"] == 3.0, str(keys))
    check("放開狀態列清掉", hints[-1] == "")
    p.undo()
    check("Ctrl+Z 回到原本的時間", times() == [1.0, 3.0], str(times()))

    # ----- 3 -----
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)
    hints.clear()
    mark = p.history.mark()
    drag(key_point("overlays", 0, 3.0), key_point("overlays", 0, 4.0), release=False)
    QTest.keyClick(tv, Qt.Key_Escape)
    wait(20)
    QTest.mouseRelease(tv.viewport(), Qt.LeftButton, Qt.NoModifier, key_point("overlays", 0, 4.0))
    wait(20)
    check("Esc：放回原本的、狀態列清掉", times() == [1.0, 3.0] and hints[-1] == "", str((times(), hints[-1:])))
    check("Esc：沒記復原", p.history.mark() == mark)

    # ----- 4 -----
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)
    length = tv.track_span("overlays", 0)[1] - tv.track_span("overlays", 0)[0]
    drag(key_point("overlays", 0, 3.0), key_point("overlays", 0, length + 3.0), release=False)
    check("拖過頭：狀態列寫夾住的秒數", hints and hints[-1].startswith(f"關鍵影格 {length:.2f} 秒"), str(hints[-1:]))
    QTest.mouseRelease(tv.viewport(), Qt.LeftButton, Qt.NoModifier, key_point("overlays", 0, length + 3.0))
    wait(30)
    check("拖過頭：夾在這一段的長度", abs(times()[-1] - length) < 0.01, str((times(), length)))
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)
    drag(key_point("overlays", 0, 1.0), key_point("overlays", 0, length))
    check("撞到別的：蓋掉那一個", len(p.tracks["overlays"][0]["keys"]["x"]) == 1, str(p.tracks["overlays"][0]["keys"]))

    # ----- 5 -----
    p.tracks["music"][0]["keys"] = {"volume": [{"t": 0.5, "v": 0.2, "ease": "linear"},
                                               {"t": 1.5, "v": 0.8, "ease": "linear"}]}
    p.refresh_tracks()
    tv.select_track_item("music", 0, seek=False)
    wait(20)
    drag(key_point("music", 0, 0.5), key_point("music", 0, 1.0))
    check("音樂的音量菱形也能拖", abs(times("music")[0] - 1.0) < 0.05, str(times("music")))
    p.toggle_lock("music")
    tv.select_track_item("music", 0, seek=False)
    wait(20)
    before = times("music")
    check("鎖住的軌：抓不到", tv.key_handle_at(key_point("music", 0, 1.5)) is None)
    drag(key_point("music", 0, 1.5), key_point("music", 0, 0.2))
    check("鎖住的軌：拖不動", times("music") == before, str(times("music")))
    p.toggle_lock("music")

    # ----- 6 -----
    p.set_main_keys({"zoom": [{"t": 1.0, "v": 1.0, "ease": "linear"}, {"t": 4.0, "v": 2.0, "ease": "linear"}]})
    wait(30)

    def main_point(t):
        pt = tv.mapFromScene(QPointF(t * pps, tv._main_key_y))
        return QPoint(pt.x(), pt.y())

    def zoom_times():
        return [k["t"] for k in p.main_keys.get("zoom", [])]

    check("主片菱形抓得到", tv.main_key_at(main_point(4.0)) == 4.0 and tv.main_key_at(main_point(2.5)) is None)
    check("主片那一列的上面抓不到", tv.main_key_at(main_point(4.0) - QPoint(0, 20)) is None)
    QTest.mouseMove(tv.viewport(), main_point(1.0))
    wait(20)
    check("滑過主片菱形游標變左右箭頭", tv.viewport().cursor().shape() == Qt.SizeHorCursor)
    hints.clear()
    drag(main_point(4.0), main_point(3.0), release=False)
    check("拖的時候：狀態列寫秒數、菱形跟著動、主片還沒改", hints and hints[-1].startswith("縮放關鍵影格 3.00 秒")
          and any(abs(x - 3.0 * pps) < 2 for x in tv.main_key_marks()) and zoom_times() == [1.0, 4.0],
          str((hints[-1:], tv.main_key_marks())))
    QTest.mouseRelease(tv.viewport(), Qt.LeftButton, Qt.NoModifier, main_point(3.0))
    wait(30)
    check("放開：改主片的關鍵影格、值不變", [(k["t"], k["v"]) for k in p.main_keys["zoom"]] == [(1.0, 1.0), (3.0, 2.0)]
          and hints[-1] == "", str(p.main_keys))
    check("預覽照新的時間（3 秒放大 2 倍）", abs(p.main_zoom_now(3.0) - 2.0) < 1e-6)
    drag(main_point(3.0), main_point(4.5), release=False)
    QTest.keyClick(tv, Qt.Key_Escape)
    wait(20)
    QTest.mouseRelease(tv.viewport(), Qt.LeftButton, Qt.NoModifier, main_point(4.5))
    wait(20)
    check("Esc：主片不改、菱形回原位", zoom_times() == [1.0, 3.0]
          and any(abs(x - 3.0 * pps) < 2 for x in tv.main_key_marks()), str(tv.main_key_marks()))
    drag(main_point(1.0), main_point(3.0))
    check("撞到別的：蓋掉那一個", [(k["t"], k["v"]) for k in p.main_keys["zoom"]] == [(3.0, 1.0)], str(p.main_keys))
    p.set_main_keys({"zoom": [{"t": 1.0, "v": 1.0, "ease": "linear"}, {"t": 4.0, "v": 2.0, "ease": "linear"}]})
    p.track_exporter.busy = True
    drag(main_point(4.0), main_point(2.0))
    check("輸出中：拖了不改、菱形回原位", zoom_times() == [1.0, 4.0]
          and any(abs(x - 4.0 * pps) < 2 for x in tv.main_key_marks()), str(tv.main_key_marks()))
    p.track_exporter.busy = False

    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("拖關鍵影格小菱形（E-13g5）測試全數通過。")

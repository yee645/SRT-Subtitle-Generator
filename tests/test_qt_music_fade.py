# -*- coding: utf-8 -*-
"""
剪輯器 E-12f：音樂段的淡入淡出（屬性面板的框、時間軸上的斜角與把手）。

1. 選了音樂：屬性面板有音樂自己的「淡入」「淡出」秒數框（0～MAX_FADE、提示講聲音），在屬性面板裡、整顆看得到；
   選疊加時藏起來（疊加有自己的一組）；選音樂時疊加那一組藏起來。
2. 調框：寫進這段音樂的 fade_in／fade_out；按住上下鍵一連串只記一筆復原；調回 0 拿掉這個鍵。
3. 時間軸：音樂塊頭尾畫斜角、標籤與提示寫淡入淡出；沒淡的沒有斜角。
4. 選取後有兩個把手；真的用滑鼠拖淡出把手往左 1 秒：拖的時候狀態列寫秒數，放開寫回、框跟著變、一筆復原；Esc 放回。
5. 存專案再開：淡入淡出還在。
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
    from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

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
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x0000ff:s=320x180:r=25:d=8",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=8", "-c:v", "libx264", "-preset",
                    "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", main], check=True)
    red = os.path.join(tmp, "紅.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=320x180", "-frames:v", "1",
                    red], check=True)
    music = os.path.join(tmp, "歌.m4a")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=660:duration=5", music],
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
    tv = p.timeline
    min_, mout = p.music_fade_in_spin, p.music_fade_out_spin

    p.open_video(main)
    check("（準備）影片有畫面", wait_until(lambda: not p.video_item.nativeSize().isEmpty()))
    wait_until(lambda: p.media_duration() > 7.5)
    check("（準備）加入一段 5 秒音樂（1 秒開始）與一張圖", p.add_track("music", music, at=1.0)
          and p.add_track("overlays", red, at=0.0) and not errors, str(errors))
    wait(30)

    # ----- 1 -----
    tv.select_track_item("music", 0, seek=False)
    wait(30)
    check("選了音樂：有音樂的淡入、淡出框，在屬性面板裡", min_.isVisible() and mout.isVisible()
          and win.inspector_panel.isAncestorOf(min_) and win.inspector_panel.isAncestorOf(mout))
    check("選了音樂：疊加那一組藏起來", not p.fade_in_spin.isVisible() and not p.fade_out_spin.isVisible())
    check("範圍 0～MAX_FADE 秒、提示講聲音", min_.minimum() == 0 and min_.maximum() == assemble.MAX_FADE
          and min_.toolTip() == player_mod.MUSIC_FADE_TIPS["fade_in"] and "大聲" in min_.toolTip()
          and "小聲" in mout.toolTip())
    check("沒調過：顯示 0", min_.value() == 0 and mout.value() == 0)
    view = next(a for a in win.inspector_panel.findChildren(QScrollArea) if a.isAncestorOf(min_))
    edges = [w.mapTo(view.viewport(), QPoint(w.width(), 0)).x() for w in (min_, mout, p.volume_spin)]
    check("音量、淡入、淡出整顆在屬性面板裡（沒有被擠出去）", max(edges) <= view.viewport().width()
          and not view.horizontalScrollBar().isVisible(), (edges, view.viewport().width()))
    tops = [w.mapTo(view.viewport(), QPoint(0, 0)).y() for w in (p.volume_spin, min_, mout, p.loop_box)]
    check("順序：音量、淡入、淡出、循環", tops == sorted(tops), tops)
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)
    check("選疊加：音樂那一組藏起來", not min_.isVisible() and not mout.isVisible() and p.fade_in_spin.isVisible())

    # ----- 2 -----
    tv.select_track_item("music", 0, seek=False)
    wait(20)
    depth = len(p.history._done)
    min_.setFocus()
    for _ in range(5):
        QTest.keyClick(min_, Qt.Key_Up)
    mout.setFocus()  # 離開＝editingFinished
    wait(20)
    check("按上鍵 5 下：淡入 0.5 秒寫進這段音樂", p.tracks["music"][0].get("fade_in") == 0.5, p.tracks["music"][0])
    check("一連串只記一筆復原", len(p.history._done) == depth + 1, (len(p.history._done), depth))
    check("疊加沒被改到", "fade_in" not in p.tracks["overlays"][0], p.tracks["overlays"][0])
    min_.setValue(0)
    check("調回 0：拿掉這個鍵", "fade_in" not in p.tracks["music"][0], p.tracks["music"][0])
    p.undo()
    wait(20)
    check("Ctrl+Z：回到 0.5、框跟著變", p.tracks["music"][0].get("fade_in") == 0.5 and min_.value() == 0.5,
          (p.tracks["music"][0], min_.value()))

    # ----- 3 -----
    def block():
        return tv.track_items["music"][0]

    def label_text():
        texts = [c.text() for c in block().childItems() if hasattr(c, "text")]
        return texts[0] if texts else ""

    check("時間軸：淡入有斜角", block().data(0) == ("fade_in",), block().data(0))
    check("標籤與提示寫淡入", "淡入 0.5 秒" in label_text() and "淡入 0.5 秒" in block().toolTip(),
          (label_text(), block().toolTip()))
    check("提示講怎麼拖", "小圓點改頭尾的淡化秒數" in block().toolTip())

    # ----- 4 -----
    def knobs():
        return {c.data(0) for c in block().childItems() if str(c.data(0)).startswith("knob_")}

    check("選取後：兩個把手", knobs() == {"knob_fade_in", "knob_fade_out"}, knobs())
    tv.select_track_item("overlays", 0, seek=False)
    wait(20)
    check("改選疊加：音樂塊沒有把手", knobs() == set(), knobs())
    tv.select_track_item("music", 0, seek=False)
    wait(20)

    pps = tv.px_per_sec
    x1 = 6.0 * pps  # 音樂塊的結尾（1 秒開始、5 秒長）

    def view_point(scene_x, dy=2):
        pt = tv.mapFromScene(QPointF(scene_x, tv.row_y["music"] + 2 + dy))
        return QPoint(pt.x(), pt.y())

    check("上緣抓得到淡出把手（音樂列）", tv.fade_handle_at(view_point(x1 - 1)) == (0, "fade_out"))
    check("上緣以下：不算把手", tv.fade_handle_at(view_point(x1 - 1, dy=tv.row_h["music"] - 6)) is None)
    hints = []
    tv.fadeDragHint.connect(hints.append)
    depth = len(p.history._done)
    vp = tv.viewport()
    start, end = view_point(x1 - 1), view_point(x1 - 1 - 1.0 * pps)
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, start)
    for k in range(1, 7):
        QTest.mouseMove(vp, QPoint(start.x() + (end.x() - start.x()) * k // 6, end.y()))
        wait(10)
    check("拖的時候：狀態列寫淡出秒數、時間軸的音樂塊變了（還沒寫回）",
          hints and hints[-1].startswith("淡出 1.0 秒") and tv.tracks["music"][0].get("fade_out") == 1.0
          and "fade_out" not in p.tracks["music"][0], (hints[-1:], tv.tracks["music"][0]))
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, end)
    wait(40)
    check("放開：寫回 fade_out 1.0、框跟著變", p.tracks["music"][0].get("fade_out") == 1.0 and mout.value() == 1.0,
          (p.tracks["music"][0], mout.value()))
    check("放開：記一筆復原、狀態列清掉", len(p.history._done) == depth + 1 and hints[-1] == "")
    check("其他欄位沒被改到", p.tracks["music"][0].get("fade_in") == 0.5 and p.tracks["music"][0]["at"] == 1.0,
          p.tracks["music"][0])
    tv.select_track_item("music", 0, seek=False)
    wait(20)
    before = dict(p.tracks["music"][0])
    start = view_point(x1 - 1.0 * pps)
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, start)
    QTest.mouseMove(vp, QPoint(start.x() - int(1.0 * pps), start.y()))
    wait(20)
    QTest.keyClick(tv, Qt.Key_Escape)
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, QPoint(start.x() - int(1.0 * pps), start.y()))
    wait(30)
    check("Esc：放回原本的", p.tracks["music"][0] == before and tv.tracks["music"][0] == before,
          (p.tracks["music"][0], before))

    # ----- 5 -----
    path = os.path.join(tmp, "專案.srtproj")
    check("（準備）存專案", p.save_project(path))
    path = p.project_path
    p.tracks["music"][0] = {k: v for k, v in p.tracks["music"][0].items() if not k.startswith("fade")}
    check("（準備）開回專案", p.open_project(path) is not False)
    wait_until(lambda: p.tracks["music"], 10000)
    m = p.tracks["music"][0] if p.tracks["music"] else {}
    check("存了再開：淡入淡出還在", (m.get("fade_in"), m.get("fade_out")) == (0.5, 1.0), m)

    win.close()
    wait(50)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

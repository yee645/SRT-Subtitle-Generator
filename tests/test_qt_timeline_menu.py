# -*- coding: utf-8 -*-
"""
剪輯器 E-12o：時間軸右鍵選單（剪映、Premiere 在塊上按右鍵都有）。

1. 在疊加素材上按右鍵：先選那一段（播放頭不動）、跳選單：分割、刪除，加上疊加這一列的鎖住、隱藏；
   項目接現有的動作：按〔刪除〕刪掉、Ctrl+Z 拿回來；按〔分割〕在播放頭切成兩段。
2. 字幕上按右鍵：選那一句、分割與刪除對到字幕（選著的素材不會被刪）；字幕列沒有鎖定與隱藏。
3. 畫面軌的主片上按右鍵：選那一段，〔分割〕切主片。
4. 音樂列：鎖住、靜音；按〔鎖住音樂軌〕真的鎖住，再按右鍵：分割、刪除停用並寫原因，鎖頭那項變〔解鎖〕；
   〔靜音音樂軌〕真的關掉那一軌，再按右鍵變〔打開音樂軌〕。
5. 空白處：字幕列的空白沒有選單、選取不動；疊加列的空白只有鎖定與隱藏。
6. 沒有片子、拖到一半：不跳選單。
7. 兩套主題：選單的圖示跟著主題的字色。FEATURE_MAP 有這一項。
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
    from PySide6.QtCore import QEventLoop, QPoint, QPointF, QTimer, Qt  # noqa: E402
    from PySide6.QtGui import QContextMenuEvent  # noqa: E402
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

    def wait_until(cond, timeout_ms=30000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    def make_video(name):
        path = os.path.join(tmp, name)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x0000ff:s=320x180:r=25:d=6",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-c:v", "libx264", "-preset",
                        "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path], check=True)
        return path

    main = make_video("主片.mp4")
    red = os.path.join(tmp, "紅.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=320x180", "-frames:v", "1",
                    red], check=True)
    music = os.path.join(tmp, "歌.m4a")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=660:duration=3", music],
                   check=True)

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    win.apply_editor_theme("dark")
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p._show_project_message = lambda *a: None
    errors = []
    p._show_track_error = errors.append
    tv = p.timeline
    shown = []  # 跳出的選單：(項目文字, 能不能按, QAction)

    def fake_exec(menu, global_pos):
        shown.append([(a.text(), a.isEnabled(), a) for a in menu.actions() if not a.isSeparator()])
        pending = getattr(fake_exec, "choose", None)
        fake_exec.choose = None
        if pending:
            for a in menu.actions():
                if a.text().startswith(pending):
                    a.trigger()
                    break
            else:
                failures.append(f"選單裡沒有「{pending}」")
    fake_exec.choose = None
    win._exec_menu = fake_exec

    # 6. 沒有片子：不跳
    pt0 = tv.mapFromScene(QPointF(10, tv.row_y["overlays"] + 5))  # 疊加列：有片子時空白處也有選單
    QApplication.sendEvent(tv.viewport(), QContextMenuEvent(QContextMenuEvent.Mouse, pt0, tv.viewport().mapToGlobal(pt0)))
    check("沒有片子：按右鍵不跳選單（疊加列也不跳）", not shown)

    p.open_video(main)
    check("（準備）影片有畫面", wait_until(lambda: not p.video_item.nativeSize().isEmpty()))
    wait_until(lambda: p.media_duration() > 5.5)
    check("（準備）加入圖片與一段音樂", p.add_track("overlays", red, at=1.0)
          and p.add_track("music", music, at=0.0) and not errors, str(errors))
    p.tracks["overlays"][0]["duration"] = 3.0
    p.refresh_tracks()
    p.set_cues([{"start": 0.5, "end": 2.0, "text": "第一句"}, {"start": 3.0, "end": 5.0, "text": "第二句"}])
    tv.select_track_item("", -1, seek=False)
    tv.select_cue(-1, seek=False)
    wait(50)
    pps = tv.px_per_sec

    def seek(seconds):
        p.player.setPosition(int(seconds * 1000))
        wait_until(lambda: abs(p.player.position() - seconds * 1000) < 50, 5000)
        tv.set_position(int(seconds * 1000), follow=False)
        wait(30)

    def right_click(row, seconds, choose=None):
        """真的送右鍵事件給時間軸（跟按滑鼠右鍵一樣走 contextMenuEvent）。回傳跳出的選單（沒跳是 None）。"""
        fake_exec.choose = choose
        before = len(shown)
        pt = tv.mapFromScene(QPointF(seconds * pps, tv.row_y[row] + tv.row_h[row] / 2))
        vp = tv.viewport()
        QApplication.sendEvent(vp, QContextMenuEvent(QContextMenuEvent.Mouse, pt, vp.mapToGlobal(pt)))
        wait(40)
        return shown[-1] if len(shown) > before else None

    def texts(menu):
        """選單項目（不含快捷鍵）。複製、貼上是 E-12p 的項目，在 test_qt_track_paste.py 測，這裡不算。"""
        return [t.split("\t")[0] for t, _e, _a in menu if not t.startswith(("複製", "貼上"))] if menu else None

    def enabled(menu, prefix):
        return [e for t, e, _a in menu if t.startswith(prefix)] == [True]

    # 1. 疊加素材
    seek(2.0)
    menu = right_click("overlays", 2.5)
    check("疊加素材上按右鍵：選那一段", tv.track_selected == ("overlays", 0) and tv.last_pick == "track",
          str(tv.track_selected))
    check("右鍵不移播放頭", abs(tv.position_ms - 2000) < 60, str(tv.position_ms))
    check("選單：分割、刪除、鎖住疊加軌、隱藏疊加軌",
          texts(menu) == ["在播放頭分割", "刪除", "鎖住疊加軌", "隱藏疊加軌"], str(texts(menu)))
    check("分割、刪除寫了快捷鍵", menu and menu[0][0].endswith("\tCtrl+B") and menu[1][0].endswith("\tDelete"))
    check("分割、刪除能按", menu and enabled(menu, "在播放頭分割") and enabled(menu, "刪除"))
    right_click("overlays", 2.5, choose="刪除")
    check("按〔刪除〕：那段疊加刪掉了", p.tracks["overlays"] == [], str(p.tracks["overlays"]))
    p.undo()
    wait(30)
    check("Ctrl+Z 拿回來", len(p.tracks["overlays"]) == 1)
    seek(2.0)
    right_click("overlays", 3.5, choose="在播放頭分割")
    spans = [(round(x["at"], 2), round(x["at"] + x["duration"], 2)) for x in p.tracks["overlays"]]
    check("按〔分割〕：在播放頭（2 秒）切成兩段、選後段", spans == [(1.0, 2.0), (2.0, 4.0)]
          and tv.track_selected == ("overlays", 1), f"{spans} {tv.track_selected}")
    p.undo()
    wait(30)
    check("（分割也能復原）", len(p.tracks["overlays"]) == 1)

    # 2. 字幕
    seek(1.0)
    menu = right_click("cues", 1.0)
    check("字幕上按右鍵：選那一句、最後選的是字幕", tv.selected == 0 and tv.last_pick == "cue",
          f"{tv.selected} {tv.last_pick}")
    check("字幕列：只有分割、刪除（沒有鎖定、隱藏）", texts(menu) == ["在播放頭分割", "刪除"], str(texts(menu)))
    right_click("cues", 1.0, choose="刪除")
    check("按〔刪除〕刪的是字幕，素材還在", [c["text"] for c in p.cues] == ["第二句"]
          and len(p.tracks["overlays"]) == 1, str(p.cues))
    p.undo()
    wait(30)
    seek(4.0)
    right_click("cues", 3.5, choose="在播放頭分割")
    check("按〔分割〕切字幕（4 秒）", [(c["start"], c["end"]) for c in p.cues] == [(0.5, 2.0), (3.0, 4.0), (4.0, 5.0)],
          str(p.cues))
    p.undo()
    wait(30)
    # 字幕與素材可以同時選著（〔刪除〕刪最後選的）：在已經選著的那塊上再按右鍵，也要變成「最後選的」
    tv.select_cue(0, seek=False)
    tv.select_track_item("overlays", 0, seek=False)
    right_click("cues", 1.0, choose="刪除")
    check("已選著的字幕上再按右鍵〔刪除〕：刪字幕、不刪素材", [c["text"] for c in p.cues] == ["第二句"]
          and len(p.tracks["overlays"]) == 1, f"{p.cues} {p.tracks['overlays']}")
    p.undo()
    wait(30)
    tv.select_track_item("overlays", 0, seek=False)
    tv.select_cue(0, seek=False)
    right_click("overlays", 2.5, choose="刪除")
    check("已選著的素材上再按右鍵〔刪除〕：刪素材、不刪字幕", len(p.cues) == 2 and p.tracks["overlays"] == [],
          f"{p.cues} {p.tracks['overlays']}")
    p.undo()
    wait(30)

    # 3. 主片
    seek(3.0)
    menu = right_click("thumbs", 4.5)
    check("主片上按右鍵：選那一段", tv.main_selected == 0 and tv.last_pick == "main")
    check("畫面軌：分割、刪除", texts(menu) == ["在播放頭分割", "刪除"], str(texts(menu)))
    right_click("thumbs", 4.5, choose="在播放頭分割")
    check("按〔分割〕切主片", len(tv.main_segments) == 2 and abs(tv.main_segments[0][1] - 3.0) < 0.05,
          str(tv.main_segments))
    p.undo()
    wait(30)

    # 4. 音樂列
    menu = right_click("music", 1.0)
    check("音樂上按右鍵：選那一段", tv.track_selected == ("music", 0))
    check("音樂列：分割、刪除、鎖住音樂軌、靜音音樂軌",
          texts(menu) == ["在播放頭分割", "刪除", "鎖住音樂軌", "靜音音樂軌"], str(texts(menu)))
    right_click("music", 1.0, choose="鎖住音樂軌")
    check("按〔鎖住音樂軌〕：真的鎖住（標頭也是）", "music" in p.tracks_locked and "music" in tv.tracks_locked)
    menu = right_click("music", 1.0)
    check("鎖住後：分割、刪除停用並寫原因", menu and [e for _t, e, _a in menu[:2]] == [False, False]
          and all(ed.EditorWindow.TIMELINE_MENU_LOCKED in t for t, _e, _a in menu[:2]), str(texts(menu)))
    check("鎖住後：鎖頭那項變〔解鎖音樂軌〕", texts(menu)[2] == "解鎖音樂軌", str(texts(menu)))
    right_click("music", 1.0, choose="解鎖音樂軌")
    check("按〔解鎖〕打開", "music" not in p.tracks_locked)
    right_click("music", 1.0, choose="靜音音樂軌")
    check("按〔靜音音樂軌〕：那一軌關掉", "music" in p.tracks_off and "music" in tv.tracks_off)
    menu = right_click("music", 1.0)
    check("關掉後：那項變〔打開音樂軌〕", texts(menu)[3] == "打開音樂軌", str(texts(menu)))
    right_click("music", 1.0, choose="打開音樂軌")
    check("再按一下打開", "music" not in p.tracks_off)

    # 5. 空白處
    tv.select_cue(1, seek=False)
    before = len(shown)
    right_click("cues", 2.5)
    check("字幕列的空白：沒有選單、選取不動", len(shown) == before and tv.selected == 1, str(tv.selected))
    menu = right_click("overlays", 5.5)
    check("疊加列的空白：只有鎖定與隱藏", texts(menu) == ["鎖住疊加軌", "隱藏疊加軌"], str(texts(menu)))
    right_click("overlays", 5.5, choose="隱藏疊加軌")
    check("按〔隱藏疊加軌〕：那一軌關掉", "overlays" in p.tracks_off)
    menu = right_click("overlays", 5.5)
    check("隱藏後：那項變〔顯示疊加軌〕", texts(menu) == ["鎖住疊加軌", "顯示疊加軌"], str(texts(menu)))
    right_click("overlays", 5.5, choose="顯示疊加軌")

    # 6. 拖到一半
    vp = tv.viewport()
    start = tv.mapFromScene(QPointF(2.5 * pps, tv.row_y["overlays"] + tv.row_h["overlays"] / 2))
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, start)
    QTest.mouseMove(vp, QPoint(start.x() + 40, start.y()))
    before = len(shown)
    QApplication.sendEvent(vp, QContextMenuEvent(QContextMenuEvent.Mouse, start, vp.mapToGlobal(start)))
    check("拖到一半按右鍵：不跳選單", len(shown) == before)
    QTest.keyClick(tv, Qt.Key_Escape)
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, QPoint(start.x() + 40, start.y()))
    wait(30)

    # 7. 主題
    for name in ("dark", "light"):
        win.apply_editor_theme(name)
        t = ed.theme.tokens(name)
        menu = win.timeline_menu("overlays", "track")
        image = menu.actions()[0].icon().pixmap(16, 16).toImage()
        want = [int(t["text.primary"].lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
        hits = 0
        for x in range(image.width()):
            for y in range(image.height()):
                c = image.pixelColor(x, y)
                if c.alpha() > 200 and sum(abs(a - b) for a, b in zip((c.red(), c.green(), c.blue()), want)) <= 30:
                    hits += 1
        check(f"{name}：選單圖示用主題的字色（text.primary）", hits >= 8, str(hits))
        menu.deleteLater()
    check("沒有東西可列時不建選單", win.timeline_menu("cues", "") is None)
    check("FEATURE_MAP：時間軸右鍵選單", any("E-12o" in n and where == "timeline" for n, _p, where in ed.FEATURE_MAP))

    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
print("全部通過" if not failures else f"{len(failures)} 項失敗：{failures}")
sys.exit(1 if failures else 0)

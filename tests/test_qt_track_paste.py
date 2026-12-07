# -*- coding: utf-8 -*-
"""
剪輯器 E-12p：素材複製貼上（剪映、Premiere 的 Ctrl+C／Ctrl+V）。

1. 選一段疊加按 Ctrl+C：狀態列講怎麼貼；移播放頭按 Ctrl+V：同一列多一段、在播放頭、設定照舊、選著新的那段；
   Ctrl+Z 拿掉、Ctrl+Shift+Z 拿回來。改貼上的那段不動到原本的。
2. 音樂：貼在片尾附近截掉尾巴；循環的音樂照樣貼。
3. 貼不了講原因：沒複製過、沒選素材就 Ctrl+C、軌道鎖住（鎖住的軌還是能複製）、播放頭在片尾、檔案不見了；
   這些情況素材不變。
4. 打字的地方（逐句校對的編輯框）按 Ctrl+C／Ctrl+V 是那個欄位自己的，素材不變。
5. 右鍵選單：素材上有〔複製〕〔貼上到播放頭〕；字幕上只有〔貼上〕；沒複製過〔貼上〕停用；
   鎖住的軌〔貼上〕停用並寫原因；選單項目真的會複製、貼上。
6. 編輯選單有〔複製素材〕〔貼上素材到播放頭〕，寫了快捷鍵；FEATURE_MAP 有；兩套主題的圖示照字色。
7. 存專案再開：貼上的那段還在。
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
    statuses = []
    real_status = win.statusBar().showMessage
    win.statusBar().showMessage = lambda text, ms=0: (statuses.append(text), real_status(text, ms))

    p.open_video(main)
    check("（準備）影片有畫面", wait_until(lambda: not p.video_item.nativeSize().isEmpty()))
    wait_until(lambda: p.media_duration() > 5.5)
    total = p.media_duration()
    check("（準備）加入圖片與一段音樂", p.add_track("overlays", red, at=1.0)
          and p.add_track("music", music, at=0.0) and not errors, str(errors))
    p.tracks["overlays"][0].update(duration=2.0, opacity=0.5, fade_in=0.4, rect=[0.6, 0.04, 0.33, 0.33])
    p.refresh_tracks()
    p.set_cues([{"start": 0.5, "end": 2.0, "text": "第一句"}])
    wait(50)

    def seek(seconds):
        p.player.setPosition(int(seconds * 1000))
        wait_until(lambda: abs(p.player.position() - seconds * 1000) < 50, 5000)
        tv.set_position(int(seconds * 1000), follow=False)
        wait(30)

    def key(k, mod=Qt.ControlModifier, target=None):
        target = target or tv
        target.setFocus()
        wait(20)
        QTest.keyClick(target, k, mod)
        wait(40)

    # ----- 1 -----
    tv.select_track_item("overlays", 0, seek=False)
    key(Qt.Key_C)
    check("Ctrl+C：複製了那段疊加", p.track_clipboard is not None and p.track_clipboard[0] == "overlays")
    check("狀態列講怎麼貼", statuses and "Ctrl+V" in statuses[-1], str(statuses[-1:]))
    seek(3.5)
    key(Qt.Key_V)
    over = p.tracks["overlays"]
    check("Ctrl+V：疊加列多一段、在播放頭", len(over) == 2 and over[1]["at"] == 3.5, str(over))
    check("設定照舊（長度、不透明度、淡入、位置）", {k: v for k, v in over[1].items() if k != "at"}
          == {k: v for k, v in over[0].items() if k != "at"}, str(over))
    check("選著貼上的那段", tv.track_selected == ("overlays", 1) and tv.last_pick == "track")
    check("狀態列講貼上了、可以復原", "已貼上" in statuses[-1] and "Ctrl+Z" in statuses[-1], statuses[-1])
    check("時間軸上也畫出來了", len(tv.tracks["overlays"]) == 2)
    over[1]["rect"][0] = 0.0
    check("改貼上的那段不動到原本的", over[0]["rect"][0] == 0.6)
    over[1]["rect"][0] = 0.6
    p.undo()
    wait(30)
    check("Ctrl+Z：貼上的那段拿掉", len(p.tracks["overlays"]) == 1)
    p.redo()
    wait(30)
    check("重做：又回來", len(p.tracks["overlays"]) == 2 and p.tracks["overlays"][1]["at"] == 3.5)
    key(Qt.Key_V)
    check("再按一次 Ctrl+V：又貼一段（剪貼簿留著）", len(p.tracks["overlays"]) == 3)
    p.undo()
    p.undo()
    wait(30)
    check("（復原兩次回到一段）", len(p.tracks["overlays"]) == 1)
    # 複製的是按 Ctrl+C 那一刻的樣子：之後原本那段再改，貼上的不跟著變
    tv.select_track_item("overlays", 0, seek=False)
    key(Qt.Key_C)
    p.tracks["overlays"][0]["opacity"] = 0.9
    seek(3.5)
    key(Qt.Key_V)
    check("複製之後原本那段再改：貼上的是複製當下的樣子", p.tracks["overlays"][-1].get("opacity") == 0.5
          and p.tracks["overlays"][0]["opacity"] == 0.9, str(p.tracks["overlays"]))
    p.undo()
    wait(30)
    p.tracks["overlays"][0]["opacity"] = 0.5
    p.refresh_tracks()

    # ----- 2 -----
    tv.select_track_item("music", 0, seek=False)
    key(Qt.Key_C)
    seek(total - 1.0)
    key(Qt.Key_V)
    tail = p.tracks["music"][-1]
    check("音樂貼在片尾附近：尾巴截在片尾", len(p.tracks["music"]) == 2 and tail["at"] == round(total - 1.0, 3)
          and abs(tail["out"] - tail.get("in", 0.0) - 1.0) < 0.01, str(tail))
    p.undo()
    wait(30)
    p.tracks["music"][0]["loop"] = True
    p.refresh_tracks()
    tv.select_track_item("music", 0, seek=False)
    key(Qt.Key_C)
    seek(2.0)
    key(Qt.Key_V)
    check("循環的音樂照樣貼", len(p.tracks["music"]) == 2 and p.tracks["music"][1].get("loop") is True)
    p.undo()
    p.undo()
    wait(30)

    # ----- 3 -----
    p.track_clipboard = None
    before = copy.deepcopy(p.tracks)
    key(Qt.Key_V)
    check("沒複製過：貼不了、講原因", p.tracks == before and "不能貼上" in statuses[-1] and "Ctrl+C" in statuses[-1],
          statuses[-1])
    tv.select_track_item("", -1, seek=False)
    tv.select_cue(0, seek=False)
    key(Qt.Key_C)
    check("沒選素材就 Ctrl+C：講原因、剪貼簿不變", p.track_clipboard is None and "不能複製" in statuses[-1], statuses[-1])
    p.toggle_lock("overlays")
    tv.select_track_item("overlays", 0, seek=False)
    key(Qt.Key_C)
    check("鎖住的軌還是能複製", p.track_clipboard is not None and p.track_clipboard[0] == "overlays")
    seek(3.0)
    key(Qt.Key_V)
    check("鎖住的軌貼不了、講怎麼打開", p.tracks == before and "鎖住" in statuses[-1] and "鎖頭" in statuses[-1],
          statuses[-1])
    p.toggle_lock("overlays")
    seek(total)
    key(Qt.Key_V)
    check("播放頭在片尾：貼不了、講原因", p.tracks == before and "片尾" in statuses[-1], statuses[-1])
    seek(3.0)
    gone = os.path.join(tmp, "會不見.png")
    shutil.copy(red, gone)
    p.track_clipboard = ("overlays", dict(p.tracks["overlays"][0], path=gone))
    os.remove(gone)
    key(Qt.Key_V)
    check("檔案不見了：貼不了、講是哪個檔", p.tracks == before and "會不見.png" in statuses[-1], statuses[-1])
    tv.select_track_item("overlays", 0, seek=False)
    key(Qt.Key_C)

    # ----- 4 -----
    win.show_section("subtitles")
    wait(50)
    box = win.cue_panel.editor
    box.setPlainText("一二三")
    box.selectAll()
    key(Qt.Key_C, target=box)
    box.moveCursor(box.textCursor().MoveOperation.End)
    key(Qt.Key_V, target=box)
    check("打字的地方 Ctrl+C／V：是那個欄位自己的（素材不變）", p.tracks == before
          and box.toPlainText() == "一二三一二三", box.toPlainText())

    # ----- 5 -----
    shown = []

    def fake_exec(menu, global_pos):
        shown.append([(a.text(), a.isEnabled(), a) for a in menu.actions() if not a.isSeparator()])
        want = getattr(fake_exec, "choose", None)
        fake_exec.choose = None
        for a in menu.actions():
            if want and a.text().startswith(want):
                a.trigger()
                return
        if want:
            failures.append(f"選單裡沒有「{want}」")
    fake_exec.choose = None
    win._exec_menu = fake_exec
    pps = tv.px_per_sec

    def right_click(row, seconds, choose=None):
        fake_exec.choose = choose
        pt = tv.mapFromScene(QPointF(seconds * pps, tv.row_y[row] + tv.row_h[row] / 2))
        vp = tv.viewport()
        QApplication.sendEvent(vp, QContextMenuEvent(QContextMenuEvent.Mouse, pt, vp.mapToGlobal(pt)))
        wait(40)
        return {t.split("\t")[0]: e for t, e, _a in shown[-1]}

    p.track_clipboard = None
    seek(4.0)
    items = right_click("overlays", 1.5)
    check("素材上：有〔複製〕〔貼上到播放頭〕", "複製" in items and "貼上到播放頭" in items, str(items))
    check("沒複製過：〔貼上〕停用", items.get("貼上到播放頭") is False and items.get("複製") is True, str(items))
    right_click("overlays", 1.5, choose="複製")
    check("按〔複製〕：複製了", p.track_clipboard is not None and p.track_clipboard[0] == "overlays")
    items = right_click("cues", 1.0)
    check("字幕上：只有〔貼上〕（沒有〔複製〕）、能按", "複製" not in items and items.get("貼上到播放頭") is True,
          str(items))
    items = right_click("music", 5.0)
    check("空白的音樂列：〔貼上〕也在", "貼上到播放頭" in items, str(items))
    right_click("music", 5.0, choose="貼上到播放頭")
    check("按〔貼上到播放頭〕：貼在疊加列（複製的那一列）的播放頭", len(p.tracks["overlays"]) == 2
          and p.tracks["overlays"][1]["at"] == 4.0, str(p.tracks["overlays"]))
    p.undo()
    wait(30)
    p.toggle_lock("overlays")
    shown_items = right_click("overlays", 1.5)
    menu_text = [t for t, _e, _a in shown[-1] if t.startswith("貼上")]
    check("鎖住的軌：〔複製〕能按、〔貼上〕停用並寫原因", shown_items.get("複製") is True
          and menu_text and "鎖住" in menu_text[0] and [e for t, e, _a in shown[-1] if t.startswith("貼上")] == [False],
          str(menu_text))
    p.toggle_lock("overlays")
    seek(total)
    right_click("overlays", 1.5)
    end_text = [t for t, _e, _a in shown[-1] if t.startswith("貼上")]
    check("播放頭在片尾：〔貼上〕停用並寫原因", [e for t, e, _a in shown[-1] if t.startswith("貼上")] == [False]
          and end_text and "片尾" in end_text[0], str(end_text))
    seek(4.0)

    # ----- 6 -----
    copy_action, paste_action = win.menu_actions.get("編輯/複製素材"), win.menu_actions.get("編輯/貼上素材到播放頭")
    check("編輯選單：複製素材、貼上素材到播放頭，寫了快捷鍵", copy_action is not None and paste_action is not None
          and copy_action.text().endswith("\tCtrl+C") and paste_action.text().endswith("\tCtrl+V"))
    seek(4.5)
    paste_action.trigger()
    wait(30)
    check("編輯選單的〔貼上〕真的貼上", len(p.tracks["overlays"]) == 2 and p.tracks["overlays"][1]["at"] == 4.5)
    check("FEATURE_MAP：素材複製貼上", any("E-12p" in n and where == "timeline" for n, _p, where in ed.FEATURE_MAP))
    for name in ("dark", "light"):
        win.apply_editor_theme(name)
        t = ed.theme.tokens(name)
        menu = win.timeline_menu("overlays", "track")
        want = [int(t["text.primary"].lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
        for label in ("複製", "貼上"):
            action = [a for a in menu.actions() if a.text().startswith(label)][0]
            image = action.icon().pixmap(16, 16).toImage()
            solid = [image.pixelColor(x, y) for x in range(image.width()) for y in range(image.height())
                     if image.pixelColor(x, y).alpha() > 200]
            hits = sum(1 for c in solid if sum(abs(a - b) for a, b in zip((c.red(), c.green(), c.blue()), want)) <= 30)
            check(f"{name}：〔{label}〕有圖示、線條都是主題的字色", hits >= 8 and hits >= 0.9 * len(solid),
                  f"{hits}/{len(solid)}")
        menu.deleteLater()

    # ----- 7 -----
    path = os.path.join(tmp, "專案.srtproj")
    check("（準備）存專案", p.save_project(path))
    saved = copy.deepcopy(p.tracks["overlays"])
    p.tracks["overlays"] = []
    p.refresh_tracks()
    check("（準備）開回專案", p.open_project(path) is not False)
    wait_until(lambda: p.media_duration() > 5.5)
    wait(50)
    check("開回來：貼上的那段還在", p.tracks["overlays"] == saved, str(p.tracks["overlays"]))

    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
print("全部通過" if not failures else f"{len(failures)} 項失敗：{failures}")
sys.exit(1 if failures else 0)

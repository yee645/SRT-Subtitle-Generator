# -*- coding: utf-8 -*-
"""
剪輯器 E-10a：人工剪掉一段（使用者回饋「沒有可供剪輯師一般人工審片和剪輯的地方」）。

照 Premiere／剪映的入出點：I 在播放頭標入點、O 標出點，時間軸上畫出範圍；X 把那一段剪掉。
規則在 test_manualcut.py；這裡驗剪輯器裡真的按鍵、真的播、真的輸出：
1. 沒開影片：按鍵與工具列不動作、講原因。
2. I／O：時間軸上畫出範圍（只標一邊時只畫一條線），工具列〔剪掉〕跟著能不能按。
3. X：剪點選單維持「不顯示」也照樣生效——時間軸上有那段剪點、預覽剪後自動勾上、照剪點輸出能按。
4. 播放：真的播，剪掉的那段一格都沒畫。
5. Ctrl+Z／Ctrl+Shift+Z：復原、重做剪點（跟字幕同一條順序）。
6. 跟自動剪點一起：選了停頓跳剪，兩種都在、摘要分開寫；「還原剪點」不動手動的。
7. Shift+X 恢復一段、點剪點停用、拖剪點的邊。
8. 打字的地方按 x 是打字，不會剪片。
9. 存專案、重開：手動剪點還在；換片子：清掉。
10. 照剪點輸出：ffmpeg 真的剪，長度對。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過人工剪掉一段（規則本身在 test_manualcut.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtMultimedia import QMediaPlayer  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication, QLineEdit  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    PLAYING = QMediaPlayer.PlaybackState.PlayingState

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
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "8",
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

    def key(k, mod=Qt.NoModifier, target=None):
        QTest.keyClick(target or tv, k, mod)
        wait(30)

    def seek(seconds):
        p.player.setPosition(int(seconds * 1000))
        wait_until(lambda: abs(p.player.position() - seconds * 1000) < 50, 5000)
        wait(30)

    def spans():
        return [(m["start"], m["end"]) for m in (p.cut_plan or {"marks": []})["marks"] if m["source"] == "manual"]

    # ----- 1. 沒開影片 -----
    check("沒開影片：入點、出點、剪掉都不能按",
          not any(t.isEnabled() for t in win.mark_tools))
    check("沒開影片：按 I 不動作、狀態列講原因", win.mark("in") is False and p.mark_in is None
          and "先開影片" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    check("工具列提示寫著快捷鍵", "（I）" in win.mark_in_tool.toolTip() and "（O）" in win.mark_out_tool.toolTip()
          and "（X）" in win.cut_range_tool.toolTip())
    check("編輯選單有入出點的五項", all(f"編輯/{t}" in win.menu_actions for t in
                                       ("標入點", "標出點", "剪掉入點到出點", "恢復入點到出點", "清掉入出點")))

    p.open_video(video)
    wait_until(lambda: tv.duration > 7.5)
    wait(100)
    tv.setFocus()
    check("開了影片：入點、出點能按；還沒標，剪掉不能按",
          win.mark_in_tool.isEnabled() and win.mark_out_tool.isEnabled() and not win.cut_range_tool.isEnabled())
    check("剪點選單維持「不顯示」", p.cut_combo.currentData() == "")

    # ----- 2. I／O -----
    seek(2.0)
    key(Qt.Key_I)
    check("按 I：在播放頭標入點", p.mark_in == 2.0, str(p.mark_in))
    drawn = tv.in_out_rects()
    check("只標入點：時間軸上畫一條入點線（沒有範圍）", [k for k, _ in drawn] == ["in"]
          and abs(drawn[0][1] - 2.0 * tv.px_per_sec) < 0.5, str(drawn))
    check("只標入點：〔剪掉〕可以按（剪到播放頭）", win.cut_range_tool.isEnabled())
    seek(3.5)
    key(Qt.Key_O)
    drawn = dict(tv.in_out_rects())
    check("按 O：出點 3.5、時間軸畫出範圍（入點線、出點線、中間淡底）",
          p.mark_out == 3.5 and set(drawn) == {"range", "in", "out"}
          and abs(drawn["range"].left() - 2.0 * tv.px_per_sec) < 0.5
          and abs(drawn["range"].width() - 1.5 * tv.px_per_sec) < 0.5
          and drawn["range"].height() == tv.total_h, str(drawn))
    check("狀態列寫入出點與要剪幾秒", "入點 00:00:02.00" in win.statusBar().currentMessage()
          and "出點 00:00:03.50" in win.statusBar().currentMessage() and "1.50 秒" in win.statusBar().currentMessage(),
          win.statusBar().currentMessage())
    seek(1.0)
    key(Qt.Key_O)
    check("出點標在入點前面：入點拿掉（範圍要從入點往後）", p.mark_out == 1.0 and p.mark_in is None)
    key(Qt.Key_X, Qt.AltModifier)
    check("Alt+X 清掉入出點：時間軸上也不畫了", p.mark_in is None and p.mark_out is None and tv.in_out_rects() == []
          and not win.cut_range_tool.isEnabled())
    seek(2.0)
    key(Qt.Key_I)
    seek(3.5)
    key(Qt.Key_O)
    tv.set_zoom(tv.px_per_sec * 2)
    wait(30)
    drawn = dict(tv.in_out_rects())
    check("標好之後縮放：範圍照新倍率重畫", abs(drawn["range"].left() - 2.0 * tv.px_per_sec) < 0.5
          and abs(drawn["in"] - 2.0 * tv.px_per_sec) < 0.5, str(drawn))

    # ----- 3. X -----
    key(Qt.Key_X)
    check("按 X：那一段變成手動剪點", p.manual_cuts == [(2.0, 3.5)] and spans() == [(2.0, 3.5)], str(p.manual_cuts))
    check("剪完入出點清掉", p.mark_in is None and p.mark_out is None and tv.in_out_rects() == [])
    check("剪點選單是「不顯示」照樣生效：時間軸上畫著那段剪點",
          p.cut_combo.currentData() == "" and [(m["start"], m["end"]) for m in tv.cut_marks] == [(2.0, 3.5)])
    check("預覽剪後自動勾上、可以用；保留片段扣掉那段",
          p.preview_cut_box.isChecked() and p.preview_cut_box.isEnabled()
          and p._preview_keep == [(0.0, 2.0), (3.5, round(p.media_duration(), 3))], str(p._preview_keep))
    check("照剪點輸出可以按", p.export_btn.isEnabled())
    check("剪點那一行寫手動剪了幾秒", p.cut_label.text() == "手動剪點：1 處，共剪掉 1.5 秒", p.cut_label.text())
    check("狀態列寫剪掉哪一段、可以復原", "剪掉 00:00:02.00～00:00:03.50" in win.statusBar().currentMessage()
          and "Ctrl+Z" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    check("算專案的變更（換片子前會問）", p.project_changed())
    check("X 沒標入出點：不動作、講原因", win.mark("cut") is False and p.manual_cuts == [(2.0, 3.5)]
          and "I、O" in win.statusBar().currentMessage(), win.statusBar().currentMessage())

    # ----- 4. 真的播 -----
    painted = []
    real_set_position = tv.set_position

    def recording(ms, *args, **kwargs):
        painted.append(ms)
        return real_set_position(ms, *args, **kwargs)
    tv.set_position = recording
    seek(1.2)
    painted.clear()
    p.player.play()
    reached = wait_until(lambda: p.player.position() >= 4300 or p.player.playbackState() != PLAYING, 12000)
    p.player.pause()
    wait(50)
    tv.set_position = real_set_position
    inside = [ms for ms in painted if 2100 < ms < 3400]
    check("播放：剪掉的那段一格都沒畫、跳到出點之後接著播",
          reached and not inside and any(ms >= 3500 for ms in painted) and any(ms < 2000 for ms in painted),
          f"{inside[:10]} {painted[:50]}")

    # ----- 5. 復原、重做 -----
    key(Qt.Key_Z, Qt.ControlModifier)
    check("Ctrl+Z：剪點拿掉、時間軸上不畫了、預覽剪後不能用",
          p.manual_cuts == [] and p.cut_plan is None and tv.cut_marks == [] and not p.preview_cut_box.isEnabled(),
          str(p.manual_cuts))
    key(Qt.Key_Z, Qt.ControlModifier | Qt.ShiftModifier)
    check("Ctrl+Shift+Z：剪點回來", p.manual_cuts == [(2.0, 3.5)] and spans() == [(2.0, 3.5)])
    seek(0.5)
    key(Qt.Key_I)
    seek(1.0)
    key(Qt.Key_O)
    key(Qt.Key_X)
    check("再剪一段", p.manual_cuts == [(0.5, 1.0), (2.0, 3.5)])
    p.set_cues([{"start": 4.0, "end": 5.0, "text": "一"}, {"start": 7.0, "end": 7.8, "text": "二"}])  # 中間停頓 2 秒：停頓跳剪有一段
    # 換字幕會清掉復原紀錄：先記一筆字幕的修改（照 EditHistory 的格式），再記剪點
    p.history.record(0, (4.0, 5.0), (4.0, 5.2))
    p.cues[0]["end"] = 5.2
    p._set_manual_cuts([(0.5, 1.0), (2.0, 3.5), (7.0, 7.5)])
    key(Qt.Key_Z, Qt.ControlModifier)
    check("跟字幕同一條復原順序：先退最後做的剪點", p.manual_cuts == [(0.5, 1.0), (2.0, 3.5)]
          and p.cues[0]["end"] == 5.2, f"{p.manual_cuts} {p.cues[0]}")
    key(Qt.Key_Z, Qt.ControlModifier)
    check("再按一次退字幕那筆，剪點不動", p.cues[0]["end"] == 5.0 and p.manual_cuts == [(0.5, 1.0), (2.0, 3.5)],
          f"{p.manual_cuts} {p.cues[0]}")

    # ----- 6. 跟自動剪點一起 -----
    p.show_cut_marks("jumpcut")
    sources = {m["source"] for m in p.cut_plan["marks"]}
    check("選了停頓跳剪：兩種剪點都在", sources == {"jumpcut", "manual"}, str(p.cut_plan["marks"]))
    check("摘要分開寫", p.cut_label.text().startswith("停頓跳剪：") and "；手動剪點：2 處，共剪掉 2.0 秒" in p.cut_label.text(),
          p.cut_label.text())
    auto_at = next(i for i, m in enumerate(p.cut_plan["marks"]) if m["source"] == "jumpcut")
    tv.cutMarkToggled.emit(auto_at, False)
    man_at = next(i for i, m in enumerate(p.cut_plan["marks"]) if m["source"] == "manual")
    tv.cutMarkToggled.emit(man_at, False)
    p.reset_cut_marks()
    state = {(m["source"], m["enabled"]) for m in p.cut_plan["marks"]}
    check("「還原剪點」只管自動的：自動那段回來啟用，手動剪點與它的停用都留著",
          p.manual_cuts == [(0.5, 1.0), (2.0, 3.5)] and ("jumpcut", True) in state and ("manual", False) in state
          and ("jumpcut", False) not in state, str(p.cut_plan["marks"]))
    man_at = next(i for i, m in enumerate(p.cut_plan["marks"]) if m["source"] == "manual" and not m["enabled"])
    tv.cutMarkToggled.emit(man_at, True)
    p.show_cut_marks("")
    check("切回「不顯示」：手動剪點照樣在", spans() == [(0.5, 1.0), (2.0, 3.5)])

    # ----- 7. Shift+X、停用、拖邊 -----
    seek(2.5)
    key(Qt.Key_I)
    seek(3.0)
    key(Qt.Key_O)
    key(Qt.Key_X, Qt.ShiftModifier)
    check("Shift+X：入出點之間恢復（一段拆成兩段）", p.manual_cuts == [(0.5, 1.0), (2.0, 2.5), (3.0, 3.5)],
          str(p.manual_cuts))
    key(Qt.Key_Z, Qt.ControlModifier)
    check("恢復也可以復原", p.manual_cuts == [(0.5, 1.0), (2.0, 3.5)])
    at = next(i for i, m in enumerate(p.cut_plan["marks"]) if m["start"] == 2.0)
    tv.cutMarkToggled.emit(at, False)
    check("點剪點停用：那段不剪（保留片段沒扣它）",
          not p.cut_plan["marks"][at]["enabled"] and any(s <= 2.7 <= e for s, e in p._preview_keep),
          str(p._preview_keep))
    tv.cutMarkChanged.emit(at, 2.0, 4.0)
    check("拖剪點的邊：手動剪點的範圍跟著改、停用的狀態跟著走",
          p.manual_cuts == [(0.5, 1.0), (2.0, 4.0)] and not p.cut_plan["marks"][at]["enabled"],
          f"{p.manual_cuts} {p.cut_plan['marks']}")
    key(Qt.Key_Z, Qt.ControlModifier)
    check("拖邊也可以復原", p.manual_cuts == [(0.5, 1.0), (2.0, 3.5)], str(p.manual_cuts))
    at = next(i for i, m in enumerate(p.cut_plan["marks"]) if m["start"] == 2.0)
    tv.cutMarkToggled.emit(at, True)

    # ----- 8. 打字的地方 -----
    field = QLineEdit(win)
    field.show()
    field.setFocus()
    wait(30)
    seek(5.0)
    win.mark("in")
    seek(6.0)
    win.mark("out")
    QTest.keyClicks(field, "xio")
    wait(30)
    check("在文字欄打 x、i、o 是打字，不會剪片或改入出點",
          field.text() == "xio" and p.manual_cuts == [(0.5, 1.0), (2.0, 3.5)] and (p.mark_in, p.mark_out) == (5.0, 6.0),
          f"{field.text()} {p.manual_cuts} {(p.mark_in, p.mark_out)}")
    field.deleteLater()
    win.mark("clear")

    # ----- 9. 專案 -----
    proj = os.path.join(tmp, "a.srtproj")
    check("存專案", p.save_project(proj))
    p.open_video(other)
    wait_until(lambda: tv.duration > 7.5 and p.media_path == other)
    wait(100)
    check("換片子：手動剪點與入出點清掉、時間軸上不畫",
          p.manual_cuts == [] and p.mark_in is None and tv.cut_marks == [] and p.history.next_kind() != "cuts")
    p.open_project(proj)
    wait_until(lambda: tv.duration > 7.5 and p.media_path == video)
    wait(100)
    check("開專案：手動剪點回來", p.manual_cuts == [(0.5, 1.0), (2.0, 3.5)] and spans() == [(0.5, 1.0), (2.0, 3.5)],
          str(p.manual_cuts))
    check("剛開的專案沒有變更", not p.project_changed())

    # ----- 10. 照剪點輸出 -----
    out = os.path.join(tmp, "out.mp4")
    p._ask_export_path = lambda _suggested: out
    errors = []
    p._show_export_error = errors.append
    check("照剪點輸出開始了", p.export_cuts())
    wait_until(lambda: p.last_export is not None or errors, 60000)
    wait(50)
    got = probe_duration(out) if os.path.isfile(out) else 0
    check("輸出的長度＝片長扣掉手動剪掉的 2 秒（誤差 0.2 秒）", not errors and abs(got - 6.0) <= 0.2,
          f"{got} {errors}")
    win.close()

    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

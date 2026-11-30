# -*- coding: utf-8 -*-
"""
剪輯器 E-10f：來源監看。規則在 test_source_range.py；這裡在剪輯器裡真的按：
1. 素材庫的〔看素材〕：選一個影片或聲音才能按（圖片、選兩個、沒選都不能）；雙擊照舊是〔加到播放頭〕（E-4 的斷言不變）。
2. 按了開來源監看：播的是素材本身，主片的播放器不動。
3. I／O 標入出點（標到另一邊外面時另一邊清掉）、下面那行寫入出點與用幾秒、Alt+X 清掉。
4. 〔放到畫面軌〕：只用入出點那一段、放在主片播放頭；Ctrl+Z 復原。
5. 聲音檔：〔放到畫面軌〕停用、提示寫原因；〔放到音樂軌〕可以。
6. 換主題：來源監看跟著換樣式表。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過來源監看（規則本身在 test_source_range.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QItemSelectionModel, Qt, QTimer  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import theme  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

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

    main = make("main.mp4", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25", "-t", "10", "-c:v", "libx264",
                "-preset", "ultrafast", "-pix_fmt", "yuv420p")
    broll = make("broll.mp4", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=25", "-f", "lavfi", "-i",
                 "sine=frequency=440", "-t", "6", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-shortest")
    song = make("song.m4a", "-f", "lavfi", "-i", "sine=frequency=220", "-t", "8", "-c:a", "aac")
    logo = make("logo.png", "-f", "lavfi", "-i", "color=c=red:s=64x64", "-frames:v", "1")

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    bin_ = win.media_bin
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    errors = []
    p._show_track_error = errors.append  # 原本會跳對話框：測試收起來看內容

    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 9.5)
    wait(100)
    bin_.add_files([broll, song, logo])
    wait_until(lambda: bin_.list.count() == 3, 10000)
    wait(200)

    def select(*paths):
        bin_.list.clearSelection()
        for i in range(bin_.list.count()):
            item = bin_.list.item(i)
            if item.data(Qt.UserRole) in paths:
                bin_.list.selectionModel().select(bin_.list.indexFromItem(item), QItemSelectionModel.Select)
        wait(30)

    # ----- 1. 按鈕 -----
    btn = bin_.preview_btn
    check("〔看素材〕在素材庫那一排", btn.isVisibleTo(win) and btn.text() == "看素材")
    select()
    check("沒選：不能按", not btn.isEnabled())
    select(logo)
    check("圖片：不能按", not btn.isEnabled() and not bin_.preview_selected())
    select(broll, song)
    check("選兩個：不能按", not btn.isEnabled())
    select(broll)
    check("選一個影片：可以按", btn.isEnabled())
    check("按鈕排得下（字沒被截掉）", btn.width() >= btn.fontMetrics().horizontalAdvance(btn.text()) + 8,
          f"{btn.width()}")
    bin_.list.itemDoubleClicked.emit(bin_.list.selectedItems()[0])
    check("雙擊照舊＝加到播放頭（E-4）", [os.path.basename(i["path"]) for i in p.tracks["overlays"]] == ["broll.mp4"])
    p.undo()
    wait(40)
    check("復原拿掉", p.tracks["overlays"] == [])

    # ----- 2. 開來源監看 -----
    p.player.setPosition(4000)
    wait_until(lambda: abs(p.player.position() - 4000) < 60, 5000)
    QTest.mouseClick(btn, Qt.LeftButton)
    sm = win.source_monitor
    check("開了來源監看、播的是素材", sm is not None and sm.isVisible() and sm.path == broll)
    wait_until(lambda: sm.slider.maximum() > 5500, 10000)  # 播放器載入完（之前跳的位置會被重設）
    wait(100)
    check("量到素材長度 6 秒", abs(sm.length - 6.0) < 0.1, str(sm.length))
    check("載入好就進「暫停」（停止狀態下跳轉不出畫格、一片黑）",
          wait_until(lambda: sm.player.playbackState() == sm.player.PlaybackState.PausedState, 5000))
    check("標題寫素材檔名", "broll.mp4" in sm.windowTitle())
    check("沒標入出點：寫頭、尾、用整段", sm.range_label.text().startswith("入點 頭　出點 尾"), sm.range_label.text())
    sm.seek(2.0)
    wait_until(lambda: abs(sm.player.position() - 2000) < 60, 5000)
    check("在來源監看跳動：主片的播放頭不動", abs(p.player.position() - 4000) < 60 and p.media_path == main)

    # ----- 3. I／O -----
    sm.view.setFocus()
    QTest.keyClick(sm.view, Qt.Key_I)
    sm.seek(4.5)
    wait_until(lambda: abs(sm.player.position() - 4500) < 60, 5000)
    QTest.keyClick(sm.view, Qt.Key_O)
    check("I／O 標入點 2、出點 4.5", (sm.mark_in, sm.mark_out) == (2.0, 4.5), f"{sm.mark_in} {sm.mark_out}")
    check("下面寫入出點與用幾秒", sm.range_label.text() == "入點 0:02.0　出點 0:04.5　用 2.5 秒", sm.range_label.text())
    check("〔清掉〕可以按", sm.clear_btn.isEnabled())
    sm.seek(5.0)
    wait_until(lambda: abs(sm.player.position() - 5000) < 60, 5000)
    sm.set_mark("in")
    check("入點標到出點後面：出點清掉（不會變成負的範圍）", (sm.mark_in, sm.mark_out) == (5.0, None))
    QTest.keyClick(sm.view, Qt.Key_X, Qt.AltModifier)
    check("Alt+X 清掉入出點", (sm.mark_in, sm.mark_out) == (None, None) and not sm.clear_btn.isEnabled())
    sm.seek(1.0)
    wait_until(lambda: abs(sm.player.position() - 1000) < 60, 5000)
    sm.set_mark("in")
    sm.seek(3.0)
    wait_until(lambda: abs(sm.player.position() - 3000) < 60, 5000)
    sm.set_mark("out")

    # ----- 4. 放到畫面軌 -----
    check("影片：兩個都能按", sm.overlay_btn.isEnabled() and sm.music_btn.isEnabled())
    QTest.mouseClick(sm.overlay_btn, Qt.LeftButton)
    wait(60)
    ov = p.tracks["overlays"]
    check("放到畫面軌：只用 1～3 秒、放在主片播放頭 4 秒", len(ov) == 1 and (ov[0]["in"], ov[0]["out"], ov[0]["at"])
          == (1.0, 3.0, 4.0), str(ov))
    check("時間軸上那一段 2 秒長", p.timeline.track_span("overlays", 0) == (4.0, 6.0), str(p.timeline.track_span("overlays", 0)))
    check("狀態列講放了什麼、怎麼復原", "Ctrl+Z" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    p.undo()
    wait(40)
    check("Ctrl+Z 復原", p.tracks["overlays"] == [])

    # ----- 5. 聲音檔 -----
    check("來源監看是另一個視窗：換素材用素材庫", win.open_source_monitor(song) and sm.path == song)
    wait_until(lambda: sm.slider.maximum() > 7500, 10000)
    check("聲音：〔放到畫面軌〕停用、提示寫原因", not sm.overlay_btn.isEnabled() and "沒有畫面" in sm.overlay_btn.toolTip())
    check("換素材：入出點清掉", (sm.mark_in, sm.mark_out) == (None, None))
    before = len(errors)
    check("〔放到畫面軌〕直接叫也不放（先擋下、不去讀檔跳錯誤）", not sm.place("overlays") and p.tracks["overlays"] == []
          and len(errors) == before, str(errors[before:]))
    QTest.mouseClick(sm.music_btn, Qt.LeftButton)
    wait(60)
    mu = p.tracks["music"]
    check("〔放到音樂軌〕：整段放在播放頭", len(mu) == 1 and (mu[0]["in"], mu[0]["at"]) == (0.0, 4.0)
          and abs(mu[0]["out"] - 8.0) < 0.1, str(mu))
    check("圖片不能開來源監看（講原因）", not win.open_source_monitor(logo) and sm.path == song
          and errors and "不是影片或聲音" in errors[-1], str(errors))

    # ----- 6. 主題 -----
    win.apply_editor_theme("dark")
    check("換深色：來源監看的樣式表跟著換", sm.styleSheet() == theme.stylesheet("dark"))
    win.apply_editor_theme("light")
    check("換淺色：跟著換", sm.styleSheet() == theme.stylesheet("light"))
    sm.toggle_play()
    wait_until(lambda: sm.player.playbackState() == sm.player.PlaybackState.PlayingState, 3000)
    check("Space／〔播放〕：素材在播（按鈕寫暫停）", sm.player.playbackState() == sm.player.PlaybackState.PlayingState
          and sm.play_btn.text() == "暫停")
    sm.close()
    wait(60)
    check("關掉：素材停播", sm.player.playbackState() != sm.player.PlaybackState.PlayingState)
    win.close()

    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

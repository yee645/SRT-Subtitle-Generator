# -*- coding: utf-8 -*-
"""
剪輯器 E-10e：片段排序（在剪後條拖一塊換順序）。規則在 test_segment_order.py；這裡在剪輯器裡真的拖：
1. 剪了兩刀（三段）：剪後條上每塊寫原片開頭時間；拖第 3 段到最前面 → 排序、標「已重排」、狀態列講怎麼復原。
2. 拖不夠遠（點一下）：不換順序、照舊跳過去；拖到原位：不換；Esc 反悔。
3. 播放：勾著「預覽剪後」時照新順序一段接一段（第 3 段播完接第 1 段）。
4. Ctrl+Z 復原排序、重做；右鍵〔照時間排回〕；編輯選單〔片段照時間排回〕。
5. 只切開（Ctrl+B 的切點）沒剪：剪後條照樣出現、可以重排，「照剪點輸出」可以按。
6. 輸出：照新順序（ffmpeg 真的接，量畫面）；有接縫轉場時拒絕並講原因（不會悄悄照時間輸出）。
7. 存專案重開：排序還在；換片子清掉。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過片段排序（規則本身在 test_segment_order.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QPoint, Qt, QTimer  # noqa: E402
    from PySide6.QtMultimedia import QMediaPlayer  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import cutmarks  # noqa: E402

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

    # 每秒一個顏色：輸出後量畫面就知道接的是原片哪一秒
    video = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=64x36:r=25:d=10",
                    "-vf", "drawbox=x=0:y=0:w=64:h=36:color=white@1:t=fill:enable='gte(t,8)'",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", video], check=True)
    other = os.path.join(tmp, "other.mp4")
    shutil.copy(video, other)

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    strip = win.cut_strip
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"

    def drag(src_x, dst_x, steps=6, esc=False):
        y = strip.height() // 2
        QTest.mousePress(strip, Qt.LeftButton, Qt.NoModifier, QPoint(int(src_x), y))
        for i in range(1, steps + 1):
            QTest.mouseMove(strip, QPoint(int(src_x + (dst_x - src_x) * i / steps), y))
            wait(10)
        if esc:
            QTest.keyClick(strip, Qt.Key_Escape)
        QTest.mouseRelease(strip, Qt.LeftButton, Qt.NoModifier, QPoint(int(dst_x), y))
        wait(60)

    def mid(i):
        a, b = strip.view["segments"][i][:2]
        return strip.x_for((a + b) / 2)

    p.open_video(video)
    wait_until(lambda: p.timeline.duration > 9.5)
    wait(100)

    # ----- 1. 拖曳重排 -----
    p._set_manual_cuts([(2.0, 3.5), (6.0, 7.0)])  # 保留 0～2、3.5～6、7～10
    wait(60)
    check("三段、照時間排、沒標重排", strip.keep == [(0.0, 2.0), (3.5, 6.0), (7.0, 10.0)] and "已重排" not in strip.label_text())
    drag(mid(2), strip.x_for(0) + 1)
    check("拖第 3 段到最前面：照新順序", strip.keep == [(7.0, 10.0), (0.0, 2.0), (3.5, 6.0)], str(strip.keep))
    check("存成排序（開頭秒數）", p.segment_order == [7.0, 0.0, 3.5] and p.is_reordered(), str(p.segment_order))
    check("剪後條寫「已重排」", "已重排" in strip.label_text(), strip.label_text())
    check("狀態列講搬了什麼、怎麼復原", "Ctrl+Z" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    check("算專案的變更", p.project_changed())
    check("自動勾「預覽剪後」", p.preview_cut_box.isChecked() and p.preview_cut_box.isEnabled())

    # ----- 2. 點、原位、Esc -----
    before = list(p.segment_order)
    y = strip.height() // 2
    QTest.mousePress(strip, Qt.LeftButton, Qt.NoModifier, QPoint(int(mid(1)), y))
    QTest.mouseMove(strip, QPoint(int(mid(1)) + 3, y))
    wait(20)
    check("按著移動不到 6px：還不算拖曳（不畫插入線）", strip.drag_target == -1, str(strip.drag_target))
    QTest.mouseRelease(strip, Qt.LeftButton, Qt.NoModifier, QPoint(int(mid(1)) + 3, y))
    wait(40)
    drag(mid(1), mid(1) + 3, steps=1)
    check("移動不到 6px（點）：不換、照舊跳過去", p.segment_order == before and abs(p.player.position() - 1000) < 300,
          f"{p.segment_order} {p.player.position()}")
    drag(mid(1), mid(1) + 20)
    check("拖了但放回原位：不換", p.segment_order == before)
    drag(mid(0), strip.bar_rect().right() - 1, esc=True)
    check("拖到一半按 Esc：不換", p.segment_order == before and strip.drag_target == -1)

    # ----- 3. 播放照新順序 -----
    p.player.setPosition(9600)
    wait_until(lambda: abs(p.player.position() - 9600) < 80, 5000)
    p._preview_index = 0
    p.player.play()
    ok = wait_until(lambda: p.player.position() < 2000, 4000)
    check("第 1 段（原片 7～10）播完：接原片 0 秒那段", ok, str(p.player.position()))
    p.player.pause()
    wait(60)
    action = cutmarks.ordered_jump(1.98, p._preview_keep, 1)
    check("第 2 段播完接第 3 段（原片 3.5）", action == ("jump", 3.5, 2), str(action))

    # ----- 4. 復原、右鍵、選單 -----
    p.undo()
    wait(40)
    check("Ctrl+Z：排序復原（照時間）", p.segment_order == [] and strip.keep[0] == (0.0, 2.0))
    p.redo()
    wait(40)
    check("重做：又重排", p.segment_order == [7.0, 0.0, 3.5])
    menu = strip.context_menu()
    act = menu.actions()[0]
    check("右鍵選單有〔照時間排回〕、重排過才能按", act.text() == "照時間排回" and act.isEnabled())
    act.trigger()
    wait(40)
    check("〔照時間排回〕：回到照時間排、可以復原", p.segment_order == [] and p.history.can_undo())
    check("沒重排時右鍵那項不能按", not strip.context_menu().actions()[0].isEnabled())
    win.menu_actions["編輯/片段照時間排回"].trigger()
    check("選單〔片段照時間排回〕：本來就照時間排時講一聲", "本來就" in win.statusBar().currentMessage())

    # ----- 5. 只切開沒剪 -----
    p._set_manual_cuts([])
    wait(40)
    check("沒剪也沒切：剪後條藏起來", not strip.isVisible())
    p.player.setPosition(5000)
    wait_until(lambda: abs(p.player.position() - 5000) < 80, 5000)
    p.split_main_at_playhead()
    wait(60)
    check("只切開：剪後條出現（兩段可以拖）", strip.isVisible() and len(strip.view["segments"]) == 2)
    check("沒剪沒重排：「照剪點輸出」不能按", not p.export_btn.isEnabled())
    drag(mid(1), strip.x_for(0) + 1)
    check("切開後拖：後半段到前面", strip.keep == [(5.0, 10.0), (0.0, 5.0)] and p.export_btn.isEnabled(), str(strip.keep))

    # ----- 6. 輸出 -----
    out = os.path.join(tmp, "out.mp4")
    check("照剪點輸出：開始", p.export_cuts(out))
    wait_until(lambda: not p.exporter.busy, 60000)
    wait(100)

    def brightness(path, t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "gray", "-"], capture_output=True).stdout
        return sum(raw) / max(len(raw), 1)

    check("輸出檔在、照新順序：開頭是原片 8 秒後的白畫面、後面是黑的",
          os.path.exists(out) and brightness(out, 3.5) > 200 and brightness(out, 7.0) < 40,
          f"{os.path.exists(out)} {brightness(out, 3.5) if os.path.exists(out) else '-'}")
    check("狀態寫「照重排的片段順序」", "照重排" in p.cut_label.text() or "照重排" in win.statusBar().currentMessage(),
          p.cut_label.text())
    p.seam_combo.setCurrentIndex(1)  # 接縫用轉場（E-10e2：多軌輸出也照新順序，不再拒絕）
    wait(40)
    errors = []
    p._show_export_error = errors.append
    out2 = os.path.join(tmp, "dissolve.mp4")
    check("有接縫轉場：照樣輸出（走多軌的 xfade）", p.export_cuts(out2) and not errors, str(errors))
    wait_until(lambda: not p.exporter.busy, 90000)
    wait(100)
    check("轉場輸出也照新順序：開頭白、後面黑", os.path.exists(out2) and brightness(out2, 3.8) > 200
          and brightness(out2, 7.5) < 40, f"{os.path.exists(out2)}")
    check("用了轉場、寫在狀態裡", (p.last_export or {}).get("seam") is not None and p.last_export.get("reordered"))
    p.seam_combo.setCurrentIndex(0)
    wait(40)
    # E-10e2：輸出多軌（加一張紅色圖疊在原片 0～1 秒）也照新順序：原片 0 秒那段在後面，紅色跟著它走
    red = os.path.join(tmp, "red.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=64x36", "-frames:v", "1", red],
                   check=True)
    track_errors = []
    p._show_track_error = track_errors.append
    check("加一張圖到原片 0 秒", p.add_track("overlays", red, at=0.0) and not track_errors, str(track_errors))
    p.tracks["overlays"][0]["duration"] = 1.0
    p.refresh_tracks()
    check("素材那一行寫「照重排的片段順序」", "照重排" in p.track_label.text(), p.track_label.text())
    out3 = os.path.join(tmp, "tracks.mp4")
    check("輸出多軌：開始", p.export_tracks(out3) and not track_errors, str(track_errors))
    wait_until(lambda: not p.track_exporter.busy, 90000)
    wait(100)
    check("輸出多軌照新順序：開頭是原片 8 秒後的白、紅圖跟著原片 0 秒那段排到 5 秒之後",
          os.path.exists(out3) and brightness(out3, 3.8) > 200 and 40 < brightness(out3, 5.5) < 120
          and brightness(out3, 2.0) < 40, f"{os.path.exists(out3)}")
    p.undo()
    wait(40)

    # ----- 7. 專案 -----
    proj = os.path.join(tmp, "a.srtproj")
    check("存專案", p.save_project(proj))
    p.open_video(other)
    wait_until(lambda: p.timeline.duration > 9.5 and p.media_path == other)
    wait(100)
    check("換片子：排序清掉", p.segment_order == [] and not strip.isVisible())
    p.open_project(proj)
    wait_until(lambda: p.timeline.duration > 9.5 and p.media_path == video)
    wait(150)
    check("開專案：排序回來", p.segment_order == [5.0, 0.0] and strip.keep == [(5.0, 10.0), (0.0, 5.0)], str(strip.keep))
    check("剛開的專案沒有變更", not p.project_changed())
    win.close()

    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

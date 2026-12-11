# -*- coding: utf-8 -*-
"""
剪輯器 E-13c3b2b：〔預覽這個轉場〕（時間軸右鍵、gui_qt/seam_preview.py）。規則在 test_seam_preview.py。

用 ffmpeg 真的剪：主片 12 秒（0～4 紅、4～8 綠、8～12 藍），三句字幕中間兩段停頓剪掉，留三段、兩個接縫。

1. 接縫是硬切時右鍵沒有〔預覽這個轉場〕；有轉場就有，寫第幾段。播放頭在第一段：preview_seam_here 不開、狀態列寫原因。
2. 第三段溶接 1 秒：按了在背景產生、小視窗開著寫「正在產生」；好了寫種類與長度、〔重播〕能按、在播；
   產生的片長對、轉場正中間綠藍各半。
3. 產生中再按一次：不收、寫原因。硬切的接縫：不產生，狀態列寫「硬切」。
4. 關小視窗：停播、暫存檔刪掉（產生中就關掉的，好了也不播、照樣刪）。關主視窗也會關它。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過〔預覽這個轉場〕（規則在 test_seam_preview.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QElapsedTimer, QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication, QMenu  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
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

    def wait_until(cond, timeout_ms=120000):
        clock = QElapsedTimer()
        clock.start()
        while not cond() and clock.elapsed() < timeout_ms:
            wait(50)
        return cond()

    def run(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    def duration(path):
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True).stdout
        return float(out.strip() or 0)

    main = os.path.join(tmp, "main.mp4")
    run("-f", "lavfi", "-i", "color=c=red:size=640x360:rate=30:d=4",
        "-f", "lavfi", "-i", "color=c=0x00ff00:size=640x360:rate=30:d=4",
        "-f", "lavfi", "-i", "color=c=blue:size=640x360:rate=30:d=4",
        "-f", "lavfi", "-i", "sine=frequency=150:sample_rate=48000:d=12",
        "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1[v]", "-map", "[v]", "-map", "3:a",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", main)
    other = os.path.join(tmp, "other.mp4")
    shutil.copy(main, other)

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "dark"
    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"
    errors = []
    p._show_export_error = errors.append
    p._show_track_error = errors.append
    p.open_video(main)
    wait_until(lambda: p.player.duration() > 0, 20000)
    wait(100)
    p.set_cues([{"start": 1.0, "end": 3.0, "text": "紅"}, {"start": 5.0, "end": 7.0, "text": "綠"},
                {"start": 9.0, "end": 11.0, "text": "藍"}])
    p.show_cut_marks("jumpcut")
    wait(50)
    keep = assemble.usable_keep(p._preview_keep)
    check("剪成三段、兩個接縫", len(keep) == 3, str(keep))
    k1, k2 = assemble.seam_key(keep[1][0]), assemble.seam_key(keep[2][0])

    def seek(seconds):
        p.player.setPosition(int(seconds * 1000))
        wait_until(lambda: abs(p.player.position() - int(seconds * 1000)) <= 1, 5000)

    def length_menu():
        menu = win.timeline_menu("", "")
        return menu.findChild(QMenu, "seamLengthMenu") if menu is not None else None

    def actions(sub):
        return {a.text(): a for a in sub.actions() if not a.isSeparator()}

    def menu_action():
        menu = win.timeline_menu("", "")
        if menu is None:
            return None
        found = [a for a in menu.actions() if a.objectName() == "seamPreviewAction"]
        return found[0] if found else None

    def rgb(path, t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1",
                              "-vf", "crop=8:8:20:300,scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             capture_output=True).stdout
        return tuple(raw[:3])

    # ----- 1 -----
    seek((keep[2][0] + keep[2][1]) / 2)
    check("硬切的接縫：沒有〔預覽這個轉場〕", menu_action() is None)
    p.set_seam_override(k2, "dissolve")
    p.set_seam_length(k2, 1.0)
    act = menu_action()
    check("有轉場：有〔預覽這個轉場（第 3 段）〕", act is not None and act.text() == "預覽這個轉場（第 3 段）"
          and act.toolTip(), act and act.text())
    seek((keep[0][0] + keep[0][1]) / 2)
    check("播放頭在第一段：不開、寫原因", win.preview_seam_here() is False and win.seam_preview is None
          and "第二段以後" in win.statusBar().currentMessage())

    # ----- 2 -----
    seek((keep[2][0] + keep[2][1]) / 2)
    menu_action().trigger()
    dlg = win.seam_preview
    check("按了：小視窗開著、在背景產生", dlg is not None and dlg.isVisible() and dlg.busy
          and "正在產生第 3 段" in dlg.status.text() and not dlg.replay_btn.isEnabled(), dlg and dlg.status.text())

    # ----- 3 -----
    check("產生中再按一次：不收、寫原因", win.preview_seam_here() is False
          and "還在產生" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    check("等它產生完", wait_until(lambda: not dlg.busy and dlg.replay_btn.isEnabled(), 60000), dlg.status.text())
    path = dlg.path
    check("好了：寫種類與長度", "第 3 段進場：溶接 1 秒" in dlg.status.text(), dlg.status.text())
    check("在播", wait_until(lambda: dlg.player.playbackState() == dlg.player.PlaybackState.PlayingState
                             or dlg.player.mediaStatus() == dlg.player.MediaStatus.EndOfMedia, 10000))
    check("產生的片長對", abs(duration(path) - dlg.info["length"]) < 0.1, f"{duration(path)} {dlg.info}")
    mid = rgb(path, dlg.info["at"] + dlg.info["seconds"] / 2)
    check("轉場正中間綠藍各半", len(mid) == 3 and abs(mid[1] - 128) < 50 and abs(mid[2] - 128) < 50, str(mid))
    dlg.player.pause()
    dlg.player.setPosition(int(dlg.info["length"] * 1000) - 300)
    wait_until(lambda: dlg.player.position() > 1000, 3000)
    dlg.replay()
    check("〔重播〕從頭播", dlg.player.position() < 500, str(dlg.player.position()))
    p.set_seam_override(k2, "")
    check("硬切的接縫：不產生，狀態列寫硬切", win.preview_seam_here() is False
          and "硬切，沒有轉場" in win.statusBar().currentMessage() and not dlg.replay_btn.isEnabled(),
          win.statusBar().currentMessage())

    # ----- 4 -----
    folder = os.path.dirname(path)
    dlg.close()
    check("關小視窗：停播、暫存檔刪掉", not os.path.exists(folder) and dlg.path == ""
          and dlg.player.source().isEmpty())
    p.set_seam_override(k2, "dissolve")
    win.preview_seam_here()
    early = os.path.dirname(dlg.path)
    dlg.close()
    check("產生中就關掉：好了也不播、暫存檔刪掉", wait_until(lambda: not dlg.busy, 60000) and wait_until(
        lambda: not os.path.exists(early), 3000) and dlg.player.source().isEmpty(), str(dlg.player.source()))
    win.preview_seam_here()
    wait_until(lambda: not dlg.busy, 60000)
    wait(100)
    folder = os.path.dirname(dlg.path)
    check("再開一次照樣產生", os.path.isfile(dlg.path) and dlg.isVisible())
    win.close()
    check("關主視窗也關掉它、刪暫存檔", not dlg.isVisible() and not os.path.exists(folder))
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("〔預覽這個轉場〕（E-13c3b2b）介面測試全數通過。")

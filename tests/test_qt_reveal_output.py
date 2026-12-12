# -*- coding: utf-8 -*-
"""
剪輯器 E-16b：輸出完找得到檔（核心在 test_reveal.py；④〔完成輸出〕那一份在 test_qt_output.py）。
1. 匯出視窗「剪好的影片」那一段最下面：剛輸出的完整路徑＋〔打開資料夾〕，還沒輸出時灰掉。
2. 照剪點輸出、輸出多軌、切片籃做完：寫完整路徑、可以按；窄的那一行提示放完整路徑。
3. 按下去開剛輸出的那一支；開不了講原因。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過（核心在 test_reveal.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import app as qt_app  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import player as pl  # noqa: E402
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

    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x180:r=25:d=6",
                    "-f", "lavfi", "-i", "sine=d=6", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", main], check=True)
    logo = os.path.join(tmp, "logo.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=32x32", "-frames:v", "1", logo],
                   check=True)

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    errors = []
    p._show_export_error = errors.append
    p._show_track_error = errors.append
    opened = []
    real = pl.reveal.reveal
    pl.reveal.reveal = lambda path: opened.append(path) or True

    # ----- 1. 位置 -----
    section = win.export_sections["video"]
    check("〔打開資料夾〕與那一行在「剪好的影片」那一段", section.isAncestorOf(p.reveal_btn)
          and section.isAncestorOf(p.output_note))
    check("還沒輸出：灰掉、那一行空的", not p.reveal_btn.isEnabled() and p.output_note.text() == ""
          and p.last_output == "")
    check("還沒輸出：〔打開資料夾〕不顯示（E-17c）", not p.reveal_btn.isVisibleTo(section))
    check("提示講會選中那個檔", "選中" in p.reveal_btn.toolTip())

    # ----- 2. 照剪點輸出 -----
    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 5.5)
    p.set_cues([{"start": 0.5, "end": 1.5, "text": "一"}])
    p._set_manual_cuts([(2.0, 4.0)])
    wait(60)
    cut = os.path.join(tmp, "輸出", "剪好.mp4")
    os.makedirs(os.path.dirname(cut))
    check("照剪點輸出：開始", p.export_cuts(cut), str(errors))
    wait_until(lambda: not p.exporter.busy and p.last_export is not None, 60000)
    wait(100)
    check("做完：那一行寫完整路徑", p.output_note.text() == f"剛輸出：{cut}" and p.last_output == cut,
          p.output_note.text())
    check("〔打開資料夾〕可以按、出現在那一行旁邊（E-17c）", p.reveal_btn.isEnabled() and p.reveal_btn.isVisibleTo(section))
    check("剪點那一行（窄）提示放完整路徑", p.cut_label.toolTip() == cut)
    p.reveal_btn.click()
    check("按下去：開剛輸出的那一支", opened == [cut], str(opened))

    # ----- 輸出多軌 -----
    p.add_track("overlays", logo, at=5.0)
    wait(80)
    multi = os.path.join(tmp, "多軌.mp4")
    p.last_assemble = None
    check("輸出多軌：開始", p.export_tracks(multi), str(errors))
    wait_until(lambda: not p.track_exporter.busy and getattr(p, "last_assemble", None) is not None, 60000)
    wait(100)
    check("多軌做完：換成這一支", p.last_output == multi and p.output_note.text() == f"剛輸出：{multi}"
          and p.track_label.toolTip() == multi, p.output_note.text())

    # ----- 切片籃 -----
    clips = [os.path.join(tmp, "籃", "a.mp4"), os.path.join(tmp, "籃", "b.mp4")]
    p._on_basket_done(clips)
    check("切片籃做完：寫第一支的完整路徑", p.last_output == clips[0]
          and p.output_note.text() == f"切片籃輸出了 2 支，第一支：{clips[0]}", p.output_note.text())

    # ----- 3. 開不了 -----
    pl.reveal.reveal = lambda path: False
    check("開不了：回傳 False、講原因與路徑", p.reveal_last_output() is False
          and p.output_note.text() == f"打不開資料夾（檔案可能被搬走了）：{clips[0]}", p.output_note.text())
    pl.reveal.reveal = real
    check("沒有錯誤", not errors, str(errors))
    win.close()
    # 四頁籤沒放這顆按鈕：輸出完不能讓它自己變成一個小視窗（E-17c）
    tabs = qt_app.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    tp = tabs.player_panel
    tp._set_last_output(cut, "剛輸出")
    check("四頁籤：輸出完那顆按鈕不會自己跳成一個視窗", tp.reveal_btn.parentWidget() is None
          and not tp.reveal_btn.isVisible() and tp.reveal_btn.isEnabled())
    tp._ask_discard = lambda *a: "discard"
    tp._ask_project_discard = lambda *a: "discard"
    tp.shutdown()
    tabs.close()
    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

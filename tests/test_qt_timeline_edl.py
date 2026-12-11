# -*- coding: utf-8 -*-
"""
剪輯器 E-16e：〔時間軸匯出 EDL…〕（核心在 test_timeline_edl.py）。
1. 在匯出視窗「剪好的影片」那一段、檔案選單也有；沒剪點灰掉，有剪點能按。
2. 匯出：照剪點剪好的段落（重排過照新順序），29.97 用丟格；結果那一行寫段數、丟格、EDL 不帶素材軌，〔打開資料夾〕能按。
3. 寫不進去：講原因、回傳空字串。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過（核心在 test_timeline_edl.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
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

    def wait_until(cond, timeout_ms=20000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    main = os.path.join(tmp, "訪談.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x180:r=25:d=6",
                    "-f", "lavfi", "-i", "sine=d=6", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", main], check=True)

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    errors = []
    p._show_export_error = errors.append

    # ----- 1. 位置 -----
    btn = p.timeline_edl_btn
    check("在匯出視窗「剪好的影片」那一段", win.export_sections["video"].isAncestorOf(btn))
    check("檔案選單有", "檔案/時間軸匯出 EDL…" in win.menu_actions)
    check("提示講 Premiere／Resolve、丟格、素材軌不帶", all(w in btn.toolTip() for w in ("Premiere", "Resolve", "丟格", "疊加")))
    check("沒開影片：灰掉、按了不寫", not btn.isEnabled() and p.export_timeline_edl(os.path.join(tmp, "x.edl")) == ""
          and not os.path.exists(os.path.join(tmp, "x.edl")))
    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 5.5)
    wait(100)
    check("沒剪點：灰掉", not btn.isEnabled())
    p._set_manual_cuts([(2.0, 3.0)])
    wait(60)
    check("有剪點：能按", btn.isEnabled())

    # ----- 2. 匯出 -----
    p.media_fps = 29.97
    path = os.path.join(tmp, "時間軸.edl")
    check("匯出：回傳寫好的檔", p.export_timeline_edl(path) == path and os.path.exists(path), str(errors))
    text = open(path, encoding="utf-8").read()
    events = [l for l in text.split("\n") if l[:3].isdigit()]
    check("兩段（剪掉 2～3 秒）、丟格", len(events) == 2 and "FCM: DROP FRAME" in text and "TITLE: 訪談" in text, text)
    check("第二段來源從 3 秒起、記錄接在 2 秒後", events[1].split()[-4] == "00:00:03;00"
          and events[1].split()[-2] == "00:00:02;00", events[1])
    check("結果那一行寫段數、丟格、EDL 不帶素材軌", all(w in p.output_note.text() for w in ("2 段", "丟格", "素材軌")),
          p.output_note.text())
    check("〔打開資料夾〕能按、選中這個 EDL", p.reveal_btn.isEnabled() and p.last_output == path)

    p.media_fps = 25.0
    path2 = os.path.join(tmp, "25.edl")
    p.export_timeline_edl(path2)
    text2 = open(path2, encoding="utf-8").read()
    check("25 格：非丟格、結果寫 25 格／秒", "FCM: NON-DROP FRAME" in text2 and "25 格／秒" in p.output_note.text(),
          p.output_note.text())

    # ----- 3. 寫不進去 -----
    bad = os.path.join(tmp, "沒有這個資料夾", "a.edl")
    check("寫不進去：回傳空字串、講原因", p.export_timeline_edl(bad) == "" and errors and "沒有寫成" in errors[-1],
          str(errors))
    errors.clear()
    p._set_manual_cuts([])
    wait(60)
    check("剪點清掉：直接叫也不寫、講沒東西可剪", p.export_timeline_edl(os.path.join(tmp, "y.edl")) == ""
          and errors and not os.path.exists(os.path.join(tmp, "y.edl")), str(errors))
    win.close()
    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

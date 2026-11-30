# -*- coding: utf-8 -*-
"""
剪輯器 E-11b2：存檔只剩一個。
1. Ctrl+S：開著影片＝存專案（還沒存過問存到哪；存過就存回去，不問）；編輯框改到一半的先套用再存。
2. 還沒開影片（只載了字幕）：Ctrl+S 照舊存字幕。
3. Ctrl+Alt+S：存字幕（開著影片也是）；Ctrl+Shift+S 照樣存專案。Ctrl+S 只有一個有效的快捷鍵。
4. 〔存字幕〕從時間軸工具列移進匯出「字幕檔」那一段；提示講存專案已經含字幕。選單寫新的快捷鍵。
5. 四頁籤：Ctrl+S 照舊存字幕。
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
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtGui import QKeySequence  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import app as qt_app  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import project  # noqa: E402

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

    video = os.path.join(tmp, "片子.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=25", "-t", "4",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", video], check=True)
    srt = os.path.join(tmp, "片子.srt")
    with open(srt, "w", encoding="utf-8") as fp:
        fp.write("1\n00:00:00,500 --> 00:00:01,500\n第一句\n\n2\n00:00:02,000 --> 00:00:03,000\n第二句\n")

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"

    def key(k, mod):
        QTest.keyClick(win.player_panel.timeline, k, mod)
        wait(40)

    # ----- 4. 位置、提示、選單 -----
    check("〔存字幕〕在匯出「字幕檔」那一段", win.export_sections["subtitles"].isAncestorOf(p.save_btn))
    check("時間軸工具列上沒有〔存字幕〕了", not win.timeline_panel.isAncestorOf(p.save_btn))
    check("〔存字幕〕提示講存專案已經含字幕、寫 Ctrl+Alt+S", "存專案" in p.save_btn.toolTip()
          and "Ctrl+Alt+S" in p.save_btn.toolTip())
    check("〔存專案〕提示寫 Ctrl+S", "（Ctrl+S）" in p.save_project_btn.toolTip())
    check("選單：存專案寫 Ctrl+S、存字幕寫 Ctrl+Alt+S", win.menu_actions["檔案/存專案"].text().endswith("\tCtrl+S")
          and win.menu_actions["檔案/存字幕"].text().endswith("\tCtrl+Alt+S"))
    check("FEATURE_MAP：存字幕在匯出", any(path == "player_panel.save_btn" and where == "export"
                                     for _n, path, where in ed.FEATURE_MAP))
    ctrl_s = [sc for sc in win.shortcuts if sc.key() == QKeySequence("Ctrl+S") and sc.isEnabled()]
    check("Ctrl+S 只有一個有效的快捷鍵（不衝突）", len(ctrl_s) == 1, str(len(ctrl_s)))

    # ----- 2. 沒開影片 -----
    p.load_subtitles(srt)
    wait(40)
    saved_subs = []
    real_save = p.save
    p.save = lambda: saved_subs.append("subs") or True
    asked_proj = []
    p._ask_project_path = lambda suggested: asked_proj.append(suggested) or ""
    key(Qt.Key_S, Qt.ControlModifier)
    check("沒開影片：Ctrl+S 存字幕", saved_subs == ["subs"] and not asked_proj, f"{saved_subs} {asked_proj}")

    # ----- 1. 開著影片 -----
    p.open_video(video)
    wait_until(lambda: p.timeline.duration > 3.5)
    p.set_cues([{"start": 0.5, "end": 1.5, "text": "第一句"}, {"start": 2.0, "end": 3.0, "text": "第二句"}], srt)
    wait(60)
    saved_subs.clear()
    key(Qt.Key_S, Qt.ControlModifier)
    check("開著影片、還沒存過專案：Ctrl+S 問專案存到哪（不是存字幕）", len(asked_proj) == 1 and not saved_subs,
          f"{asked_proj} {saved_subs}")
    proj = os.path.join(tmp, "片子.srtproj")
    p._ask_project_path = lambda suggested: asked_proj.append(suggested) or proj
    key(Qt.Key_S, Qt.ControlModifier)
    check("選了位置：存成專案", os.path.isfile(proj) and p.project_path == os.path.abspath(proj))
    win.show_section("subtitles")
    wait(40)
    cp = win.cue_panel
    cp.table.selectRow(1)
    wait(40)
    cp.editor.setPlainText("第二句改過")
    asked_proj.clear()
    key(Qt.Key_S, Qt.ControlModifier)
    texts = [c["text"] for c in project.load(proj)[0]["cues"]]
    check("存過專案：Ctrl+S 直接存回去、不再問", not asked_proj, str(asked_proj))
    check("編輯框改到一半的先套用再存（專案裡是改過的字）", "第二句改過" in texts, str(texts))
    check("Ctrl+S 存專案時不存字幕檔", not saved_subs, str(saved_subs))

    # ----- 3. Ctrl+Alt+S、Ctrl+Shift+S -----
    key(Qt.Key_S, Qt.ControlModifier | Qt.AltModifier)
    check("Ctrl+Alt+S：存字幕（開著影片也是）", saved_subs == ["subs"], str(saved_subs))
    p.save = real_save
    os.remove(proj)
    key(Qt.Key_S, Qt.ControlModifier | Qt.ShiftModifier)
    check("Ctrl+Shift+S：照樣存專案", os.path.isfile(proj))
    win.close()

    # ----- 5. 四頁籤 -----
    win2 = qt_app.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win2.tabs.setCurrentIndex(1)
    win2.show()
    wait(60)
    p2 = win2.player_panel
    p2._ask_discard = lambda *a: "discard"
    p2._ask_project_discard = lambda *a: "discard"
    p2.open_video(video)
    wait_until(lambda: p2.timeline.duration > 3.5)
    p2.set_cues([{"start": 0.5, "end": 1.5, "text": "四頁籤改過"}], srt)
    four = []
    p2._ask_project_path = lambda suggested: four.append("project") or ""
    win2.activateWindow()
    p2.timeline.setFocus()
    wait(40)
    QTest.keyClick(p2.timeline, Qt.Key_S, Qt.ControlModifier)
    wait(60)
    check("四頁籤：Ctrl+S 照舊存字幕（字幕檔寫進去了、沒問專案）",
          "四頁籤改過" in open(srt, encoding="utf-8").read() and not four, str(four))
    win2.close()

    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

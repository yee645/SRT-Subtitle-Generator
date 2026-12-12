# -*- coding: utf-8 -*-
"""
剪輯器 E-17j：字幕頁沒有字幕時那一行用剪輯器的說法。

之前寫「在播放器那邊按「載入字幕」或「開專案…」」（四頁籤的說法），剪輯器裡沒有「播放器那邊」，也沒講最常用的〔生成字幕…〕。
1. 剪輯器、沒有字幕：那一行是 CUE_EMPTY_HINT，不寫「播放器那邊」。
2. 寫到的按鈕名字是真的，在講的地方：〔生成字幕…〕在字幕頁上面、〔載入字幕〕在左邊「媒體」、〔新增一句〕在字幕頁。
3. 有字幕後換成平常那一行；字幕刪光又回來。
4. 四頁籤照舊（原本那一句）。
"""
import copy
import os
import shutil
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過字幕頁空狀態")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import app as qt_app  # noqa: E402
    from gui_qt import cue_panel as cp  # noqa: E402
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

    def close(w):
        w.player_panel._ask_discard = lambda *a: "discard"
        w.player_panel._ask_project_discard = lambda *a: "discard"
        w.player_panel.shutdown()
        w.close()

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    win.show_section("subtitles")
    wait(100)
    p, panel = win.player_panel, win.cue_panel
    # ----- 1 -----
    check("沒有字幕：那一行是剪輯器的說法", panel.note.text() == ed.CUE_EMPTY_HINT, panel.note.text())
    check("不寫「播放器那邊」", "播放器那邊" not in panel.note.text())
    # ----- 2 -----
    gen, subs, add = p.generate_btn.text(), p.subs_btn.text(), panel.add_btn.text()
    check("寫到的〔生成字幕…〕是真的按鈕名字", f"〔{gen}〕" in ed.CUE_EMPTY_HINT, gen)
    check("〔生成字幕…〕真的在字幕頁", win.left_pages["subtitles"].isAncestorOf(p.generate_btn))
    check("寫到的〔載入字幕〕是真的、在左邊「媒體」", f"左邊「媒體」按〔{subs}〕" in ed.CUE_EMPTY_HINT
          and win.left_pages["media"].isAncestorOf(p.subs_btn), subs)
    check("寫到的〔新增一句〕是真的、在字幕頁", f"〔{add}〕" in ed.CUE_EMPTY_HINT
          and win.left_pages["subtitles"].isAncestorOf(panel.add_btn), add)
    # ----- 3 -----
    p.set_cues([{"start": 0.5, "end": 1.5, "text": "大家好"}])
    wait(60)
    check("有字幕：換成平常那一行", panel.note.text() != ed.CUE_EMPTY_HINT and "播放器那邊" not in panel.note.text(),
          panel.note.text())
    p.set_cues([])
    wait(60)
    check("字幕刪光：又回到空的那一行", panel.note.text() == ed.CUE_EMPTY_HINT, panel.note.text())
    close(win)
    # ----- 4 -----
    tabs = qt_app.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    tabs.show()
    wait(80)
    check("四頁籤照舊", tabs.cue_panel.note.text() == cp.EMPTY_HINT, tabs.cue_panel.note.text())
    close(tabs)
    wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("字幕頁空狀態（E-17j）測試全數通過。")

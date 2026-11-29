# -*- coding: utf-8 -*-
"""
剪輯器版面 E-9p：智慧剪輯的空狀態（editor-ui-review 清單第 6 條）。

之前還沒分析時，段落色條（40px）與圖例（精彩、一般、待審視、冷場＋統計）是空的，〔開始分析〕下面空出一大塊。
1. 剪輯器、還沒分析：色條與圖例藏起來，段落清單的標題緊接在〔開始分析〕那一列下面。
2. 分析完（真的跑一次）：色條與圖例露出來，統計有字。
3. 改篩選、切換保留（清單重畫）時照樣露著。
4. 四頁籤照舊：還沒分析時色條與圖例也在。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過智慧剪輯的空狀態")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import app as qt_app  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import exporter  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, limit=60000):
        waited = 0
        while not cond() and waited < limit:
            wait(50)
            waited += 50
        return cond()

    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=22050", "-t", "20", "-pix_fmt", "yuv420p",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", main], check=True)
    srt = os.path.join(tmp, "main.srt")
    exporter.export([{"start": 1.0, "end": 4.0, "text": "大家好今天要來介紹這台新的相機"},
                     {"start": 8.0, "end": 11.0, "text": "天啊這個畫質也太誇張了吧！真的超級無敵厲害！"},
                     {"start": 15.0, "end": 18.0, "text": "最後總結一下這台相機值得買"}], srt)

    def y_of(w, root):
        return w.mapTo(root, w.rect().topLeft()).y()

    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    rp = win.review_panel
    win.show_section("smart")
    wait(50)
    strip, legend = win.smart_result_rows
    # ----- 1 -----
    check("（準備）圖例那一列是 stats_label 所在的那一排、不是整個面板", legend is not rp and legend.isAncestorOf(rp.stats_label))
    check("還沒分析：段落色條藏起來", not strip.isVisible())
    check("還沒分析：圖例藏起來", not legend.isVisible())
    gap = y_of(rp.list_title, rp) - (y_of(rp.analyze_btn, rp) + rp.analyze_btn.height())
    check("還沒分析：段落清單標題緊接在〔開始分析〕下面（≤ 24px）", 0 <= gap <= 24, gap)

    # ----- 2 -----
    p = win.player_panel
    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 0)
    p.load_subtitles(srt)
    wait(300)
    win.show_section("smart")
    check("（準備）開始分析", rp.start_analysis() is True)
    check("（準備）分析完", wait_until(lambda: not rp.busy()) and bool(rp.items), len(rp.items))
    wait(50)
    check("分析完：段落色條露出來", strip.isVisible() and strip.height() == 40)
    check("分析完：圖例露出來、統計有字", legend.isVisible() and rp.stats_label.text().startswith("保留"),
          rp.stats_label.text())
    check("分析完：色條在〔開始分析〕與清單標題之間",
          y_of(rp.analyze_btn, rp) < y_of(strip, rp) < y_of(rp.list_title, rp))

    # ----- 3 -----
    rp.repopulate()
    wait(30)
    check("清單重畫後照樣露著", strip.isVisible() and legend.isVisible())

    # ----- 4 -----
    tabs = qt_app.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    tabs.resize(1440, 900)
    tabs.show()
    tabs.tabs.setCurrentIndex(0)
    wait(80)
    trp = tabs.review_panel
    check("四頁籤：還沒分析時色條也在（照舊）", not trp.items and trp.strip.isVisible() and trp.stats_label.isVisible())

    for w in (win, tabs):
        w.player_panel._ask_discard = lambda *a: "discard"
        w.player_panel._ask_project_discard = lambda *a: "discard"
        w.player_panel.shutdown()
        w.close()
    wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("智慧剪輯的空狀態（E-9p）測試全數通過。")

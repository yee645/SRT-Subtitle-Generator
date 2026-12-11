# -*- coding: utf-8 -*-
"""
剪輯器版面 E-17b：屬性面板「專案」頁的空狀態（editor-ui-review 清單第 6 條）。

之前還沒開影片時，主片段那一排音量、亮度、裁切、旋轉全是停用的控制項，看起來像壞掉。
1. 還沒開影片：一句「開啟影片後…」＋〔開啟影片…〕；主片段、剪點、切片籃那些控制項都藏起來。
2. 〔開啟影片…〕跟頂列〔開專案〕旁邊那顆開影片是同一個動作。
3. 開了影片：空狀態藏起來，控制項露出來（主片音量、畫面比例、〔一鍵剪口播〕看得到）。
4. 四頁籤照舊（沒有這個空狀態）。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過屬性面板空狀態")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

    import config  # noqa: E402
    from gui_qt import app as qt_app  # noqa: E402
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

    def wait_until(cond, limit=60000):
        waited = 0
        while not cond() and waited < limit:
            wait(50)
            waited += 50
        return cond()

    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=22050", "-t", "5", "-pix_fmt", "yuv420p",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", main], check=True)

    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    win.inspector_stack.setCurrentWidget(win.inspector_pages["project"])
    wait(30)
    inner = (p.main_volume_spin, p.aspect_combo, p.talk_btn, win.main_picture, win.basket_list)
    # ----- 1 -----
    check("還沒開影片：空狀態看得到", win.inspector_empty.isVisible())
    check("還沒開影片：那句話寫了開影片後可以調什麼", ed.INSPECTOR_EMPTY_TEXT.startswith("開啟影片後")
          and any(lab.text() == ed.INSPECTOR_EMPTY_TEXT and lab.isVisible()
                  for lab in win.inspector_empty.findChildren(type(win.timeline_empty_label))))
    check("還沒開影片：〔開啟影片…〕看得到、可以按", win.inspector_open_btn.isVisible()
          and win.inspector_open_btn.isEnabled())
    check("還沒開影片：主片段、剪點、切片籃的控制項都藏起來", not any(w.isVisible() for w in inner),
          [type(w).__name__ for w in inner if w.isVisible()])
    check("回傳是空狀態", win._sync_inspector_empty() is True)

    # ----- 2 -----
    calls = []
    # 不真的開檔案視窗：把 open_btn 原本接的動作換掉，只記有沒有被按
    try:
        p.open_btn.clicked.disconnect()
    except (RuntimeError, TypeError):
        pass
    p.open_btn.clicked.connect(lambda *_a: calls.append(1))
    win.inspector_open_btn.click()
    check("〔開啟影片…〕＝開影片那顆按鈕的動作", calls == [1], calls)

    # ----- 3 -----
    p.open_video(main)
    check("（準備）片子開了", wait_until(lambda: p.timeline.duration > 0))
    wait(80)
    check("開了影片：空狀態藏起來", not win.inspector_empty.isVisible())
    check("開了影片：控制項露出來", all(w.isVisible() for w in inner),
          [type(w).__name__ for w in inner if not w.isVisible()])
    check("回傳不是空狀態", win._sync_inspector_empty() is False)

    # ----- 4 -----
    tabs = qt_app.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    check("四頁籤：沒有這個空狀態", not tabs.findChildren(QWidget, "inspectorEmpty"))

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
print("屬性面板空狀態（E-17b）測試全數通過。")

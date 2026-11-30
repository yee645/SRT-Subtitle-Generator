# -*- coding: utf-8 -*-
"""
剪輯器 E-10d：剪後條（預覽下面那一條：剪掉的地方收起來、保留片段接在一起）。規則在 test_cutview.py。
1. 沒有剪點：藏起來。
2. 剪了（X 或刪主片片段）：出現，寫剪後多長、剪掉幾秒、幾個接點；每段一塊、接點畫在對的位置。
3. 播放頭：照剪後的位置畫；在剪掉的地方時寫在接縫上。
4. 點剪後條：跳到對應的原片秒數（不會跳進剪掉的地方）。
5. 剪點全停用、復原到沒有剪點：又藏起來。
6. 深淺兩色都照色票畫（取色），字沒有被截掉。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過剪後條（規則本身在 test_cutview.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QPoint, Qt, QTimer  # noqa: E402
    from PySide6.QtGui import QColor, QFontMetrics  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import designtokens  # noqa: E402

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

    video = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25", "-t", "10",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", video], check=True)

    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.apply_editor_theme("dark")  # 預設設定是淺色：先換深色，第 6 節再換淺色
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    strip = win.cut_strip

    def seek(seconds):
        p.player.setPosition(int(seconds * 1000))
        wait_until(lambda: abs(p.player.position() - seconds * 1000) < 50, 5000)
        wait(40)

    def pixel(x, y=None):
        img = strip.grab().toImage()
        return QColor(img.pixel(int(x), int(strip.height() / 2 if y is None else y)))

    check("沒開影片：剪後條藏著", not strip.isVisible())
    check("剪後條在預覽區（播放進度條下面）", win.preview_panel.isAncestorOf(strip))
    p.open_video(video)
    wait_until(lambda: p.timeline.duration > 9.5)
    wait(100)
    dur = round(p.media_duration(), 3)
    check("開了影片、沒有剪點：照樣藏著", not strip.isVisible())

    # ----- 2. 剪了 -----
    p._set_manual_cuts([(2.0, 3.5), (8.0, 9.0)])
    wait(60)
    check("剪了：剪後條出現", strip.isVisible())
    check("三段、接在一起", [seg[:2] for seg in strip.view["segments"]] == [(0.0, 2.0), (2.0, 6.5), (6.5, round(dur - 2.5, 3))],
          str(strip.view))
    seek(1.0)
    check("左邊寫剪後位置、剪後多長、剪掉幾秒、幾個接點",
          strip.label_text() == f"剪後 0:01.0／0:{dur - 2.5:04.1f}　剪掉 2.5 秒・2 個接點", strip.label_text())
    metrics = QFontMetrics(strip.label_font())
    check("字沒有被截掉（條從字的後面才開始）",
          strip.bar_rect().left() >= metrics.horizontalAdvance(strip.label_text()), str(strip.bar_rect()))
    bar = strip.bar_rect()
    join = strip.x_for(2.0)
    check("接點的 x 照剪後秒數比例", abs(join - (bar.left() + bar.width() * 2.0 / (dur - 2.5))) < 0.5)
    t = {k: QColor(v) for k, v in designtokens.TOKENS["dark"].items()}
    check("接點畫剪點的紅（色票 track.cut）", pixel(join).name() == t["track.cut"].name(), pixel(join).name())
    check("保留片段畫畫面軌的顏色（色票 track.video）", pixel(strip.x_for(0.5)).name() == t["track.video"].name(),
          pixel(strip.x_for(0.5)).name())

    # ----- 3. 播放頭 -----
    seek(5.0)
    after, in_cut = strip.after_position()
    check("播放頭在保留片段裡：照剪後的位置（5 秒 → 剪後 3.5 秒）", after == 3.5 and not in_cut)
    check("播放頭畫在剪後的位置（強調色）", pixel(strip.x_for(3.5), 2).name() == t["accent"].name(),
          pixel(strip.x_for(3.5), 2).name())
    seek(2.7)
    after, in_cut = strip.after_position()
    check("播放頭在剪掉的地方：畫在接縫上、標成剪掉", after == 2.0 and in_cut)

    # ----- 4. 點剪後條 -----
    QTest.mouseClick(strip, Qt.LeftButton, Qt.NoModifier, QPoint(int(strip.x_for(3.0)), strip.height() // 2))
    wait(100)
    check("點剪後 3 秒：跳到原片 4.5 秒（跳過 2～3.5 剪掉的那段）", abs(p.player.position() - 4500) < 60,
          str(p.player.position()))
    QTest.mouseClick(strip, Qt.LeftButton, Qt.NoModifier, QPoint(int(strip.x_for(6.6)), strip.height() // 2))
    wait(100)
    check("點第三段：跳到原片 9 秒之後", 9000 <= p.player.position() <= 9300, str(p.player.position()))
    QTest.mouseClick(strip, Qt.LeftButton, Qt.NoModifier, QPoint(5, strip.height() // 2))
    wait(100)
    check("點在左邊的字上：當作剪後 0 秒", p.player.position() < 60, str(p.player.position()))

    # ----- 5. 又藏起來 -----
    for i, m in enumerate(p.cut_plan["marks"]):
        p.timeline.cutMarkToggled.emit(i, False)
    wait(40)
    check("剪點全停用：藏起來", not strip.isVisible())
    for i, m in enumerate(p.cut_plan["marks"]):
        p.timeline.cutMarkToggled.emit(i, True)
    wait(40)
    check("再啟用：出現", strip.isVisible())
    p.undo()
    wait(40)
    check("復原到沒有剪點：藏起來", p.manual_cuts == [] and not strip.isVisible())

    # ----- 6. 淺色 -----
    p._set_manual_cuts([(2.0, 3.5)])
    win.apply_editor_theme("light")
    wait(60)
    lt = {k: QColor(v) for k, v in designtokens.TOKENS["light"].items()}
    check("換淺色：接點照淺色色票", pixel(strip.x_for(2.0)).name() == lt["track.cut"].name(),
          pixel(strip.x_for(2.0)).name())
    p._ask_discard = lambda *a: "discard"  # 剪過沒存：關視窗會問，測試直接放棄
    p._ask_project_discard = lambda *a: "discard"
    win.close()

    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

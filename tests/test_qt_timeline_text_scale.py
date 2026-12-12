# -*- coding: utf-8 -*-
"""
剪輯器版面 E-18j：時間軸上的字跟著字級放大。

之前「大／特大」字級只放大面板與按鈕，時間軸上自己畫的字（刻度、字幕塊、素材塊、軌道名稱、剪後檢視）照舊 11～12px，
放大字級的人反而在最常看的地方最吃力。
1. 標準字級：倍數 1.0、軌道標頭寬照舊 TrackHeader.WIDTH、字幕塊的字 12px。
2. 改成特大：時間軸倍數 1.3、字幕塊的字 round(12×1.3)、剪後檢視倍數 1.3、軌道標頭跟著放寬。
3. 特大時軌道名稱不會壓到鎖頭與眼睛／喇叭（名字的右邊在開關左邊）。
4. 改回標準：都回到原本的大小。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過時間軸字級")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from PySide6.QtGui import QFont, QFontMetrics  # noqa: E402

    from gui_qt import editor as ed  # noqa: E402
    from subtitle import designtokens  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, limit=20000):
        waited = 0
        while not cond() and waited < limit:
            wait(50)
            waited += 50
        return cond()

    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25", "-t", "6",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", main], check=True)

    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p.open_video(main)
    check("（準備）片子開了", wait_until(lambda: p.timeline.duration > 0))
    p.set_cues([{"start": 0.5, "end": 2.0, "text": "大家好"}])
    wait(80)
    tl_view = p.timeline
    header = win.track_header

    def cue_px():
        _item, label = tl_view.cue_items[0]
        return label.font().pixelSize() if label is not None else None

    # ----- 1 -----
    check("標準：時間軸倍數 1.0", tl_view.text_scale == 1.0, tl_view.text_scale)
    check("標準：軌道標頭寬照舊", header.width() == tl.TrackHeader.WIDTH, header.width())
    check("標準：字幕塊的字 12px", cue_px() == 12, cue_px())

    # ----- 2 -----
    factor = designtokens.font_scale("xlarge")
    win.set_font_scale("xlarge")
    wait(100)
    check("特大：時間軸倍數跟著字級", abs(tl_view.text_scale - factor) < 1e-6, tl_view.text_scale)
    check("特大：字幕塊的字放大", cue_px() == round(12 * factor), cue_px())
    check("特大：刻度的字放大", tl_view.text_px(11) == round(11 * factor))
    check("特大：剪後檢視倍數跟著字級", abs(win.ripple_view.text_scale - factor) < 1e-6)
    check("特大：軌道標頭放寬", header.width() == round(tl.TrackHeader.WIDTH * factor), header.width())

    # ----- 3 -----
    font = QFont(header.font())
    font.setPixelSize(tl_view.text_px(designtokens.FONT_PX["small"]))
    metrics = QFontMetrics(font)
    clear = []
    for name, label, _color in tl.TRACK_HEADERS:
        lock = header.lock_rect(name)
        if lock is None:
            continue
        right = header.row_rect(name).left() + 14 + metrics.horizontalAdvance(label)
        clear.append((label, right, lock.left()))
    check("特大：軌道名稱不壓到開關", bool(clear) and all(r <= l for _n, r, l in clear), clear)

    # 時間軸自己換倍數也重畫（不靠換主題那一輪）
    tl_view.set_text_scale(1.15)
    wait(30)
    check("set_text_scale 自己就重畫字幕塊", cue_px() == round(12 * 1.15), cue_px())
    tl_view.set_text_scale(factor)
    wait(30)

    # ----- 4 -----
    win.set_font_scale("standard")
    wait(100)
    check("改回標準：倍數 1.0、字 12px、標頭寬照舊", tl_view.text_scale == 1.0 and cue_px() == 12
          and header.width() == tl.TrackHeader.WIDTH, (tl_view.text_scale, cue_px(), header.width()))

    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p.shutdown()
    win.close()
    wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("時間軸字級（E-18j）測試全數通過。")

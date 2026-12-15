# -*- coding: utf-8 -*-
"""
E-23g：在預覽上看品牌套版的浮水印（`subtitle/branding.py` 的 watermark_box、`gui_qt/brand_preview.py`）。

1. watermark_box 跟輸出的 overlay 同一套算法：寬＝畫面寬×比例、高照圖片比例、五種位置照邊距；尺寸不明回傳 None。
2. 實際套版輸出的影片：浮水印落在 watermark_box 算的位置（白色 Logo 疊在黑底上，量那幾個像素）。
3. 品牌套版那一塊有「在預覽上看浮水印位置」勾選與提示；FEATURE_MAP 有這一項；預設沒勾、預覽上不畫。
4. 勾了：預覽上畫出浮水印，位置、大小照 watermark_box 換算到預覽、透明度照設定、在字幕上面。
5. 改位置、大小：預覽跟著變；沒設浮水印圖片：不畫；取消勾選：不畫。
"""
import copy
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import branding  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


S = dict(branding.resolve_branding_settings({}), watermark_scale=0.2, watermark_margin=10)

# ----- 1 -----
check("預設位置是右下", branding.watermark_box(320, 180, 40, 20, S) == (246, 138, 64, 32),
      str(branding.watermark_box(320, 180, 40, 20, S)))
for pos, want in (("top_left", (10, 10)), ("top_right", (246, 10)), ("bottom_left", (10, 138)),
                  ("bottom_right", (246, 138)), ("center", (128.0, 74.0))):
    box = branding.watermark_box(320, 180, 40, 20, dict(S, watermark_position=pos))
    check(f"位置 {pos}", box[:2] == want and box[2:] == (64, 32), str(box))
check("尺寸不明：None", branding.watermark_box(0, 180, 40, 20, S) is None
      and branding.watermark_box(320, 180, 0, 20, S) is None)

try:
    import PySide6  # noqa: F401
except ImportError:
    PySide6 = None

if PySide6 is None or not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg（畫面部分）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import brand_preview  # noqa: E402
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

    def wait_until(cond, timeout_ms=60000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    def ff(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    main = os.path.join(tmp, "主片.mp4")
    ff("-f", "lavfi", "-i", "color=c=black:s=320x180:r=25:d=2", "-f", "lavfi", "-i", "sine=duration=2",
       "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", main)
    logo = os.path.join(tmp, "logo.png")
    ff("-f", "lavfi", "-i", "color=c=white:s=40x20", "-frames:v", "1", logo)

    # ----- 2 -----
    settings = dict(S, watermark_path=logo, watermark_opacity=1.0)
    out = branding.apply_branding(main, os.path.join(tmp, "套版.mp4"), settings=settings)
    x, y, w, h = branding.watermark_box(320, 180, 40, 20, settings)

    def luma(px, py):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "0.5", "-i", out, "-frames:v", "1", "-vf",
                              f"crop=1:1:{int(px)}:{int(py)},format=gray", "-f", "rawvideo", "-"],
                             capture_output=True).stdout
        return raw[0] if raw else -1

    check("輸出：框內是浮水印（亮）", luma(x + w / 2, y + h / 2) > 200, str(luma(x + w / 2, y + h / 2)))
    check("輸出：框左邊外面是黑的", luma(x - 4, y + h / 2) < 40, str(luma(x - 4, y + h / 2)))
    check("輸出：框上面外面是黑的", luma(x + w / 2, y - 4) < 40, str(luma(x + w / 2, y - 4)))

    # ----- 3 -----
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"
    p.open_video(main)
    wait_until(lambda: not p.video_item.nativeSize().isEmpty() and p.timeline.duration > 1.5)
    wait(200)
    box = win.output_panel.branding
    check("有勾選與提示", box.preview_box.text() == "在預覽上看浮水印位置" and "不會改到影片" in box.preview_box.toolTip())
    check("FEATURE_MAP 有這一項", any(path == "output_panel.branding.preview_box" for _n, path, _w in ed.FEATURE_MAP))
    box.path_edits["watermark_path"].setText(logo)
    check("預設沒勾：不畫", not box.preview_box.isChecked() and not p.brand_mark.isVisible())

    # ----- 4 -----
    box.scale_spin.setValue(20)
    box.margin_spin.setValue(12)
    box.opacity_spin.setValue(0.5)
    box.preview_box.setChecked(True)
    wait(50)
    mark = p.brand_mark
    frame = p._frame_rect()
    want = branding.watermark_box(320, 180, 40, 20, box.collect_settings())
    factor = frame.width() / 320.0
    check("勾了：畫出來", mark.isVisible())
    check("位置照輸出換算", mark.box == want and abs(mark.pos().x() - (frame.x() + want[0] * factor)) < 1
          and abs(mark.pos().y() - (frame.y() + want[1] * factor)) < 1, f"{mark.pos()} {want} {frame}")
    check("大小照輸出換算", abs(mark.pixmap().width() - want[2] * factor) <= 1, f"{mark.pixmap().width()} {want}")
    check("透明度照設定", abs(mark.opacity() - 0.5) < 1e-6, str(mark.opacity()))
    check("在字幕上面", mark.zValue() > p.subtitle_item.zValue() and mark.zValue() == brand_preview.BRAND_Z)

    # ----- 5 -----
    before = mark.pos()
    box.position_combo.setCurrentIndex(box.position_combo.findData("top_left"))
    wait(50)
    check("改位置：預覽跟著變", mark.pos() != before and abs(mark.pos().x() - (frame.x() + 12 * factor)) < 1,
          f"{before} → {mark.pos()}")
    width = mark.pixmap().width()
    box.scale_spin.setValue(40)
    wait(50)
    check("改大小：預覽跟著變", mark.pixmap().width() > width * 1.5, f"{width} → {mark.pixmap().width()}")
    win.resize(1200, 800)
    wait(200)
    frame2 = p._frame_rect()
    check("視窗換大小：照新的預覽重排", abs(mark.pixmap().width() - frame2.width() * 0.4) <= 2,
          f"{mark.pixmap().width()} {frame2.width()}")
    box.path_edits["watermark_path"].setText("")
    wait(50)
    check("沒設浮水印圖片：不畫", not mark.isVisible())
    box.path_edits["watermark_path"].setText(logo)
    box.preview_box.setChecked(False)
    wait(50)
    check("取消勾選：不畫", not mark.isVisible())

    p.shutdown()
    win.close()
    wait(50)

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

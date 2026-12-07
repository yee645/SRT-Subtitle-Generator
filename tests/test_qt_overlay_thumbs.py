# -*- coding: utf-8 -*-
"""
剪輯器 E-12n：時間軸上的疊加塊鋪縮圖（照剪映的畫中畫塊）。

1. 圖片：馬上鋪滿整塊、每格同一張、從塊的開頭鋪起、最後一格截在塊尾、底下留一條塊的顏色；看得到那張圖的顏色；
   檔名底下墊一塊（塊的顏色）、在縮圖上面。
2. 影片：背景抽好縮圖條後鋪上；照進點取那幾秒的畫面（進點 1 秒：前段綠、後段藍）；改進點跟著換；同一支只抽一次。
3. 抽不到（不是影片）：不鋪、不墊、不當掉、不再抽。
4. 兩套主題：墊底是塊的顏色（半透明），換主題跟著換。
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
    from PySide6.QtCore import QEventLoop, QPoint, QPointF, QTimer, Qt  # noqa: E402
    from PySide6.QtGui import QImage, QPainter  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QGraphicsItem  # noqa: E402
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

    def wait_until(cond, timeout_ms=30000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    def make_video(name):
        path = os.path.join(tmp, name)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x0000ff:s=320x180:r=25:d=6",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-c:v", "libx264", "-preset",
                        "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path], check=True)
        return path

    main, other = make_video("主片.mp4"), make_video("另一支.mp4")
    red = os.path.join(tmp, "紅.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=320x180", "-frames:v", "1",
                    red], check=True)
    def run(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    yellow = os.path.join(tmp, "黃.png")
    run("-f", "lavfi", "-i", "color=c=yellow:s=320x180", "-frames:v", "1", yellow)
    clip = os.path.join(tmp, "紅綠藍.mp4")  # 每秒換一個顏色：紅、綠、藍
    run("-f", "lavfi", "-i", "color=c=red:s=320x180:r=25:d=1", "-f", "lavfi", "-i", "color=c=0x00ff00:s=320x180:r=25:d=1",
        "-f", "lavfi", "-i", "color=c=blue:s=320x180:r=25:d=1", "-filter_complex", "[0][1][2]concat=n=3:v=1:a=0",
        "-c:v", "libx264", "-preset", "ultrafast", "-g", "5", "-pix_fmt", "yuv420p", clip)
    broken = os.path.join(tmp, "壞掉.mp4")
    with open(broken, "wb") as fh:
        fh.write(b"not a video")

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    win.apply_editor_theme("dark")
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p._show_project_message = lambda *a: None
    errors = []
    p._show_track_error = errors.append
    tv, header = p.timeline, win.track_header

    p.open_video(main)
    check("（準備）影片有畫面", wait_until(lambda: not p.video_item.nativeSize().isEmpty()))
    wait_until(lambda: p.media_duration() > 5.5)
    pps = tv.px_per_sec
    calls = []
    real_load = tv.overlay_thumb_loader.load
    tv.overlay_thumb_loader.load = lambda path: (calls.append(path), real_load(path))

    def block(index):
        return tv.track_items["overlays"][index]

    def pixel(index, seconds, dy=3):
        """疊加塊上第 seconds 秒的顏色（dy：離塊上緣幾像素；預設 3＝縮圖上、避開中間的檔名）。"""
        rect = block(index).rect()
        view_pt = tv.mapFromScene(QPointF(seconds * pps, rect.top() + dy))
        image = tv.viewport().grab().toImage()
        ratio = image.devicePixelRatio()
        c = image.pixelColor(int(view_pt.x() * ratio), int(view_pt.y() * ratio))
        return c.red(), c.green(), c.blue()

    def plate(index):
        kids = block(index).childItems()
        plates = [c for c in kids if c.data(0) == "label_bg"]
        labels = [c for c in kids if hasattr(c, "text") and callable(c.text)]
        return plates, labels, kids

    # ----- 1 -----
    check("（準備）加一張黃色圖片（0～2 秒）", p.add_track("overlays", yellow, at=0.0) and not errors, str(errors))
    p.tracks["overlays"][0]["duration"] = 2.0
    p.refresh_tracks()
    wait(30)
    thumbs = tv.overlay_thumb_items(0)
    rect = block(0).rect()
    check("圖片：馬上鋪縮圖", len(thumbs) >= 2, len(thumbs))
    band = tl.OVERLAY_BAND_PX
    check("從塊的開頭鋪起、格子從塊的上緣到底下那一條、一格接一格",
          abs(thumbs[0].pos().x() - rect.left()) < 0.5 and all(abs(t.pos().y() - rect.top()) < 0.5 for t in thumbs)
          and all(abs(t.pixmap().height() - (rect.height() - band)) <= 1 for t in thumbs)
          and all(abs(thumbs[i].pos().x() + thumbs[i].pixmap().width() - thumbs[i + 1].pos().x()) < 1.0
                  for i in range(len(thumbs) - 1)), [(t.pos().x(), t.pixmap().width()) for t in thumbs][:4])
    check("最後一格在塊裡開始、蓋到塊尾、超出的截掉", thumbs[-1].pos().x() < rect.right()
          and thumbs[-1].pos().x() + thumbs[-1].pixmap().width() >= rect.right() - 0.5
          and bool(block(0).flags() & QGraphicsItem.ItemClipsChildrenToShape))
    check("每格同一張（圖片）", all(t.data(1) == 0.0 for t in thumbs))
    px = pixel(0, 1.0)
    check("看得到那張圖的顏色（黃）", px[0] > 200 and px[1] > 200 and px[2] < 80, px)
    ov = tv.colors["overlays"]
    bottom = pixel(0, 1.0, dy=rect.height() - 2)
    check("底下留一條塊的顏色（一眼看得出是疊加）", band >= 3
          and sum(abs(a - b) for a, b in zip(bottom, (ov.red(), ov.green(), ov.blue()))) < 30, (bottom, ov.name()))
    plates, labels, kids = plate(0)
    check("檔名底下墊一塊、在縮圖上面、檔名在它上面", len(plates) == 1 and labels
          and kids.index(thumbs[-1]) < kids.index(plates[0]) < kids.index(labels[0]))

    p.tracks["overlays"][0]["duration"] = 0.1  # 很窄（不畫檔名）的塊：縮圖照樣截在塊尾
    p.refresh_tracks()
    wait(30)
    narrow = block(0).rect()
    check("（準備）窄到不畫檔名", narrow.width() <= 24 and not plate(0)[1], narrow.width())
    check("窄的塊：縮圖照樣鋪、超出的截掉（不會畫到塊外面）", tv.overlay_thumb_items(0)
          and bool(block(0).flags() & QGraphicsItem.ItemClipsChildrenToShape)
          and block(0).sceneBoundingRect().right() <= narrow.right() + 1.5
          and block(0).childrenBoundingRect().right() > narrow.right(), (narrow, block(0).childrenBoundingRect()))
    outside = pixel(0, (narrow.right() + 6) / pps)
    check("窄的塊：塊外面看不到那張圖", not (outside[0] > 200 and outside[1] > 200 and outside[2] < 80), outside)
    p.tracks["overlays"][0]["duration"] = 2.0
    p.refresh_tracks()
    wait(30)

    # ----- 2 -----
    check("（準備）加一段影片（3 秒開始、進點 1 秒＝綠、藍）", p.add_track("overlays", clip, at=3.0) and not errors,
          str(errors))
    p.tracks["overlays"][1].update({"in": 1.0, "out": 3.0})
    p.refresh_tracks()
    check("影片：背景抽好後鋪縮圖", wait_until(lambda: len(tv.overlay_thumb_items(1)) >= 2, 20000),
          len(tv.overlay_thumb_items(1)))
    wait(50)
    sources = [t.data(1) for t in tv.overlay_thumb_items(1)]
    check("每格對到素材的第幾秒：照進點、往右遞增", 1.0 <= sources[0] < 1.5 and sources == sorted(sources)
          and sources[-1] <= 3.0, sources)
    early, late = pixel(1, 3.2), pixel(1, 4.8)
    check("前段是綠、後段是藍", early[1] > 150 and early[0] < 80 and late[2] > 150 and late[1] < 80, (early, late))
    check("同一支只抽一次", calls.count(clip) == 1, calls)
    p.tracks["overlays"][1]["in"] = 2.0
    p.refresh_tracks()
    wait(50)
    px = pixel(1, 3.2)
    check("改進點（2 秒）：開頭換成藍", px[2] > 150 and px[1] < 80, px)
    check("改進點之後：還是只抽過一次", calls.count(clip) == 1, calls)
    check("影片的檔名也墊底", len(plate(1)[0]) == 1)

    # ----- 3 -----（片長 6 秒：放在 5～5.8 秒）
    check("（準備）加一個壞掉的影片", p.add_track("overlays", broken, at=5.0) is not None)
    if len(p.tracks["overlays"]) < 3:  # add_track 不收壞檔時直接放進時間軸
        p.tracks["overlays"].append({"path": broken, "at": 5.0, "in": 0.0, "out": 0.8})
        p.refresh_tracks()
    check("抽不到：記成 None", wait_until(lambda: tv.overlay_strips.get(broken, 0) is None, 20000))
    wait(50)
    check("抽不到：不鋪、不墊", tv.overlay_thumb_items(2) == [] and plate(2)[0] == [])
    p.refresh_tracks()
    wait(50)
    check("抽不到的不再抽", calls.count(broken) == 1, calls)

    # ----- 4 -----
    for theme in ("dark", "light"):
        win.apply_editor_theme(theme)
        wait(40)
        brush = plate(0)[0][0].brush().color()
        want = designtokens.TOKENS[theme]["track.overlay"].lstrip("#").lower()
        got = f"{brush.red():02x}{brush.green():02x}{brush.blue():02x}"
        check(f"{theme}：墊底是塊的顏色、半透明", got == want and 120 <= brush.alpha() < 255, (got, want, brush.alpha()))

    win.close()
    wait(50)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

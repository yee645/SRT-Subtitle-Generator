# -*- coding: utf-8 -*-
"""
剪輯器 E-11j1：預覽上的 9:16 直式框。

1. 檢視選單有〔顯示直式框（9:16）〕（可勾、有提示）；沒開影片勾了不畫、狀態列講要先開影片。
2. 開了 16:9 的影片：框畫在影片範圍裡、寬高比 9:16、位置照智慧剪輯的焦點；框外真的調暗（截預覽的像素：
   框外比框裡暗）、取消勾選就不畫。
3. 拖框：往右拖，拖的時候只重畫（設定不動），放開才寫回設定 shorts.focus_x、智慧剪輯的焦點數字跟著改；
   反過來改焦點數字，框跟著移。直的片子拖不動。
4. 版式換成模糊背景：虛線框住整個畫面、框外不調暗、拖不動、字寫明不用焦點。
5. 主片做了裁切（畫面調整）：框不畫、狀態列講原因；調回來又畫。只調亮度照畫。
6. 深淺色：框的顏色跟著主題的強調色；框上的字是強調色底配 accent.text（兩套都看得清楚）。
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
    from PySide6.QtCore import QEventLoop, QPointF, Qt, QTimer  # noqa: E402
    from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import theme  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from gui_qt import vertical_frame as vfm  # noqa: E402
    from subtitle import verticalframe  # noqa: E402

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

    def make(path, size):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0xc8c8c8:s={size}:r=25:d=4",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=4", "-c:v", "libx264", "-preset",
                        "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path], check=True)

    wide = os.path.join(tmp, "橫的.mp4")
    tall = os.path.join(tmp, "直的.mp4")
    make(wide, "320x180")
    make(tall, "180x320")

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["shorts"] = dict(cfg.get("shorts") or {}, mode="crop", focus_x=0.3)
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p._show_project_message = lambda *a: None
    p._show_track_error = lambda *a: None
    rp = win.review_panel
    item = p.vertical_frame
    act = win.vertical_frame_action

    # ----- 1 -----
    view_menu = [a.menu() for a in win.menuBar().actions() if a.text() == "檢視"]
    check("檢視選單有〔顯示直式框（9:16）〕", bool(view_menu) and act in view_menu[0].actions()
          and act.text() == "顯示直式框（9:16）")
    check("可勾、一開始沒勾、有提示", act.isCheckable() and not act.isChecked() and "焦點" in act.toolTip())
    act.setChecked(True)
    wait(20)
    check("沒開影片：不畫", not item.isVisible())
    check("沒開影片：狀態列講要先開影片", "開了影片" in win.statusBar().currentMessage(),
          win.statusBar().currentMessage())
    act.setChecked(False)

    # ----- 2 -----
    p.open_video(wide)
    check("影片有畫面", wait_until(lambda: not p.video_item.nativeSize().isEmpty()))
    wait(100)
    check("勾之前不畫", not item.isVisible())
    act.setChecked(True)
    wait(30)
    check("勾了：畫出來", item.isVisible())
    check("勾了：狀態列講怎麼用", "拖框改焦點" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    video = p._video_rect()
    rect = item.frame_rect()
    check("框在影片範圍裡", video.adjusted(-0.5, -0.5, 0.5, 0.5).contains(rect), (video, rect))
    check("框 9:16", abs(rect.width() / rect.height() - 9 / 16) < 0.01, rect)
    check("框高＝影片高", abs(rect.height() - video.height()) < 0.5)
    want_x = video.x() + verticalframe.frame(320, 180, 0.3)[0] * video.width()
    check("位置照焦點 0.3", abs(rect.x() - want_x) < 0.5 and item.focus_x == 0.3, (rect.x(), want_x))
    check("框上的字", item.text() == "直式 9:16｜偏左（焦點 0.30）", item.text())

    def scene_pixels():
        img = QImage(int(p.scene.width()), int(p.scene.height()), QImage.Format_RGB32)
        img.fill(QColor(0, 0, 0))
        painter = QPainter(img)
        p.scene.render(painter)
        painter.end()
        return img

    # 用框的畫法單獨畫在一張灰底上，量框裡框外的亮度（影片在 offscreen 不一定畫得出來）
    def item_pixels(it):
        img = QImage(int(p.scene.width()), int(p.scene.height()), QImage.Format_RGB32)
        img.fill(QColor(200, 200, 200))
        painter = QPainter(img)
        it.paint(painter, None)
        painter.end()
        return img

    img = item_pixels(item)
    mid_y = int(rect.y() + rect.height() * 0.7)
    inside = QColor(img.pixel(int(rect.center().x()), mid_y)).lightness()
    outside = QColor(img.pixel(int(video.right() - 3), mid_y)).lightness()
    check("框外調暗、框裡不變", inside >= 195 and outside < inside - 60, (inside, outside))
    accent = QColor(theme.tokens(win._theme)["accent"])
    edge = QColor(img.pixel(int(rect.x() + 1), mid_y))
    check("框用強調色描邊", abs(edge.red() - accent.red()) < 40 and abs(edge.blue() - accent.blue()) < 40,
          (edge.name(), accent.name()))
    check("整個場景畫得出來（不會出錯）", not scene_pixels().isNull())
    act.setChecked(False)
    wait(20)
    check("取消勾：不畫", not item.isVisible())
    act.setChecked(True)
    wait(20)

    # ----- 3 -----
    dragged, committed = [], []
    item.focusDragged.connect(dragged.append)
    p.verticalFocusChanged.connect(committed.append)
    room = verticalframe.movable(320, 180) * video.width()
    start = QPointF(rect.center())
    check("框可以拖", item.draggable())
    item._drag = (start.x(), item.focus_x)
    item.drag_to(start.x() + room * 0.4)
    check("拖的時候：框移了", item.focus_x == 0.7 and item.frame_rect().x() > rect.x(), item.focus_x)
    check("拖的時候：只重畫，設定與智慧剪輯不動",
          dragged == [0.7] and not committed and cfg["shorts"]["focus_x"] == 0.3
          and rp.shorts_focus_spin.value() == 0.3, (dragged, committed, rp.shorts_focus_spin.value()))

    class _Release:
        def __init__(self, x):
            self._pos = QPointF(x, start.y())

        def pos(self):
            return self._pos

    item.mouseReleaseEvent(_Release(start.x() + room * 0.5))
    wait(20)
    check("放開：焦點 0.8、寫回設定", item.focus_x == 0.8 and p._config["shorts"]["focus_x"] == 0.8,
          (item.focus_x, p._config.get("shorts")))
    check("放開：智慧剪輯的焦點跟著改", committed == [0.8] and abs(rp.shorts_focus_spin.value() - 0.8) < 1e-9,
          (committed, rp.shorts_focus_spin.value()))
    check("智慧剪輯輸出用的設定也是 0.8", rp.shorts_settings()["focus_x"] == 0.8)
    rp.shorts_focus_spin.setValue(0.1)
    wait(10)
    check("改焦點數字：框跟著移", item.focus_x == 0.1 and "偏左" in item.text())
    check("改數字不會反過來送 verticalFocusChanged", committed == [0.8], committed)

    class _Press:
        def __init__(self, pt):
            self._pos, self.accepted = QPointF(pt), None

        def pos(self):
            return self._pos

        def accept(self):
            self.accepted = True

        def ignore(self):
            self.accepted = False

    fr = item.frame_rect()
    outside_press = _Press(QPointF(video.right() - 2, fr.center().y()) if fr.right() < video.right() - 4
                           else QPointF(video.x() + 2, fr.center().y()))
    item.mousePressEvent(outside_press)
    check("按在框外：不接（不拖）", outside_press.accepted is False and item._drag is None)
    inside_press = _Press(fr.center())
    item.mousePressEvent(inside_press)
    check("按在框裡：接住準備拖", inside_press.accepted is True and item._drag is not None)
    item._drag = None

    # ----- 4 -----
    rp.shorts_mode_box.setCurrentIndex([rp.shorts_mode_box.itemData(i) for i in
                                        range(rp.shorts_mode_box.count())].index("blur"))
    wait(10)
    mid = item.frame_rect()
    check("模糊背景：虛線框住整個畫面", abs(mid.width() - video.width()) < 0.5 and abs(mid.x() - video.x()) < 0.5,
          (mid, video))
    img = item_pixels(item)
    check("模糊背景：不調暗（整個畫面都會放進去）",
          QColor(img.pixel(int(video.right() - 6), int(video.y() + video.height() * 0.7))).lightness() >= 195)
    check("模糊背景：拖不動、字寫明", not item.draggable() and item.text() == vfm.BLUR_NOTE)
    rp.shorts_mode_box.setCurrentIndex([rp.shorts_mode_box.itemData(i) for i in
                                        range(rp.shorts_mode_box.count())].index("crop"))
    wait(10)
    check("換回裁切：可以拖、焦點照舊", item.draggable() and item.focus_x == 0.1)

    # ----- 5 -----
    p.set_main_adjust({"crop": [0.1, 0.0, 0.8, 1.0]})
    wait(30)
    check("主片裁切過：不畫", not item.isVisible())
    win.set_vertical_frame(True)
    check("主片裁切過：狀態列講原因", "裁切" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    p.set_main_adjust({})
    wait(30)
    check("調回來：又畫", item.isVisible())
    p.set_main_adjust({"brightness": 0.2})
    wait(30)
    check("只調亮度：照畫", item.isVisible())
    p.set_main_adjust({})

    # ----- 6 -----
    for name in ("dark", "light"):
        win.apply_editor_theme(name)
        wait(10)
        img = item_pixels(item)
        fr = item.frame_rect()
        edge = QColor(img.pixel(int(fr.x() + 1), int(fr.y() + fr.height() * 0.7)))
        accent = QColor(theme.tokens(name)["accent"])
        tokens = theme.tokens(name)
        label_px = [QColor(img.pixel(x, int(fr.y() + 5))) for x in range(int(fr.x() + 6), int(fr.x() + 80))]
        on_accent = sum(1 for c in label_px if c.name() == QColor(tokens["accent"]).name())
        check(f"{name}：框上的字是強調色底（字用 accent.text）", on_accent >= len(label_px) * 0.5,
              (on_accent, len(label_px)))
        check(f"{name}：框是這個主題的強調色",
              abs(edge.red() - accent.red()) < 40 and abs(edge.green() - accent.green()) < 40
              and abs(edge.blue() - accent.blue()) < 40, (edge.name(), accent.name()))

    # ----- 3b：直的片子 -----
    p.open_video(tall)
    check("直的片子有畫面", wait_until(lambda: p.video_item.nativeSize().height() > p.video_item.nativeSize().width()))
    wait(100)
    check("直的片子：框就是整個畫面、拖不動",
          item.isVisible() and not item.draggable()
          and abs(item.frame_rect().width() - p._video_rect().width()) < 0.5)

    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("全部通過")

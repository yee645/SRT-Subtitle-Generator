# -*- coding: utf-8 -*-
"""
剪輯器 E-13e1：主片的畫面特效（屬性面板「畫面特效」、播放器預覽、輸出、專案）。

1. 屬性面板：專案頁「畫面特效」一節，八種各一列（勾選＋強度、有提示）；沒開影片時不能改。
2. 勾黑白：播放器記下來、預覽掛上效果、資訊列寫「特效 黑白 100%」、可以輸出多軌；改強度、取消勾都跟著改；
   全部拿掉：效果拿下來。只開銳利：記著、能輸出，但預覽不掛效果（看不出來）。
3. 預覽的近似：同一張圖用 ffmpeg（vfx.filters）與預覽（apply_effects）套，顏色差不多（黑白、懷舊、冷暖色、
   高對比）；暈影兩邊都是角落暗、中間不變；模糊兩邊都把分界糊開。
4. 輸出：主片那一段（多軌輸出、剪後輸出、切片籃）都帶著特效。
5. 存專案再開：特效還在、屬性面板照它擺；換一支影片：清掉。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg（規則與輸出在 test_vfx.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import picture_preview as pp  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import clipbasket, vfx  # noqa: E402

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

    def video(name, color):
        path = os.path.join(tmp, name)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={color}:size=320x180:rate=25:d=4",
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", path], check=True)
        return path

    main = video("main.mp4", "0x208040")
    other = video("other.mp4", "0x402080")

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "dark"
    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"
    fx = win.main_effects

    # ----- 1 -----
    check("屬性面板專案頁有「畫面特效」", ed.region(win, "inspector").isAncestorOf(fx)
          and win.inspector_pages["project"].isAncestorOf(fx))
    check("八種各一列、名稱與提示照 vfx", [fx.checks[k].text() for k in vfx.KINDS] == list(vfx.KINDS.values())
          and all(fx.checks[k].toolTip() == vfx.TIPS[k] for k in vfx.KINDS))
    check("強度 1～100%、預設照 vfx", all(fx.spins[k].minimum() == 1 and fx.spins[k].maximum() == 100
                                       and fx.spins[k].value() == vfx.DEFAULT_AMOUNT[k] for k in vfx.KINDS))
    check("沒開影片：不能改", not fx.isEnabled())
    check("沒開影片：改了也不收", p.set_main_effects([{"kind": "mono"}]) == [] and p.main_effects == [])

    p.open_video(main)
    wait_until(lambda: p.player.duration() > 0)
    wait(100)
    check("開了影片：能改、一開始都沒勾、強度不能改、〔全部拿掉〕停用", fx.isEnabled()
          and not any(c.isChecked() for c in fx.checks.values())
          and not any(s.isEnabled() for s in fx.spins.values()) and not fx.clear_btn.isEnabled())

    # ----- 2 -----
    fx.checks["mono"].setChecked(True)
    check("勾黑白：播放器記下來", p.main_effects == [{"kind": "mono", "amount": 100}], p.main_effects)
    check("勾了：那一格強度能改、〔全部拿掉〕能按", fx.spins["mono"].isEnabled() and fx.clear_btn.isEnabled())
    check("預覽掛上效果、照特效", p.picture_effect is not None and p.picture_effect.effects() == p.main_effects
          and p.video_item.graphicsEffect() is p.picture_effect)
    check("資訊列寫出特效", "特效 黑白 100%" in p._track_summary(), p._track_summary())
    check("可以輸出多軌", p.main_changed() and p.assemble_btn.isEnabled())
    fx.spins["mono"].setValue(40)
    check("改強度", p.main_effects == [{"kind": "mono", "amount": 40}] and p.picture_effect.effects() == p.main_effects)
    fx.checks["vignette"].setChecked(True)
    check("再勾暈影：兩個都在、照順序", [i["kind"] for i in p.main_effects] == ["mono", "vignette"])
    fx.checks["mono"].setChecked(False)
    check("取消勾黑白：拿掉、強度那格停用", p.main_effects == [{"kind": "vignette", "amount": 50}]
          and not fx.spins["mono"].isEnabled())
    fx.clear_btn.click()
    check("全部拿掉：清單空的、效果拿下來", p.main_effects == [] and p.picture_effect is None
          and p.video_item.graphicsEffect() is None and not fx.checks["vignette"].isChecked())
    check("全部拿掉：不再算改過主片", not p.main_changed())
    fx.checks["sharpen"].setChecked(True)
    check("只開銳利：記著、能輸出", p.main_effects == [{"kind": "sharpen", "amount": 50}] and p.main_changed())
    check("只開銳利：預覽不掛效果（看不出來）", p.picture_effect is None)
    p.set_main_adjust({"saturation": 0.5})
    check("調了顏色又有銳利：掛效果、特效照樣帶著", p.picture_effect is not None
          and p.picture_effect.effects() == [{"kind": "sharpen", "amount": 50}])
    p.set_main_adjust({})
    errors = []
    p._show_track_error = errors.append  # 原本跳出警告視窗（會等人按）
    check("不合理的清單：不收、原本的留著", p.set_main_effects([{"kind": "blur", "amount": 0}])
          == [{"kind": "sharpen", "amount": 50}])
    check("不合理：講哪裡不對", len(errors) == 1 and "模糊" in errors[0] and "1～100" in errors[0], errors)
    p.set_main_effects([{"kind": "warm", "amount": 30}, {"kind": "blur", "amount": 20, "on": False}])
    wait(20)
    check("從播放器改（例如開專案）：屬性面板照著填，關著的顯示成沒勾、強度照記的",
          fx.checks["warm"].isChecked() and fx.spins["warm"].value() == 30
          and not fx.checks["blur"].isChecked() and fx.spins["blur"].value() == 20
          and not fx.checks["sharpen"].isChecked())

    # ----- 3 -----
    def ffmpeg_color(rgb, effects):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                              f"color=c=0x{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}:size=64x36:d=0.04", "-vf",
                              ",".join(["format=rgb24"] + vfx.filters(effects, 36) + ["format=rgb24"]),
                              "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             capture_output=True, check=True).stdout
        i = (18 * 64 + 32) * 3
        return raw[i], raw[i + 1], raw[i + 2]

    def preview_color(rgb, effects):
        img = QImage(64, 36, QImage.Format_ARGB32_Premultiplied)
        img.fill(QColor(*rgb))
        c = QColor(pp.apply_effects(img, effects).pixel(32, 18))
        return c.red(), c.green(), c.blue()

    for kind, amount in (("mono", 100), ("mono", 50), ("sepia", 80), ("cool", 100), ("warm", 60), ("punch", 100)):
        effects = [{"kind": kind, "amount": amount}]
        for rgb in ((192, 96, 48), (60, 140, 200)):
            a, b = ffmpeg_color(rgb, effects), preview_color(rgb, effects)
            check(f"預覽近似 ffmpeg：{vfx.KINDS[kind]} {amount}% {rgb}", max(abs(x - y) for x, y in zip(a, b)) <= 28,
                  (a, b))
    img = QImage(160, 90, QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor(144, 144, 144))
    vig = pp.apply_effects(img, [{"kind": "vignette", "amount": 100}])
    check("預覽暈影：角落暗、中間不變", QColor(vig.pixel(1, 1)).red() < 80 and QColor(vig.pixel(80, 45)).red() == 144)
    edge = QImage(160, 90, QImage.Format_ARGB32_Premultiplied)
    edge.fill(QColor(0, 0, 0))
    painter = QPainter(edge)
    painter.fillRect(80, 0, 80, 90, QColor(255, 255, 255))
    painter.end()
    blurred = pp.apply_effects(edge, [{"kind": "blur", "amount": 100}])
    check("預覽模糊：分界兩邊混在一起、遠的地方不變", 30 < QColor(blurred.pixel(78, 45)).red() < 220
          and QColor(blurred.pixel(5, 45)).red() < 10 and QColor(blurred.pixel(155, 45)).red() > 245,
          (QColor(blurred.pixel(78, 45)).red(), QColor(blurred.pixel(5, 45)).red()))
    check("預覽：只開銳利、或全部關著，就不算有效果", not pp.has_effects([{"kind": "sharpen"}])
          and not pp.has_effects([{"kind": "mono", "on": False}]) and pp.has_effects([{"kind": "blur"}]))
    shown = p.picture_effect.frames if p.picture_effect else 0
    p.player.setPosition(1000)
    wait(400)
    check("播放器真的每一格在套", p.picture_effect is not None and p.picture_effect.frames > shown)

    def center():
        rect = p.view.mapFromScene(p.video_item.sceneBoundingRect()).boundingRect()
        c = QColor(p.view.grab().toImage().pixel(rect.center()))
        return c.red(), c.green(), c.blue()

    p.set_main_effects([])
    p.player.setPosition(1500)
    wait(400)
    plain = center()
    p.set_main_effects([{"kind": "mono"}])
    p.player.setPosition(2000)
    wait(400)
    gray = center()
    check("播放器畫面：原本是綠的、開黑白後變灰", plain[1] > plain[0] + 40 and max(gray) - min(gray) <= 6, (plain, gray))
    p.set_main_effects([{"kind": "warm", "amount": 30}, {"kind": "blur", "amount": 20, "on": False}])

    # ----- 4 -----
    clip = p._main_clip()
    check("多軌輸出的主片那一段帶著特效", clip.get("effects") == p.main_effects)
    basket = p._with_main_volume(clipbasket.clip_timeline(p.media_path, {"start": 0.5, "end": 2.0}))
    check("切片籃那一段也帶著", basket["main"][0].get("effects") == p.main_effects)
    p.set_main_effects([])
    check("沒有特效：主片那一段不寫", "effects" not in p._main_clip())
    p.set_main_effects([{"kind": "mono", "amount": 70}, {"kind": "vignette", "amount": 40}])

    # ----- 5 -----
    path = os.path.join(tmp, "fx.srtproj")
    p.save_project(path)
    check("存專案：寫著特效", p.project_state().get("effects") == p.main_effects)
    p.open_video(other)
    wait_until(lambda: p.media_path == other)
    wait(100)
    check("換一支影片：特效清掉、效果拿下來、面板也清掉", p.main_effects == [] and p.picture_effect is None
          and not fx.checks["mono"].isChecked())
    p.open_project(path)
    wait_until(lambda: p.media_path == main)
    wait(100)
    check("再開專案：特效還在", p.main_effects == [{"kind": "mono", "amount": 70}, {"kind": "vignette", "amount": 40}],
          p.main_effects)
    check("再開：屬性面板照它擺、預覽掛著", fx.checks["mono"].isChecked() and fx.spins["mono"].value() == 70
          and fx.checks["vignette"].isChecked() and p.picture_effect is not None)
    check("再開：沒有改過", not p.project_changed())
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("主片的畫面特效（E-13e1）介面測試全數通過。")

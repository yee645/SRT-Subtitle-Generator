# -*- coding: utf-8 -*-
"""
剪輯器 E-13e2b：左側「效果」區的畫面特效（拖到主片或疊加上、〔加到主片〕〔加到選取的疊加〕、主片的時間軸標記）。

規則在 test_effectdrop.py；這裡驗介面：

1. 效果區下半有畫面特效清單（十種，名稱與說明照 vfx），沒開影片不能用；〔加到選取的疊加〕要先選一段疊加。
2. 拖到畫面軌：預覽框住主片、寫「加上黑白」；放下＝主片加上黑白（預設強度）、屬性面板跟著勾、時間軸畫面軌左上角
   多一個「特效 黑白 100%」標籤、狀態列講一聲。再拖一次同一種：不變（強度照原本的）。
3. 拖到疊加軌的某一段：只改那一段（可以復原）、選到那一段；拖到疊加軌空的地方或字幕列：不改、寫原因。
4. 〔加到主片〕、〔加到選取的疊加〕；疊加軌鎖住時不能加、講原因。
5. 主片特效全部拿掉：標籤消失。存專案再開：標籤照專案。
6. 深淺主題切換不出錯。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg（規則在 test_effectdrop.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QMimeData, QPointF, Qt, QTimer  # noqa: E402
    from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import effectdrop, vfx  # noqa: E402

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

    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25:d=8",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", main], check=True)
    red = os.path.join(tmp, "red.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=320x180", "-frames:v", "1",
                    red], check=True)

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
    p._show_project_message = lambda *a: None
    errors = []
    p._show_track_error = errors.append
    fx = win.effects_panel
    t = p.timeline
    win.show_section("effects")

    # ----- 1 -----
    names = [fx.vfx_list.item(i).text() for i in range(fx.vfx_list.count())]
    check("特效清單十種、照 vfx", names == list(vfx.KINDS.values()), names)
    check("每一項的說明照 vfx", all(fx.vfx_list.item(i).toolTip() == vfx.TIPS[k] for i, k in enumerate(vfx.KINDS)))
    check("按鈕有提示", fx.main_btn.toolTip() and fx.overlay_btn.toolTip())
    check("沒開影片：不能用", not fx.vfx_list.isEnabled() and not fx.main_btn.isEnabled() and not fx.overlay_btn.isEnabled())
    check("沒開影片：直接呼叫也不加", not win.add_vfx_to_main("mono") and p.main_effects == [])

    p.open_video(main)
    wait_until(lambda: p.media_duration() > 7.5)
    wait(100)
    check("（準備）兩段疊加（0～3 秒、4～7 秒）", p.add_track("overlays", red, at=0.0)
          and p.add_track("overlays", red, at=4.0) and not errors, str(errors))
    t.select_track_item("overlays", -1)
    wait(20)
    check("開了影片：清單與〔加到主片〕能用、沒選疊加不能〔加到選取的疊加〕", fx.vfx_list.isEnabled()
          and fx.main_btn.isEnabled() and not fx.overlay_btn.isEnabled())

    # ----- 2 -----
    held = []

    def mime(code):
        data = QMimeData()
        data.setData(effectdrop.MIME, effectdrop.encode("vfx", code))
        held.append(data)
        return data

    def point(seconds, row):
        x = seconds * t.px_per_sec - t.horizontalScrollBar().value()
        y = t.row_y[row] + t.row_h[row] / 2 - t.verticalScrollBar().value()
        return QPointF(x, y)

    def enter(code, seconds, row):
        ev = QDragEnterEvent(point(seconds, row).toPoint(), Qt.CopyAction, mime(code), Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(t.viewport(), ev)
        return ev.isAccepted()

    def drop(code, seconds, row):
        enter(code, seconds, row)
        ev = QDropEvent(point(seconds, row), Qt.CopyAction, mime(code), Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(t.viewport(), ev)
        wait(30)
        return ev.isAccepted()

    check("拖到畫面軌：收", enter("mono", 2.0, "thumbs"))
    check("預覽：寫「加上黑白」", t.drop_chips() == [("thumbs", "accept", "加上黑白")], str(t.drop_chips()))
    check("預覽：提示寫主片", "主片" in t.drop_hint)
    QApplication.sendEvent(t.viewport(), QDragLeaveEvent())
    check("還沒有特效：沒有標籤", t.main_effects_chip() == "")
    drop("mono", 2.0, "thumbs")
    check("放下：主片加上黑白（預設強度）", p.main_effects == [{"kind": "mono", "amount": vfx.DEFAULT_AMOUNT["mono"]}],
          str(p.main_effects))
    check("屬性面板跟著勾", win.main_effects.checks["mono"].isChecked())
    check("畫面軌標籤", t.main_effects_chip() == "特效 黑白 100%", t.main_effects_chip())
    check("狀態列講一聲", "主片加上黑白" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    p.set_main_effects([{"kind": "mono", "amount": 40}])
    drop("mono", 5.0, "thumbs")
    check("再拖一次同一種：不變（強度照原本的）", p.main_effects == [{"kind": "mono", "amount": 40}])
    check("標籤跟著強度", t.main_effects_chip() == "特效 黑白 40%", t.main_effects_chip())

    # ----- 3 -----
    check("拖到第 2 段疊加：預覽寫加上", enter("vignette", 5.0, "overlays")
          and t.drop_chips() == [("overlays", "accept", "加上暈影")] and "第 2 段疊加" in t.drop_hint, str(t.drop_chips()))
    QApplication.sendEvent(t.viewport(), QDragLeaveEvent())
    drop("vignette", 5.0, "overlays")
    check("放下：只改第 2 段", p.tracks["overlays"][1].get("effects") == [{"kind": "vignette", "amount": 50}]
          and "effects" not in p.tracks["overlays"][0], str(p.tracks["overlays"]))
    check("選到第 2 段", t.track_selected == ("overlays", 1))
    check("主片不受影響", p.main_effects == [{"kind": "mono", "amount": 40}])
    p.undo_btn.click()
    wait(20)
    check("可以復原", "effects" not in p.tracks["overlays"][1])
    p.redo_btn.click()
    wait(20)
    before = copy.deepcopy(p.tracks["overlays"])
    enter("sepia", 3.5, "overlays")
    check("疊加軌空的地方：寫原因", t.drop_chips() == [("overlays", "refuse", "放在主片或疊加上")], str(t.drop_chips()))
    QApplication.sendEvent(t.viewport(), QDragLeaveEvent())
    drop("sepia", 3.5, "overlays")
    check("疊加軌空的地方：不改、講原因", p.tracks["overlays"] == before and "畫面軌" in win.statusBar().currentMessage())
    drop("sepia", 2.0, "cues")
    check("字幕列：不改", p.tracks["overlays"] == before and p.main_effects == [{"kind": "mono", "amount": 40}])

    # ----- 4 -----
    fx.select_vfx("warm")
    fx.main_btn.click()
    check("〔加到主片〕", [i["kind"] for i in p.main_effects] == ["mono", "warm"])
    t.select_track_item("overlays", 0, seek=False)
    wait(20)
    check("選了疊加：〔加到選取的疊加〕能按", fx.overlay_btn.isEnabled())
    fx.select_vfx("blur")
    fx.overlay_btn.click()
    check("〔加到選取的疊加〕：只加到第 1 段", p.tracks["overlays"][0].get("effects") == [{"kind": "blur", "amount": vfx.DEFAULT_AMOUNT["blur"]}])
    p.set_tracks_locked(["overlays"])
    wait(20)
    check("（準備）疊加軌鎖住", "overlays" in p.tracks_locked)
    win._sync_effects_panel()
    check("鎖住：〔加到選取的疊加〕不能按", not fx.overlay_btn.isEnabled())
    before = copy.deepcopy(p.tracks["overlays"])
    win.statusBar().clearMessage()
    check("鎖住：拖上去也不改、講原因", drop("mono", 1.0, "overlays") and p.tracks["overlays"] == before
          and "鎖住" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    p.set_tracks_locked([])
    t.select_track_item("overlays", -1)
    wait(20)
    check("沒選疊加直接呼叫：不加、講原因", not win.add_vfx_to_selected("mono") and "先在疊加軌點一段" in win.statusBar().currentMessage())

    # ----- 5 -----
    proj = os.path.join(tmp, "a.srtproj")
    check("存專案", p.save_project(proj))
    win.main_effects.clear_btn.click()
    wait(20)
    check("全部拿掉：標籤消失", p.main_effects == [] and t.main_effects_chip() == "")
    check("開專案", p.open_project(proj))
    wait_until(lambda: p.media_duration() > 7.5)
    wait(50)
    check("開專案：標籤照專案", t.main_effects_chip() == "特效 黑白 40%、暖色 50%", t.main_effects_chip())

    # ----- 6 -----
    try:
        win.apply_editor_theme("light")
        enter("mono", 2.0, "thumbs")
        QApplication.sendEvent(t.viewport(), QDragLeaveEvent())
        win.apply_editor_theme("dark")
        check("深淺主題切換不出錯", True)
    except Exception as exc:  # noqa: BLE001
        check("深淺主題切換不出錯", False, repr(exc))
    win.close()

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("效果區的畫面特效（E-13e2b）介面測試全數通過。")

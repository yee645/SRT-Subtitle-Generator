# -*- coding: utf-8 -*-
"""
剪輯器 E-13d2：屬性面板「動畫」（只改選著的那一句）。規則在 test_cueanim_each.py。

1. 選一句：屬性面板有入場、出場兩個下拉，第一項「跟著整份（整份現在是什麼）」，後面列出全部種類（有提示）。
2. 改入場浮出：只有那一句記下來、狀態列講一聲、預覽那一句動、別句不動。
3. 復原：回到跟著整份；重做又回來。
4. 字幕樣式換了：「跟著整份（…）」跟著改。整份淡入時改這句「無」：這句不動。
5. 逐字動態字幕開著：兩個下拉不能改；關掉又能改。
6. 存專案再開：那一句的動畫還在。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過每一句的動畫（規則在 test_cueanim_each.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import cueanim  # noqa: E402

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
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x208040:size=640x360:rate=30:d=8",
                    "-f", "lavfi", "-i", "sine=frequency=150:sample_rate=48000:d=8", "-c:v", "libx264",
                    "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", main], check=True)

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
    p.open_video(main)
    wait_until(lambda: p.player.duration() > 0)
    wait(100)
    p.set_cues([{"start": 1.0, "end": 3.0, "text": "第一句"}, {"start": 4.0, "end": 6.0, "text": "第二句"}])
    item = p.subtitle_item

    def at(seconds):
        p._show_at(int(round(seconds * 1000)))
        return round(item.opacity(), 3)

    def items(combo):
        return [combo.itemData(i) for i in range(combo.count())]

    # ----- 1 -----
    p.timeline.select_cue(1, seek=False)
    win.sync_inspector()
    cin, cout = win.cue_anim_in_combo, win.cue_anim_out_combo
    check("屬性面板有兩個下拉", ed.region(win, "inspector").isAncestorOf(cin) and cin.isEnabled() and cout.isEnabled())
    check("第一項跟著整份（無），後面全部種類", cin.itemText(0) == "跟著整份（無）" and items(cin) == [None, *cueanim.IN_KINDS]
          and items(cout) == [None, *cueanim.OUT_KINDS], f"{cin.itemText(0)} {items(cin)}")
    check("每一種有提示", all(cin.itemData(i, Qt.ToolTipRole) == cueanim.IN_TIPS[k] for i, k in enumerate(items(cin)) if k))
    check("一開始選跟著整份", cin.currentIndex() == 0 and cout.currentIndex() == 0)

    # ----- 2 -----
    cin.setCurrentIndex(cin.findData("rise"))
    check("只有那一句記下來", p.cues[1].get("anim_in") == "rise" and "anim_out" not in p.cues[1]
          and "anim_in" not in p.cues[0], str(p.cues))
    check("狀態列講一聲", "第 2 句：入場往上浮出" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    check("預覽：那一句動、別句不動", at(4.15) == 0.5 and at(1.15) == 1.0, f"{at(4.15)} {at(1.15)}")

    # ----- 3 -----
    p.undo()
    win.sync_inspector()
    check("復原：回到跟著整份", "anim_in" not in p.cues[1] and cin.currentIndex() == 0 and at(4.15) == 1.0)
    p.redo()
    win.sync_inspector()
    check("重做：又回來", p.cues[1].get("anim_in") == "rise" and cin.currentData() == "rise")
    cin.setCurrentIndex(0)
    check("下拉選回跟著整份：拿掉那一句的設定", "anim_in" not in p.cues[1] and at(4.15) == 1.0, str(p.cues[1]))
    p.undo()
    win.sync_inspector()
    check("再復原：浮出又回來", p.cues[1].get("anim_in") == "rise")

    # ----- 4 -----
    dlg = win.cue_panel.open_style()
    dlg.anim_in_combo.setCurrentIndex(dlg.anim_in_combo.findData("fade"))
    check("字幕樣式換了：跟著整份（淡入）", cin.itemText(0) == "跟著整份（淡入）", cin.itemText(0))
    p.timeline.select_cue(0, seek=False)
    win.sync_inspector()
    check("第一句跟著整份：淡入", at(1.15) == 0.5)
    cin.setCurrentIndex(cin.findData("none"))
    check("改這句「無」：這句不動、第二句照舊浮出", p.cues[0].get("anim_in") == "none" and at(1.05) == 1.0
          and at(4.15) == 0.5)

    # ----- 5 -----
    dlg.dynamic_combo.setCurrentIndex(dlg.dynamic_combo.findData("karaoke"))
    check("逐字動態字幕開著：不能改", not cin.isEnabled() and not cout.isEnabled())
    dlg.dynamic_combo.setCurrentIndex(dlg.dynamic_combo.findData("off"))
    check("關掉又能改", cin.isEnabled())
    dlg.close()

    # ----- 6 -----
    state = p.project_state()
    win2 = ed.EditorWindow(copy.deepcopy(cfg))
    win2.show()
    wait(50)
    p2 = win2.player_panel
    p2._ask_discard = lambda *a, **k: "discard"
    p2._ask_project_discard = lambda *a, **k: "discard"
    p2.apply_project(copy.deepcopy(state))
    wait(50)
    check("存專案再開：每一句的動畫還在", p2.cues[0].get("anim_in") == "none" and p2.cues[1].get("anim_in") == "rise",
          str(p2.cues))
    p2.timeline.select_cue(1, seek=False)
    win2.sync_inspector()
    check("再開：屬性面板照它擺", win2.cue_anim_in_combo.currentData() == "rise")
    win2.close()
    try:
        p.set_cue_anim(0, "spin")
        check("不認得的種類拋 ValueError", False)
    except ValueError:
        check("不認得的種類拋 ValueError", True)
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("每一句自己的動畫（E-13d2）介面測試全數通過。")

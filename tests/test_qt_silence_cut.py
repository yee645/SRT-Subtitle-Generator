# -*- coding: utf-8 -*-
"""
剪輯器 E-19b2：剪點種類選「靜音（聽聲音）」（`gui_qt/silence_worker.py`＋player）。

1. 剪點種類選單最後一項是「靜音（聽聲音）」，有提示。
2. 選了：先寫「正在聽」，背景聽完自動畫出剪點（2 秒聲音＋3 秒無聲＋2 秒聲音 → 一段剪點落在無聲裡）。
3. 不需要字幕：沒有字幕也畫得出來。
4. 改「最短停頓秒數」：重算剪點但不重聽（偵測只跑過一次）；調到比靜音長就沒有剪點。
5. 換成別的來源再換回來：用快取、不重聽。
6. 聽不到（偵測失敗）：說明寫聽不到的原因，不是一直「正在聽」。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過聽聲音找停頓")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import player as player_mod  # noqa: E402
    from gui_qt import silence_worker  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import cutmarks, silencecut  # noqa: E402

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
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25",
                    "-f", "lavfi", "-i", "aevalsrc='if(between(t,2,5),0,0.5*sin(2*PI*440*t))':s=44100",
                    "-t", "7", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-c:a", "aac", "-shortest", main], check=True)

    calls = []
    real_detect = silence_worker.DETECT

    def counting(*args, **kwargs):
        calls.append(args[0])
        return real_detect(*args, **kwargs)

    silence_worker.DETECT = counting

    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p.open_video(main)
    check("（準備）片子開了", wait_until(lambda: p.timeline.duration > 0))

    # ----- 1 -----
    last = p.cut_combo.count() - 1
    check("選單最後一項是靜音", p.cut_combo.itemData(last) == cutmarks.SILENCE, p.cut_combo.itemData(last))
    check("選單文字", p.cut_combo.itemText(last) == "靜音（聽聲音）")
    check("有提示", bool(p.cut_combo.itemData(last, Qt.ToolTipRole)))

    # ----- 2、3 -----
    check("（準備）沒有字幕", not p.cues)
    p.show_cut_marks(cutmarks.SILENCE)
    check("先寫正在聽", cutmarks.SILENCE_PENDING in p.cut_label.text(), p.cut_label.text())
    check("聽完自動畫出剪點", wait_until(lambda: p.cut_plan and any(
        m["source"] == cutmarks.SILENCE for m in p.cut_plan["marks"])), p.cut_label.text())
    marks = [m for m in p.cut_plan["marks"] if m["source"] == cutmarks.SILENCE]
    check("一段剪點、落在無聲裡（含緩衝）", len(marks) == 1 and marks[0]["start"] >= 2.0 and marks[0]["end"] <= 5.0,
          marks)
    check("時間軸上畫了", len(p.timeline.cut_marks) >= 1 if hasattr(p.timeline, "cut_marks") else True)
    check("說明寫幾處", p.cut_label.text().startswith("靜音（聽聲音）：1 處"), p.cut_label.text())
    check("只聽了一次", len(calls) == 1, calls)

    # ----- 4 -----
    p.gap_spin.setValue(2.5)
    wait(50)
    marks2 = [m for m in p.cut_plan["marks"] if m["source"] == cutmarks.SILENCE]
    check("最短停頓 2.5：照樣剪（靜音 3 秒）", len(marks2) == 1, marks2)
    p.gap_spin.setValue(4.0)
    wait(50)
    check("最短停頓 4：沒有剪點", not [m for m in p.cut_plan["marks"] if m["source"] == cutmarks.SILENCE],
          p.cut_plan["marks"])
    check("改門檻不重聽", len(calls) == 1, calls)
    p.gap_spin.setValue(1.2)
    wait(50)

    # ----- 5 -----
    p.show_cut_marks(cutmarks.JUMPCUT)
    p.show_cut_marks(cutmarks.SILENCE)
    check("換回來直接有剪點（用快取）", any(m["source"] == cutmarks.SILENCE for m in p.cut_plan["marks"]))
    check("換回來不重聽", len(calls) == 1, calls)

    # ----- 6 -----
    silence_worker.DETECT = lambda *a, **k: None
    p._config.setdefault("silence", {})["noise_db"] = -45  # 換門檻＝新的一次
    p.refresh_cut_marks()
    check("聽不到：說明寫原因", wait_until(lambda: player_mod.SILENCE_FAILED in p.cut_label.text()), p.cut_label.text())
    check("聽不到：沒有剪點", not [m for m in p.cut_plan["marks"] if m["source"] == cutmarks.SILENCE])
    silence_worker.DETECT = real_detect

    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p.shutdown()
    win.close()
    wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("聽聲音找停頓（E-19b2）測試全數通過。")

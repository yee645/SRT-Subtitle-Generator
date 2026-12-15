# -*- coding: utf-8 -*-
"""
剪輯器 E-23a：剪口播併入聽聲音找到的句中停頓（player 的 refresh_cut_marks／_on_silence_done）。

1. 按〔一鍵剪口播〕：先用字幕算、說明寫「正在聽聲音」；聽完自動補上句中停頓的剪點。
2. 原因寫「句中停頓（聽聲音）」；說明不再寫正在聽。
3. 聽不到聲音（沒有 ffmpeg 等）：照舊只用字幕，說明寫原因。
4. 停頓跳剪、重講照舊不聽聲音。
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
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import silence_worker  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import cutmarks  # noqa: E402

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

    main = os.path.join(tmp, "口播.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25",
                    "-f", "lavfi", "-i", "aevalsrc='if(between(t,2,4.5),0,0.5*sin(2*PI*440*t))':s=44100",
                    "-t", "8", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-c:a", "aac", "-shortest", main], check=True)
    CUES = [
        {"start": 0.0, "end": 6.0, "text": "大家好今天來講剪輯的第一步"},
        {"start": 6.1, "end": 8.0, "text": "然後匯入素材"},
    ]

    gate = {"open": False}
    real_detect = silence_worker.DETECT

    def slow(*args, **kwargs):  # 等測試放行才回傳：確認「先用字幕、聽完再補」
        while not gate["open"]:
            import time
            time.sleep(0.02)
        return real_detect(*args, **kwargs)

    silence_worker.DETECT = slow
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg.setdefault("jumpcut", {})["min_gap"] = 1.0
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p.open_video(main)
    check("（準備）片子開了", wait_until(lambda: p.timeline.duration > 7))
    p.set_cues(copy.deepcopy(CUES), os.path.join(tmp, "口播.srt"))
    wait(60)

    # ----- 1 -----
    p.talk_btn.click()
    wait(60)
    check("聽完前：先只用字幕（沒有句中停頓）",
          not any("句中停頓（聽聲音）" in m["reasons"] for m in p.cut_plan["marks"]), p.cut_plan["marks"])
    check("聽完前：說明寫正在聽", cutmarks.TALK_LISTENING in p.cut_label.text(), p.cut_label.text())
    gate["open"] = True
    check("聽完自動補上句中停頓", wait_until(lambda: any(
        "句中停頓（聽聲音）" in m["reasons"] for m in p.cut_plan["marks"])), p.cut_plan["marks"])

    # ----- 2 -----
    talk = [m for m in p.cut_plan["marks"] if "句中停頓（聽聲音）" in m["reasons"]]
    check("剪點落在無聲裡", len(talk) == 1 and talk[0]["start"] >= 2.0 and talk[0]["end"] <= 4.6, talk)
    check("來源是剪口播", all(m["source"] == cutmarks.TALK for m in talk))
    check("聽完：說明不寫正在聽", cutmarks.TALK_LISTENING not in p.cut_label.text(), p.cut_label.text())
    check("時間軸畫出來", len(p.timeline.cut_marks) == len(p.cut_plan["marks"]))

    # ----- 3 -----
    silence_worker.DETECT = lambda *a, **k: None
    p._config.setdefault("silence", {})["noise_db"] = -45  # 換門檻＝新的一次
    p.refresh_cut_marks()
    check("聽不到：說明寫只照字幕", wait_until(lambda: cutmarks.TALK_NO_AUDIO in p.cut_label.text()),
          p.cut_label.text())
    check("聽不到：沒有句中停頓", not any("句中停頓（聽聲音）" in m["reasons"] for m in p.cut_plan["marks"]))

    # ----- 4 -----
    calls = []
    silence_worker.DETECT = lambda *a, **k: calls.append(1)
    p._config["silence"]["noise_db"] = -50
    p.show_cut_marks(cutmarks.JUMPCUT)
    p.show_cut_marks(cutmarks.RETAKES)
    wait(100)
    check("停頓跳剪、重講不聽聲音", not calls, calls)
    check("停頓跳剪說明沒有聽聲音的字", cutmarks.TALK_NO_AUDIO not in p.cut_label.text())
    silence_worker.DETECT = real_detect

    p.shutdown()
    win.close()
    wait(50)

    print()
    print("FAIL:", len(failures)) if failures else print("全部通過")
    sys.exit(1 if failures else 0)

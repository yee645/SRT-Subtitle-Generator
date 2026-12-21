# -*- coding: utf-8 -*-
"""
E-28a：AI 對話框結果清單空的時候寫一行說明（`gui_qt/ai_empty.py`）。

1. 核心：沒列、沒在問、沒跑過 → 待命說明；正在問 → 回覆中說明；有列或跑過 → 不顯示。
2. 建議剪點、找精華、推薦配樂、校對字幕：一打開清單位置就有說明，寫著要按哪顆開始、哪顆套用（按鈕文字對得上）。
3. 建議剪點跑一次：回覆中改成「會陸續列在這裡」；有結果時說明藏起來、列出結果；
   再跑一次沒結果也不再出現（狀態列已經寫「沒找到」）。
4. AI 指令：步驟清單是空的時候說明畫在清單正中間、蓋滿可視區域，不算清單的一列；問過之後不再顯示。
"""
import copy
import os
import subprocess
import sys
import tempfile
import threading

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

if PySide6 is None:
    print("SKIP 這個環境沒有 PySide6")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

    import config  # noqa: E402
    from gui_qt import ai_dialog, ai_empty  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import aiassist, aicuts  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, timeout_ms=5000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(20)
            waited += 20
        return cond()

    # ----- 1 -----
    host = QLabel()
    host.setProperty("idle_text", "待命")
    check("沒列、沒在問、沒跑過：待命說明", ai_empty.sync(host, False, False, False, "回覆中") == "待命"
          and not host.isHidden() and host.text() == "待命")
    check("正在問：回覆中說明", ai_empty.sync(host, False, True, True, "回覆中") == "回覆中" and host.text() == "回覆中")
    check("有列：不顯示", ai_empty.sync(host, True, False, True) == "" and host.isHidden())
    check("跑過沒結果：不顯示", ai_empty.sync(host, False, False, True) == "" and host.isHidden())
    check("有列但還在問：不顯示", ai_empty.sync(host, True, True, True) == "")

    gates = []  # 每一次送出要等的 Event（空了就不等）
    replies = []

    class Obj:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    class FakeClient:
        def __init__(self, conn):
            self.messages = Obj(create=self._create)

        def _create(self, **kw):
            if gates:
                gates.pop(0).wait(5)
            reply = replies.pop(0) if replies else '{"cuts": []}'
            return {"stop_reason": "end_turn", "content": [{"type": "text", "text": reply}]}

    ai_dialog.CLIENT_FACTORY = FakeClient

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"
    win._save_ai_settings(aiassist.normalize({"mode": "cloud", "provider": "claude", "cloud_model": "claude-opus-5-5",
                                              "api_keys": {"claude": "sk-ant-x"}}))
    main = os.path.join(tmp, "主片.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=160x90:r=10:d=40",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", main], check=True)
    p.open_video(main)
    wait_until(lambda: p.media_duration() > 30)
    p.set_cues([{"start": i * 2.0 + 0.25, "end": i * 2.0 + 1.75, "text": f"第{i}句"} for i in range(20)], "")

    # ----- 2 -----
    openers = {"建議剪點": win.open_ai_cuts, "找精華": win.open_ai_highlights, "推薦配樂": win.open_ai_sound,
               "校對字幕": win.open_ai_proof}
    for name, opener in openers.items():
        dlg = opener()
        wait(30)
        hint = getattr(dlg, "empty_hint", None)
        ok = hint is not None and hint.isVisible()
        check(f"{name}：一打開清單位置有說明", ok)
        if not ok:
            dlg.close()
            continue
        check(f"{name}：說明在結果清單裡、排第一", dlg.list_lay.indexOf(hint) == 0 and hint.parentWidget() is dlg.list_host)
        text = hint.text()
        check(f"{name}：說明寫開始與套用的按鈕", f"〔{dlg.start_btn.text()}〕" in text
              and f"〔{dlg.apply_btn.text()}〕" in text, text)
        check(f"{name}：說明是灰字、會換行", hint.property("secondary") is True and hint.wordWrap())
        check(f"{name}：說明不擋按鈕（開始照樣能按）", dlg.start_btn.isEnabled())
        dlg.close()

    # ----- 3 -----
    dlg = win.open_ai_cuts()
    wait(30)
    hint = dlg.empty_hint
    orig_batches = aicuts.batches
    aicuts.batches = lambda cues: orig_batches(cues, 10)  # 20 句分兩批：第一批回來時還在問
    first, second = threading.Event(), threading.Event()
    gates[:] = [first, second]
    replies[:] = ['{"cuts": [{"from": 3, "to": 4, "kind": "flub", "why": "講錯重講"}]}', '{"cuts": []}']
    started = dlg.start()
    wait(60)
    check("回覆中：說明改成會陸續列在這裡", started and dlg.busy and hint.isVisible() and hint.text() == ai_empty.BUSY,
          hint.text())
    first.set()
    wait_until(lambda: len(dlg.rows) == 1)
    wait(30)
    check("第一批有結果、第二批還在問：說明已經藏起來", dlg.busy and len(dlg.rows) == 1 and hint.isHidden())
    second.set()
    wait_until(lambda: not dlg.busy)
    wait(30)
    check("問完有結果：說明藏起來、列出結果", len(dlg.rows) == 1 and hint.isHidden())
    aicuts.batches = orig_batches
    replies[:] = ['{"cuts": []}']
    dlg.start()
    wait_until(lambda: not dlg.busy)
    wait(30)
    check("再跑一次沒結果：不再出現", not dlg.rows and hint.isHidden() and "沒找到" in dlg.status.text(),
          dlg.status.text())
    dlg.close()
    again = win.open_ai_cuts()
    check("關掉再打開（同一個對話框，結果還在狀態列）：不重新出現", again is dlg and again.empty_hint.isHidden())
    again.close()

    # ----- 4 -----
    dlg = win.open_ai_command()
    wait(30)
    hint = dlg.empty_hint
    view = dlg.step_list.viewport()
    check("AI 指令：步驟清單空的時候有說明", hint.isVisible() and "〔問 AI〕" in hint.text() and "〔照做〕" in hint.text(),
          hint.text())
    check("AI 指令：說明畫在清單可視區域裡", hint.parentWidget() is view)
    check("AI 指令：說明不算清單的一列", dlg.step_list.count() == 0)
    dlg.resize(dlg.width() + 120, dlg.height() + 80)
    wait(60)
    geo = hint.geometry()
    inner = view.rect().adjusted(16, 16, -16, -16)
    check("AI 指令：說明跟著清單變大、蓋滿可視區域（四邊留 16）", geo == inner, f"{geo} {view.size()}")
    gate = threading.Event()
    gates[:] = [gate]
    replies[:] = ['{"steps": []}']
    dlg.command_edit.setText("字幕改成黃字")
    asked = dlg.ask()
    wait(60)
    check("AI 指令：回覆中改寫", asked and hint.isVisible() and hint.text() == ai_empty.COMMAND_BUSY, hint.text())
    gate.set()
    wait_until(lambda: not dlg.busy)
    wait(30)
    check("AI 指令：問過之後不再顯示", hint.isHidden())
    dlg.close()
    win.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

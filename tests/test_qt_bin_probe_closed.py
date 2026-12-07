# -*- coding: utf-8 -*-
"""
素材庫量縮圖（media_bin._Probe）與 AI 背景工作（ai_dialog.AIJob）：做完之前物件已刪（視窗關了），
做完時不能在背景執行緒丟例外。

Qt 全套偶爾印出 `RuntimeError: Signal source has been deleted`（test_qt_collect 關視窗時素材庫還在量縮圖），
跟 test_qt_fps_probe_closed.py 同一種問題、同一種驗法：
1. 物件還在：結果照常送回。
2. 物件已刪才做完：執行緒安靜結束，沒有未處理的例外。
"""
import os
import sys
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
    print("SKIP 這個環境沒有 PySide6：略過背景工作的收尾")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import shiboken6  # noqa: E402
    from PySide6.QtCore import QCoreApplication  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    from gui_qt import ai_dialog, media_bin  # noqa: E402

    app = QApplication.instance() or QApplication(sys.argv)
    errors = []
    old_hook = threading.excepthook
    threading.excepthook = lambda a: errors.append(a.exc_value)
    real_probe = media_bin.assemble_mod.probe_seconds
    gate = threading.Event()
    workers = []

    def slow(*_args):
        workers.append(threading.current_thread())
        gate.wait(10)
        return 3.0

    def pump(cond):
        for _ in range(300):
            QCoreApplication.processEvents()
            if cond():
                return True
            threading.Event().wait(0.01)
        return cond()

    media_bin.assemble_mod.probe_seconds = slow
    try:
        for label, make, start, connect in (
            ("量縮圖", media_bin._Probe, lambda o: o.start({"path": "a.m4a", "kind": "audio"}),
             lambda o, got: o.done.connect(lambda path, thumb, secs: got.append((path, secs)))),
            ("AI 背景工作", ai_dialog.AIJob, lambda o: o.start("find", slow),
             lambda o, got: o.done.connect(lambda name, result, error: got.append((name, result)))),
        ):
            # 1. 物件還在
            got = []
            gate.set()
            one = make()
            connect(one, got)
            start(one)
            check(f"{label}：物件還在，結果照常送回", pump(lambda: bool(got)) and got[0][1] == 3.0, got)
            # 2. 物件已刪才做完
            gate.clear()
            workers.clear()
            two = make()
            start(two)
            pump(lambda: bool(workers))
            shiboken6.delete(two)
            check(f"{label}：物件已刪（前提）", not shiboken6.isValid(two))
            gate.set()
            for w in workers:
                w.join(5)
            check(f"{label}：背景執行緒已結束", workers and not any(w.is_alive() for w in workers))
            check(f"{label}：物件已刪才做完，沒有未處理的例外", errors == [], errors)
    finally:
        media_bin.assemble_mod.probe_seconds = real_probe
        threading.excepthook = old_hook

if failures:
    print(f"\n{len(failures)} 項失敗")
    sys.exit(1)
print("\n背景工作收尾（素材庫量縮圖、AI）測試全數通過。")

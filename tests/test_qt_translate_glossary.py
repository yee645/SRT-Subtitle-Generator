# -*- coding: utf-8 -*-
"""
剪輯器 E-19c：翻譯視窗的術語表（`gui_qt/translate_dialog.py`）。

1. 翻譯視窗有「術語表（固定譯法）」一格，預設帶設定裡的 translate.glossary，有提示與說明。
2. 改術語表：寫進設定、說明寫幾組、用到幾組。
3. 有用到的詞條：送出前的說明多一句「術語表用到的 N 組也會一起送出」；沒用到就不寫。
4. 開始翻譯：送出的系統提示帶用到的詞條、不帶沒用到的；翻譯中術語表不能改。
"""
import copy
import json
import os
import sys
import tempfile
import threading
import types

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
    print("SKIP 這個環境沒有 PySide6：略過翻譯術語表的介面")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    calls = []
    gate = threading.Event()
    gate.set()

    class _Completions:
        def create(self, model=None, messages=None):
            batch = json.loads(messages[-1]["content"])
            calls.append({"batch": batch, "system": messages[0]["content"]})
            gate.wait(20)
            content = json.dumps(["T:" + t for t in batch], ensure_ascii=False)
            return types.SimpleNamespace(choices=[types.SimpleNamespace(
                message=types.SimpleNamespace(content=content))])

    class _OpenAI:
        def __init__(self, api_key=None, **_kw):
            self.chat = types.SimpleNamespace(completions=_Completions())

    fake = types.ModuleType("openai")
    fake.OpenAI = _OpenAI
    sys.modules["openai"] = fake

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from gui_qt import translate_dialog as td  # noqa: E402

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

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["transcription"] = dict(cfg.get("transcription") or {}, api_key="sk-test")
    cfg["translate"] = dict(cfg.get("translate") or {}, glossary="鴻海=Foxconn")
    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p.set_cues([{"start": 0.5, "end": 2.0, "text": "鴻海今天開會"}, {"start": 3.0, "end": 4.0, "text": "大家好"}])
    wait(50)
    dlg = td.TranslateDialog(p, win)
    dlg.show()
    wait(50)

    # ----- 1 -----
    check("有術語表一格、帶設定裡的", dlg.glossary_edit.toPlainText() == "鴻海=Foxconn")
    check("術語表的框標題", dlg.glossary_group.title() == "術語表（固定譯法）")
    check("有提示", "原文=譯文" in dlg.glossary_edit.toolTip())
    check("說明寫幾組、用到幾組", dlg.glossary_note.text().startswith("術語表 1 組；這份字幕用到 1 組"),
          dlg.glossary_note.text())

    # ----- 2、3 -----
    check("用到的詞條：送出前寫會一起送", "術語表用到的 1 組也會一起送出" in dlg.notice.text(), dlg.notice.text())
    dlg.glossary_edit.setPlainText("鴻海=Foxconn\n台積電=TSMC")
    wait(20)
    check("改了寫進設定", p._config["translate"]["glossary"] == "鴻海=Foxconn\n台積電=TSMC")
    check("說明跟著變", dlg.glossary_note.text().startswith("術語表 2 組；這份字幕用到 1 組"), dlg.glossary_note.text())
    dlg.glossary_edit.setPlainText("台積電=TSMC")
    wait(20)
    check("沒用到：送出前不寫術語", "術語表" not in dlg.notice.text(), dlg.notice.text())
    dlg.glossary_edit.setPlainText("鴻海=Foxconn\n台積電=TSMC")
    wait(20)

    # ----- 4 -----
    gate.clear()
    check("（準備）可以開始", dlg.start_btn.isEnabled(), dlg.notice.text())
    dlg.start()
    check("翻譯中術語表不能改", wait_until(lambda: bool(calls)) and dlg.glossary_edit.isReadOnly())
    gate.set()
    check("翻完", wait_until(lambda: not dlg.worker.busy))
    system = calls[0]["system"]
    check("系統提示帶用到的詞條", "鴻海 => Foxconn" in system, system)
    check("沒用到的不送", "TSMC" not in system, system)
    wait(50)
    check("翻完術語表可以改", not dlg.glossary_edit.isReadOnly())

    dlg.close()
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p.shutdown()
    win.close()
    wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("翻譯術語表介面（E-19c）測試全數通過。")

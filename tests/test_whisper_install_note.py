# -*- coding: utf-8 -*-
"""
E-33b：「不用金鑰也能生字幕」的說明補上安裝需求（`subtitle/transcriber.py`、`gui_qt/editor.py`）。

打包好的版本沒有內建 Whisper；說明只寫「在你的電腦上跑、不用付費」，新手照著按會卡住。

1. local_needs_install：程式裡 import 不到 whisper、也沒指定外部 Python 才要裝；指定了就不講。
2. whisper_importable 只找不載入（找不到回傳 False，不丟例外）。
3. 剪輯器〔不用金鑰也能生字幕〕：要裝時多一段（Python、openai-whisper、使用說明方式 B、〔轉寫與金鑰〕的本地 Python），
   仍以「你現在用的就是本機 Whisper。」結尾；裝好了、指定了 Python、設成 OpenAI 時不多寫。
"""
import copy
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import transcriber  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


real = transcriber.whisper_importable
# ----- 1 -----
transcriber.whisper_importable = lambda: False
check("沒有 whisper、沒指定 Python：要裝", transcriber.local_needs_install({}) is True)
check("設定是 None 也照判斷", transcriber.local_needs_install(None) is True)
check("指定了外部 Python：不講", transcriber.local_needs_install({"python_path": "C:/Python312/python.exe"}) is False)
check("只填空白不算指定", transcriber.local_needs_install({"python_path": "   "}) is True)
transcriber.whisper_importable = lambda: True
check("程式裡有 whisper：不用裝", transcriber.local_needs_install({}) is False)
transcriber.whisper_importable = real
# ----- 2 -----
sys.modules.pop("whisper", None)
check("whisper_importable 回傳布林、不載入 whisper", isinstance(real(), bool) and "whisper" not in sys.modules)

# ----- 3 -----
try:
    import PySide6  # noqa: F401
except ImportError:
    PySide6 = None
if PySide6 is None:
    print("SKIP 這個環境沒有 PySide6")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    trans = win.player_panel._config.setdefault("transcription", {})
    trans.update(use_api=False, python_path="")

    def explain(importable):
        transcriber.whisper_importable = lambda: importable
        text = win.explain_free_subtitles()
        win.free_subs_box.close()
        return text

    text = explain(False)
    check("要裝：多一段安裝說明", ed.FREE_SUBS_INSTALL in text, text)
    check("安裝說明講 Python、openai-whisper、方式 B、本地 Python",
          all(w in ed.FREE_SUBS_INSTALL for w in ("Python", "openai-whisper", "方式 B", "〔轉寫與金鑰〕", "本地 Python")))
    check("要裝：仍以「你現在用的就是本機 Whisper。」結尾", text.endswith(ed.FREE_SUBS_LOCAL_NOW.strip()), text[-40:])
    check("安裝說明在「現在用的」前面", text.index(ed.FREE_SUBS_INSTALL) < text.index(ed.FREE_SUBS_LOCAL_NOW.strip()))
    check("裝好了：不多寫", ed.FREE_SUBS_INSTALL not in explain(True))
    trans["python_path"] = "C:/Python312/python.exe"
    check("指定了外部 Python：不多寫", ed.FREE_SUBS_INSTALL not in explain(False))
    trans.update(python_path="", use_api=True)
    text = explain(False)
    check("設成 OpenAI：不多寫安裝，照舊講怎麼改回本機", ed.FREE_SUBS_INSTALL not in text
          and text.endswith(ed.FREE_SUBS_API_NOW))
    transcriber.whisper_importable = real
    win.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

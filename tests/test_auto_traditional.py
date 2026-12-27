# -*- coding: utf-8 -*-
"""
E-23b：轉寫語言「自動偵測」聽出是中文時也轉成台灣繁體（`subtitle/transcriber.py`）。

1. looks_chinese：有漢字、沒有日文假名、沒有韓文才算中文；空的、英文都不算。
2. 自動偵測（auto 或空白）＋中文結果：轉繁體；日文、英文不轉。
3. 選「中文（不轉繁體）」（zh）：照舊不轉；「中文（轉成繁體）」照舊轉。
4. 快取：之前存下的自動偵測結果（簡體）讀回時也轉繁體。
6. E-33a：沒裝 zhconv 時照舊回傳原本的逐字、不中斷，並記一筆警告（NO_ZHCONV）。
5. 選單說明：auto、zh-TW、zh 都有說明，auto 講會轉繁體、zh 講不轉；Qt 轉寫設定的語言選單掛上提示。
（zhconv 用假模組：把「这个」換成「這個」，確認有呼叫轉換。）
"""
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

fake = types.ModuleType("zhconv")
fake.convert = lambda text, locale: text.replace("这个", "這個").replace("软件", "軟體")
sys.modules["zhconv"] = fake

from subtitle import transcache, transcriber  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def words(*items):
    return [{"word": w, "start": float(i), "end": float(i) + 0.5} for i, w in enumerate(items)]


# ----- 1 -----
check("中文算", transcriber.looks_chinese(words("这个", "软件")))
check("日文混漢字不算", not transcriber.looks_chinese(words("今日は", "天気")))
check("韓文混漢字不算", not transcriber.looks_chinese(words("한국", "漢字")))
check("英文不算", not transcriber.looks_chinese(words("hello", "world")))
check("空的不算", not transcriber.looks_chinese([]))

# ----- 2、3 -----
tmp = tempfile.mkdtemp()
media = os.path.join(tmp, "a.wav")
with open(media, "wb") as fp:
    fp.write(b"0" * 100)
transcache.CACHE_DIR = os.path.join(tmp, "cache")
result = {"words": words("这个", "软件")}
transcriber._transcribe_with_local = lambda *a, **k: [dict(w) for w in result["words"]]


def run(language, use_cache=False):
    cfg = {"transcription": {"language": language, "use_cache": use_cache}}
    return "".join(w["word"] for w in transcriber.transcribe(media, cfg))


check("auto＋中文：轉繁體", run("auto") == "這個軟體", run("auto"))
check("語言空白＝自動偵測：轉繁體", run("") == "這個軟體", run(""))
check("zh：不轉", run("zh") == "这个软件", run("zh"))
check("zh-TW：照舊轉", run("zh-TW") == "這個軟體", run("zh-TW"))
result["words"] = words("这个", "です")
check("auto＋日文：不轉", run("auto") == "这个です", run("auto"))
result["words"] = words("hello")
check("auto＋英文：不變", run("auto") == "hello")

# ----- 4 -----
result["words"] = words("这个", "软件")
key = transcache.make_key(media, {"language": "auto", "use_cache": True})
check("（準備）快取鍵算得出來", bool(key))
transcache.save_cached_words(key, words("这个", "软件"))  # 以前存的簡體
result["words"] = words("不該", "跑到")  # 有讀快取就不會跑辨識
got = run("auto", use_cache=True)
check("快取裡的簡體讀回也轉繁體", got == "這個軟體", got)

# ----- 5 -----
notes = transcriber.LANGUAGE_NOTES
check("auto、zh-TW、zh 都有說明", {"auto", "zh-TW", "zh"} <= set(notes))
check("auto 說明講會轉繁體", "繁體" in notes["auto"] and "中文" in notes["auto"])
check("zh 說明講不轉繁體", "不轉繁體" in notes["zh"])
check("選單名稱不變（自動偵測）", transcriber.LANGUAGE_LABELS["auto"] == "自動偵測")
try:
    import PySide6  # noqa: F401
except ImportError:
    PySide6 = None
if PySide6 is not None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    from gui_qt import transcribe_dialog  # noqa: E402

    app = QApplication.instance() or QApplication([])
    dlg = transcribe_dialog.TranscriptionDialog({"transcription": {}})
    box = dlg.language_box
    auto = box.findData("auto")
    check("Qt：自動偵測那一項有提示", box.itemData(auto, Qt.ToolTipRole) == notes["auto"])
    check("Qt：語言選單的提示寫自動偵測會轉繁體、要簡體選哪個",
          "繁體" in box.toolTip() and "不轉繁體" in box.toolTip(), box.toolTip())
    dlg.close()

# ----- 6 -----
import logging  # noqa: E402


class _Grab(logging.Handler):
    def __init__(self):
        super().__init__()
        self.messages = []

    def emit(self, record):
        self.messages.append(record.getMessage())


grab = _Grab()
logging.getLogger(transcriber.__name__).addHandler(grab)
sys.modules["zhconv"] = None  # 讓 import zhconv 丟 ImportError
before = words("这个", "软件")
after = transcriber._to_traditional(before)
check("沒裝 zhconv：照舊回傳原本的逐字", after == before, str(after))
check("沒裝 zhconv：記一筆警告、講要裝什麼", grab.messages == [transcriber.NO_ZHCONV]
      and "zhconv" in transcriber.NO_ZHCONV and "簡體" in transcriber.NO_ZHCONV, str(grab.messages))
sys.modules["zhconv"] = fake
grab.messages.clear()
check("有 zhconv：照樣轉、不記警告", [w["word"] for w in transcriber._to_traditional(before)] == ["這個", "軟體"]
      and not grab.messages)

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

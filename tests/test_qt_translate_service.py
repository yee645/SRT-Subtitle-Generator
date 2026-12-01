# -*- coding: utf-8 -*-
"""
剪輯器 E-11h2：〔翻譯字幕〕的「翻譯服務」——OpenAI 或自訂（OpenAI 相容）。
1. 預設 OpenAI：網址、模型、金鑰三格藏起來；說明講送 OpenAI。下拉有提示。
2. 改成自訂：三格出現；寫回 qt_translate_endpoint；沒填網址／模型講原因、不能按；填好講送到哪台主機、不送 OpenAI。
3. 沒有 OpenAI 金鑰、用自訂服務：可以按；按下去翻譯函式拿到 endpoint（網址、模型、佔位金鑰），
   **拿到的 OpenAI 金鑰參數是空的**；多語字幕包也帶。
4. 只限本機：遠端服務擋、講原因；本機服務放行。
5. 即時查譯：說明改講送到哪、不送 OpenAI；送出時走自訂服務（沿用 translate_texts 帶 endpoint、只翻譯、
   不附關鍵詞解說、存快取）；改回 OpenAI 說明照舊。
"""
import copy
import os
import shutil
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
    from gui_qt import quicklookup_dialog as qd  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from gui_qt import translate_dialog as td  # noqa: E402
    from subtitle import endpoint as ep  # noqa: E402
    from subtitle import multilang, quicktranslate, translator  # noqa: E402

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

    got = []

    def fake_cues(cues, settings, api_key, progress_cb=None, endpoint=None):
        got.append(("translate", api_key, endpoint))
        return [dict(c, text=c["text"] + "\nT") for c in cues]

    def fake_pack(cues, languages, api_key, media_path, out_dir, **kw):
        got.append(("pack", api_key, kw.get("endpoint")))
        return {"pack": {}, "paths": {}, "failed": {}, "stopped": False, "skipped": []}

    def fake_snippet(text, api_key, settings=None, cache=None):
        got.append(("openai-lookup", api_key, None))
        return {"source": text, "translation": "譯文", "terms": [], "cached": False}

    def fake_texts(texts, target_language, api_key, progress_cb=None, batch_size=30, endpoint=None):
        got.append(("lookup", api_key, endpoint))
        return [f"譯:{t}" for t in texts]

    translator.translate_cues = fake_cues
    translator.translate_texts = fake_texts
    multilang.write_language_pack = fake_pack
    quicktranslate.translate_snippet = fake_snippet

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["transcription"].update(api_key="")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"
    p.set_cues([{"start": 0.0, "end": 1.0, "text": "你好"}])
    d = td.TranslateDialog(p, win)
    d.show()
    wait(50)

    # ----- 1 -----
    fields = (d.url_edit, d.model_edit, d.key_edit)
    check("預設 OpenAI：三格藏起來", d.service_box.currentData() is False and not any(f.isVisible() for f in fields))
    check("預設 OpenAI：說明講送 OpenAI；沒有金鑰不能按", "OpenAI" in d.service_note.text()
          and not d.start_btn.isEnabled())
    check("下拉有提示、講 OpenAI 金鑰不會送給自訂服務", "不會送給它" in d.service_box.toolTip())

    # ----- 2 -----
    d.service_box.setCurrentIndex(1)
    wait(20)
    check("改成自訂：三格出現", all(f.isVisible() for f in fields))
    wait(50)
    check("改成自訂：視窗跟著長高、三格沒被擠扁", all(f.height() >= f.sizeHint().height() for f in fields)
          and d.notice.height() >= d.notice.heightForWidth(d.notice.width()) - 1,
          str([(f.height(), f.sizeHint().height()) for f in fields]))
    need = d.layout().totalHeightForWidth(d.width())
    check("改成自訂：視窗長到版面要的高度（說明不會被截）", d.height() >= need, f"{d.height()} < {need}")
    d.resize(d.width(), 100)  # 使用者把視窗拉到最小
    wait(50)
    check("視窗拉到最小：三格與下拉照樣不擠扁", all(f.height() >= f.sizeHint().height()
                                         for f in (*fields, d.service_box)),
          str([(f.height(), f.sizeHint().height()) for f in (*fields, d.service_box)]))
    d.resize(d.width(), 700)
    check("改成自訂：寫回設定", cfg[ep.CONFIG_KEY]["enabled"] is True)
    check("沒填網址：講原因、不能按", "網址" in d.service_note.text() and not d.start_btn.isEnabled()
          and "網址" in d.notice.text(), d.notice.text())
    d.url_edit.setText("http://llm.corp.local:8000/v1")
    check("沒填模型：講原因", "模型" in d.service_note.text(), d.service_note.text())
    d.model_edit.setText("qwen2.5")
    check("填好：寫回設定", cfg[ep.CONFIG_KEY] == {"enabled": True, "base_url": "http://llm.corp.local:8000/v1",
                                              "model": "qwen2.5", "api_key": ""}, str(cfg[ep.CONFIG_KEY]))
    check("填好：說明講送到哪台主機、不送 OpenAI", "llm.corp.local" in d.notice.text()
          and "不送 OpenAI" in d.notice.text() and "照用量收費" not in d.notice.text(), d.notice.text())

    # ----- 3 -----
    check("沒有 OpenAI 金鑰、用自訂：可以按", d.start_btn.isEnabled())
    cfg["transcription"]["api_key"] = "sk-openai-secret"
    d.refresh()
    check("開始翻譯", d.start())
    wait_until(lambda: not d.busy())
    check("翻譯函式拿到 endpoint（網址、模型、佔位金鑰）", got and got[-1][0] == "translate" and got[-1][2] == {
        "base_url": "http://llm.corp.local:8000/v1", "model": "qwen2.5", "api_key": ep.PLACEHOLDER_KEY}, str(got))
    check("endpoint 裡沒有 OpenAI 金鑰", "sk-openai-secret" not in str(got[-1][2]))
    d.pack_edit.setText("en")
    d._ask_folder = lambda: tmp
    d._ask_overwrite = lambda names: True
    check("多語字幕包：開始", d.start_pack())
    wait_until(lambda: not d.busy())
    check("多語字幕包帶 endpoint", got[-1][0] == "pack" and got[-1][2]["model"] == "qwen2.5", str(got))

    # ----- 4 -----
    cfg["qt_privacy"] = {"local_only": True}
    d.refresh()
    check("只限本機＋遠端：擋、講原因", not d.start_btn.isEnabled() and "不在這台電腦" in d.notice.text(), d.notice.text())
    d.url_edit.setText("http://127.0.0.1:11434/v1")
    check("只限本機＋本機服務：放行、講這台電腦", d.start_btn.isEnabled() and "這台電腦" in d.notice.text(), d.notice.text())
    cfg["qt_privacy"] = {"local_only": False}

    # ----- 5 -----
    q = qd.QuickLookupDialog(p, win.cue_panel, win)
    q.open()
    wait(20)
    check("即時查譯：說明講送到哪、不送 OpenAI", "127.0.0.1" in q.hint_label.text()
          and "不送 OpenAI" in q.hint_label.text() and "不送 OpenAI" in q.clip_hint_label.text(), q.hint_label.text())
    check("即時查譯：送出", q.submit("Hello there my friend", manual=True))
    wait_until(lambda: any(g[0] == "lookup" for g in got))
    look = [g for g in got if g[0] == "lookup"]
    check("即時查譯：走自訂服務帶 endpoint、不送 OpenAI 金鑰、沒走 OpenAI", look and look[-1][2]
          and look[-1][2]["base_url"] == "http://127.0.0.1:11434/v1" and look[-1][1] == ""
          and not any(g[0] == "openai-lookup" for g in got), str(got))
    wait_until(lambda: "譯:" in q.dst_text.toPlainText())
    check("即時查譯：顯示譯文、講不附關鍵詞解說", q.dst_text.toPlainText() == "譯:Hello there my friend"
          and "不附關鍵詞解說" in q.term_text.toPlainText(), q.term_text.toPlainText())
    check("即時查譯：再查一次走快取（不再送）", q.submit("Hello there my friend", manual=True)
          and len([g for g in got if g[0] == "lookup"]) == 1)
    d.service_box.setCurrentIndex(0)
    q.hide()
    q.open()
    wait(20)
    check("改回 OpenAI：說明照舊", "送到 OpenAI" in q.hint_label.text() and "不送 OpenAI" not in q.hint_label.text())
    check("改回 OpenAI：設定留著網址（下次切回來不用重填）", cfg[ep.CONFIG_KEY]["base_url"] == "http://127.0.0.1:11434/v1"
          and cfg[ep.CONFIG_KEY]["enabled"] is False)
    q.close()
    d.close()
    win.close()
    wait(50)

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

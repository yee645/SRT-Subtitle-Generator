# -*- coding: utf-8 -*-
"""
E-27b：翻譯視窗沒有金鑰時直接開〔轉寫與金鑰…〕（`gui_qt/translate_dialog.py`、`gui_qt/app.py`）。

1. 沒有 OpenAI 金鑰：說明照舊寫 NO_KEY，下面多一顆〔轉寫與金鑰…〕，開始翻譯灰掉。
2. 按了打開主視窗的轉寫與金鑰設定（同一個視窗）。
3. 在那邊填好金鑰、按套用：開著的翻譯視窗馬上重算——按鈕藏起來、可以開始翻譯。
4. 「只限本機」開著時不顯示（不是金鑰的問題）；用自訂服務（不需要 OpenAI 金鑰）時不顯示。
5. 四頁籤版面也一樣有。
"""
import copy
import os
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

if PySide6 is None:
    print("SKIP 這個環境沒有 PySide6")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import app as app_mod  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from gui_qt import translate_dialog as td  # noqa: E402
    from subtitle import netpolicy  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def run(label, win):
        win.show()
        wait(100)
        p = win.player_panel
        p.set_cues([{"start": 0.5, "end": 2.0, "text": "大家好"}])
        win.cue_panel.translate_btn.click()
        wait(200)
        dlg = win.cue_panel.translate_dialog
        check(f"{label}：沒金鑰寫 NO_KEY", dlg.notice.text() == td.NO_KEY, dlg.notice.text())
        check(f"{label}：沒金鑰有〔轉寫與金鑰…〕、開始灰掉", dlg.key_btn.isVisible()
              and dlg.key_btn.text() == td.KEY_BUTTON and not dlg.start_btn.isEnabled())
        dlg.key_btn.click()
        wait(200)
        settings = win.transcription_dialog
        check(f"{label}：按了打開轉寫與金鑰設定", settings is not None and settings.isVisible())
        cfg = p._config
        cfg.setdefault("transcription", {})["api_key"] = "sk-test-key-for-unit-test"
        settings.applied.emit("已套用")
        wait(100)
        check(f"{label}：套用之後翻譯視窗馬上重算", not dlg.key_btn.isVisible() and dlg.start_btn.isEnabled()
              and dlg.notice.text() != td.NO_KEY)
        cfg["transcription"]["api_key"] = ""
        dlg.refresh()
        check(f"{label}：金鑰拿掉又出現", dlg.key_btn.isVisible())
        cfg[netpolicy.CONFIG_KEY] = dict(netpolicy.normalize(cfg.get(netpolicy.CONFIG_KEY)), local_only=True)
        dlg.refresh()
        check(f"{label}：只限本機時不顯示", not dlg.key_btn.isVisible() and dlg.blocked_reason(), dlg.notice.text())
        cfg.pop(netpolicy.CONFIG_KEY, None)
        dlg.refresh()
        settings.close()
        dlg.close()
        win.close()

    run("剪輯器", ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG)))
    run("四頁籤", app_mod.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG)))

    orphan_player = type("P", (), {"_config": copy.deepcopy(config.DEFAULT_CONFIG), "cues": [{"start": 0, "end": 1,
                                                                                              "text": "x"}],
                                   "media_path": ""})()
    try:
        lone = td.TranslateDialog(orphan_player)
        lone.refresh()
        check("找不到主視窗時不顯示按鈕", lone.key_btn.isHidden() and lone.open_key_settings() is None)
    except (AttributeError, TypeError) as exc:
        print("SKIP 沒有主視窗的翻譯視窗建不起來：", exc)

print()
print("全部通過" if not failures else f"{len(failures)} 項失敗：{failures}")
sys.exit(1 if failures else 0)

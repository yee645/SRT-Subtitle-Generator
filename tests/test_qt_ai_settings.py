# -*- coding: utf-8 -*-
"""
剪輯器 E-14a：AI 助手設定（gui_qt/ai_dialog.py、檔案 →〔AI 助手設定…〕）。

規則在 test_aiassist.py；這裡驗介面（連線用假的 SDK 物件，不打真網路）：

1. 檔案選單有〔AI 助手設定…〕；打開是現在的設定（預設不使用：功能那一塊灰掉、不能測試）。
2. 本機：選服務自動填網址；〔偵測本機服務〕在背景列出模型、填進下拉；〔測試連線〕只送固定那句、講回覆；
   連不上講白話。網址不是這台電腦就不能偵測。
3. 雲端：選服務商換網址（官方的唯讀；自訂的可以改）；每家的金鑰分開記、換服務商不會帶過去；
   沒金鑰不能〔列出模型〕；〔列出模型〕送的是那家自己的金鑰與網址；寫明會送到哪。
4. 「只限本機」開著：雲端那一頁講不能用、不能列模型、不能測試。
5. 〔儲存〕寫回設定（存到 config.json 是關程式時）；狀態列講現在的狀態；〔取消〕不動。
6. 換深淺色不出錯。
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

if PySide6 is None:
    print("SKIP 這個環境沒有 PySide6：略過 AI 助手設定介面（規則在 test_aiassist.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import ai_dialog  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import aiassist, netpolicy  # noqa: E402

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

    calls = []
    fail = {"error": None}

    class Obj:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    class FakeClient:
        def __init__(self, conn):
            calls.append(("client", dict(conn)))
            self.messages = Obj(create=self._create)
            self.chat = Obj(completions=Obj(create=self._create))
            self.models = Obj(list=self._models)

        def _create(self, **kw):
            calls.append(("create", kw))
            if fail["error"]:
                raise fail["error"]
            if "system" in kw:
                return {"stop_reason": "end_turn", "content": [{"type": "text", "text": "好"}]}
            return {"choices": [{"message": {"content": "好"}}]}

        def _models(self):
            calls.append(("models", None))
            if fail["error"]:
                raise fail["error"]
            return {"data": [{"id": "qwen2.5"}, {"id": "llama3.1"}]}

    ai_dialog.CLIENT_FACTORY = FakeClient

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "dark"
    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(cfg)
    win.show()
    wait(50)
    opened = []
    win._exec_ai_dialog = lambda dlg: opened.append(dlg)

    # ----- 1 -----
    action = win.menu_actions.get("檔案/AI 助手設定…")
    check("檔案選單有這一項", action is not None)
    action.trigger()
    dlg = opened[-1]
    check("預設不使用：功能灰掉、不能測試", dlg.mode_buttons["off"].isChecked() and not dlg.features_group.isEnabled()
          and not dlg.test_btn.isEnabled() and not dlg.where.isVisible())
    check("一顆主要按鈕（儲存）", [b.text() for b in dlg.findChildren(type(dlg.save_btn))
                                if b.property("role") == "primary"] == ["儲存"])

    # ----- 2 -----
    dlg.show()
    dlg.mode_buttons["local"].setChecked(True)
    check("本機：預設 Ollama 的網址", dlg.local_url.text() == "http://localhost:11434/v1" and dlg.features_group.isEnabled())
    dlg.local_preset.setCurrentIndex(dlg.local_preset.findData("lmstudio"))
    check("換服務自動填網址", dlg.local_url.text() == "http://localhost:1234/v1")
    check("沒選模型：講要偵測、不能測試", "偵測本機服務" in dlg.status.text() and not dlg.test_btn.isEnabled()
          and dlg.detect_btn.isEnabled())
    check("寫明送到哪（不離開電腦）", "localhost" in dlg.where.text() and "不離開" in dlg.where.text())
    check("偵測本機服務", dlg.detect_local() and wait_until(lambda: not dlg.busy))
    check("模型填進下拉、選第一個", [dlg.local_model.itemText(i) for i in range(dlg.local_model.count())]
          == ["qwen2.5", "llama3.1"] and dlg.local_model.currentText() == "qwen2.5" and "2 個模型" in dlg.status.text(),
          dlg.status.text())
    check("偵測用的是本機網址、佔位金鑰", calls[-2][1]["base_url"] == "http://localhost:1234/v1"
          and calls[-2][1]["api_key"] == aiassist.PLACEHOLDER_KEY)
    check("可以測試了", dlg.test_btn.isEnabled() and dlg.status.text() != "")
    n = len(calls)
    check("測試連線", dlg.test() and wait_until(lambda: not dlg.busy) and "連線成功" in dlg.status.text()
          and "好" in dlg.status.text())
    sent = [c for c in calls[n:] if c[0] == "create"][0][1]
    check("測試只送固定那句", sent["messages"][-1]["content"] == aiassist.TEST_PROMPT)
    fail["error"] = type("APIConnectionError", (Exception,), {})("x")
    dlg.test()
    wait_until(lambda: not dlg.busy)
    check("連不上講白話", "連不上" in dlg.status.text(), dlg.status.text())
    fail["error"] = None
    dlg.local_url.setText("http://10.0.0.5:11434/v1")
    check("網址不是這台電腦：不能偵測、講原因", not dlg.detect_btn.isEnabled() and "這台電腦" in dlg.status.text()
          and not dlg.detect_local())
    dlg.local_preset.setCurrentIndex(dlg.local_preset.findData("ollama"))

    # ----- 3 -----
    dlg.mode_buttons["cloud"].setChecked(True)
    check("雲端：預設 Claude、官方網址唯讀", dlg.provider.currentData() == "claude"
          and dlg.cloud_url.text() == "https://api.anthropic.com" and dlg.cloud_url.isReadOnly())
    check("Claude 有建議的模型", dlg.cloud_model.itemText(0) == "claude-opus-5-5")
    check("沒金鑰：不能列模型、講原因", not dlg.list_btn.isEnabled() and "金鑰" in dlg.status.text())
    dlg.api_key.setText("sk-ant-1")
    check("有金鑰：能列模型", dlg.list_btn.isEnabled())
    check("寫明送到哪", "api.anthropic.com" in dlg.where.text())
    n = len(calls)
    dlg.list_cloud_models()
    wait_until(lambda: not dlg.busy)
    client = [c for c in calls[n:] if c[0] == "client"][0][1]
    check("列模型：Claude 自己的金鑰與網址", client["api_key"] == "sk-ant-1" and client["kind"] == "anthropic"
          and client["base_url"] == "https://api.anthropic.com")
    dlg.provider.setCurrentIndex(dlg.provider.findData("gemini"))
    check("換 Gemini：金鑰欄是空的（不帶 Claude 的）、Google 的網址", dlg.api_key.text() == ""
          and "googleapis.com" in dlg.cloud_url.text() and dlg.cloud_url.isReadOnly())
    dlg.api_key.setText("g-key")
    dlg.provider.setCurrentIndex(dlg.provider.findData("claude"))
    check("換回 Claude：Claude 的金鑰還在", dlg.api_key.text() == "sk-ant-1")
    dlg.provider.setCurrentIndex(dlg.provider.findData("custom"))
    check("自訂服務：網址可以改、要填", not dlg.cloud_url.isReadOnly() and dlg.cloud_url.text() == ""
          and "網址" in dlg.status.text())
    dlg.provider.setCurrentIndex(dlg.provider.findData("claude"))
    dlg.cloud_model.setEditText("claude-opus-5-5")
    check("都填好：能測試", dlg.test_btn.isEnabled() and dlg.status.text() == "")

    # ----- 4 -----
    cfg_local = dict(win.config_data, **{netpolicy.CONFIG_KEY: {"local_only": True, "update_check": False}})
    dlg2 = ai_dialog.AIDialog(cfg_local)
    dlg2.mode_buttons["cloud"].setChecked(True)
    dlg2.api_key.setText("k")
    dlg2.cloud_model.setEditText("m")
    check("只限本機：雲端講不能用、不能列、不能測", "只限本機" in dlg2.status.text() and not dlg2.list_btn.isEnabled()
          and not dlg2.test_btn.isEnabled() and not dlg2.test() and not dlg2.list_cloud_models())
    dlg2.close()

    # ----- 5 -----
    dlg.feature_boxes["edit"].setChecked(False)
    dlg.save()
    stored = win.config_data.get(aiassist.CONFIG_KEY)
    check("儲存寫回設定", stored is not None and stored["mode"] == "cloud" and stored["cloud_model"] == "claude-opus-5-5"
          and stored["api_keys"] == {"claude": "sk-ant-1", "gemini": "g-key"} and stored["features"]["edit"] is False,
          str(stored))
    check("狀態列講現在的狀態", "AI 助手" in win.statusBar().currentMessage() and "Claude" in win.statusBar().currentMessage(),
          win.statusBar().currentMessage())
    action.trigger()
    dlg3 = opened[-1]
    check("再打開：照存的", dlg3.mode_buttons["cloud"].isChecked() and dlg3.api_key.text() == "sk-ant-1"
          and not dlg3.feature_boxes["edit"].isChecked())
    dlg3.mode_buttons["off"].setChecked(True)
    dlg3.cancel_btn.click()
    check("取消：不動", win.config_data[aiassist.CONFIG_KEY]["mode"] == "cloud")

    # ----- 6 -----
    win.toggle_theme()
    dlg3.show()
    wait(30)
    check("換主題不出錯", dlg3.isVisible())
    dlg3.close()
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("AI 助手設定（E-14a）測試全數通過。")

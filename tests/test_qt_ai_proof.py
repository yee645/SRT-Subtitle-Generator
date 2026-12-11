# -*- coding: utf-8 -*-
"""
剪輯器 E-14c2：AI 校對字幕（編輯 →〔AI 校對字幕…〕，gui_qt/ai_proof.py）。假的 AI 服務。

1. 選單有這一項；AI 助手沒開、「字幕輔助」關掉、只限本機用雲端、沒有字幕：不能開始、寫原因、什麼都不送。
2. 開始：寫明送什麼（幾句字幕的文字）、送去哪；70 句分兩批送；送的只有文字（沒有時間）；建議一條一條列出來。
3. 差別標顏色（刪掉的刪除線、加上的底線，顏色來自 designtokens）。
4. 套用勾選的：沒勾的不改；建議之後被改過的那句不套、照實講；整批一步復原（Ctrl+Z 一次全部退回）。
5. 〔存為自動修正〕：存進設定的自動修正規則；改好幾處的不能存。
6. 失敗照實講；〔停下來〕之後不再送下一批。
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
    print("SKIP 這個環境沒有 PySide6")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import ai_dialog  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import aiassist, designtokens  # noqa: E402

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

    sent = []
    replies = []

    class Obj:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    class FakeClient:
        def __init__(self, conn):
            self.messages = Obj(create=self._create)

        def _create(self, **kw):
            sent.append(kw)
            reply = replies.pop(0) if replies else '{"fixes": []}'
            if isinstance(reply, Exception):
                raise reply
            return {"stop_reason": "end_turn", "content": [{"type": "text", "text": reply}]}

    ai_dialog.CLIENT_FACTORY = FakeClient

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "light"
    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel

    cues = [{"start": i * 1.0, "end": i * 1.0 + 0.9, "text": f"第{i}句沒有問題"} for i in range(70)]
    cues[0]["text"] = "我們今天再來講剪接"
    cues[2]["text"] = "這個功能叫做 Premeire"
    cues[61]["text"] = "我在來一次"

    # ----- 1 -----
    labels = [a.text() for m in win.menuBar().actions() for a in m.menu().actions()]
    check("編輯選單有〔AI 校對字幕…〕", "AI 校對字幕…" in labels)
    dlg = win.open_ai_proof()
    check("AI 助手沒開：不能開始、講原因", not dlg.start_btn.isEnabled() and "AI 助手沒開" in dlg.privacy.text()
          and not dlg.start() and not sent, dlg.privacy.text())
    win._save_ai_settings(aiassist.normalize({"mode": "cloud", "provider": "claude", "cloud_model": "claude-opus-5-5",
                                              "api_keys": {"claude": "sk-ant-x"}}))
    dlg.refresh()
    check("沒有字幕：不能開始", not dlg.start_btn.isEnabled() and "還沒有字幕" in dlg.privacy.text(), dlg.privacy.text())
    p.set_cues(cues, "")
    section = aiassist.settings_of(win.config_data)
    section["features"]["subtitle"] = False
    win._save_ai_settings(section)
    check("字幕輔助關掉：不能開始", dlg.refresh() and "關掉" in dlg.privacy.text() and not dlg.start() and not sent)
    section["features"]["subtitle"] = True
    win._save_ai_settings(section)
    win.set_privacy("local_only", True)
    check("只限本機：不能用雲端", "只限本機" in dlg.refresh() and not dlg.start_btn.isEnabled())
    win.set_privacy("local_only", False)
    check("都好了：能開始", dlg.refresh() == "" and dlg.start_btn.isEnabled())

    # ----- 2 -----
    check("寫明送什麼、送去哪", "70 句字幕的文字" in dlg.privacy.text() and "api.anthropic.com" in dlg.privacy.text(),
          dlg.privacy.text())
    replies[:] = ['{"fixes": [{"n": 1, "text": "我們今天來講剪輯", "why": "錯字"},'
                  ' {"n": 3, "text": "這個功能叫做 Premiere", "why": "專有名詞"}]}',
                  '```json\n{"fixes": [{"n": 2, "text": "我再來一次", "why": "同音字"}]}\n```']
    check("開始：分兩批送完", dlg.start() and wait_until(lambda: not dlg.busy) and len(sent) == 2, str(len(sent)))
    first = sent[0]["messages"][0]["content"]
    check("第一批 60 句、第二批 10 句", len(first.splitlines()) == 60 and len(sent[1]["messages"][0]["content"].splitlines()) == 10)
    check("送的只有文字（沒有時間）", "1. 我們今天再來講剪接" in first and "0.9" not in first and "-->" not in first, first[:80])
    check("列出三條建議（整份的第幾句）", [r.fix["index"] for r in dlg.rows] == [0, 2, 61]
          and all(r.box.isChecked() for r in dlg.rows), str([r.fix for r in dlg.rows]))
    check("狀態寫找到幾處", "找到 3 處建議" in dlg.status.text() and dlg.apply_btn.isEnabled(), dlg.status.text())

    # ----- 3 -----
    tokens = designtokens.TOKENS["light"]
    text = dlg.rows[0].text.text()
    check("差別：刪掉的紅色刪除線、加上的強調色底線", f'color:{tokens["danger"]}; text-decoration:line-through">再' in text
          and f'color:{tokens["accent"]}; text-decoration:underline' in text and "輯</span>" in text, text)

    # ----- 5 -----
    check("改好幾處的不能存成規則", not dlg.rows[0].rule_btn.isEnabled())
    check("存為自動修正", dlg.rows[1].rule_btn.isEnabled() and dlg.save_rule(dlg.rows[1])
          and {"find": "Premeire", "replace": "Premiere"}.items() <= p._config["corrections"][-1].items()
          and dlg.rows[1].rule_btn.text() == "已存", str(p._config.get("corrections")))

    # ----- 4 -----
    dlg.rows[1].box.setChecked(False)
    p.replace_text("我在來", "我真的在來")  # 使用者在建議之後自己改了第 62 句
    before = [c["text"] for c in p.cues]
    count = dlg.apply()
    check("套用：只改勾著的、改過的那句不套", count == 1 and p.cues[0]["text"] == "我們今天來講剪輯"
          and p.cues[2]["text"] == "這個功能叫做 Premeire" and p.cues[61]["text"] == "我真的在來一次", str(count))
    check("照實講", "改了 1 句" in dlg.status.text() and "1 句在建議之後被改過" in dlg.status.text(), dlg.status.text())
    check("套過的從清單拿掉、沒勾的留著", [r.fix["index"] for r in dlg.rows] == [2])
    p.undo()
    check("Ctrl+Z 一次全部退回", [c["text"] for c in p.cues] == before)

    # ----- 6 -----
    replies[:] = [aiassist.AIError("連不上服務")]
    p.set_cues(cues[:10], "")
    dlg.refresh()
    sent.clear()
    check("失敗：照實講", dlg.start() and wait_until(lambda: not dlg.busy) and "沒成功：連不上服務" in dlg.status.text()
          and not dlg.rows, dlg.status.text())
    p.set_cues(cues * 2, "")
    dlg.refresh()
    sent.clear()
    replies[:] = []
    dlg.start()
    dlg.stop()
    check("停下來：不再送下一批", wait_until(lambda: not dlg.busy) and len(sent) == 1 and "還有 2 批沒送" in dlg.status.text(),
          f"{len(sent)} {dlg.status.text()}")
    check("再開是同一個", win.open_ai_proof() is dlg)

    dlg.close()
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("AI 校對字幕（E-14c2）介面測試全數通過。")

# -*- coding: utf-8 -*-
"""
剪輯器 E-14c3b：AI 產生發佈資訊（檔案 →〔AI 產生發佈資訊…〕，gui_qt/ai_publish.py）。假的 AI 服務。

1. 選單有這一項；AI 助手沒開、字幕輔助關掉、沒有字幕：不能產生、寫原因、什麼都不送；產生前欄位與複製都灰掉。
2. 產生：寫明送什麼、送去哪；送的只有文字（沒有時間）；標題三選一、說明含章節與 hashtag、標籤填好。
3. 改的時候即時跑發佈健檢（標題太長會講）；複製標題、說明、標籤到剪貼簿。
4. 章節存成審片標記：已經有的不動（備註不被蓋掉）；沒開影片不能存。
5. 失敗照實講；再開是同一個。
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
    from subtitle import aiassist  # noqa: E402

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
    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"

    main = os.path.join(tmp, "主片.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=160x90:r=10:d=120",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", main], check=True)
    cues = [{"start": i * 10.0 + 0.5, "end": i * 10.0 + 9.0, "text": f"第{i}段的內容"} for i in range(12)]

    # ----- 1 -----
    labels = [a.text() for m in win.menuBar().actions() for a in m.menu().actions()]
    check("檔案選單有〔AI 產生發佈資訊…〕", "AI 產生發佈資訊…" in labels)
    dlg = win.open_ai_publish()
    check("AI 助手沒開：不能產生", not dlg.go_btn.isEnabled() and "AI 助手沒開" in dlg.privacy.text() and not dlg.start()
          and not sent)
    win._save_ai_settings(aiassist.normalize({"mode": "cloud", "provider": "claude", "cloud_model": "claude-opus-5-5",
                                              "api_keys": {"claude": "sk-ant-x"}}))
    check("沒有字幕：不能產生", "還沒有字幕" in dlg.refresh() and not dlg.go_btn.isEnabled())
    p.set_cues(cues, "")
    section = aiassist.settings_of(win.config_data)
    section["features"]["subtitle"] = False
    win._save_ai_settings(section)
    check("字幕輔助關掉：不能產生", "關掉" in dlg.refresh() and not dlg.start() and not sent)
    section["features"]["subtitle"] = True
    win._save_ai_settings(section)
    check("產生前：欄位、複製、存標記都灰掉", dlg.refresh() == "" and dlg.go_btn.isEnabled() and not dlg.copy_desc_btn.isEnabled()
          and not dlg.desc_edit.isEnabled() and not dlg.markers_btn.isEnabled())

    # ----- 2 -----
    check("寫明送什麼、送去哪", "12 句字幕的文字" in dlg.privacy.text() and "api.anthropic.com" in dlg.privacy.text())
    replies[:] = ['{"titles": ["剪接入門", "三步學會剪接", "新手剪接教學"], "description": "這支影片教剪接。",'
                  ' "chapters": [{"n": 1, "title": "開場"}, {"n": 4, "title": "工具"}, {"n": 8, "title": "實作"}],'
                  ' "tags": ["剪接", "教學"], "hashtags": ["剪接"]}']
    check("產生", dlg.start() and wait_until(lambda: not dlg.busy) and len(sent) == 1)
    body = sent[0]["messages"][0]["content"]
    check("送的只有文字（沒有時間）", "1. 第0段的內容" in body and "0.5" not in body and "30.5" not in body, body[:60])
    check("標題三選一", [dlg.title_box.itemText(i) for i in range(dlg.title_box.count())] == ["剪接入門", "三步學會剪接", "新手剪接教學"])
    check("說明含章節與 hashtag", dlg.desc_edit.toPlainText() == "這支影片教剪接。\n\n0:00 開場\n0:30 工具\n1:10 實作\n\n#剪接",
          dlg.desc_edit.toPlainText())
    check("標籤", dlg.tags_edit.text() == "剪接, 教學" and "3 章" in dlg.status.text(), dlg.status.text())
    check("健檢：都在上限內", "✔" in dlg.problems.text(), dlg.problems.text())

    # ----- 3 -----
    dlg.title_box.setEditText("長" * 120)
    check("改了標題：即時講太長", "✘" in dlg.problems.text() and "標題" in dlg.problems.text(), dlg.problems.text())
    dlg.title_box.setCurrentIndex(1)
    check("複製標題", dlg.copy("title") == "三步學會剪接" and QApplication.clipboard().text() == "三步學會剪接")
    check("複製說明", dlg.copy("description").startswith("這支影片教剪接。") and "0:30 工具" in QApplication.clipboard().text())
    dlg.tags_edit.setText("剪接，教學, 新手")
    check("複製標籤（全形逗號也算）", dlg.copy("tags") == "剪接, 教學, 新手")

    # ----- 4 -----
    check("沒開影片：不能存成標記", not dlg.markers_btn.isEnabled() and dlg.save_markers() == 0)
    p.open_video(main)
    wait_until(lambda: p.media_duration() > 100)
    p.set_cues(cues, "")
    p.add_marker(30.0, "我自己的備註")
    dlg.refresh()
    check("存成審片標記：已經有的不動", dlg.markers_btn.isEnabled() and dlg.save_markers() == 2
          and [(m["t"], m["note"]) for m in p.markers] == [(0.0, "開場"), (30.0, "我自己的備註"), (70.0, "實作")],
          str(p.markers))
    check("再存一次：不重複", dlg.save_markers() == 0 and len(p.markers) == 3)

    # ----- 5 -----
    replies[:] = [aiassist.AIError("連不上服務")]
    check("失敗照實講", dlg.start() and wait_until(lambda: not dlg.busy) and "沒成功：連不上服務" in dlg.status.text())
    check("再開是同一個", win.open_ai_publish() is dlg)

    dlg.close()
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("AI 產生發佈資訊（E-14c3b）介面測試全數通過。")

# -*- coding: utf-8 -*-
"""
剪輯器 E-14c5：AI 找精華片段（編輯 →〔AI 找精華片段…〕，gui_qt/ai_highlights.py）。假的 AI 服務。

1. 選單有這一項；AI 助手沒開、「剪輯建議」關掉、沒開影片、沒有字幕：不能開始、寫原因、什麼都不送。
2. 開始：寫明送什麼、送去哪；送的只有文字（沒有時間）；建議一條一條列出來（標題、幾秒、原因）。
3. 〔聽聽看〕：播放頭跳到那一段開頭，切片籃不變。
4. 〔加進切片籃〕：只加勾著的、名字是標題；已經在切片籃的跳過並照實講；沒勾講一聲。
5. 好幾批：第二批從 1 編號、換回整份的時間；失敗照實講；再開是同一個。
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
    from gui_qt import ai_highlights  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import aiassist, aihighlights  # noqa: E402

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
            reply = replies.pop(0) if replies else '{"clips": []}'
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
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=160x90:r=10:d=40",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", main], check=True)
    cues = [{"start": i * 2.0 + 0.25, "end": i * 2.0 + 1.75, "text": f"第{i}句"} for i in range(20)]

    # ----- 1 -----
    labels = [a.text() for m in win.menuBar().actions() for a in m.menu().actions()]
    check("編輯選單有〔AI 找精華片段…〕", "AI 找精華片段…" in labels)
    dlg = win.open_ai_highlights()
    check("AI 助手沒開：不能開始", not dlg.start_btn.isEnabled() and "AI 助手沒開" in dlg.privacy.text() and not dlg.start()
          and not sent)
    win._save_ai_settings(aiassist.normalize({"mode": "cloud", "provider": "claude", "cloud_model": "claude-opus-5-5",
                                              "api_keys": {"claude": "sk-ant-x"}}))
    check("沒開影片：不能開始", "還沒開影片" in dlg.refresh())
    p.open_video(main)
    wait_until(lambda: p.media_duration() > 30)
    check("沒有字幕：不能開始", "還沒有字幕" in dlg.refresh())
    p.set_cues(cues, "")
    section = aiassist.settings_of(win.config_data)
    section["features"]["edit"] = False
    win._save_ai_settings(section)
    check("剪輯建議關掉：不能開始", "關掉" in dlg.refresh() and not dlg.start() and not sent)
    section["features"]["edit"] = True
    win._save_ai_settings(section)
    check("都好了：能開始", dlg.refresh() == "" and dlg.start_btn.isEnabled())

    # ----- 2 -----
    check("寫明送什麼、送去哪", "20 句字幕的文字" in dlg.privacy.text() and "api.anthropic.com" in dlg.privacy.text())
    replies[:] = ['{"clips": [{"from": 12, "to": 16, "title": "神回覆", "why": "全場笑翻"},'
                  ' {"from": 3, "to": 8, "title": "開場", "why": "重點講清楚"}]}']
    check("開始：送出、等回來", dlg.start() and wait_until(lambda: not dlg.busy) and len(sent) == 1)
    body = sent[0]["messages"][0]["content"]
    check("送的只有文字（沒有時間）", body.splitlines()[0] == "1. 第0句" and "0.25" not in body and "1.75" not in body, body[:40])
    check("列出兩條（標題、幾秒、原因，照時間排）", [r.box.text() for r in dlg.rows] == [
        "開場（4.2～15.8 秒，12 秒）：重點講清楚", "神回覆（22.2～31.8 秒，10 秒）：全場笑翻"],
        str([r.box.text() for r in dlg.rows]))
    check("狀態寫找到幾段", "找到 2 段精華" in dlg.status.text(), dlg.status.text())

    # ----- 3 -----
    check("聽聽看：播放頭跳過去、切片籃不變", dlg.preview(dlg.rows[1]) == 22.25
          and wait_until(lambda: abs(p.player.position() - 22250) < 150) and p.basket == [],
          str(p.player.position()))

    # ----- 4 -----
    dlg.all_box.setChecked(False)
    check("沒勾：講一聲", dlg.apply() == 0 and "沒有勾" in dlg.status.text() and p.basket == [])
    dlg.rows[1].box.setChecked(True)
    check("加進切片籃：只加勾著的、名字是標題", dlg.apply() == 1
          and [(b["start"], b["end"], b["name"]) for b in p.basket] == [(22.25, 31.75, "神回覆")], str(p.basket))
    check("照實講加了幾段", "AI 精華加了 1 段" in dlg.status.text(), dlg.status.text())
    check("加過的從清單拿掉", [r.fix["first"] for r in dlg.rows] == [2])
    p.add_ranges_to_basket([(4.25, 15.75, "手動")], "測試")
    dlg.rows[0].box.setChecked(True)
    check("已經在切片籃的：跳過並照實講", dlg.apply() == 0 and "跳過 1 段" in dlg.status.text() and len(p.basket) == 2,
          dlg.status.text())

    # ----- 5 -----
    old = aihighlights.MAX_BATCH
    aihighlights.MAX_BATCH = 10
    sent.clear()
    replies[:] = ['{"clips": [{"from": 6, "to": 10, "title": "前段"}]}',
                  '{"clips": [{"from": 5, "to": 9, "title": "後段"}]}']
    try:
        ok = dlg.start() and wait_until(lambda: not dlg.busy)
    finally:
        aihighlights.MAX_BATCH = old
    second = sent[1]["messages"][0]["content"].splitlines() if len(sent) > 1 else []
    check("分兩批送、第二批從 1 編號", ok and len(sent) == 2 and second[0] == "1. 第10句" and len(second) == 10, str(second[:2]))
    check("第二批的編號換成整份的時間", [(r.fix["title"], r.fix["start"], r.fix["end"]) for r in dlg.rows]
          == [("前段", 10.25, 19.75), ("後段", 28.25, 37.75)], str([r.fix for r in dlg.rows]))
    replies[:] = [aiassist.AIError("連不上服務")]
    check("失敗照實講", dlg.start() and wait_until(lambda: not dlg.busy) and "沒成功：連不上服務" in dlg.status.text())
    check("再開是同一個", win.open_ai_highlights() is dlg)
    check("類別有說明", isinstance(dlg, ai_highlights.AIHighlightsDialog))

    dlg.close()
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("AI 找精華片段（E-14c5）介面測試全數通過。")

# -*- coding: utf-8 -*-
"""
剪輯器 E-14d2：AI 指令列（編輯 →〔AI 指令…〕Ctrl+K，gui_qt/ai_command.py）。假的 AI 服務。

1. 選單有這一項（Ctrl+K）；AI 助手沒開、「剪輯建議」關掉、沒打字：不能問、寫原因、什麼都不送。
2. 問 AI：寫明送什麼、送去哪；送的只有那句話與句數（沒有字幕文字）；先列步驟、不做；不收的與做不到的照實寫。
3. 照做：字幕樣式（存進設定）、接縫（個別改過的也換）、主片音量、音樂音量（Ctrl+Z 一步）、刪字幕（整批一步 Ctrl+Z）。
4. 〔復原這次〕整批退回；之後又改過別的就不退、講一聲。做不了的步驟跳過並照實講；句數變了不刪。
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
    from gui_qt import ai_command  # noqa: E402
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
            reply = replies.pop(0) if replies else '{"steps": []}'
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

    music = os.path.join(tmp, "音樂.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=10", music], check=True)
    cues = [{"start": i * 2.0 + 0.25, "end": i * 2.0 + 1.75, "text": f"第{i}句"} for i in range(10)]

    def ask(dlg, command, reply):
        replies[:] = [reply]
        dlg.command_edit.setText(command)
        return dlg.ask() and wait_until(lambda: not dlg.busy)

    # ----- 1 -----
    acts = {a.text(): a for m in win.menuBar().actions() for a in m.menu().actions()}
    check("編輯選單有〔AI 指令…〕、寫著 Ctrl+K", "AI 指令…\tCtrl+K" in acts)
    from PySide6.QtGui import QShortcut  # noqa: E402
    keys = [sc for sc in win.findChildren(QShortcut) if sc.key().toString() == "Ctrl+K"]
    check("Ctrl+K 註冊在視窗上", len(keys) == 1)
    keys[0].activated.emit()
    dlg = getattr(win, "ai_command_dialog", None)
    check("按 Ctrl+K 打開", dlg is not None and dlg.isVisible())
    dlg = win.open_ai_command()
    check("AI 助手沒開：不能問", not dlg.ask_btn.isEnabled() and "AI 助手沒開" in dlg.privacy.text() and not dlg.ask()
          and not sent)
    win._save_ai_settings(aiassist.normalize({"mode": "cloud", "provider": "claude", "cloud_model": "claude-opus-5-5",
                                              "api_keys": {"claude": "sk-ant-x"}}))
    section = aiassist.settings_of(win.config_data)
    section["features"]["edit"] = False
    win._save_ai_settings(section)
    dlg.command_edit.setText("音樂小聲")
    check("剪輯建議關掉：不能問", "關掉" in dlg.refresh() and not dlg.ask() and not sent)
    section["features"]["edit"] = True
    win._save_ai_settings(section)
    dlg.command_edit.setText("   ")
    check("沒打字：不能問", dlg.refresh() == "" and not dlg.ask_btn.isEnabled() and not dlg.ask() and not sent)

    p.open_video(main)
    wait_until(lambda: p.media_duration() > 30)
    p.set_cues(cues, "")
    p.tracks["music"] = [{"path": music, "at": 0.0, "in": 0.0, "out": 10.0, "volume": 0.5, "loop": False, "duck": False}]
    p.refresh_tracks()
    p.history.clear()

    # ----- 2 -----
    dlg.command_edit.setText("字幕改成黃字黑邊")
    check("寫明送什麼、送去哪", "你打的這句話（8 字）" in dlg.privacy.text() and "不送字幕文字" in dlg.privacy.text()
          and "api.anthropic.com" in dlg.privacy.text(), dlg.privacy.text())
    reply = ('{"steps": [{"action": "subtitle_style", "args": {"text_color": "#ffff00", "stroke_color": "#000000"}},'
             ' {"action": "seams", "args": {"type": "dissolve"}},'
             ' {"action": "main_volume", "args": {"percent": 150}},'
             ' {"action": "music_volume", "args": {"change": -40}},'
             ' {"action": "delete_cues", "args": {"from": 3, "to": 5}},'
             ' {"action": "explode", "args": {}}], "cannot": "沒有爆炸特效"}')
    style_before = dict(p._style)
    check("問 AI：送出、等回來", ask(dlg, "字幕改成黃字黑邊", reply) and len(sent) == 1)
    body = sent[0]["messages"][0]["content"]
    check("送的只有那句話與句數", body == "字幕共有 10 句。\n指令：字幕改成黃字黑邊" and "第0句" not in str(sent[0]), body)
    check("先列步驟", [dlg.step_list.item(i).text() for i in range(dlg.step_list.count())] == [
        "1. 字幕樣式：字色 #FFFF00、邊框色 #000000", "2. 每個剪點的接縫改成溶接", "3. 主片原聲音量設成 150%",
        "4. 每一段音樂的音量調小 40%", "5. 刪掉第 3～5 句字幕（3 句）"],
        str([dlg.step_list.item(i).text() for i in range(dlg.step_list.count())]))
    check("還沒做", p._style == style_before and len(p.cues) == 10 and p.main_volume == 1.0)
    check("不收的寫原因", "沒收：explode：程式沒有「explode」這個動作" in dlg.problems.text()
          and "AI 說做不到：沒有爆炸特效" in dlg.problems.text(), dlg.problems.text())
    check("〔照做〕能按", dlg.run_btn.isEnabled() and "5 步" in dlg.status.text())

    # ----- 3 -----
    p.seam_overrides[12.0] = "fadeblack"
    check("照做：五步都做", dlg.run() == 5 and "做了 5 步" in dlg.status.text(), dlg.status.text())
    check("字幕樣式換了、存進設定", p._style["text_color"] == "#FFFF00" and p._style["stroke_color"] == "#000000"
          and win.config_data["subtitle_style"]["text_color"] == "#FFFF00")
    check("接縫全部溶接（個別改過的也換）", p.seam_combo.currentData() == "dissolve" and p.seam_overrides == {})
    check("主片音量 150%", p.main_volume == 1.5)
    check("音樂調小四成", p.tracks["music"][0]["volume"] == 0.3, str(p.tracks["music"][0]))
    check("刪了第 3～5 句", [c["text"] for c in p.cues] == ["第0句", "第1句", "第5句", "第6句", "第7句", "第8句", "第9句"])
    check("照做完不能再按", not dlg.run_btn.isEnabled() and dlg.run() == 0)

    # ----- 4 -----
    check("〔復原這次〕能按", dlg.undo_btn.isEnabled())
    check("復原這次：整批退回", dlg.undo_last() and p._style["text_color"] == style_before["text_color"]
          and p.seam_combo.currentData() == "" and p.seam_overrides == {12.0: "fadeblack"} and p.main_volume == 1.0
          and p.tracks["music"][0]["volume"] == 0.5 and len(p.cues) == 10
          and win.config_data["subtitle_style"]["text_color"] == style_before["text_color"], str(p.cues[:3]))
    check("退過就不能再退", not dlg.undo_btn.isEnabled() and not dlg.undo_last())
    p.redo()
    p.redo()
    check("Ctrl+Shift+Z 重做得回來（刪字幕整批一步）", len(p.cues) == 7 and p.tracks["music"][0]["volume"] == 0.3,
          str(len(p.cues)))
    p.undo()
    check("Ctrl+Z 一次退回整批刪掉的字幕", len(p.cues) == 10 and [c["text"] for c in p.cues][2:5] == ["第2句", "第3句", "第4句"])
    p.undo()

    ask(dlg, "刪第 1 句、音樂設成 80", '{"steps": [{"action": "delete_cues", "args": {"from": 1, "to": 1}},'
        ' {"action": "music_volume", "args": {"percent": 80}}]}')
    p.delete_cue(9)
    check("句數變了：刪字幕那步不做、照實講", dlg.run() == 1 and "句數變了" in dlg.status.text() and len(p.cues) == 9
          and p.tracks["music"][0]["volume"] == 0.8, dlg.status.text())
    p.set_cue_text(0, "改過")
    check("之後又改過：不整批退、講一聲", not dlg.undo_last() and "Ctrl+Z" in dlg.status.text()
          and p.tracks["music"][0]["volume"] == 0.8 and p.cues[0]["text"] == "改過" and not dlg.undo_btn.isEnabled())
    dlg.refresh()
    check("重看一次：〔復原這次〕不能按", not dlg.undo_btn.isEnabled())
    p.tracks["music"] = []
    p.refresh_tracks()
    ask(dlg, "音樂大聲", '{"steps": [{"action": "music_volume", "args": {"change": 50}}]}')
    check("沒有音樂：做不了、照實講", dlg.run() == 0 and "沒有音樂" in dlg.status.text(), dlg.status.text())

    n = len(p.cues)
    check("刪字幕範圍不對：不動", p.delete_cues(3, 99) == 0 and p.delete_cues(-1, 0) == 0 and p.delete_cues(2, 1) == 0
          and len(p.cues) == n)
    ask(dlg, "字幕黃色", '{"steps": [{"action": "subtitle_style", "args": {"text_color": "#123456"}}]}')
    p.basket_busy = lambda: True
    check("正在輸出：不照做、講一聲", dlg.run() == 0 and "正在輸出" in dlg.status.text() and p._style["text_color"] != "#123456")
    del p.basket_busy
    check("輸出完照做", dlg.run() == 1 and p._style["text_color"] == "#123456")

    # ----- 5 -----
    replies[:] = [aiassist.AIError("連不上服務")]
    dlg.command_edit.setText("字幕大一點")
    check("失敗照實講", dlg.ask() and wait_until(lambda: not dlg.busy) and "沒成功：連不上服務" in dlg.status.text()
          and dlg.step_list.count() == 0 and not dlg.run_btn.isEnabled())
    check("再開是同一個", win.open_ai_command() is dlg and isinstance(dlg, ai_command.AICommandDialog))

    dlg.close()
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("AI 指令列（E-14d2）介面測試全數通過。")

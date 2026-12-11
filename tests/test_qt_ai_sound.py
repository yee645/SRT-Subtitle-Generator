# -*- coding: utf-8 -*-
"""
剪輯器 E-14b3：AI 推薦配樂與音效（編輯 →〔AI 推薦配樂與音效…〕，gui_qt/ai_sound.py）。假的 AI 服務、
真的全域素材庫（兩個用 ffmpeg 做的聲音）。

1. 選單有這一項；AI 助手沒開、「剪輯建議」關掉、沒開影片、沒有字幕：不能開始、寫原因、什麼都不送。
   素材庫裡只挑聲音（名稱對得上的圖片不算）。
2. 開始：寫明送什麼（不送時間、素材庫）、送去哪；送的只有文字；素材庫的名稱與標籤沒送出去。
   建議列出來：配樂在最前面、音效照時間；找到素材的勾著、對不上的不能勾。
3. 〔聽聽看〕：播放頭跳到那一句，音樂軌不變。
4. 〔放上音樂軌〕：只放勾著的、音效在那一句開始、配樂從 0 秒；一步復原全部拿掉；放過的從清單拿掉；沒勾講一聲。
   音樂軌鎖住：不放、照實講。
5. 好幾批：配樂用第一批的、音效換回整份的時間；失敗照實講；再開是同一個。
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
    from gui_qt import ai_sound  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import aiassist, assetlib, aisound  # noqa: E402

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
            reply = replies.pop(0) if replies else '{"sfx": []}'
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
    lib = os.path.join(tmp, "src")
    os.makedirs(lib)
    ding = os.path.join(lib, "門鈴叮咚.wav")
    uke = os.path.join(lib, "輕快烏克麗麗.wav")
    for path, d in ((ding, 1), (uke, 70)):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=8000:d={d}",
                        path], check=True)
    picture = os.path.join(lib, "叮咚圖.png")  # 名稱對得上、但不是聲音：不能被挑
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=64x64", "-frames:v", "1", picture],
                   check=True)
    root = os.path.join(tmp, "素材庫")
    items, _added, _skipped = assetlib.import_files(
        root, [], [ding, uke, picture], "2026-12-11",
        info_of=lambda p: {"seconds": 1 if p == ding else 70, "audio": True} if p != picture else {"width": 64})
    assetlib.save_index(root, items)

    # ----- 1 -----
    labels = [a.text() for m in win.menuBar().actions() for a in m.menu().actions()]
    check("編輯選單有〔AI 推薦配樂與音效…〕", "AI 推薦配樂與音效…" in labels)
    dlg = win.open_ai_sound()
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
    check("sound_items：全域素材庫裡的聲音帶路徑", sorted(os.path.basename(i["path"]) for i in win.media_bin.sound_items())
          == ["輕快烏克麗麗.wav", "門鈴叮咚.wav"])

    # ----- 2 -----
    check("寫明送什麼、送去哪", "20 句字幕的文字" in dlg.privacy.text() and "素材庫" in dlg.privacy.text()
          and "api.anthropic.com" in dlg.privacy.text(), dlg.privacy.text())
    replies[:] = ['{"music": {"words": ["輕快", "ukulele"], "why": "開箱"},'
                  ' "sfx": [{"n": 8, "words": ["掌聲"]}, {"n": 4, "words": ["叮咚", "ding"], "why": "門鈴"}]}']
    check("開始：送出、等回來", dlg.start() and wait_until(lambda: not dlg.busy) and len(sent) == 1)
    body = sent[0]["messages"][0]["content"]
    check("送的只有文字（沒有時間）", body.splitlines()[0] == "1. 第0句" and "0.25" not in body and "1.75" not in body)
    check("素材庫的名稱沒送出去", "門鈴" not in str(sent[0]) and "烏克麗麗" not in str(sent[0]))
    texts = [r.box.text() for r in dlg.rows]
    check("配樂在最前面、音效照時間", texts == ["配樂・整支（從頭開始）：輕快、ukulele → 輕快烏克麗麗（開箱）",
                                               "音效・第 4 句（6.2 秒）：叮咚、ding → 門鈴叮咚（門鈴）",
                                               "音效・第 8 句（14.2 秒）：掌聲 → 素材庫裡沒有對得上的"], str(texts))
    check("找到的勾著、對不上的不能勾", [(r.box.isChecked(), r.box.isEnabled()) for r in dlg.rows]
          == [(True, True), (True, True), (False, False)])
    check("狀態寫建議幾處、找到幾個", "建議了 3 處" in dlg.status.text() and "找到 2 個" in dlg.status.text(), dlg.status.text())

    # ----- 3 -----
    check("聽聽看：播放頭跳到那一句、音樂軌不變", dlg.preview(dlg.rows[1]) == 6.25
          and wait_until(lambda: abs(p.player.position() - 6250) < 150) and p.tracks["music"] == [])

    # ----- 4 -----
    dlg.all_box.setChecked(False)
    check("全部勾選關掉：對不上的照樣沒勾", not dlg.rows[2].box.isChecked())
    check("沒勾：講一聲", dlg.apply() == 0 and "沒有勾" in dlg.status.text() and p.tracks["music"] == [])
    dlg.all_box.setChecked(True)
    check("全部勾選：對不上的不會被勾", not dlg.rows[2].box.isChecked())
    p.toggle_lock("music")
    check("音樂軌鎖住：不放、照實講", dlg.apply() == 0 and "鎖住" in dlg.status.text() and p.tracks["music"] == []
          and len(dlg.rows) == 3, dlg.status.text())
    p.toggle_lock("music")
    check("放上音樂軌：兩段", dlg.apply() == 2, dlg.status.text())
    music = sorted((os.path.basename(m["path"]), m["at"]) for m in p.tracks["music"])
    check("音效在那一句開始、配樂從 0 秒", music == [("輕快烏克麗麗.wav", 0.0), ("門鈴叮咚.wav", 6.25)], str(music))
    check("照實講", "放了 2 段" in dlg.status.text())
    check("放過的從清單拿掉、剩下的不能放", len(dlg.rows) == 1 and not dlg.apply_btn.isEnabled())
    p.undo()
    check("一步復原：全部拿掉", p.tracks["music"] == [])

    # ----- 5 -----
    old = aisound.MAX_BATCH
    aisound.MAX_BATCH = 10
    sent.clear()
    replies[:] = ['{"music": {"words": ["輕快"]}, "sfx": [{"n": 2, "words": ["叮咚"]}]}',
                  '{"music": {"words": ["悲傷"]}, "sfx": [{"n": 3, "words": ["叮咚"]}]}']
    try:
        ok = dlg.start() and wait_until(lambda: not dlg.busy)
    finally:
        aisound.MAX_BATCH = old
    second = sent[1]["messages"][0]["content"].splitlines() if len(sent) > 1 else []
    check("分兩批送、第二批從 1 編號", ok and len(sent) == 2 and second[0] == "1. 第10句", str(second[:2]))
    check("配樂用第一批的、音效換回整份的時間", [(r.fix["kind"], r.fix["at"], r.fix["words"]) for r in dlg.rows]
          == [("music", 0.0, ["輕快"]), ("sfx", 2.25, ["叮咚"]), ("sfx", 24.25, ["叮咚"])], str([r.fix for r in dlg.rows]))
    replies[:] = [aiassist.AIError("連不上服務")]
    check("失敗照實講", dlg.start() and wait_until(lambda: not dlg.busy) and "沒成功：連不上服務" in dlg.status.text())
    check("再開是同一個", win.open_ai_sound() is dlg and isinstance(dlg, ai_sound.AISoundDialog))

    dlg.close()
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("AI 推薦配樂與音效（E-14b3）介面測試全數通過。")

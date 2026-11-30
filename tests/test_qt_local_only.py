# -*- coding: utf-8 -*-
"""
剪輯器 E-11h1：「只限本機」與「啟動時查新版」。
1. 位置：檔案選單「隱私與連線」兩個勾選、有提示；預設只限本機沒勾、查新版有勾；勾了寫回 qt_privacy、狀態列講。
2. 只限本機開著：查新版不查；翻譯字幕〔開始翻譯〕〔多語字幕包〕不能按、說明講原因、硬按也不送；
   即時查譯不送（快取照樣顯示）；生成字幕用 OpenAI API 時不能開始、講原因；批次用 API 時拒絕、講原因；
   下載安裝 ffmpeg 不下載、講原因。每一條都用假的送出函式確認「真的沒有送」。
3. 只限本機關掉：翻譯可以按、即時查譯照送、查新版照查；查新版勾掉只擋查新版。
4. 照設定開：一開窗就勾著、狀態列講只限本機。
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
    from gui_qt import batch_dialog as bd  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import generate_dialog as gd  # noqa: E402
    from gui_qt import install_dialog as idlg  # noqa: E402
    from gui_qt import quicklookup_dialog as qd  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from gui_qt import translate_dialog as td  # noqa: E402
    from subtitle import ffmpeg_setup, netpolicy, pipeline, quicktranslate, translator  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    sent = []
    translator.translate_cues = lambda *a, **k: sent.append("translate") or []
    quicktranslate.translate_snippet = lambda *a, **k: sent.append("lookup") or {"translation": "x"}
    pipeline.generate_cues = lambda *a, **k: sent.append("generate") or ([], 0)
    pipeline.run_batch = lambda *a, **k: sent.append("batch") or []
    ffmpeg_setup.install_ffmpeg = lambda *a, **k: sent.append("download") or {}

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["transcription"].update(api_key="sk-test", use_api=True)
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"
    checks_sent = []
    win.update_worker.start = lambda *a: checks_sent.append(a)

    # ----- 1 -----
    win._sync_menus()
    titles = [a.text() for a in win.menuBar().actions()]
    file_menu = win.menuBar().actions()[titles.index("檔案")].menu()
    sub = next((a.menu() for a in file_menu.actions() if a.menu() and a.menu().title() == "隱私與連線"), None)
    check("檔案選單：隱私與連線兩個勾選", sub is not None and [a.text() for a in sub.actions()]
          == ["只限本機（不連外）", "啟動時查新版"])
    check("兩個都有提示", win.local_only_action.toolTip() and win.update_check_action.toolTip())
    check("預設：只限本機沒勾、查新版有勾、都能改", not win.local_only_action.isChecked()
          and win.update_check_action.isChecked() and win.update_check_action.isEnabled())
    check("預設：查新版照查", win.start_update_check() and len(checks_sent) == 1)
    win.local_only_action.trigger()
    check("勾只限本機：寫回 qt_privacy、狀態列講", cfg["qt_privacy"]["local_only"] is True
          and "只限本機" in win.statusBar().currentMessage(), str(cfg.get("qt_privacy")))
    check("勾只限本機：查新版那一項灰掉（勾選留著）", not win.update_check_action.isEnabled()
          and win.update_check_action.isChecked())

    # ----- 2 -----
    check("只限本機：查新版不查", not win.start_update_check() and len(checks_sent) == 1)
    p.set_cues([{"start": 0.0, "end": 1.0, "text": "你好"}, {"start": 1.0, "end": 2.0, "text": "再見"}])
    tdlg = td.TranslateDialog(p, win)
    tdlg.refresh()
    check("翻譯：開始不能按、說明講只限本機", not tdlg.start_btn.isEnabled() and "只限本機" in tdlg.notice.text(),
          tdlg.notice.text())
    tdlg.pack_edit.setText("en,ja")
    tdlg.refresh()
    check("翻譯：多語字幕包也不能按、說明不講「會送」", not tdlg.pack_btn.isEnabled()
          and "只限本機" in tdlg.pack_note.text() and "會把" not in tdlg.pack_note.text(), tdlg.pack_note.text())
    tdlg._ask_folder = lambda: tmp
    check("翻譯：硬按也不送", not tdlg.start() and not tdlg.start_pack() and "translate" not in sent, str(sent))

    qdlg = qd.QuickLookupDialog(p, win.cue_panel, win)
    check("即時查譯：不送、講原因", not qdlg.submit("Hello world, how are you", manual=True)
          and "只限本機" in qdlg.status_label.text() and "lookup" not in sent, qdlg.status_label.text())
    settings = qdlg.current_settings()
    qdlg.cache.put(quicktranslate.normalize_snippet("Good morning everyone"), settings["target_language"],
                   {"translation": "大家早安", "terms": [], "source_language": "en"}, settings["explain"])
    check("即時查譯：快取在本機，照樣顯示", qdlg.submit("Good morning everyone", manual=True) and "lookup" not in sent)

    main = os.path.join(tmp, "訪談.mp4")
    import subprocess
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=duration=1", main], check=True)
    p.media_path = main
    gdlg = gd.GenerateDialog(p, win)
    gdlg.refresh()
    check("生成字幕（API）：不能開始、講原因、講怎麼改用本機", not gdlg.start_btn.isEnabled()
          and "只限本機" in gdlg.notice.text() and "改用 OpenAI API" in gdlg.notice.text(), gdlg.notice.text())
    gdlg.start_btn.setEnabled(True)  # 按鈕狀態沒更新也照樣擋
    check("生成字幕（API）：硬按也不送", not gdlg.start() and "generate" not in sent, str(sent))

    bdlg = bd.BatchDialog(p, win)
    bdlg.add_files([main])
    bdlg._ask_send = lambda text: True
    bdlg.refresh()
    check("批次（API）：說明講只限本機", "只限本機" in bdlg.notice.text(), bdlg.notice.text())
    check("批次（API）：拒絕、講原因、不送", not bdlg.start() and "只限本機" in bdlg.status_label.text()
          and "batch" not in sent, bdlg.status_label.text())

    inst = idlg.FfmpegInstallDialog(win)
    check("下載安裝：不下載、講原因", not inst.start() and "只限本機" in inst.status_label.text()
          and not inst.worker.busy, inst.status_label.text())
    wait(100)
    check("下載安裝：真的沒有下載", "download" not in sent, str(sent))

    # ----- 3 -----
    win.local_only_action.trigger()
    check("關掉只限本機：寫回、查新版那一項又能改", cfg["qt_privacy"]["local_only"] is False
          and win.update_check_action.isEnabled())
    tdlg.refresh()
    check("關掉只限本機：翻譯可以按", tdlg.start_btn.isEnabled(), tdlg.notice.text())
    check("關掉只限本機：查新版照查", win.start_update_check() and len(checks_sent) == 2)
    win.update_check_action.trigger()
    check("查新版勾掉：寫回、不查", cfg["qt_privacy"]["update_check"] is False and not win.start_update_check()
          and len(checks_sent) == 2)
    tdlg.refresh()
    check("查新版勾掉：翻譯不受影響", tdlg.start_btn.isEnabled())
    check("關掉只限本機：即時查譯照送", qdlg.submit("Thank you very much indeed", manual=True))
    wait(200)
    check("關掉只限本機：真的送了", "lookup" in sent, str(sent))
    for d in (tdlg, qdlg, gdlg, bdlg, inst):
        d.close()
    win.close()
    wait(50)

    # ----- 4 -----
    cfg2 = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg2["qt_privacy"] = {"local_only": True, "update_check": False}
    win2 = ed.EditorWindow(cfg2)
    win2.show()
    wait(50)
    check("照設定開：勾著只限本機、查新版沒勾", win2.local_only_action.isChecked()
          and not win2.update_check_action.isChecked())
    check("照設定開：狀態列講只限本機", "只限本機" in win2.statusBar().currentMessage(),
          win2.statusBar().currentMessage())
    check("照設定開：不查新版", not win2.start_update_check())
    win2.close()
    wait(50)

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

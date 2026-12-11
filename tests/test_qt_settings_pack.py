# -*- coding: utf-8 -*-
"""
剪輯器 E-16h2：檔案 →〔設定包匯出…〕〔設定包匯入…〕（核心在 test_settingspack.py）。
1. 匯出：有設定的組才能勾；存成檔、補副檔名、不含金鑰；全不勾不能按。
2. 匯入：讀不了的檔在狀態列講原因、不開窗；讀得出來開窗寫內容與略過的；只套勾的組、改進這次開啟的設定、講改了哪些。
"""
import copy
import json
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
    print("SKIP 這個環境沒有 PySide6：略過（核心在 test_settingspack.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import settings_pack as spd  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import settingspack  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["corrections"] = [{"find": "雲端", "replace": "云端"}]
    cfg["subtitle_style"]["font_size"] = 72
    cfg["transcription"]["api_key"] = "sk-秘密"
    win = ed.EditorWindow(cfg)

    # ----- 1. 匯出 -----
    check("檔案選單有匯出、匯入", "檔案/設定包匯出…" in win.menu_actions and "檔案/設定包匯入…" in win.menu_actions)
    win.menu_actions["檔案/設定包匯出…"].trigger()
    dlg = win.settings_pack_dialog
    check("匯出視窗：講不含金鑰、輸出資料夾不帶", "不含任何金鑰" in dlg.intro_label.text() and "輸出資料夾" in dlg.intro_label.text())
    check("有設定的組勾著；沒有的（隱私：沒設過）灰掉", dlg.boxes["corrections"].isChecked() and dlg.boxes["style"].isChecked()
          and not dlg.boxes["privacy"].isEnabled() and dlg.boxes["privacy"].toolTip())
    for code in ("output", "branding"):
        dlg.boxes[code].setChecked(False)
    check("勾的組", dlg.groups() == ["corrections", "style"], str(dlg.groups()))
    path = os.path.join(tmp, "給同事")
    text = dlg.run(path)
    saved = path + settingspack.EXTENSION
    check("存好了：補副檔名、講路徑與不含金鑰", os.path.exists(saved) and saved in text and "不含任何金鑰" in text, text)
    body = open(saved, encoding="utf-8").read()
    check("檔裡只有勾的兩組、沒有金鑰", set(json.loads(body)["sections"]) == {"corrections", "style"} and "秘密" not in body)
    for box in dlg.boxes.values():
        box.setChecked(False)
    check("全不勾：〔存成設定包…〕不能按、按了不做", not dlg.action_btn.isEnabled() and dlg.run(path) == "")
    dlg.boxes["style"].setChecked(True)
    check("取消存檔：不寫", (lambda: (setattr(dlg, "_ask_save_path", lambda: ""), dlg.run())[1])() == "")
    bad = dlg.run(os.path.join(tmp, "沒有這個資料夾", "a.srtpack"))
    check("存不進去：講原因", bad.startswith("沒有存成："), bad)
    dlg.close()
    win.close()

    # ----- 2. 匯入 -----
    friend = copy.deepcopy(config.DEFAULT_CONFIG)
    friend["corrections"] = [{"find": "影片", "replace": "視頻"}]
    win2 = ed.EditorWindow(friend)
    junk = os.path.join(tmp, "壞的.srtpack")
    open(junk, "w", encoding="utf-8").write("不是設定包")
    check("讀不了：不開窗、狀態列講原因", win2.open_settings_pack_import(junk) is None
          and "設定包沒有匯入" in win2.statusBar().currentMessage(), win2.statusBar().currentMessage())
    check("沒有這個檔：不開窗", win2.open_settings_pack_import(os.path.join(tmp, "沒有.srtpack")) is None
          and "讀不了" in win2.statusBar().currentMessage())
    check("取消選檔：不開窗", (lambda: (setattr(spd, "ask_open_path", lambda parent: ""),
                                       win2.open_settings_pack_import())[1])() is None)
    pack = json.loads(body)
    pack["sections"]["style"]["transcription"] = {"api_key": "偷渡"}
    sneaky = os.path.join(tmp, "夾帶.srtpack")
    open(sneaky, "w", encoding="utf-8").write(json.dumps(pack, ensure_ascii=False))
    dlg2 = win2.open_settings_pack_import(sneaky)
    check("讀得出來：開窗、寫內容（詞庫 1 條）", dlg2 is not None and "自動修正詞庫（1 條）" in dlg2.intro_label.text(),
          dlg2.intro_label.text() if dlg2 else "")
    check("寫讀檔時略過的", dlg2.problem_label.isVisibleTo(dlg2) and "transcription" in dlg2.problem_label.text())
    check("設定包裡有的組才能勾", dlg2.boxes["corrections"].isEnabled() and dlg2.boxes["style"].isEnabled()
          and not dlg2.boxes["output"].isEnabled())
    dlg2.boxes["style"].setChecked(False)
    text = dlg2.run()
    check("只套勾的組：詞庫合併、字幕樣式不動", [r["find"] for r in friend["corrections"]] == ["影片", "雲端"]
          and friend["subtitle_style"]["font_size"] == config.DEFAULT_CONFIG["subtitle_style"]["font_size"], str(friend["corrections"]))
    check("改的是這次開啟的設定（同一份）", win2.config_data is friend)
    check("講改了哪些、重開後全部看得到", "已匯入：詞庫" in text and "重開剪輯器" in text, text)
    check("金鑰沒被寫進來", friend["transcription"]["api_key"] == config.DEFAULT_CONFIG["transcription"]["api_key"])
    dlg2.boxes["style"].setChecked(True)
    text = dlg2.run()
    check("再勾字幕樣式：套上", friend["subtitle_style"]["font_size"] == 72 and "字幕樣式" in text, text)
    dlg2.close()
    win2.close()
    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

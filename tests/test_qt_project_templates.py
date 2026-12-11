# -*- coding: utf-8 -*-
"""
剪輯器 E-13h1：專案模板（檔案 →〔專案模板…〕、gui_qt/project_templates.py）。

規則在 test_projtemplates.py；這裡驗介面：

1. 檔案選單有〔專案模板…〕，按了開視窗；清單列內建的全部、預設樣子不是任何一個（沒有「目前」）；
   右邊寫選的那一個會設成什麼；內建的不能刪；還沒套過〔還原套用前〕不能按。
2. 開了影片、套「Vlog」：字幕樣式（播放器、設定）、整支轉場（下拉與長度）、主片特效（播放器與屬性面板）都換好；
   字型、重點字詞照留；個別接縫照留；清單上 Vlog 標「目前」；狀態列講一聲。
3. 〔還原套用前〕：三項都放回套用前的樣子；按完不能再按。
4. 套「口播」再自己微調特效：不再是「目前」。
5. 〔把目前的樣子存成模板…〕：存進設定（qt_project_templates）、清單多一個★、選著它、標「目前」、可以刪；
   取消（空名）不存；用內建名稱講原因不存。〔刪除〕：設定裡拿掉。
6. 存專案再開：套的樣子跟著專案（字幕樣式、轉場、特效本來就存在專案裡）。
7. 還沒開影片也能套：只換字幕與轉場；輸出中不套。
8. 深淺主題切換不出錯。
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

if PySide6 is None or not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg（規則在 test_projtemplates.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import project_templates as ptq  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import projtemplates as pt  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, timeout_ms=20000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25:d=4",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", main], check=True)

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "dark"
    cfg["subtitle_style"] = dict(cfg.get("subtitle_style") or {}, font_family="標楷體", emphasis_words="折扣")
    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"
    shown = []
    win._exec_templates_dialog = shown.append  # 不真的 exec（會等人按）

    def rows(dlg):
        return [dlg.list.item(i).text() for i in range(dlg.list.count())]

    def select(dlg, code):
        for i in range(dlg.list.count()):
            if dlg.list.item(i).data(Qt.UserRole) == code:
                dlg.list.setCurrentRow(i)
                return True
        return False

    vlog = next(t for t in pt.BUILTIN if t["name"] == "Vlog")
    talk = next(t for t in pt.BUILTIN if t["name"] == "口播")

    # ----- 1 -----
    check("檔案選單有〔專案模板…〕", "檔案/專案模板…" in win.menu_actions)
    win.menu_actions["檔案/專案模板…"].trigger()
    check("按了開視窗", len(shown) == 1 and isinstance(shown[0], ptq.ProjectTemplatesDialog))
    dlg = shown[0]
    check("清單列內建的全部", [dlg.list.item(i).data(Qt.UserRole) for i in range(dlg.list.count())]
          == list(pt.BUILTIN_CODES))
    check("預設樣子不是任何一個（沒有「目前」）", not any(ptq.NOW_MARK in r for r in rows(dlg)), rows(dlg))
    select(dlg, vlog["code"])
    check("右邊寫會設成什麼", dlg.title.text() == "Vlog" and dlg.tip.text() == vlog["tip"]
          and dlg.detail.text() == "\n".join(pt.describe(vlog)))
    check("內建的不能刪、還沒套過不能還原", not dlg.delete_btn.isEnabled() and not dlg.undo_btn.isEnabled()
          and dlg.apply_btn.isEnabled())
    check("按鈕都有提示", all(b.toolTip() for b in (dlg.apply_btn, dlg.undo_btn, dlg.save_btn, dlg.delete_btn)))

    # ----- 2 -----
    p.open_video(main)
    wait_until(lambda: p.player.duration() > 0)
    wait(100)
    p.set_main_effects([{"kind": "mono", "amount": 70}])
    p.seam_overrides = {3.0: ""}
    p._on_seam_changed()
    look0 = copy.deepcopy(win.project_look())
    style0 = dict(p._style)
    dlg.refresh(select=vlog["code"])
    check("套用", dlg.apply_selected())
    want = pt.apply(vlog, **look0)
    check("字幕樣式換好（播放器、設定）", p._style == want["style"] and cfg["subtitle_style"] == want["style"])
    check("字型、重點字詞照留", p._style["font_family"] == "標楷體" and p._style["emphasis_words"] == "折扣")
    check("字幕動畫換成模板的", p._style["anim_in"] == "fade" and p._style["anim_out"] == "fade")
    check("整支轉場換好（下拉與長度）", p.seam_combo.currentData() == "dissolve"
          and abs(p.seam_spin.value() - vlog["seam"]["duration"]) < 1e-6)
    check("個別接縫照留", p.seam_overrides == {3.0: ""})
    check("主片特效換好（播放器）", p.main_effects == vlog["effects"], p.main_effects)
    check("屬性面板照著填", win.main_effects.current() == p.main_effects and win.main_effects.checks["warm"].isChecked()
          and not win.main_effects.checks["mono"].isChecked())
    check("專案記得這些", p.project_state()["seam"]["type"] == "dissolve"
          and p.project_state()["effects"] == vlog["effects"] and p.project_state()["style"]["anim_in"] == "fade")
    check("清單上 Vlog 標「目前」", rows(dlg)[list(pt.BUILTIN_CODES).index(vlog["code"])].endswith(ptq.NOW_MARK), rows(dlg))
    check("狀態列講一聲", "Vlog" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    check("說明那一行講可以還原", "還原套用前" in dlg.note.text() and dlg.undo_btn.isEnabled())

    # ----- 3 -----
    check("還原套用前", dlg.restore_before())
    check("字幕樣式放回", p._style == style0 and cfg["subtitle_style"] == style0)
    check("轉場放回", p.seam_combo.currentData() == look0["seam"]["type"]
          and abs(p.seam_spin.value() - look0["seam"]["duration"]) < 1e-6)
    check("特效放回", p.main_effects == [{"kind": "mono", "amount": 70}] and win.main_effects.checks["mono"].isChecked())
    check("還原完不能再按", not dlg.undo_btn.isEnabled() and not dlg.restore_before())
    check("還原完沒有「目前」", not any(ptq.NOW_MARK in r for r in rows(dlg)))

    # ----- 4 -----
    select(dlg, talk["code"])
    dlg.apply_selected()
    check("套口播：底條開、沒有特效", p._style.get("box_enabled") is True and p.main_effects == [])
    check("套口播：標「目前」", rows(dlg)[list(pt.BUILTIN_CODES).index(talk["code"])].endswith(ptq.NOW_MARK))
    win.main_effects.checks["vignette"].setChecked(True)
    dlg.refresh()
    check("自己微調特效：不再是「目前」", not any(ptq.NOW_MARK in r for r in rows(dlg)))

    # ----- 5 -----
    dlg._ask_name = lambda suggestion: ""
    check("取消（空名）不存", dlg.save_current() is None and not cfg.get(pt.CONFIG_KEY))
    dlg._ask_name = lambda suggestion: "口播"
    check("內建名稱：不存、講原因", dlg.save_current() is None and "內建" in dlg.note.text())
    asked = []
    dlg._ask_name = lambda suggestion: (asked.append(suggestion), "我的口播")[1]
    saved = dlg.save_current()
    check("問名稱時給建議名稱", asked == ["我的模板 1"], asked)
    check("存進設定", saved is not None and [t["code"] for t in cfg[pt.CONFIG_KEY]] == ["user:1"]
          and cfg[pt.CONFIG_KEY][0]["effects"] == [{"kind": "vignette", "amount": 50}])
    check("清單多一個★、選著它", rows(dlg)[-1].startswith("★ 我的口播") and dlg.selected_code() == "user:1", rows(dlg))
    check("存好的標「目前」", rows(dlg)[-1].endswith(ptq.NOW_MARK))
    check("自己的可以刪", dlg.delete_btn.isEnabled())
    select(dlg, vlog["code"])
    dlg.apply_selected()
    select(dlg, "user:1")
    dlg.apply_selected()
    check("套自己的：特效、底條回來", p.main_effects == [{"kind": "vignette", "amount": 50}]
          and p._style.get("box_enabled") is True)
    reopened = ptq.ProjectTemplatesDialog(win, win)
    check("重開視窗：自己的還在", rows(reopened)[-1].startswith("★ 我的口播"))
    reopened.deleteLater()

    # ----- 6 -----
    proj = os.path.join(tmp, "a.srtproj")
    check("存專案", p.save_project(proj))
    select(dlg, vlog["code"])
    dlg.apply_selected()
    check("開專案", p.open_project(proj))
    wait_until(lambda: p.player.duration() > 0)
    check("開專案：特效、轉場、字幕照專案", p.main_effects == [{"kind": "vignette", "amount": 50}]
          and p.seam_combo.currentData() == "" and p._style.get("box_enabled") is True)

    select(dlg, "user:1")
    check("刪除", dlg.delete_selected())
    check("設定裡拿掉、清單少一個", cfg[pt.CONFIG_KEY] == [] and len(rows(dlg)) == len(pt.BUILTIN))

    # ----- 7 -----
    p.exporter.busy = True
    select(dlg, vlog["code"])
    before = copy.deepcopy(win.project_look())
    check("輸出中：不套、講原因", not dlg.apply_selected() and win.project_look() == before and "輸出中" in dlg.note.text())
    p.exporter.busy = False

    cfg2 = copy.deepcopy(config.DEFAULT_CONFIG)
    win2 = ed.EditorWindow(cfg2)
    win2._exec_templates_dialog = lambda d: None
    d2 = win2.open_project_templates()
    for i in range(d2.list.count()):
        if d2.list.item(i).data(Qt.UserRole) == vlog["code"]:
            d2.list.setCurrentRow(i)
    check("還沒開影片：照樣能套（字幕與轉場）", d2.apply_selected()
          and win2.player_panel._style["anim_in"] == "fade" and win2.player_panel.seam_combo.currentData() == "dissolve")
    check("還沒開影片：特效沒有對象、不收", win2.player_panel.main_effects == [])
    win2.close()

    check("還沒開影片：不放文字", win2.player_panel.tracks["texts"] == [])

    # ----- 9：片頭片尾的文字（E-13h2a）-----
    cinema = next(t for t in pt.BUILTIN if t["code"] == "cinema")
    tutorial = next(t for t in pt.BUILTIN if t["code"] == "tutorial")
    p.tracks["texts"] = []
    p.refresh_tracks()
    check("自己加一段文字", p.add_text(at=1.0, text="我加的"))
    select(dlg, cinema["code"])
    check("套電影感", dlg.apply_selected())
    marks = [i.get(pt.TEXT_MARK) for i in p.tracks["texts"]]
    check("文字軌：自己的照留、放片頭標題與片尾感謝", [i["text"] for i in p.tracks["texts"]] == ["我加的", "標題", "感謝收看"]
          and marks == [None, "start:title", "end:thanks"], str(p.tracks["texts"]))
    check("狀態列講片頭片尾的字", "片頭片尾的字都換好了" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    check("電影感標「目前」", rows(dlg)[list(pt.BUILTIN_CODES).index("cinema")].endswith(ptq.NOW_MARK), rows(dlg))
    p.tracks["texts"][2]["text"] = "謝謝收看"
    p.refresh_tracks()
    select(dlg, tutorial["code"])
    dlg.apply_selected()
    check("換教學：沒改字的拿掉、改過字的留、放章節標題",
          [i["text"] for i in p.tracks["texts"]] == ["我加的", "謝謝收看", "第一章"], str(p.tracks["texts"]))
    p.undo()
    check("Ctrl+Z：文字軌回到套教學之前", [i["text"] for i in p.tracks["texts"]] == ["我加的", "標題", "謝謝收看"],
          str(p.tracks["texts"]))
    p.tracks["texts"] = [dict(i) for i in p.tracks["texts"][:1]]
    p.refresh_tracks()
    dlg.apply_selected()
    check("還原套用前：文字也放回", dlg.restore_before() and [i["text"] for i in p.tracks["texts"]] == ["我加的"])
    dlg.apply_selected()
    dlg.apply_selected()
    check("同一個連套兩次：不重複放", [i["text"] for i in p.tracks["texts"]] == ["我加的", "第一章"], str(p.tracks["texts"]))
    dlg._ask_name = lambda suggestion: "我的教學"
    dlg.apply_selected()
    mine = dlg.save_current()
    check("存成自己的：記下片頭章節標題", mine is not None and mine["texts"] == [{"where": "start", "template": "chapter"}])

    # ----- 10：畫面比例（E-13h2b3）-----
    shorts = next(t for t in pt.BUILTIN if t["code"] == "shorts")
    p.set_aspect("source")
    select(dlg, shorts["code"])
    check("套直式短片：畫面比例換成 9:16", dlg.apply_selected() and p.aspect == "9:16"
          and p.aspect_combo.currentData() == "9:16")
    check("狀態列講畫面比例也換了", "畫面特效、畫面比例" in win.statusBar().currentMessage(),
          win.statusBar().currentMessage())
    check("直式短片標「目前」", rows(dlg)[list(pt.BUILTIN_CODES).index("shorts")].endswith(ptq.NOW_MARK), rows(dlg))
    p.set_aspect("1:1")
    dlg.refresh()
    check("改了比例：不再是直式短片", not rows(dlg)[list(pt.BUILTIN_CODES).index("shorts")].endswith(ptq.NOW_MARK))
    check("還原套用前：比例也放回", dlg.restore_before() and p.aspect == "source", p.aspect)
    select(dlg, shorts["code"])
    dlg.apply_selected()
    select(dlg, tutorial["code"])
    dlg.apply_selected()
    check("換教學：回到照原片", p.aspect == "source")
    p.set_aspect("4:5")
    dlg._ask_name = lambda suggestion: "我的貼文"
    mine = dlg.save_current()
    check("存成自己的：記下 4:5", mine is not None and mine["aspect"] == "4:5")

    # ----- 8 -----
    try:
        win.apply_editor_theme("light")
        dlg.refresh()
        win.apply_editor_theme("dark")
        check("深淺主題切換不出錯", True)
    except Exception as exc:  # noqa: BLE001
        check("深淺主題切換不出錯", False, repr(exc))

    win.close()

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("專案模板（E-13h1）介面測試全數通過。")

# -*- coding: utf-8 -*-
"""
剪輯器 E-11c：剪口播一條龍。
1. 屬性面板「剪點」那一段：〔一鍵剪口播〕、停頓門檻數字框在剪點種類上面；編輯選單有「一鍵剪口播」；FEATURE_MAP 有兩項。
2. 按〔一鍵剪口播〕：剪點換成剪口播、時間軸畫出來、「預覽剪後」勾起來；選單那一項做一樣的事。
3. 停頓門檻：起始值照設定；改了寫回 config["jumpcut"]["min_gap"]、剪口播的剪點馬上重算（剪得比較少）。
   看的是重講或沒顯示剪點時，只寫設定不重算。
4. 沒字幕：按了不報錯，狀態寫還沒有字幕，預覽剪後不勾。
5. 審片的「冷場門檻」改名「審片冷場門檻」，跟停頓門檻分開。
6. 四頁籤：兩個元件也在剪點那一列。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import app as qt_app  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import review_panel  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import cutmarks  # noqa: E402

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

    video = os.path.join(tmp, "口播.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=25",
                    "-f", "lavfi", "-i", "sine=frequency=440", "-t", "17", "-c:v", "libx264", "-preset",
                    "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", video], check=True)
    CUES = [
        {"start": 0.0, "end": 2.0, "text": "大家好今天來講剪輯"},
        {"start": 2.2, "end": 2.8, "text": "嗯"},
        {"start": 5.0, "end": 7.0, "text": "第一步是打開軟體"},
        {"start": 7.2, "end": 9.0, "text": "第一步是打開這個軟體"},
        {"start": 9.1, "end": 11.0, "text": "然後匯入素材"},
        {"start": 14.0, "end": 16.0, "text": "最後輸出影片"},
    ]

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg.setdefault("jumpcut", {})["min_gap"] = 1.5
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"

    # ----- 1. 位置 -----
    page = win.inspector_pages["project"]
    check("〔一鍵剪口播〕在屬性面板（專案頁）", page.isAncestorOf(p.talk_btn))
    check("停頓門檻在屬性面板（專案頁）", page.isAncestorOf(p.gap_spin))
    y = lambda w: w.mapTo(page, w.rect().topLeft()).y()  # noqa: E731
    win.inspector_body.show()  # 沒開影片時整頁是空狀態（E-17b）：先露出來量位置
    wait(40)
    check("按鈕、門檻排在剪點種類上面", y(p.talk_btn) < y(p.gap_spin) < y(p.cut_combo),
          f"{y(p.talk_btn)} {y(p.gap_spin)} {y(p.cut_combo)}")
    win._sync_inspector_empty()
    check("編輯選單有「一鍵剪口播」", "編輯/一鍵剪口播" in win.menu_actions)
    paths = {path for _n, path, where in ed.FEATURE_MAP if where == "inspector"}
    check("FEATURE_MAP：兩項都在屬性面板", {"player_panel.talk_btn", "player_panel.gap_spin"} <= paths)
    check("提示寫清楚：三種剪點、不動原片", all(w in p.talk_btn.toolTip() for w in ("停頓", "重講", "口頭禪", "原片")))
    check("停頓門檻提示寫跟一般版同一份設定", "最短停頓秒數" in p.gap_spin.toolTip())
    check("停頓門檻起始值照設定（1.5 秒）", abs(p.gap_spin.value() - 1.5) < 1e-9, str(p.gap_spin.value()))
    check("剪點種類選單第一個（不顯示之後）是剪口播", p.cut_combo.itemData(1) == cutmarks.TALK)
    from PySide6.QtCore import Qt as _Qt  # noqa: E402
    check("剪口播那一項的提示寫出三種", all(w in str(p.cut_combo.itemData(1, _Qt.ToolTipRole)) for w in ("停頓", "重講", "口頭禪")))

    # ----- 4. 沒字幕 -----
    p.talk_btn.click()
    wait(40)
    check("沒字幕按了：狀態寫還沒有字幕", "還沒有字幕" in p.cut_label.text(), p.cut_label.text())
    check("沒字幕：預覽剪後不勾", not p.preview_cut_box.isChecked())

    # ----- 2. 按下去 -----
    p.show_cut_marks("")
    p.open_video(video)
    wait_until(lambda: p.timeline.duration > 16)
    p.set_cues(copy.deepcopy(CUES), os.path.join(tmp, "口播.srt"))
    wait(60)
    check("（起點：沒顯示剪點、沒勾預覽剪後）", p.cut_combo.currentData() == "" and not p.preview_cut_box.isChecked())
    p.talk_btn.click()
    wait(60)
    check("按了：剪點換成剪口播", p.cut_combo.currentData() == cutmarks.TALK)
    marks = p.cut_plan["marks"] if p.cut_plan else []
    check("時間軸畫出剪口播的剪點", marks and all(m["source"] == cutmarks.TALK for m in marks)
          and len(p.timeline.cut_marks) == len(marks), str(marks))
    check("有口頭禪那一處", any(m["reasons"] == ["口頭禪"] for m in marks))
    check("「預覽剪後」勾起來了", p.preview_cut_box.isChecked())
    check("狀態寫剪口播幾處", p.cut_label.text().startswith(cutmarks.SOURCE_LABELS[cutmarks.TALK]), p.cut_label.text())

    p.show_cut_marks("")
    p.preview_cut_box.setChecked(False)
    win.menu_actions["編輯/一鍵剪口播"].trigger()
    wait(60)
    check("選單那一項做一樣的事", p.cut_combo.currentData() == cutmarks.TALK and p.preview_cut_box.isChecked())

    # ----- 3. 停頓門檻 -----
    before = p.cut_plan["removed_seconds"]
    p.gap_spin.setValue(4.0)
    wait(40)
    check("改門檻寫回設定", p._config["jumpcut"]["min_gap"] == 4.0, str(p._config.get("jumpcut")))
    check("剪口播馬上重算：剪得比較少", p.cut_plan["removed_seconds"] < before,
          f"{before} → {p.cut_plan['removed_seconds']}")
    check("門檻 4 秒：沒有停頓剪點了", all(not any("停頓" in r for r in m["reasons"]) for m in p.cut_plan["marks"]))
    p.show_cut_marks(cutmarks.JUMPCUT)
    wait(40)
    jc_before = len(p.cut_plan["marks"])
    p.gap_spin.setValue(1.0)
    wait(40)
    check("看停頓跳剪時改門檻也重算", len(p.cut_plan["marks"]) > jc_before, f"{jc_before} {len(p.cut_plan['marks'])}")
    p.show_cut_marks(cutmarks.RETAKES)
    wait(40)
    calls = []
    real = p.refresh_cut_marks
    p.refresh_cut_marks = lambda: calls.append(1) or real()
    p.gap_spin.setValue(2.0)
    wait(40)
    check("看重講時改門檻：只寫設定、不重算", p._config["jumpcut"]["min_gap"] == 2.0 and not calls, str(calls))
    p.refresh_cut_marks = real

    # ----- 5. 改名 -----
    labels = [label for _k, label, *_ in review_panel.SPINS]
    check("審片的冷場門檻改名「審片冷場門檻」", "審片冷場門檻" in labels and "冷場門檻" not in labels, str(labels))

    # ----- 6. 四頁籤 -----
    old = qt_app.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    op = old.player_panel
    check("四頁籤：〔一鍵剪口播〕、停頓門檻也在剪點那一列",
          op.cut_combo.parentWidget() is op.talk_btn.parentWidget() is op.gap_spin.parentWidget())
    old.close()
    win.close()
    wait(60)

    print()
    print("FAIL:", len(failures)) if failures else print("全部通過")
    sys.exit(1 if failures else 0)

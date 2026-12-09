# -*- coding: utf-8 -*-
"""
剪輯器 E-13d1：字幕入場出場動畫的介面（字幕樣式視窗〔動畫〕、播放器預覽）。規則與真的燒在 test_cueanim.py。

1. 字幕樣式視窗有〔動畫〕：入場、出場列出全部種類（每一種有提示）、預設無、長度不能改、寫「字幕沒有動畫」。
2. 選入場往上浮出、出場淡出、0.5 秒：樣式記下來、說明跟著改、長度能改。
3. 播放器預覽：句中跟沒動畫一模一樣；入場一半時半透明、比較低；出場一半時半透明；不在字幕裡不顯示。
4. 彈出：一半時縮放 0.85；打字機：一開始只有第一個字、打完整句（換行照留）；滑入：往左偏。
5. 逐字動態字幕開著：預覽不動、說明寫先不套。
6. 存專案：動畫設定跟著字幕樣式存、再開照樣；〔還原成打開時的樣式〕回到沒動畫。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過字幕動畫的介面（規則在 test_cueanim.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import player as pl  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import cueanim  # noqa: E402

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
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x208040:size=640x360:rate=30:d=6",
                    "-f", "lavfi", "-i", "sine=frequency=150:sample_rate=48000:d=6", "-c:v", "libx264",
                    "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", main], check=True)

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "dark"
    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"
    p.open_video(main)
    wait_until(lambda: p.player.duration() > 0)
    wait(100)
    p.set_cues([{"start": 1.0, "end": 3.0, "text": "字幕重點測試"}, {"start": 4.0, "end": 5.5, "text": "第一行\n第二行"}])
    item = p.subtitle_item

    def at(seconds):
        p._show_at(int(round(seconds * 1000)))
        return {"text": item.text(), "opacity": round(item.opacity(), 3), "x": round(item.pos().x(), 1),
                "y": round(item.pos().y(), 1), "scale": round(item.scale(), 3), "visible": item.isVisible()}

    base = at(2.0)
    early = at(1.15)
    check("沒動畫：剛出現也是完整、不透明、同一個位置", early == base, f"{early} {base}")

    # ----- 1 -----
    dlg = win.cue_panel.open_style()
    ins = [dlg.anim_in_combo.itemData(i) for i in range(dlg.anim_in_combo.count())]
    outs = [dlg.anim_out_combo.itemData(i) for i in range(dlg.anim_out_combo.count())]
    check("〔動畫〕在字幕樣式視窗裡", dlg.anim_box.title() == "動畫" and dlg.isAncestorOf(dlg.anim_box))
    check("入場、出場列出全部種類", ins == list(cueanim.IN_KINDS) and outs == list(cueanim.OUT_KINDS), f"{ins} {outs}")
    check("每一種有提示", all(dlg.anim_in_combo.itemData(i, Qt.ToolTipRole) == cueanim.IN_TIPS[k] for i, k in enumerate(ins))
          and all(dlg.anim_out_combo.itemData(i, Qt.ToolTipRole) == cueanim.OUT_TIPS[k] for i, k in enumerate(outs)))
    check("預設：無、長度不能改、寫沒有動畫", dlg.anim_in_combo.currentData() == "none"
          and dlg.anim_out_combo.currentData() == "none" and not dlg.anim_spin.isEnabled()
          and dlg.anim_note.text() == "字幕沒有動畫")

    # ----- 2 -----
    dlg.anim_in_combo.setCurrentIndex(dlg.anim_in_combo.findData("rise"))
    dlg.anim_out_combo.setCurrentIndex(dlg.anim_out_combo.findData("fade"))
    dlg.anim_spin.setValue(0.5)
    style = p._config["subtitle_style"]
    check("樣式記下來", (style.get("anim_in"), style.get("anim_out"), style.get("anim_seconds")) == ("rise", "fade", 0.5),
          str(style))
    check("說明跟著改、長度能改", dlg.anim_note.text() == "入場往上浮出、出場淡出（0.5 秒）" and dlg.anim_spin.isEnabled(),
          dlg.anim_note.text())

    # ----- 3 -----
    check("句中：跟沒動畫一模一樣", at(2.0) == base, str(at(2.0)))
    half = at(1.25)
    h = p._video_rect().height()
    check("入場一半：半透明、低 2% 畫面高", half["opacity"] == 0.5 and abs(half["y"] - base["y"] - 0.02 * h) < 1.0
          and half["x"] == base["x"], f"{half} {base} {h}")
    out = at(2.75)
    check("出場一半：半透明、位置不動", out["opacity"] == 0.5 and out["y"] == base["y"], str(out))
    check("不在字幕裡：不顯示", not at(3.5)["visible"])

    # ----- 4 -----
    dlg.anim_in_combo.setCurrentIndex(dlg.anim_in_combo.findData("pop"))
    pop = at(1.25)
    check("彈出一半：縮放 0.85", pop["scale"] == 0.85 and pop["opacity"] == 0.5, str(pop))
    dlg.anim_in_combo.setCurrentIndex(dlg.anim_in_combo.findData("slide"))
    slide = at(1.25)
    check("滑入一半：往左 3% 畫面寬", abs(base["x"] - slide["x"] - 0.03 * p._video_rect().width()) < 1.0, str(slide))
    dlg.anim_in_combo.setCurrentIndex(dlg.anim_in_combo.findData("type"))
    check("打字機一開始：只有第一個字、不透明", at(1.0)["text"] == "字" and at(1.0)["opacity"] == 1.0, str(at(1.0)))
    check("打字機一半（0.5 秒打 6 個字，第 i 個字在前面 i−1 個字打完時出現）：四個字", at(1.25)["text"] == "字幕重點",
          str(at(1.25)))
    check("打字機打完：整句", at(2.0)["text"] == "字幕重點測試")
    check("打字機兩行：換行照留、不算字", at(4.3)["text"] == "第一行\n第" and at(4.2)["text"] == "第一行",
          repr(at(4.3)["text"]))
    check("p.typed_prefix：剛好打到換行，不留空行", pl.typed_prefix("第一行\n第二行", 3) == "第一行"
          and pl.typed_count("第一行\n第二行") == 6)

    # ----- 5 -----
    dlg.anim_in_combo.setCurrentIndex(dlg.anim_in_combo.findData("fade"))
    dlg.dynamic_combo.setCurrentIndex(dlg.dynamic_combo.findData("karaoke"))
    check("逐字動態字幕開著：預覽不動", at(1.05)["opacity"] == 1.0)
    check("說明寫先不套", "先不套" in dlg.anim_note.text(), dlg.anim_note.text())
    dlg.dynamic_combo.setCurrentIndex(dlg.dynamic_combo.findData("off"))

    # ----- 6 -----
    state = p.project_state()
    check("專案記下動畫設定", state["style"].get("anim_in") == "fade" and state["style"].get("anim_seconds") == 0.5,
          str(state["style"]))
    win2 = ed.EditorWindow(copy.deepcopy(cfg))
    win2.show()
    wait(50)
    p2 = win2.player_panel
    p2._ask_discard = lambda *a, **k: "discard"
    p2._ask_project_discard = lambda *a, **k: "discard"
    p2.apply_project(copy.deepcopy(state))
    wait(50)
    dlg2 = win2.cue_panel.open_style()
    check("再開：照樣是淡入淡出 0.5 秒", dlg2.anim_in_combo.currentData() == "fade"
          and dlg2.anim_out_combo.currentData() == "fade" and dlg2.anim_spin.value() == 0.5)
    dlg2.close()
    win2.close()
    dlg.reset()
    check("〔還原成打開時的樣式〕：回到沒動畫", dlg.anim_in_combo.currentData() == "none"
          and cueanim.settings(p._config["subtitle_style"])["in"] == "none" and at(1.05) == base, str(at(1.05)))
    check("沒動畫的樣式不寫動畫欄位（跟以前一模一樣）",
          not any(k.startswith("anim_") for k in p._config["subtitle_style"]), str(p._config["subtitle_style"]))
    dlg.close()
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("字幕動畫（E-13d1）介面測試全數通過。")

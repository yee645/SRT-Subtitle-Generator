# -*- coding: utf-8 -*-
"""
剪輯器 E-13d3b：好幾句一起改字幕動畫（屬性面板〔套到好幾句…〕）。規則在 test_cueanim_range.py。

1. 沒選句子：按鈕不能按、open_cue_anim_range 不開。選第 2 句：小視窗範圍預設第 2～2 句，入場出場預設「不改」，
   〔套用〕不能按、寫原因；下拉列出不改、跟著整份、全部種類（有提示）。
2. 〔這句以後〕第 2～4 句、入場浮出：寫會改幾句；套用只改那幾句、狀態列講一聲、屬性面板跟著；
   一步復原（三句一起回去）、重做又回來。
3. 〔全部〕、出場「跟著整份」：拿掉每一句自己的出場；本來就是這樣的寫出來、不能按。範圍倒過來填也照樣。
4. 逐字動態字幕開著：按鈕與〔套用〕不能按、寫原因。
5. 字幕句數變了（刪了一句）：範圍上限跟著、會改幾句照新的算。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過好幾句一起改動畫（規則在 test_cueanim_range.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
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
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x208040:size=640x360:rate=30:d=8",
                    "-f", "lavfi", "-i", "sine=frequency=150:sample_rate=48000:d=8", "-c:v", "libx264",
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
    p.set_cues([{"start": 0.5, "end": 1.5, "text": "第一句"}, {"start": 2.0, "end": 3.0, "text": "第二句"},
                {"start": 3.5, "end": 4.5, "text": "第三句", "anim_out": "sink"},
                {"start": 5.0, "end": 6.0, "text": "第四句", "anim_out": "fade"}])
    btn = win.cue_anim_range_btn
    cin = win.cue_anim_in_combo

    # ----- 1 -----
    p.timeline.select_cue(-1, seek=False)
    win.sync_inspector()
    check("沒選句子：不開", win.open_cue_anim_range() is None and win.cue_anim_range is None)
    p.timeline.select_cue(1, seek=False)
    win.sync_inspector()
    check("選一句：按鈕能按", btn.isEnabled() and btn.toolTip())
    btn.click()
    dlg = win.cue_anim_range
    check("小視窗開著、範圍預設第 2～2 句", dlg is not None and dlg.isVisible() and dlg.span() == (1, 1))
    check("預設不改、〔套用〕不能按、寫原因", dlg.in_combo.currentData() == cueanim.KEEP
          and dlg.out_combo.currentData() == cueanim.KEEP and not dlg.apply_btn.isEnabled()
          and "不改" in dlg.summary.text(), dlg.summary.text())
    names = [dlg.in_combo.itemText(i) for i in range(dlg.in_combo.count())]
    check("下拉列出不改、跟著整份、全部種類", names == ["不改", "跟著整份", *cueanim.IN_KINDS.values()], str(names))
    check("每一項有提示", all(dlg.in_combo.itemData(i, Qt.ToolTipRole) for i in range(dlg.in_combo.count()))
          and all(dlg.out_combo.itemData(i, Qt.ToolTipRole) for i in range(dlg.out_combo.count())))

    # ----- 2 -----
    dlg.after_btn.click()
    dlg.in_combo.setCurrentIndex(dlg.in_combo.findData("rise"))
    check("〔這句以後〕第 2～4 句、寫會改幾句", dlg.span() == (1, 3) and "第 2～4 句裡的 3 句" in dlg.summary.text()
          and dlg.apply_btn.isEnabled(), dlg.summary.text())
    before = copy.deepcopy(p.cues)
    dlg.apply_btn.click()
    check("套用：只改第 2～4 句的入場", [c.get("anim_in") for c in p.cues] == [None, "rise", "rise", "rise"]
          and [c.get("anim_out") for c in p.cues] == [None, None, "sink", "fade"], str(p.cues))
    check("狀態列講一聲", "改了 3 句的動畫" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    win.sync_inspector()
    check("屬性面板跟著（選著的第 2 句）", cin.currentData() == "rise")
    check("套用完：本來就是這樣、不能再按", not dlg.apply_btn.isEnabled())
    p.undo()
    check("一步復原：三句一起回去", p.cues == before, str(p.cues))
    p.redo()
    check("重做又回來", [c.get("anim_in") for c in p.cues] == [None, "rise", "rise", "rise"])

    # ----- 3 -----
    dlg.all_btn.click()
    dlg.in_combo.setCurrentIndex(0)
    dlg.out_combo.setCurrentIndex(dlg.out_combo.findData(None))
    check("〔全部〕第 1～4 句、出場跟著整份：會改 2 句", dlg.span() == (0, 3) and "裡的 2 句" in dlg.summary.text(),
          dlg.summary.text())
    check("dlg.apply 回傳改了幾句", dlg.apply() == 2 and all("anim_out" not in c for c in p.cues)
          and p.cues[1]["anim_in"] == "rise")
    check("本來就是這樣：寫出來、不能按", "本來就是這樣" in (dlg._refresh() or dlg.summary.text())
          and not dlg.apply_btn.isEnabled(), dlg.summary.text())
    check("不能按時 apply 不做事", dlg.apply() == 0)
    dlg.first_spin.setValue(4)
    dlg.last_spin.setValue(1)
    dlg.in_combo.setCurrentIndex(dlg.in_combo.findData("none"))
    check("範圍倒過來填也照樣", dlg.span() == (0, 3) and dlg.apply() == 4
          and all(c["anim_in"] == "none" for c in p.cues))

    # ----- 4 -----
    style = win.cue_panel.open_style()
    style.dynamic_combo.setCurrentIndex(style.dynamic_combo.findData("karaoke"))
    dlg.out_combo.setCurrentIndex(dlg.out_combo.findData("fade"))
    win.sync_inspector()
    check("逐字動態字幕開著：按鈕與〔套用〕不能按、寫原因", not btn.isEnabled() and "逐字" in btn.toolTip()
          and not dlg.apply_btn.isEnabled() and "逐字" in dlg.summary.text(), dlg.summary.text())
    frozen = copy.deepcopy(p.cues)
    check("逐字動態字幕開著：apply 不做事", dlg.apply() == 0 and p.cues == frozen)
    style.dynamic_combo.setCurrentIndex(style.dynamic_combo.findData("off"))
    style.close()
    win.sync_inspector()
    check("關掉又能按", btn.isEnabled() and dlg.apply_btn.isEnabled())

    # ----- 5 -----
    p.delete_cue(3)
    check("句數變了：範圍上限跟著、會改幾句照新的算", dlg.last_spin.maximum() == 3 and dlg.span() == (0, 2)
          and "第 1～3 句裡的 3 句" in dlg.summary.text(), dlg.summary.text())
    dlg.close()
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("好幾句一起改動畫（E-13d3b）介面測試全數通過。")

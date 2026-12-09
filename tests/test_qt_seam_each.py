# -*- coding: utf-8 -*-
"""
剪輯器 E-13c2：每個接縫各自的轉場（時間軸右鍵〔這一段怎麼接進來〕）。規則在 test_seam_plan.py。

用 ffmpeg 真的剪：主片 12 秒（0～4 紅、4～8 綠、8～12 藍），三句字幕中間兩段停頓剪掉，留三段、兩個接縫。

1. 播放頭在第一段：右鍵沒有這個子選單；在第二段：有，「跟著整支（硬切）」打勾，列出硬切與八種轉場（附說明）。
   按在疊加、音樂那一列：沒有。
2. 第三段改溶接：只有那個接縫有轉場；長度能改；時間軸只標那一個接縫；素材軌那一行寫接縫用溶接；狀態列講一聲。
   再開選單：溶接打勾。
3. 整支改黑場：第二段跟著黑場、第三段照舊溶接；那一行寫「接縫用轉場」。按〔跟著整支〕：第三段回到黑場。
4. 存專案再開：個別接縫照樣還原。換一支片子：個別接縫清掉。
5. 整支硬切、只有第三段溶接，照剪點輸出：片長只少 0.5 秒；第一個接縫是硬切（接縫後馬上是綠），
   第二個接縫正中間綠藍各半；那一行寫「1 個接縫用溶接」。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過每個接縫各自的轉場（規則在 test_seam_plan.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QElapsedTimer, QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication, QMenu  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import assemble  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, timeout_ms=120000):
        clock = QElapsedTimer()
        clock.start()
        while not cond() and clock.elapsed() < timeout_ms:
            wait(50)
        return cond()

    def run(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    def duration(path):
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True).stdout
        return float(out.strip() or 0)

    def rgb(path, t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1",
                              "-vf", "crop=8:8:20:300,scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             capture_output=True).stdout
        return tuple(raw[:3])

    def near(color, want, tol=45):
        return len(color) == 3 and all(abs(a - b) <= tol for a, b in zip(color, want))

    main = os.path.join(tmp, "main.mp4")
    run("-f", "lavfi", "-i", "color=c=red:size=640x360:rate=30:d=4",
        "-f", "lavfi", "-i", "color=c=0x00ff00:size=640x360:rate=30:d=4",
        "-f", "lavfi", "-i", "color=c=blue:size=640x360:rate=30:d=4",
        "-f", "lavfi", "-i", "sine=frequency=150:sample_rate=48000:d=12",
        "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1[v]", "-map", "[v]", "-map", "3:a",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", main)
    other = os.path.join(tmp, "other.mp4")
    shutil.copy(main, other)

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
    errors = []
    p._show_export_error = errors.append
    p._show_track_error = errors.append
    p.open_video(main)
    wait_until(lambda: p.player.duration() > 0, 20000)
    wait(100)
    p.set_cues([{"start": 1.0, "end": 3.0, "text": "紅"}, {"start": 5.0, "end": 7.0, "text": "綠"},
                {"start": 9.0, "end": 11.0, "text": "藍"}])
    p.show_cut_marks("jumpcut")
    wait(50)
    keep = assemble.usable_keep(p._preview_keep)
    check("剪成三段、兩個接縫", len(keep) == 3, str(keep))
    k1, k2 = assemble.seam_key(keep[1][0]), assemble.seam_key(keep[2][0])

    def seek(seconds):
        p.player.setPosition(int(seconds * 1000))
        wait_until(lambda: abs(p.player.position() - int(seconds * 1000)) <= 1, 5000)

    def seam_menu(row=""):
        menu = win.timeline_menu(row, "")
        sub = menu.findChild(QMenu, "seamMenu") if menu is not None else None
        return menu, sub

    def actions(sub):
        return {a.text(): a for a in sub.actions() if not a.isSeparator()}

    def spans():
        return len(p.timeline.seam_rects())

    # ----- 1 -----
    seek((keep[0][0] + keep[0][1]) / 2)
    menu, sub = seam_menu()
    check("播放頭在第一段：沒有〔這一段怎麼接進來〕", sub is None and p.seam_at(p.player.position() / 1000) is None)
    seek((keep[2][0] + keep[2][1]) / 2)
    menu, sub = seam_menu()
    check("播放頭在第三段：有子選單、寫第幾段", sub is not None and "第 3 段" in sub.title(), sub and sub.title())
    acts = actions(sub)
    names = list(acts)
    check("列出跟著整支、硬切、八種轉場", names == ["跟著整支（硬切）", "硬切"]
          + [label for label, _f in assemble.TRANSITIONS.values()], str(names))
    check("跟著整支打勾、其他沒勾", acts["跟著整支（硬切）"].isChecked()
          and sum(a.isChecked() for a in acts.values()) == 1)
    check("每一種轉場有說明", all(acts[label].toolTip() == assemble.TRANSITION_TIPS[key]
                              for key, (label, _f) in assemble.TRANSITIONS.items()))
    check("按在疊加、音樂那一列：沒有這個子選單", all(seam_menu(row)[1] is None for row in tl.TRACK_NAMES))

    # ----- 2 -----
    check("一開始全部硬切：時間軸不標接縫", spans() == 0 and p.seam_transition() is None and not p.seam_spin.isEnabled())
    acts["溶接"].trigger()
    check("第三段改溶接：只記這一個接縫", p.seam_overrides == {k2: "dissolve"}, str(p.seam_overrides))
    check("seam_transition 帶上個別接縫", p.seam_transition() == {"type": "", "duration": 0.5,
                                                            "seams": [{"at": k2, "type": "dissolve"}]},
          str(p.seam_transition()))
    check("長度能改", p.seam_spin.isEnabled())
    check("時間軸只標那一個接縫（前後兩截）", spans() == 2, str(spans()))
    check("狀態列講一聲", "這個接縫改用溶接" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    check("吃掉的秒數：第二個接縫硬切、第三個溶接",
          assemble.seam_durations({"main": [p._main_clip()]}, keep, p.seam_transition()) == [0.0, 0.0, 0.5])
    menu, sub = seam_menu()
    acts = actions(sub)
    check("再開選單：溶接打勾、跟著整支沒勾", acts["溶接"].isChecked() and not acts["跟著整支（硬切）"].isChecked()
          and sum(a.isChecked() for a in acts.values()) == 1)

    # ----- 3 -----
    p.seam_combo.setCurrentIndex(p.seam_combo.findData("fadeblack"))
    check("整支改黑場：第二段黑場、第三段照舊溶接",
          [s and s["type"] for s in assemble.seam_plan(keep, p.seam_transition())] == [None, "fadeblack", "dissolve"])
    check("時間軸兩個接縫都標", spans() == 4, str(spans()))
    check("p.seam_kind_at：個別改過的、跟著整支的", p.seam_kind_at(k2) == ("dissolve", True)
          and p.seam_kind_at(k1) == ("fadeblack", False))
    seek((keep[2][0] + keep[2][1]) / 2)
    menu, sub = seam_menu()
    check("跟著整支寫的是現在整支的設定", "跟著整支（黑場）" in actions(sub), str(list(actions(sub))))
    actions(sub)["跟著整支（黑場）"].trigger()
    check("按〔跟著整支〕：第三段回到黑場", p.seam_overrides == {} and p.seam_transition() == {"type": "fadeblack",
                                                                                    "duration": 0.5})
    check("狀態列講改回跟著整支", "改回跟著整支" in win.statusBar().currentMessage())
    seek((keep[1][0] + keep[1][1]) / 2)
    menu, sub = seam_menu()
    actions(sub)["硬切"].trigger()
    check("第二段改硬切（整支黑場時）", p.seam_overrides == {k1: ""}
          and [s and s["type"] for s in assemble.seam_plan(keep, p.seam_transition())] == [None, None, "fadeblack"])

    # ----- 4 -----
    p.set_seam_override(k2, "wipeleft")
    state = p.project_state()
    check("專案記下個別接縫", state["seam"].get("seams") == [{"at": k1, "type": ""}, {"at": k2, "type": "wipeleft"}],
          str(state["seam"]))
    win2 = ed.EditorWindow(copy.deepcopy(cfg))
    win2.show()
    wait(50)
    p2 = win2.player_panel
    p2._ask_discard = lambda *a, **k: "discard"
    p2._ask_project_discard = lambda *a, **k: "discard"
    p2.apply_project(copy.deepcopy(state))
    wait(50)
    check("再開：個別接縫照樣還原", p2.seam_overrides == {k1: "", k2: "wipeleft"}
          and p2.seam_combo.currentData() == "fadeblack", str(p2.seam_overrides))
    win2.close()
    p.set_seam_override(k1, None)
    check("p.set_seam_override：不認得的不收", not p.set_seam_override(k1, "zoom") and k1 not in p.seam_overrides)

    # ----- 5 -----
    p.seam_combo.setCurrentIndex(0)
    p.set_seam_override(k2, "dissolve")
    logo = os.path.join(tmp, "logo.png")
    run("-f", "lavfi", "-i", "color=c=white:size=320x180", "-frames:v", "1", logo)
    seek(0.5)
    p.add_track("overlays", logo)
    p.set_track_props(rect=assemble.position_rect("top_right"))  # 量顏色看左下角，不會蓋到
    check("素材軌那一行寫接縫用溶接", "接縫用溶接" in p.track_label.text() and p._planned_seam_label() == "溶接",
          p.track_label.text())
    out = os.path.join(tmp, "個別.mp4")
    check("開始輸出", p.export_cuts(out) is True, str(errors))
    wait_until(lambda: not p.exporter.busy)
    wait(100)
    kept = sum(b - a for a, b in keep)
    check("片長只少第三段那 0.5 秒", abs(duration(out) - (kept - 0.5)) < 0.1 and errors == [],
          f"{duration(out)} {kept} {errors}")
    first = keep[0][1] - keep[0][0]
    second = keep[1][1] - keep[1][0]
    after = rgb(out, first + 0.1)
    blend = rgb(out, first + second - 0.25)
    check("第一個接縫硬切：接縫後馬上是綠", near(after, (0, 255, 0)), str(after))
    check("第二個接縫溶接：正中間綠藍各半", near(blend, (0, 128, 128)), str(blend))
    check("那一行寫 1 個接縫用溶接", "1 個接縫用溶接" in p.cut_label.text(), p.cut_label.text())
    p.seam_combo.setCurrentIndex(p.seam_combo.findData("fadeblack"))
    check("兩種混著：素材軌那一行寫接縫用轉場", "接縫用轉場" in p.track_label.text()
          and p._planned_seam_label() == "轉場", p.track_label.text())

    p.open_video(other)
    wait_until(lambda: p.media_path == other and p.player.duration() > 0, 20000)
    wait(100)
    check("換一支片子：個別接縫清掉", p.seam_overrides == {})
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("每個接縫各自的轉場（E-13c2）介面測試全數通過。")

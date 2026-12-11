# -*- coding: utf-8 -*-
"""
剪輯器 E-13c3b2：每個接縫自己的轉場長度（時間軸右鍵〔這個接縫的長度〕）。規則在 test_seam_length.py。

用 ffmpeg 真的剪：主片 12 秒（0～4 紅、4～8 綠、8～12 藍），三句字幕中間兩段停頓剪掉，留三段、兩個接縫。

1. 接縫是硬切時右鍵沒有〔這個接縫的長度〕；有轉場（整支或個別）就有，「跟著整支（0.5 秒）」打勾，列出常用長度。
2. 第三段改 1.5 秒：只有那個接縫變長，種類固定成現在用的那一種；狀態列講一聲；再開選單 1.5 秒打勾。
   改整支那一格不影響它；〔跟著整支〕長度回到整支那一格。改回〔跟著整支〕種類＝長度也跟著整支。
3. 不收的：硬切的接縫、超出範圍、不是數字。
4. 存專案再開：長度照樣還原；換一支片子：清掉。AI 指令清個別接縫、〔復原這次〕連長度一起還原。
5. 整支溶接 0.5 秒、第三段 1 秒，照剪點輸出：片長少 1.5 秒。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過每個接縫自己的長度（規則在 test_seam_length.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QElapsedTimer, QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication, QMenu  # noqa: E402

    import config  # noqa: E402
    from gui_qt import ai_command  # noqa: E402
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

    def length_menu():
        menu = win.timeline_menu("", "")
        return menu.findChild(QMenu, "seamLengthMenu") if menu is not None else None

    def actions(sub):
        return {a.text(): a for a in sub.actions() if not a.isSeparator()}

    # ----- 1 -----
    seek((keep[2][0] + keep[2][1]) / 2)
    check("硬切的接縫：沒有〔這個接縫的長度〕", length_menu() is None)
    p.seam_combo.setCurrentIndex(p.seam_combo.findData("dissolve"))
    sub = length_menu()
    check("整支溶接：有子選單、寫第幾段", sub is not None and "第 3 段" in sub.title(), sub and sub.title())
    acts = actions(sub)
    check("列出跟著整支與常用長度", list(acts) == ["跟著整支（0.5 秒）", "0.3 秒", "0.5 秒", "0.8 秒", "1 秒",
                                             "1.5 秒", "2 秒"], str(list(acts)))
    check("跟著整支打勾、其他沒勾", acts["跟著整支（0.5 秒）"].isChecked()
          and sum(a.isChecked() for a in acts.values()) == 1)
    seek((keep[0][0] + keep[0][1]) / 2)
    check("播放頭在第一段：沒有", length_menu() is None)

    # ----- 2 -----
    seek((keep[2][0] + keep[2][1]) / 2)
    actions(length_menu())["1.5 秒"].trigger()
    check("第三段改 1.5 秒：種類固定成溶接", p.seam_overrides == {k2: "dissolve"} and p.seam_lengths == {k2: 1.5},
          f"{p.seam_overrides} {p.seam_lengths}")
    check("seam_transition 帶上長度", p.seam_transition() == {"type": "dissolve", "duration": 0.5, "seams": [
        {"at": k2, "type": "dissolve", "duration": 1.5}]}, str(p.seam_transition()))
    check("吃掉的秒數：0.5、第三段比 1 秒長（前後段短，自動縮到放得下）",
          assemble.seam_durations({"main": [p._main_clip()]}, keep, p.seam_transition())[1] == 0.5
          and 1.0 < assemble.seam_durations({"main": [p._main_clip()]}, keep, p.seam_transition())[2] <= 1.5)
    check("狀態列講一聲", "1.5 秒" in win.statusBar().currentMessage(), win.statusBar().currentMessage())
    acts = actions(length_menu())
    check("再開選單：1.5 秒打勾", acts["1.5 秒"].isChecked() and sum(a.isChecked() for a in acts.values()) == 1)
    p.seam_spin.setValue(0.8)
    check("改整支那一格不影響它", p.seam_length_at(k2) == (1.5, True) and p.seam_length_at(k1) == (0.8, False))
    actions(length_menu())["跟著整支（0.8 秒）"].trigger()
    check("〔跟著整支〕：長度回到整支那一格、種類照留", p.seam_lengths == {} and p.seam_overrides == {k2: "dissolve"}
          and "改回跟著整支" in win.statusBar().currentMessage())
    check("沒有自己的長度時〔跟著整支〕不算改", p.set_seam_length(k2, None) is False)
    p.set_seam_length(k2, 2.0)
    p.set_seam_override(k2, None)
    check("種類改回跟著整支：長度也跟著整支", p.seam_overrides == {} and p.seam_lengths == {})
    p.set_seam_length(k2, 1.0)
    p.set_seam_override(k2, "wipeleft")
    check("只換種類：長度照留", p.seam_lengths == {k2: 1.0} and p.seam_overrides == {k2: "wipeleft"})

    # ----- 3 -----
    p.set_seam_override(k1, "")
    check("硬切的接縫不收", p.set_seam_length(k1, 1.0) is False and k1 not in p.seam_lengths)
    check("超出範圍、不是數字不收", not p.set_seam_length(k2, 9.0) and not p.set_seam_length(k2, 0.0)
          and not p.set_seam_length(k2, "1") and not p.set_seam_length(k2, True) and p.seam_lengths == {k2: 1.0})

    # ----- 4 -----
    state = p.project_state()
    check("專案記下長度", state["seam"].get("seams") == [{"at": k1, "type": ""},
                                                     {"at": k2, "type": "wipeleft", "duration": 1.0}], str(state["seam"]))
    win2 = ed.EditorWindow(copy.deepcopy(cfg))
    win2.show()
    wait(50)
    p2 = win2.player_panel
    p2._ask_discard = lambda *a, **k: "discard"
    p2._ask_project_discard = lambda *a, **k: "discard"
    p2.apply_project(copy.deepcopy(state))
    wait(50)
    check("再開：長度照樣還原", p2.seam_lengths == {k2: 1.0} and p2.seam_overrides == {k1: "", k2: "wipeleft"},
          f"{p2.seam_lengths} {p2.seam_overrides}")
    win2.close()

    dialog = ai_command.AICommandDialog(win)
    undo = dialog._do({"action": "seams", "args": {"type": "fadeblack"}})
    check("AI 指令清個別接縫：長度一起清", p.seam_overrides == {} and p.seam_lengths == {})
    undo()
    check("〔復原這次〕連長度一起還原", p.seam_lengths == {k2: 1.0} and p.seam_overrides == {k1: "", k2: "wipeleft"},
          f"{p.seam_lengths} {p.seam_overrides}")
    dialog.close()

    # ----- 5 -----
    p.set_seam_override(k1, None)
    p.set_seam_override(k2, "dissolve")
    p.set_seam_length(k2, 1.0)
    p.seam_spin.setValue(0.5)
    out = os.path.join(tmp, "長度.mp4")
    check("開始輸出", p.export_cuts(out) is True, str(errors))
    wait_until(lambda: not p.exporter.busy)
    wait(100)
    kept = sum(b - a for a, b in keep)
    check("片長少 0.5＋1 秒", abs(duration(out) - (kept - 1.5)) < 0.1 and errors == [],
          f"{duration(out)} {kept} {errors}")

    p.open_video(other)
    wait_until(lambda: p.media_path == other and p.player.duration() > 0, 20000)
    wait(100)
    check("換一支片子：長度清掉", p.seam_lengths == {} and p.seam_overrides == {})
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("每個接縫自己的長度（E-13c3b2）介面測試全數通過。")

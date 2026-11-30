# -*- coding: utf-8 -*-
"""
剪輯器 E-11e2：切片籃的直式與快速加。
1. 〔從標記加〕：沒有標記不能按（直接叫講要先按 M）；有標記：每個標記到下一個（最後一個到片尾）、名字用備註；
   再按一次不重複加（講跳過幾段）。
2. 〔這段輸出成直式（9:16）〕：選一段才能勾；勾了清單標〔直式〕、換選別段時勾選跟著那段；存專案再開還在。
3. 全部輸出：直式那支是 9:16（照智慧剪輯「直式短片」的版式、安全區設定）、檔名加「_直式」、長度對、旁邊 .srt 從 0 起；
   橫式那支照舊；勾燒字幕時直式那支也燒（把原本時間的字幕交給直式輸出）。
4. 智慧剪輯段落清單的〔加進切片籃〕：剪輯器才看得到、FEATURE_MAP 有；沒選講要先選；選兩段加兩段、名字用那段話的開頭。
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
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import review_panel as rpm  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import shorts  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, timeout_ms=30000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    def probe(path):
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=width,height:format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True).stdout.split()
        if len(out) < 2:
            return (0, 0, 0.0)
        w, h = out[0].split(",")[:2]
        return int(w), int(h), float(out[1])

    main = os.path.join(tmp, "訪談.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=25:d=8",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=8", "-c:v", "libx264", "-preset",
                    "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", main], check=True)

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["shorts"] = dict(cfg.get("shorts") or {}, mode="blur", safe_zone_enabled=True)
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p._show_project_message = lambda *a: None
    errors = []
    p._show_track_error = errors.append
    bl = win.basket_list
    rp = win.review_panel

    # ----- 1 -----
    check("沒開影片：〔從標記加〕不能按", not bl.markers_btn.isEnabled())
    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 7.5)
    wait(100)
    p.set_cues([{"start": 0.5, "end": 2.5, "text": "開場白"}, {"start": 3.0, "end": 4.5, "text": "中間"},
                {"start": 6.0, "end": 7.5, "text": "收尾"}])
    check("沒有標記：不能按", not bl.markers_btn.isEnabled())
    check("沒有標記：直接叫不加、講要先按 M", p.add_markers_to_basket() == 0 and "M" in p.basket_note and not p.basket)
    p.add_marker(2.0, "第二段")
    p.add_marker(5.0, "")
    wait(20)
    check("有標記：可以按", bl.markers_btn.isEnabled())
    QTest.mouseClick(bl.markers_btn, Qt.LeftButton)
    wait(30)
    check("從標記加：到下一個、最後一個到片尾、名字用備註", [(x["start"], x["end"], x["name"]) for x in p.basket]
          == [(2.0, 5.0, "第二段"), (5.0, 8.0, "")], str(p.basket))
    check("下面那一行講加了幾段", "從標記加了 2 段" in bl.note_label.text(), bl.note_label.text())
    check("再按一次：不重複加、講跳過幾段", p.add_markers_to_basket() == 0 and len(p.basket) == 2
          and "跳過 2 段" in p.basket_note, p.basket_note)

    # ----- 2 -----
    bl.select(-1)
    check("沒選段：直式不能勾", not bl.vertical_box.isEnabled())
    bl.select(0)
    check("選了段：直式可以勾、預設沒勾", bl.vertical_box.isEnabled() and not bl.vertical_box.isChecked())
    QTest.mouseClick(bl.vertical_box, Qt.LeftButton)
    wait(20)
    check("勾直式：存進那一段、清單標〔直式〕", p.basket[0].get("vertical") is True and "〔直式〕" in bl.list.item(0).text()
          and "vertical" not in p.basket[1])
    check("勾完選取還在同一段", bl.list.currentRow() == 0)
    bl.select(1)
    check("換選橫式那段：勾選跟著變", not bl.vertical_box.isChecked())
    bl.select(0)
    check("選回直式那段：勾著", bl.vertical_box.isChecked())
    check("提示講照智慧剪輯「直式短片」的設定、檔名加 _直式", "直式短片" in bl.vertical_box.toolTip()
          and "_直式" in bl.vertical_box.toolTip())

    proj = os.path.join(tmp, "訪談.srtproj")
    check("存專案", p.save_project(proj))

    # ----- 3 -----
    calls = []
    real_cut = shorts.cut_vertical_clip

    def spy(*args, **kw):
        calls.append((args, kw))
        return real_cut(*args, **kw)

    shorts.cut_vertical_clip = spy
    out_dir = os.path.join(tmp, "切片")
    os.makedirs(out_dir)
    p.burn_box.setChecked(True)
    check("開始輸出", p.export_basket(out_dir))
    wait_until(lambda: not p.basket_busy(), 120000)
    wait(50)
    shorts.cut_vertical_clip = real_cut
    p.burn_box.setChecked(False)
    outs = p.last_basket_export or []
    check("兩支：直式那支檔名加「_直式」", [os.path.basename(x) for x in outs] == ["訪談_第二段_直式.mp4", "訪談_片段02.mp4"],
          str(outs) + p.basket_note)
    if len(outs) == 2:
        w, h, d = probe(outs[0])
        check("直式那支：1080x1920、長度 3 秒", (w, h) == (1080, 1920) and abs(d - 3.0) < 0.15, f"{w}x{h} {d}")
        w, h, d = probe(outs[1])
        check("橫式那支：照原片比例、長度 3 秒", (w, h) == (160, 90) and abs(d - 3.0) < 0.15, f"{w}x{h} {d}")
        srt = open(os.path.splitext(outs[0])[0] + ".srt", encoding="utf-8-sig").read()
        check("直式旁邊 .srt：從 0 起、跨頭的切掉外面、外面的不要", "00:00:00,000 --> 00:00:00,500" in srt
              and "00:00:01,000 --> 00:00:02,500" in srt and "中間" in srt and "收尾" not in srt, srt)
    check("只有直式那段走直式輸出", len(calls) == 1 and calls[0][0][1:3] == (2.0, 5.0), str([c[0] for c in calls]))
    if calls:
        kw = calls[0][1]
        check("直式照智慧剪輯「直式短片」的版式與安全區", kw.get("mode") == "blur" and kw.get("safe_zone_enabled") is True,
              str(kw))
        check("勾燒字幕：直式也燒（交原本時間的字幕，直式那邊自己平移）", kw.get("style")
              and [c["text"] for c in kw.get("cues") or []] == ["開場白", "中間", "收尾"], str(kw.get("cues")))

    # ----- 4 -----
    check("智慧剪輯〔加進切片籃〕：剪輯器看得到", rp.basket_btn.isVisibleTo(rp))
    check("FEATURE_MAP：在智慧剪輯", any(path == "review_panel.basket_btn" and where == "left:smart"
                                     for _n, path, where in ed.FEATURE_MAP))
    check("段落名字：那段話的開頭、太長截掉", rpm.basket_name("  一二三四五六七八九十一二三四  ") == "一二三四五六七八九十一二…"
          and rpm.basket_name("短 句") == "短 句")
    rp.items = [{"start": 0.5, "end": 2.5, "kind": "speech", "text": "開場白", "tags": [], "keep": True, "fillers": 0, "filler_spans": [], "score": 0.0},
                {"start": 3.0, "end": 4.5, "kind": "speech", "text": "中間那一段", "tags": [], "keep": True, "fillers": 0, "filler_spans": [], "score": 0.0},
                {"start": 6.0, "end": 7.5, "kind": "speech", "text": "收尾", "tags": [], "keep": True, "fillers": 0, "filler_spans": [], "score": 0.0}]
    rp.duration = 8.0
    rp.repopulate()
    wait(30)
    rp.tree.clearSelection()
    check("沒選段落：不加、講要先選", rp.add_selected_to_basket() == 0 and "先在清單選段落" in rp.status_label.text())
    for row in (0, 2):
        rp.tree.topLevelItem(row).setSelected(True)
    wait(20)
    before = len(p.basket)
    QTest.mouseClick(rp.basket_btn, Qt.LeftButton)
    wait(30)
    added = p.basket[before:]
    check("選兩段：加兩段、名字用那段話", [(x["start"], x["end"], x["name"]) for x in added]
          == [(0.5, 2.5, "開場白"), (6.0, 7.5, "收尾")], str(added))
    check("狀態講加了幾段、去哪裡輸出", "從審片段落加了 2 段" in rp.status_label.text() and "切片籃" in rp.status_label.text(),
          rp.status_label.text())

    # 專案（2 的直式）
    p.open_project(proj)
    wait_until(lambda: len(p.basket) == 2, 10000)
    check("再開專案：直式還在", len(p.basket) == 2 and p.basket[0].get("vertical") is True, str(p.basket))

    win.close()
    wait(50)

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

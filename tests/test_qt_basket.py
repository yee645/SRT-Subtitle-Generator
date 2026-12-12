# -*- coding: utf-8 -*-
"""
剪輯器 E-11e1：切片籃（屬性面板「專案」頁，`gui_qt/basket_list.py`；輸出在 `PlayerPanel.export_basket`）。
1. 位置：在屬性面板、FEATURE_MAP 有；編輯選單兩項；沒開影片、沒標入出點時不能加、不能輸出；空的時候說明下一步。
2. 加：I／O 標好按〔加進切片籃〕或 B，加在最後、選到新的那段、入出點清掉；只標入點時另一頭用播放頭；太短講原因。
3. 改名（Enter 存）、上移下移、刪除；點一段：播放頭跳過去、入出點標回那一段。
4. 全部輸出：每段一支（長度對、畫面是那一段）、旁邊的 .srt 從 0 起；已經有的檔不蓋掉；勾燒字幕就燒進去。
5. 輸出中：不能再輸出、不能刪；失敗講原因、前面輸出好的照講。
6. 專案：存了再開切片籃還在；開別的影片切片籃清空；還沒存的切片籃算有變更。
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

    def wait_until(cond, timeout_ms=30000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    def make(name, *args):
        path = os.path.join(tmp, name)
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args, path], check=True)
        return path

    def rgb(path, t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        if not raw:
            return (0, 0, 0)
        n = len(raw) // 3
        return tuple(sum(raw[i::3]) // n for i in range(3))

    def length(path):
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True).stdout.strip()
        return float(out or 0)

    # 前 3 秒紅、後 3 秒藍，有聲音
    red = make("r.mp4", "-f", "lavfi", "-i", "color=c=red:s=96x54:r=25:d=3", "-c:v", "libx264", "-preset",
               "ultrafast", "-pix_fmt", "yuv420p")
    blue = make("b.mp4", "-f", "lavfi", "-i", "color=c=blue:s=96x54:r=25:d=3", "-c:v", "libx264", "-preset",
                "ultrafast", "-pix_fmt", "yuv420p")
    main = make("訪談.mp4", "-i", red, "-i", blue, "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
                "-filter_complex", "[0:v][1:v]concat=n=2:v=1[v]", "-map", "[v]", "-map", "2:a",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest")
    other = make("other.mp4", "-f", "lavfi", "-i", "color=c=green:s=96x54:r=25:d=2", "-c:v", "libx264",
                 "-preset", "ultrafast", "-pix_fmt", "yuv420p")

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    win.activateWindow()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    msgs = []
    p._show_project_message = lambda title, text: msgs.append(text)
    errors = []
    p._show_track_error = errors.append
    bl = win.basket_list

    def mark(a, b):
        p.mark_in, p.mark_out = a, b
        p._refresh_in_out()
        wait(20)

    # ----- 1 -----
    check("在屬性面板（專案頁；沒開影片時跟著整頁空狀態藏起來，E-17b）", win.inspector_pages["project"].isAncestorOf(bl)
          and bl.isVisibleTo(win.inspector_body))
    check("FEATURE_MAP：切片籃在屬性面板", any(path == "basket_list" and where == "inspector"
                                         for _n, path, where in ed.FEATURE_MAP))
    check("編輯選單：加進切片籃（B）、全部輸出", "編輯/入點到出點加進切片籃" in win.menu_actions
          and "編輯/切片籃全部輸出…" in win.menu_actions
          and win.menu_actions["編輯/入點到出點加進切片籃"].text().endswith("\tB"))
    check("沒開影片：不能加、不能輸出", not bl.add_btn.isEnabled() and not bl.export_btn.isEnabled())
    check("空的：說明下一步、清單收起來", bl.empty_label.isVisibleTo(bl) and "I、O" in bl.empty_label.text()
          and not bl.list.isVisibleTo(bl))
    check("沒開影片：直接叫也不加、講原因", p.add_to_basket() == -1 and "先開啟影片" in p.basket_note)
    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 5.5)
    wait(100)
    p.set_cues([{"start": 0.5, "end": 2.5, "text": "紅的"}, {"start": 3.5, "end": 5.0, "text": "藍的"}])
    p.mark_in = p.mark_out = None
    p._refresh_in_out()
    wait(20)
    check("開了影片、沒標入出點：不能加", not bl.add_btn.isEnabled())
    check("沒標：直接叫也不加、講要先標", p.add_to_basket() == -1 and "I、O" in p.basket_note)

    # ----- 2 -----
    mark(0.5, 2.5)
    check("標好入出點：可以加", bl.add_btn.isEnabled())
    QTest.mouseClick(bl.add_btn, Qt.LeftButton)
    wait(30)
    check("〔加進切片籃〕：加在最後", p.basket == [{"start": 0.5, "end": 2.5, "name": ""}], str(p.basket))
    check("加完：入出點清掉、選到新的那段、清單出現", p.mark_in is None and p.mark_out is None
          and bl.list.currentRow() == 0 and bl.list.isVisibleTo(bl) and not bl.empty_label.isVisibleTo(bl))
    check("清單：名字一行、起訖與長度另一行（窄的面板長度不會被截掉）",
          bl.list.item(0).text().split("\n")[1].strip() == "00:00.5–00:02.5（2.0 秒）", bl.list.item(0).text())
    check("下面那一行：加了哪段、共幾段幾秒", "片段01" in bl.note_label.text() and "共 1 段" in bl.note_label.text())
    mark(3.5, 5.0)
    QTest.keyClick(p.timeline, Qt.Key_B)
    wait(40)
    check("按 B 也加得進去、選到新的", len(p.basket) == 2 and p.basket[1]["start"] == 3.5 and bl.list.currentRow() == 1,
          str(p.basket))
    p.player.setPosition(4000)
    wait_until(lambda: abs(p.player.position() - 4000) < 50, 5000)
    p.mark_in, p.mark_out = 1.0, None
    p._refresh_in_out()
    check("只標入點：另一頭用播放頭", p.add_to_basket() == 2 and p.basket[2]["start"] == 1.0
          and abs(p.basket[2]["end"] - 4.0) < 0.1, str(p.basket))
    mark(2.0, 2.02)
    check("太短：不加、講原因", p.add_to_basket() == -1 and "太短" in p.basket_note and len(p.basket) == 3)

    # ----- 3 -----
    bl.select(1)
    bl.name_edit.setFocus()
    bl.name_edit.setText("Q&A: 藍")  # QTest.keyClicks 打不了中文
    QTest.keyClick(bl.name_edit, Qt.Key_Return)
    wait(30)
    check("改名：Enter 存、清單跟著變", p.basket[1]["name"] == "Q&A: 藍" and "Q&A: 藍" in bl.list.item(1).text())
    bl.select(0)
    check("第一段：不能上移、可以下移", not bl.up_btn.isEnabled() and bl.down_btn.isEnabled())
    QTest.mouseClick(bl.down_btn, Qt.LeftButton)
    wait(20)
    check("下移：換位置、選取跟著走", [x["start"] for x in p.basket] == [3.5, 0.5, 1.0] and bl.list.currentRow() == 1)
    QTest.mouseClick(bl.up_btn, Qt.LeftButton)
    wait(20)
    check("上移：換回來", [x["start"] for x in p.basket] == [0.5, 3.5, 1.0] and bl.list.currentRow() == 0)
    bl.select(2)
    check("最後一段：不能下移", not bl.down_btn.isEnabled())
    QTest.mouseClick(bl.remove_btn, Qt.LeftButton)
    wait(20)
    check("刪除：拿掉、選到前一段", [x["start"] for x in p.basket] == [0.5, 3.5] and bl.list.currentRow() == 1)
    rect = bl.list.visualItemRect(bl.list.item(1))
    QTest.mouseClick(bl.list.viewport(), Qt.LeftButton, Qt.NoModifier, rect.center())
    wait_until(lambda: abs(p.player.position() - 3500) < 60, 5000)
    check("點一段：播放頭跳過去、入出點標回那一段", abs(p.player.position() - 3500) < 60
          and (p.mark_in, p.mark_out) == (3.5, 5.0), f"{p.player.position()} {p.mark_in} {p.mark_out}")
    check("點的那段名字出現在下面那一欄", bl.name_edit.text() == "Q&A: 藍")

    # ----- 6（存專案） -----
    check("還沒存的切片籃：算有變更", p.project_changed())
    proj = os.path.join(tmp, "訪談.srtproj")
    check("存專案", p.save_project(proj))

    # ----- 4 -----
    out_dir = os.path.join(tmp, "切片")
    os.makedirs(out_dir)
    open(os.path.join(out_dir, "訪談_片段01.mp4"), "wb").write(b"old")
    asked = []
    p._ask_basket_folder = lambda start: asked.append(start) or out_dir
    p.burn_box.setChecked(False)
    win._sync_menus()  # 打開選單時照按鈕能不能按
    check("選單的全部輸出：有片段就能按", win.menu_actions["編輯/切片籃全部輸出…"].isEnabled())
    win.menu_actions["編輯/切片籃全部輸出…"].trigger()
    check("選單的全部輸出：先問資料夾（從片子那裡開始）", asked == [os.path.dirname(main)], str(asked))
    check("輸出中：不能再輸出、不能刪", p.basket_busy() and not bl.export_btn.isEnabled() and not bl.remove_btn.isEnabled()
          and not p.export_basket(out_dir) and p.remove_from_basket(0) is False and len(p.basket) == 2)
    check("輸出中：下面那一行講正在輸出", "正在輸出" in p.basket_note)
    wait_until(lambda: not p.basket_busy(), 60000)
    wait(50)
    outs = p.last_basket_export or []
    check("輸出兩支、已經有的不蓋掉（加 _2）", [os.path.basename(x) for x in outs] == ["訪談_片段01_2.mp4", "訪談_Q&A_ 藍.mp4"],
          str(outs))
    check("原本的檔沒動", open(os.path.join(out_dir, "訪談_片段01.mp4"), "rb").read() == b"old")
    if len(outs) == 2:
        check("長度對", abs(length(outs[0]) - 2.0) < 0.15 and abs(length(outs[1]) - 1.5) < 0.15,
              f"{length(outs[0])} {length(outs[1])}")
        r0, r1 = rgb(outs[0], 1.0), rgb(outs[1], 0.7)
        check("畫面是那一段（紅、藍）", r0[0] > 180 and r0[2] < 80 and r1[2] > 180 and r1[0] < 80, f"{r0} {r1}")
        text0 = open(os.path.splitext(outs[0])[0] + ".srt", encoding="utf-8-sig").read()
        text1 = open(os.path.splitext(outs[1])[0] + ".srt", encoding="utf-8-sig").read()
        check("字幕：從 0 起、只有那一段的", "00:00:00,000 --> 00:00:02,000" in text0 and "紅的" in text0
              and "藍的" not in text0, text0)
        check("字幕：第二支只有藍的", "00:00:00,000 --> 00:00:01,500" in text1 and "藍的" in text1 and "紅的" not in text1,
              text1)
    check("完成：講輸出幾支、到哪裡、附 .srt", "輸出了 2 支" in p.basket_note and out_dir in p.basket_note
          and ".srt" in p.basket_note, p.basket_note)
    check("完成：狀態列也講", "輸出了 2 支" in win.statusBar().currentMessage())
    check("完成：又可以輸出、可以刪", bl.export_btn.isEnabled() and bl.remove_btn.isEnabled())

    # 燒字幕
    burned = []
    real_render = assemble.render

    def spy(timeline, output, report=None, config=None, **kw):
        burned.append((kw.get("burn_cues"), kw.get("burn_style")))
        return real_render(timeline, output, report, config, **kw)

    assemble.render = spy
    p.burn_box.setChecked(True)
    check("勾燒字幕：開始輸出", p.export_basket(out_dir))
    wait_until(lambda: not p.basket_busy(), 60000)
    assemble.render = real_render
    p.burn_box.setChecked(False)
    check("勾燒字幕：每支都把那一段的字幕燒進去", len(burned) == 2 and all(c and s for c, s in burned)
          and burned[0][0][0]["text"] == "紅的" and burned[0][0][0]["start"] == 0.0, str(burned)[:300])
    outs2 = p.last_basket_export or []
    check("再輸出一次：又加 _3、_2，舊的都留著", [os.path.basename(x) for x in outs2]
          == ["訪談_片段01_3.mp4", "訪談_Q&A_ 藍_2.mp4"], str(outs2))

    # ----- 5（失敗） -----
    def boom(timeline, output, report=None, config=None, **kw):
        if "Q&A" in output:
            raise RuntimeError("磁碟滿了")
        return real_render(timeline, output, report, config, **kw)

    assemble.render = boom
    errors.clear()
    p.export_basket(out_dir)
    wait_until(lambda: not p.basket_busy(), 60000)
    wait(50)
    assemble.render = real_render
    check("失敗：講原因、前面輸出好的照講", "磁碟滿了" in p.basket_note and "前 1 支" in p.basket_note
          and errors and "磁碟滿了" in errors[-1], p.basket_note)
    check("失敗：可以再輸出", bl.export_btn.isEnabled() and not p.basket_busy())

    # ----- 6 -----
    check("開別的影片前：切片籃沒動過也存過了", not p.project_changed())
    p.open_video(other)
    wait_until(lambda: p.media_path == other)
    wait(100)
    check("開別的影片：切片籃清空、清單收起來", p.basket == [] and bl.empty_label.isVisibleTo(bl) and bl.list.count() == 0)
    opened = p.open_project(proj)
    check("再開專案：切片籃回來（含名字）", opened and wait_until(lambda: len(p.basket) == 2, 10000)
          and p.basket[1]["name"] == "Q&A: 藍" and bl.list.count() == 2, str(p.basket))

    win.close()
    wait(50)

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

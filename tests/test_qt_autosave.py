# -*- coding: utf-8 -*-
"""
剪輯器 E-11b：自動存檔。規則在 test_project_autosave.py；這裡在剪輯器裡真的改、真的存、真的還原：
1. 每 60 秒一次的計時器開著；沒影片、沒變更不存；有變更存到旁邊（還沒存過專案：影片旁邊），不建專案檔。
2. 選「不存」關掉：自動存檔刪掉。
3. 開影片找到比較新的自動存檔：問；還原＝時間軸回來、算有變更；不還原＝刪掉。
4. 有專案：自動存到「專案名.autosave.srtproj」、原本的專案檔不動；狀態寫幾點自動存了一份；〔存專案〕成功就刪掉。
5. 開專案找到比較新的自動存檔：還原後專案還是原本那個（有變更還沒存）；不還原就刪掉、照專案開。
6. 輸出前先存一份；輸出中不存。
"""
import copy
import os
import shutil
import subprocess
import sys
import tempfile
import time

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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過（規則在 test_project_autosave.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import player as player_mod  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import project  # noqa: E402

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

    video = os.path.join(tmp, "片子.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=25", "-t", "6",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", video], check=True)
    past = time.time() - 300
    os.utime(video, (past, past))
    media_auto = os.path.join(tmp, "片子.autosave.srtproj")

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    answers = {"discard": "discard", "restore": True}
    asked = []
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: answers["discard"]

    def ask_restore(when):
        asked.append(when)
        return answers["restore"]

    p._ask_restore_autosave = ask_restore

    def load_video():
        p.open_video(video)
        wait_until(lambda: p.timeline.duration > 5.5)
        wait(80)

    # ----- 1. 計時器與什麼時候存 -----
    check("每 60 秒一次的計時器開著", p.autosave_timer.isActive() and p.autosave_timer.interval() == 60000
          and player_mod.AUTOSAVE_MS == 60000)
    check("沒有影片：不存", p.autosave_now() == "")
    load_video()
    check("沒有變更：不存", p.autosave_now() == "" and not os.path.exists(media_auto))
    p._set_manual_cuts([(1.0, 2.0)])
    wait(40)
    check("有變更：存到影片旁邊", p.autosave_now() == media_auto and os.path.isfile(media_auto))
    check("內容是現在的時間軸", project.load(media_auto)[0]["cuts"].get("manual") == [[1.0, 2.0]])
    check("沒有因此建專案檔、也沒有專案路徑", p.project_path == ""
          and not [n for n in os.listdir(tmp) if n.endswith(".srtproj") and "autosave" not in n])
    p.autosave_timer.timeout.emit()  # 計時器到了走同一條路
    check("計時器到了也存（時間更新）", p.last_autosave == media_auto and p._autosave_time != "")

    # ----- 2. 選不存 -----
    check("選「不存」關掉：可以繼續", p.maybe_close())
    check("選「不存」：自動存檔刪掉", not os.path.exists(media_auto))

    # ----- 3. 開影片時還原 -----
    load_video()
    p._set_manual_cuts([(3.0, 4.0)])
    wait(40)
    p.autosave_now()
    load_video()  # 重開同一支（上次沒存就關掉的情況）
    check("重開影片：時間軸是空的", p.manual_cuts == [])
    answers["restore"] = True
    check("開影片找到比影片新的自動存檔：問、還原", p.offer_media_autosave() and len(asked) == 1, str(asked))
    check("還原：剪點回來", [list(c) for c in p.manual_cuts] == [[3.0, 4.0]], str(p.manual_cuts))
    check("還原後還是沒有專案檔、算有變更", p.project_path == "" and p.project_changed())
    load_video()
    answers["restore"] = False
    check("不還原：照空的開", not p.offer_media_autosave() and p.manual_cuts == [])
    check("不還原：自動存檔刪掉（下次不再問）", not os.path.exists(media_auto))
    check("沒有自動存檔：不問", not p.offer_media_autosave() and len(asked) == 2)
    offered = []
    p._ask_video_path = lambda: video
    real_offer = p.offer_media_autosave
    p.offer_media_autosave = lambda: offered.append("choose") or False
    p._choose_video()
    check("〔開啟影片〕：開完也問要不要還原", offered == ["choose"], str(offered))
    p.offer_media_autosave = real_offer
    wait_until(lambda: p.timeline.duration > 5.5)
    offered = []
    real_offer = p.offer_media_autosave
    p.offer_media_autosave = lambda: offered.append(p.media_path) or False
    win.media_bin.selected_paths = lambda: [video]
    check("素材庫〔開成主片〕：開完也問要不要還原", win.media_bin.open_selected_as_main() and offered == [video], str(offered))
    del win.media_bin.selected_paths
    p.offer_media_autosave = real_offer
    wait_until(lambda: p.timeline.duration > 5.5)

    # ----- 4. 有專案 -----
    proj = os.path.join(tmp, "我的專案.srtproj")
    proj_auto = os.path.join(tmp, "我的專案.autosave.srtproj")
    p._set_manual_cuts([(1.0, 1.5)])
    check("還沒存過專案：先自動存在影片旁邊", p.autosave_now() == media_auto)
    check("存專案", p.save_project(proj))
    old = time.time() - 120
    os.utime(proj, (old, old))
    p._set_manual_cuts([(1.0, 1.5), (4.0, 5.0)])
    wait(40)
    check("有專案：自動存到「專案名.autosave.srtproj」", p.autosave_now() == proj_auto and os.path.isfile(proj_auto))
    check("原本的專案檔不動（還是上次存的）", project.load(proj)[0]["cuts"].get("manual") == [[1.0, 1.5]])
    check("專案狀態寫幾點自動存了一份", "自動存了一份" in p._project_label(), p._project_label())
    check("〔存專案〕成功：自動存檔刪掉", p.save_project() and not os.path.exists(proj_auto))
    check("影片旁邊那份也一起清掉", not os.path.exists(media_auto))
    check("存好了：狀態不再寫自動存", "自動存" not in p._project_label())

    # ----- 5. 開專案時還原 -----
    os.utime(proj, (old, old))
    p._set_manual_cuts([(0.5, 0.8)])
    wait(40)
    p.autosave_now()
    answers["discard"] = "discard"
    asked.clear()
    p._drop_autosaves = lambda: None  # 模擬當掉：關之前沒機會刪
    answers["restore"] = True
    check("開專案（上次沒存就當掉）", p.open_project(proj))
    check("找到比較新的自動存檔：問、還原", len(asked) == 1
          and [list(c) for c in p.manual_cuts] == [[0.5, 0.8]], f"{asked} {p.manual_cuts}")
    check("還原後專案還是原本那個、有變更還沒存", p.project_path == os.path.abspath(proj) and p.project_changed()
          and "有變更還沒存" in p._project_label(), p._project_label())
    del p._drop_autosaves
    os.utime(proj, (old, old))
    answers["restore"] = False
    asked.clear()
    p._ask_project_discard = lambda *a: "discard"
    p._drop_autosaves = lambda: None
    check("再開一次、選不還原", p.open_project(proj) and len(asked) == 1)
    del p._drop_autosaves
    check("不還原：照專案開、自動存檔刪掉", [list(c) for c in p.manual_cuts] == [[1.0, 1.5], [4.0, 5.0]]
          and not os.path.exists(proj_auto) and not p.project_changed(), str(p.manual_cuts))

    # ----- 6. 輸出 -----
    p._show_export_error = lambda *a: None
    p._set_manual_cuts([(2.0, 3.0)])
    wait(40)
    out = os.path.join(tmp, "out.mp4")
    check("照剪點輸出：開始", p.export_cuts(out))
    check("輸出前先存一份", os.path.isfile(proj_auto))
    p._set_manual_cuts([(2.0, 3.5)])
    before = os.path.getmtime(proj_auto)
    check("輸出中不存", p.exporter.busy and p.autosave_now() == "" and os.path.getmtime(proj_auto) == before)
    wait_until(lambda: not p.exporter.busy, 60000)
    p._ask_project_discard = lambda *a: "discard"
    win.close()

    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

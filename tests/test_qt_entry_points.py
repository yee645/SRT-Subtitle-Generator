# -*- coding: utf-8 -*-
"""
剪輯器 E-16c：常用入口外移（第二次群體試用評估）。
1. 〔一鍵剪口播〕智慧剪輯最上面也有一顆：跟屬性面板那一顆同一個動作、能不能按跟著它。
2. 時間軸工具列的畫面比例快速切換：兩邊互相跟著、能不能按跟著屬性面板那一格。
3. 「文字稿對齊」說明寫歌詞、講稿都可以。
4. 說明選單〔不用金鑰也能生字幕〕：白話講本機 Whisper 免費、切到「字幕」區、不擋畫面；設成 OpenAI 時講怎麼改回來。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import generate_dialog as gd  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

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
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x180:r=25:d=4",
                    "-f", "lavfi", "-i", "sine=d=4", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", main], check=True)

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"

    # ----- 1. 一鍵剪口播 -----
    btn = win.smart_talk_btn
    smart = win.left_pages["smart"]
    check("智慧剪輯裡有〔一鍵剪口播〕", smart.isAncestorOf(btn) and btn.text() == "一鍵剪口播")
    win.show_section("smart")
    wait(50)
    first = min((w for w in smart.findChildren(type(btn)) if w.isVisible() and w is not btn),
                key=lambda w: w.mapTo(smart, w.rect().topLeft()).y(), default=None)
    check("放在最上面（比智慧剪輯其他按鈕都高）", first is None
          or btn.mapTo(smart, btn.rect().topLeft()).y() < first.mapTo(smart, first.rect().topLeft()).y())
    check("屬性面板那一顆照留", win.inspector_panel.isAncestorOf(p.talk_btn))
    check("提示跟屬性面板那一顆一樣", btn.toolTip() == p.talk_btn.toolTip() and btn.toolTip())
    check("沒開影片：能不能按跟屬性面板那一顆一樣", btn.isEnabled() == p.talk_btn.isEnabled())
    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 3.5)
    p.set_cues([{"start": 0.2, "end": 1.0, "text": "嗯那個大家好"}])
    wait(100)
    check("能按時跟著能按", btn.isEnabled() == p.talk_btn.isEnabled() and btn.isEnabled())
    clicks = []
    p.talk_btn.clicked.connect(lambda *_a: clicks.append(1))
    btn.click()
    check("按下去：就是屬性面板那一顆的動作", clicks == [1])
    p.talk_btn.setEnabled(False)
    check("屬性面板那一顆灰掉：這一顆也灰掉", not btn.isEnabled())
    p.talk_btn.setEnabled(True)

    # ----- 2. 畫面比例快速切換（時間軸工具列） -----
    quick, src = win.aspect_quick, p.aspect_combo
    check("工具列有畫面比例，選項跟屬性面板一樣",
          [quick.itemData(i) for i in range(quick.count())] == [src.itemData(i) for i in range(src.count())]
          and quick.count() >= 4)
    check("工具列寫短的：原片比例、16:9、9:16…（看得懂是比例）",
          [quick.itemText(i) for i in range(quick.count())] == ["原片比例", "16:9", "9:16", "1:1", "4:5"],
          str([quick.itemText(i) for i in range(quick.count())]))
    check("在時間軸工具列（跟剪後檢視同一排）", win.timeline_panel.isAncestorOf(quick)
          and quick.parentWidget() is win.ripple_tool.parentWidget())
    check("開了影片：能選", quick.isEnabled() and src.isEnabled())
    quick.setCurrentIndex(1)
    wait(50)
    check("工具列選了：屬性面板跟著、專案比例真的改了", src.currentIndex() == 1 and p.aspect == quick.itemData(1),
          f"{src.currentIndex()} {p.aspect}")
    src.setCurrentIndex(2)
    wait(50)
    check("屬性面板改了：工具列跟著", quick.currentIndex() == 2 and p.aspect == src.itemData(2))
    src.setCurrentIndex(0)
    check("改回來", quick.currentIndex() == 0)
    src.setEnabled(False)
    check("屬性面板那一格灰掉：這一格也灰掉", not quick.isEnabled())
    src.setEnabled(True)

    # ----- 3. 文字稿對齊 -----
    check("生成視窗：文字稿對齊寫歌詞、講稿都可以", any(v == "align" and "講稿" in t and "歌詞" in t for v, t in gd.MODE_LABELS))
    check("〔生成字幕〕提示也寫", "歌詞" in p.generate_btn.toolTip() and "講稿" in p.generate_btn.toolTip())

    # ----- 4. 說明選單 -----
    titles = [a.text() for a in win.menu_actions.values()]
    action = win.menu_actions.get("說明/不用金鑰也能生字幕")
    check("說明選單有〔不用金鑰也能生字幕〕", action is not None, str(titles))
    win.show_section("media")
    action.trigger()
    wait(50)
    box = getattr(win, "free_subs_box", None)
    check("跳出說明（open()，不卡住程式等人按）", box is not None and box.isVisible())
    text = box.text() if box else ""
    check("白話講：本機 Whisper、不用金鑰、不用付費、聲音不送出去", all(w in text for w in ("本機 Whisper", "不用金鑰", "不用付費",
                                                                       "不會送出去")), text)
    check("講要金鑰的只有 OpenAI、從哪裡開始", "OpenAI" in text and "〔生成字幕…〕" in text and "文字稿對齊" in text)
    check("現在是本機：講你現在用的就是", text.endswith(ed.FREE_SUBS_LOCAL_NOW.strip()) and "改用 OpenAI" not in text.split("\n")[-1])
    check("左側切到「字幕」區", win.left_stack.currentWidget() is win.left_pages["subtitles"])
    box.close()
    p._config.setdefault("transcription", {})["use_api"] = True
    text = win.explain_free_subtitles()
    check("設成 OpenAI：講怎麼改回免費的本機", text.endswith(ed.FREE_SUBS_API_NOW) and "取消「改用 OpenAI」" in text)
    win.free_subs_box.close()
    p._config["transcription"]["use_api"] = False

    check("FEATURE_MAP 有兩個新入口", {"smart_talk_btn", "aspect_quick"} <= {path for _n, path, _w in ed.FEATURE_MAP})
    win.close()
    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

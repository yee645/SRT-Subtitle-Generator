# -*- coding: utf-8 -*-
"""
剪輯器版面 E-9o：智慧剪輯、健檢裡面還攤著的說明段收進旁邊那個元件的提示（頁首那段見 E-9n）。

1. 剪輯器：八段說明都藏起來、字不變（剪輯器的說法）；提示放在它旁邊那個元件上，逐字、用 <p> 包（才會換行）：
   偵測設定 → 那一框；輸出四個分頁 → 各自的分頁標籤；系列一致性 → 〔系列一致性比對…〕；發佈文字、封面圖 → 收合列。
   原本就有的提示（按鈕、收合列）留在前面一段。
2. 提示裡沒有四頁籤的位置說法（②③）。
3. 滑到框裡沒有自己提示的元件（例如偵測設定的數字框），跳出的是那一框的提示。
4. 四頁籤照舊：八段說明照樣在、提示不動。
"""
import copy
import os
import shutil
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過面板裡的說明")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEvent, QEventLoop, QPoint, QTimer  # noqa: E402
    from PySide6.QtGui import QHelpEvent  # noqa: E402
    from PySide6.QtWidgets import QApplication, QToolTip  # noqa: E402

    import config  # noqa: E402
    from gui_qt import app as qt_app  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import health_panel as hpm  # noqa: E402
    from gui_qt import review_panel as rpm  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from gui_qt.places import for_editor, has_tab_place  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def notes(rp, hp):
        """[(名稱, 說明標籤, 原文, 提示放在哪, 取提示)]"""
        tabs = rp.out_tabs
        box = rp.settings_hint.parentWidget()
        out = [("偵測設定", rp.settings_hint, rpm.SETTINGS_HINT, box, box.toolTip)]
        raws = {"video": rpm.OUTPUT_NOTE, "publish": rpm.PUBLISH_NOTE, "thumbs": rpm.THUMB_NOTE,
                "shorts": rpm.SHORTS_NOTE}
        for key, label in rpm.OUT_TABS:
            i = tabs.indexOf(rp.out_pages[key])
            out.append((f"輸出分頁「{label}」", rp.out_notes[key], raws[key], tabs, lambda i=i: tabs.tabToolTip(i)))
        out += [("系列一致性", hp.series_note, hpm.SERIES_NOTE, hp.series_btn, hp.series_btn.toolTip),
                ("發佈文字", hp.publish_note, hpm.PUBLISH_NOTE, hp.publish_toggle, hp.publish_toggle.toolTip),
                ("封面圖", hp.thumb_note, hpm.THUMB_NOTE, hp.thumb_toggle, hp.thumb_toggle.toolTip)]
        return out

    tabs_win = qt_app.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    before = {name: get() for name, _n, _r, _o, get in notes(tabs_win.review_panel, tabs_win.health_panel)}

    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(100)
    rp, hp = win.review_panel, win.health_panel
    hp.show_publish(True)
    hp.show_thumbs(True)
    heads = {"系列一致性": "同一系列的多支影片彼此比對：音量、解析度、亮度、色調", "發佈文字": ed.HEALTH_PUBLISH_TIP,
             "封面圖": ed.HEALTH_THUMB_TIP}
    items = notes(rp, hp)
    check("（準備）八段說明", len(items) == 8)
    for name, note, raw, owner, get in items:
        key = "health" if owner in (hp.series_btn, hp.publish_toggle, hp.thumb_toggle) else "smart"
        win.show_section(key)
        if owner is rp.out_tabs:
            for k, _label in rpm.OUT_TABS:
                if rp.out_notes[k] is note:
                    owner.setCurrentWidget(rp.out_pages[k])
        wait(30)
        # ----- 1 -----
        check(f"{name}：說明段藏起來", not note.isVisible())
        check(f"{name}：說明段的字還是剪輯器的說法", note.text() == for_editor(raw), note.text()[:30])
        want = f"<p>{heads[name]}</p><p>{note.text()}</p>" if name in heads else f"<p>{note.text()}</p>"
        check(f"{name}：提示逐字、原本的提示留在前面", get() == want, get()[:60])
        # ----- 2 -----
        check(f"{name}：提示裡沒有四頁籤的位置說法", not has_tab_place(get()), get()[:60])

    # ----- 3 -----
    win.show_section("smart")
    wait(30)
    spin = next(iter(rp.spins.values()))
    check("（準備）數字框自己沒有提示", not spin.toolTip(), spin.toolTip())
    pos = spin.rect().center()
    app.sendEvent(spin, QHelpEvent(QEvent.ToolTip, pos, spin.mapToGlobal(pos)))
    wait(60)
    check("滑到偵測設定的數字框：跳出那一框的提示", QToolTip.isVisible()
          and QToolTip.text() == rp.settings_hint.parentWidget().toolTip(), QToolTip.text()[:40])
    QToolTip.hideText()

    win.show_section("health")
    wait(40)
    btn = hp.series_btn
    check("〔系列一致性比對…〕沒有被拉滿整列（說明收起來之後）", btn.isVisible() and btn.width() <= btn.sizeHint().width() + 2,
          f"{btn.width()} vs {btn.sizeHint().width()}")
    left = hp.publish_toggle.mapTo(hp, hp.publish_toggle.rect().topLeft()).x()
    check("〔系列一致性比對…〕靠左（跟上面的收合列對齊）", abs(btn.mapTo(hp, btn.rect().topLeft()).x() - left) <= 2,
          f"{btn.mapTo(hp, btn.rect().topLeft()).x()} vs {left}")

    # ----- 4 -----
    tabs_win.resize(1440, 900)
    tabs_win.show()
    wait(60)
    for name, note, raw, _owner, get in notes(tabs_win.review_panel, tabs_win.health_panel):
        check(f"四頁籤：{name} 的說明照樣在、字不變、提示不動",
              not note.isHidden() and note.text() == raw and get() == before[name], note.text()[:30])

    for w in (win, tabs_win):
        w.player_panel.shutdown()
        w.close()
    wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("面板裡的說明收進提示（E-9o）測試全數通過。")

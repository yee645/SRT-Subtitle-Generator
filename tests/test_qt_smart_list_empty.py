# -*- coding: utf-8 -*-
"""
剪輯器版面 E-18b：智慧剪輯段落清單的空狀態。

之前按〔開始分析〕之前清單是一大塊空白表格，沒講下一步，底下那一排按鈕被擠到左側面板邊緣只露出半截。
1. 剪輯器、還沒分析：表格裡寫 LIST_EMPTY（提到的〔開始分析〕就是那顆按鈕的字）；清單高度收成 EMPTY_LIST_HEIGHT；
   底下〔切換保留〕〔套用建議〕〔全部保留〕〔加進切片籃〕那一排在 1440×900 不用捲就整排看得到。
2. 分析完（有段落）：提示藏起來、清單撐開（比 EMPTY_LIST_HEIGHT 高）。
3. 篩選篩掉全部：表格裡改寫 LIST_NO_MATCH；改回「全部」提示又藏起來。
4. 四頁籤：一樣有提示，清單高度不收（照舊）。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過段落清單空狀態")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

    import config  # noqa: E402
    from gui_qt import app as qt_app  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import review_panel as rpm  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def scroll_of(w):
        p = w.parentWidget()
        while p is not None and not isinstance(p, QScrollArea):
            p = p.parentWidget()
        return p

    def shown_height(w):
        """w 在包著它的捲動區裡（不捲的話）露出幾 px。"""
        area = scroll_of(w)
        vp = area.viewport()
        top = w.mapTo(vp, w.rect().topLeft()).y()
        return max(0, min(vp.height(), top + w.height()) - max(0, top))

    def editor(cfg):
        win = ed.EditorWindow(cfg)
        win.resize(1440, 900)
        win.show()
        win.show_section("smart")
        wait(120)
        return win

    def close(w):
        w.player_panel._ask_discard = lambda *a: "discard"
        w.player_panel._ask_project_discard = lambda *a: "discard"
        w.player_panel.shutdown()
        w.close()

    ed.apply_initial_theme(app, "dark")
    win = editor(copy.deepcopy(config.DEFAULT_CONFIG))
    rp = win.review_panel

    def bottom_shown(w):
        area = scroll_of(w)
        vp = area.viewport()
        top = w.mapTo(vp, w.rect().topLeft()).y()
        return top >= 0 and top + w.height() <= vp.height()

    # ----- 1 -----
    check("還沒分析：表格裡看得到提示", rp.tree_empty.isVisible() and rp.tree_empty.text() == rpm.LIST_EMPTY,
          rp.tree_empty.text())
    check("提示寫的〔開始分析〕就是那顆按鈕", "〔" + rp.analyze_btn.text() + "〕" in rpm.LIST_EMPTY, rp.analyze_btn.text())
    check("提示在表格裡面（表頭底下）", rp.tree_empty.parentWidget() is rp.tree.viewport()
          and rp.tree_empty.width() > rp.tree.viewport().width() // 2)
    check("還沒分析：清單收成 EMPTY_LIST_HEIGHT", rp.tree.height() <= rpm.EMPTY_LIST_HEIGHT, rp.tree.height())
    row = (rp.toggle_btn, rp.suggest_btn, rp.keep_all_btn, rp.basket_btn)
    check("1440×900：底下那一排按鈕不用捲就整排看得到", all(w.isVisible() and bottom_shown(w) for w in row),
          [bottom_shown(w) for w in row])

    # ----- 2 -----
    items = [{"start": i * 2.0, "end": i * 2.0 + 1.5, "text": f"第{i}句", "keep": True, "tags": [], "kind": "speech", "fillers": 0, "filler_spans": [],
              "score": 0.0} for i in range(12)]
    try:
        rp.items, rp.duration = items, 30.0
        rp.repopulate()
        populated = True
    except Exception as exc:  # noqa: BLE001
        populated = False
        print("（準備失敗）", exc)
    wait(50)
    check("（準備）清單有 12 列", populated and rp.tree.topLevelItemCount() == 12, rp.tree.topLevelItemCount())
    check("分析完：提示藏起來", not rp.tree_empty.isVisible())
    check("分析完：清單撐開（比空的時候高）", rp.tree.height() > rpm.EMPTY_LIST_HEIGHT, rp.tree.height())

    # ----- 3 -----
    others = [k for k, _label in rpm.FILTERS if k != "all"]
    emptied = None
    for key in others:
        rp.filter_buttons[key].setChecked(True)
        wait(20)
        if rp.tree.topLevelItemCount() == 0:
            emptied = key
            break
    check("（準備）有一種篩選篩掉全部", emptied is not None)
    check("篩掉全部：表格裡寫改選「全部」", rp.tree_empty.isVisible() and rp.tree_empty.text() == rpm.LIST_NO_MATCH,
          rp.tree_empty.text())
    check("篩掉全部：提示寫的「全部」就是那個選項", "「" + dict(rpm.FILTERS)["all"] + "」" in rpm.LIST_NO_MATCH)
    rp.filter_buttons["all"].setChecked(True)
    wait(20)
    check("改回全部：提示藏起來", not rp.tree_empty.isVisible())
    close(win)

    # ----- 4 -----
    tabs = qt_app.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    tabs.resize(1440, 900)
    tabs.show()
    wait(80)
    trp = tabs.review_panel
    check("四頁籤：也有提示", trp.tree_empty.text() == rpm.LIST_EMPTY and not trp.tree_empty.isHidden())
    check("四頁籤：清單高度不收", trp.tree.maximumHeight() > rpm.EMPTY_LIST_HEIGHT, trp.tree.maximumHeight())
    close(tabs)
    wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("段落清單空狀態（E-18b）測試全數通過。")

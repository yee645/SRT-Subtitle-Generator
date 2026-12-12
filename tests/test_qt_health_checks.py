# -*- coding: utf-8 -*-
"""
剪輯器版面 E-17d：健檢的「要跑哪些檢查」收成一列，〔開始健檢〕與結果一打開就看得到。

之前十幾個勾選框佔掉左側面板大半，〔開始健檢〕要往下捲才看得到。
1. 剪輯器預設：那一列看得到、寫勾了幾項、勾選框收起來；〔開始健檢〕不用捲就整顆看得到，結果清單露出至少 80px。
2. 點一下展開（框出現、字換成 ▾、記進設定），再點一下收起（記進設定）。
3. 收起時改勾選（例如用程式）：那一列的項數跟著變；勾選照樣算數。
4. 記住：設定裡記著展開的，下次開剪輯器就是展開的；框不重複寫標題。
5. 四頁籤照舊：沒有那一列、框攤開、有標題。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過健檢勾選收合")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

    import config  # noqa: E402
    from gui_qt import app as qt_app  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import health_panel as hpm  # noqa: E402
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
        win.show_section("health")
        wait(120)
        return win

    def close(w):
        w.player_panel._ask_discard = lambda *a: "discard"
        w.player_panel._ask_project_discard = lambda *a: "discard"
        w.player_panel.shutdown()
        w.close()

    ed.apply_initial_theme(app, "dark")
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    win = editor(cfg)
    hp = win.health_panel

    def count():
        return sum(cb.isChecked() for cb in hp.check_boxes.values())

    # ----- 1 -----
    check("預設：那一列看得到", hp.checks_toggle.isVisible())
    check("預設：勾選框收起來", not hp.checks_box.isVisible())
    check("預設：那一列寫勾了幾項", hp.checks_toggle.text() == hpm.CHECKS_CLOSED.format(n=count()) and count() > 0,
          hp.checks_toggle.text())
    check("預設：〔開始健檢〕不用捲就整顆看得到", shown_height(hp.run_btn) == hp.run_btn.height(),
          f"{shown_height(hp.run_btn)} / {hp.run_btn.height()}")
    h = shown_height(hp.splitter)
    check("預設：結果清單不用捲就露出至少 80px", h >= 80, h)

    # ----- 2 -----
    hp.checks_toggle.click()
    wait(50)
    check("點一下：勾選框展開", hp.checks_box.isVisible())
    check("點一下：字換成 ▾", hp.checks_toggle.text() == hpm.CHECKS_OPEN, hp.checks_toggle.text())
    check("點一下：記進設定（展開）", win.config_data.get(hpm.CHECKS_OPEN_KEY) is True)
    check("展開時勾選框看得到", next(iter(hp.check_boxes.values())).isVisible())
    hp.checks_toggle.click()
    wait(50)
    check("再點一下：收起", not hp.checks_box.isVisible()
          and hp.checks_toggle.text() == hpm.CHECKS_CLOSED.format(n=count()))
    check("再點一下：記進設定（收起）", win.config_data.get(hpm.CHECKS_OPEN_KEY) is False)

    # ----- 3 -----
    before = count()
    first = next(cb for cb in hp.check_boxes.values() if cb.isChecked())
    first.setChecked(False)
    check("收起時改勾選：項數跟著變", count() == before - 1
          and hp.checks_toggle.text() == hpm.CHECKS_CLOSED.format(n=before - 1), hp.checks_toggle.text())
    check("收起時勾選照樣算數", not first.isChecked())
    close(win)

    # ----- 4 -----
    cfg2 = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg2[hpm.CHECKS_OPEN_KEY] = True
    win2 = editor(cfg2)
    check("記住：上次展開的，下次開就是展開的", win2.health_panel.checks_box.isVisible()
          and win2.health_panel.checks_toggle.text() == hpm.CHECKS_OPEN)
    check("剪輯器裡框不重複寫標題（那一列就是標題）", win2.health_panel.checks_box.title() == "")
    close(win2)

    # ----- 5 -----
    tabs = qt_app.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    tabs.resize(1440, 900)
    tabs.show()
    wait(80)
    thp = tabs.health_panel
    check("四頁籤：沒有那一列", thp.checks_toggle.isHidden())
    check("四頁籤：框攤開、有標題", not thp.checks_box.isHidden() and thp.checks_box.title() == hpm.CHECKS_TITLE)
    close(tabs)
    wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("健檢勾選收合（E-17d）測試全數通過。")

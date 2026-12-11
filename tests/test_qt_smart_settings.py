# -*- coding: utf-8 -*-
"""
剪輯器版面 E-17a：智慧剪輯的偵測設定收成一列，段落清單一打開就看得到。

之前「偵測設定」一框十幾個數字框佔掉左側面板大半，段落清單只露出表頭。
1. 剪輯器預設：〔▸ 偵測設定〕那一列看得到、設定框收起來；段落清單在左側面板裡（不用捲）露出至少 150px。
2. 點一下展開（框出現、字換成 ▾、記進設定），再點一下收起（記進設定）。
3. 記住：設定裡記著展開的，下次開剪輯器就是展開的。
4. 收起時數字框的值照樣算數（開始分析讀得到）。
5. 四頁籤照舊：沒有那一列、設定框攤開、有標題。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過智慧剪輯偵測設定收合")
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
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    win = editor(cfg)
    rp = win.review_panel
    # ----- 1 -----
    check("預設：〔偵測設定〕那一列看得到", rp.settings_toggle.isVisible())
    check("預設：設定框收起來", not rp.settings_box.isVisible())
    check("預設：那一列寫「▸ 偵測設定」", rp.settings_toggle.text() == rpm.SETTINGS_CLOSED, rp.settings_toggle.text())
    h = shown_height(rp.tree)
    check("預設：段落清單不用捲就露出至少 150px", h >= 150, h)
    check("（對照）收起後清單在〔開始分析〕下面", rp.tree.mapTo(rp, rp.tree.rect().topLeft()).y()
          > rp.analyze_btn.mapTo(rp, rp.analyze_btn.rect().topLeft()).y())

    # ----- 2 -----
    rp.settings_toggle.click()
    wait(50)
    check("點一下：設定框展開", rp.settings_box.isVisible())
    check("點一下：字換成 ▾", rp.settings_toggle.text() == rpm.SETTINGS_OPEN, rp.settings_toggle.text())
    check("點一下：記進設定（展開）", win.config_data.get(rpm.SETTINGS_OPEN_KEY) is True,
          win.config_data.get(rpm.SETTINGS_OPEN_KEY))
    check("展開時數字框看得到", next(iter(rp.spins.values())).isVisible())
    rp.settings_toggle.click()
    wait(50)
    check("再點一下：收起", not rp.settings_box.isVisible() and rp.settings_toggle.text() == rpm.SETTINGS_CLOSED)
    check("再點一下：記進設定（收起）", win.config_data.get(rpm.SETTINGS_OPEN_KEY) is False,
          win.config_data.get(rpm.SETTINGS_OPEN_KEY))

    # ----- 4 -----
    key = next(iter(rp.spins))
    rp.spins[key].setValue(rp.spins[key].maximum())
    check("收起時數字框的值照樣算數", rp.spins[key].value() == rp.spins[key].maximum())
    close(win)

    # ----- 3 -----
    cfg2 = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg2[rpm.SETTINGS_OPEN_KEY] = True
    win2 = editor(cfg2)
    check("記住：上次展開的，下次開就是展開的", win2.review_panel.settings_box.isVisible()
          and win2.review_panel.settings_toggle.text() == rpm.SETTINGS_OPEN)
    check("剪輯器裡設定框不重複寫標題（那一列就是標題）", win2.review_panel.settings_box.title() == "")
    close(win2)

    # ----- 5 -----
    tabs = qt_app.MainWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    tabs.resize(1440, 900)
    tabs.show()
    tabs.tabs.setCurrentIndex(0)
    wait(80)
    trp = tabs.review_panel
    check("四頁籤：沒有那一列", not trp.settings_toggle.isVisible())
    check("四頁籤：設定框攤開、有標題", trp.settings_box.isVisible() and trp.settings_box.title() == rpm.SETTINGS_TITLE)
    close(tabs)
    wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("智慧剪輯偵測設定收合（E-17a）測試全數通過。")

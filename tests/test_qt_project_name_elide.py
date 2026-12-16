# -*- coding: utf-8 -*-
"""
E-25a：頂列專案名稱太長時不切掉狀態（`gui_qt/name_label.py`）。

1. 名稱很長：畫出來的字從中間省略（有「…」），副檔名與「（還沒存成專案）」留著；
   text() 仍是完整的文字；滑鼠停上去看完整路徑。
2. 存成專案、有變更：名稱很長也看得到「•」。
3. 名稱短：照原樣畫，不省略。
4. 標準與特大字級：名稱不會蓋到旁邊的〔開專案…〕，畫出來的字放得進標籤，視窗不被撐寬。
"""
import copy
import os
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

if PySide6 is None:
    print("SKIP 這個環境沒有 PySide6")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    LONG = "2026年度全公司員工大會暨各部門業績報告與下半年策略規劃說明會完整錄影（含問答時間）最終版"

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def run(scale):
        win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
        win.resize(1280, 800)
        win.set_font_scale(scale)
        win.show()
        wait(100)
        p, label = win.player_panel, win.project_name_label
        metrics = label.fontMetrics()

        p.media_path = os.path.join(tmp, LONG + ".mp4")
        text = win.refresh_project_name()
        wait(50)
        shown = label.shown_text()
        check(f"{scale}：長名稱 text() 是完整的", label.text() == text == LONG + ".mp4（還沒存成專案）", label.text())
        check(f"{scale}：長名稱從中間省略", "…" in shown and shown != text, shown)
        check(f"{scale}：省略後「（還沒存成專案）」與副檔名留著", shown.endswith(".mp4（還沒存成專案）"), shown)
        check(f"{scale}：省略後放得進標籤",
              metrics.horizontalAdvance(shown) <= label.contentsRect().width(),
              f"{metrics.horizontalAdvance(shown)} > {label.contentsRect().width()}")
        check(f"{scale}：滑鼠停上去看完整路徑", label.toolTip() == p.media_path, label.toolTip())
        open_btn = p.open_project_btn
        right = label.mapTo(win, label.rect().topRight()).x()
        check(f"{scale}：名稱不蓋到〔開專案…〕", right < open_btn.mapTo(win, open_btn.rect().topLeft()).x(),
              f"{right}")
        check(f"{scale}：長名稱不把視窗撐寬", win.width() == 1280 and win.minimumSizeHint().width() <= 1280,
              f"{win.width()} {win.minimumSizeHint().width()}")
        check(f"{scale}：匯出按鈕整顆在視窗裡",
              win.export_button.mapTo(win, win.export_button.rect().topRight()).x() <= win.width())

        p.project_path = os.path.join(tmp, LONG + ".srtproj")
        p.project_changed = lambda: True
        win.refresh_project_name()
        wait(50)
        shown = label.shown_text()
        check(f"{scale}：有變更還沒存：長名稱也看得到「•」", shown.endswith("•") and "…" in shown, shown)
        check(f"{scale}：專案的完整路徑在提示裡", label.toolTip() == p.project_path, label.toolTip())

        p.project_path = os.path.join(tmp, "短.srtproj")
        p.project_changed = lambda: False
        win.refresh_project_name()
        wait(50)
        check(f"{scale}：短名稱照原樣", label.shown_text() == "短.srtproj", label.shown_text())

        p.project_path = ""
        p.media_path = ""
        win.refresh_project_name()
        wait(50)
        check(f"{scale}：沒開影片：未命名專案、沒有提示",
              label.shown_text() == "未命名專案" and label.toolTip() == "", label.toolTip())
        win.close()

    for key in ("standard", "xlarge"):
        run(key)

print()
print("全部通過" if not failures else f"{len(failures)} 項失敗：{failures}")
sys.exit(1 if failures else 0)

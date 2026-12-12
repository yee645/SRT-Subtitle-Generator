# -*- coding: utf-8 -*-
"""
剪輯器版面 E-18e：版面介紹好讀一點。

之前介紹是一整塊純文字，段落標題用【】、項目用 ◆，一眼看不出哪裡是標題；快捷鍵表用空白補齊，比例字型下說明欄歪掉。
1. `item_title_span`：標題行整行、「◆ 名字：說明」到冒號、「◆ 名字」整行、其他行不加粗。
2. 剪輯器的版面介紹：純文字照舊等於 `editorguide.body_text()`；【快捷鍵】那一行粗體而且比內文大；
   「◆ 左邊：…」只有「◆ 左邊」粗體，冒號後面不是；一般說明行不是粗體。
3. 快捷鍵表：每一行鍵與說明之間一個 Tab；說明欄在視窗裡對齊（每一行說明的起點 x 一樣），而且在最長的鍵右邊。
4. 四頁籤的新介面導覽（同一個視窗）也一樣分層次。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過版面介紹排版")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from PySide6.QtGui import QFont, QTextFormat  # noqa: E402

    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import guide_dialog as gd  # noqa: E402
    from gui_qt.guide_dialog import GuideDialog  # noqa: E402
    from subtitle import editorguide as eg  # noqa: E402
    from subtitle import qtguide  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, limit=20000):
        waited = 0
        while not cond() and waited < limit:
            wait(50)
            waited += 50
        return cond()


    # ----- 1 -----
    check("標題行整行", gd.item_title_span("【快捷鍵】") == (0, 5))
    check("◆ 名字：說明 → 到冒號", gd.item_title_span("　◆ 左邊：圖示列") == (1, 4))
    check("◆ 名字 → 整行", gd.item_title_span("　◆ 素材庫") == (1, 5))
    check("一般行不加粗", gd.item_title_span("　　〔匯入素材…〕一次選好") is None and gd.item_title_span("") is None)

    def formats(dlg, prefix):
        """第一個以 prefix 開頭（去掉前面的全形空白）的段落：(文字, [(起點, 長度, 粗體?, 字級)])。"""
        doc = dlg.body.document()
        block = doc.begin()
        while block.isValid():
            if block.text().lstrip("　 ").startswith(prefix):
                spans = [(r.start, r.length, r.format.fontWeight() >= QFont.Bold,
                          r.format.intProperty(QTextFormat.FontPixelSize) or r.format.fontPointSize())
                         for r in block.layout().formats()]
                return block, spans
            block = block.next()
        return None, []

    def bold_at(spans, pos):
        return any(s <= pos < s + n and b for s, n, b, _z in spans)

    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    win.resize(1440, 900)
    win.show()
    wait(80)
    dlg = win.open_guide()
    wait(120)
    # ----- 2 -----
    check("純文字照舊等於 body_text()", dlg.body.toPlainText() == eg.body_text())
    block, spans = formats(dlg, "【快捷鍵】")
    check("【快捷鍵】整行粗體", block is not None and all(bold_at(spans, i) for i in range(len(block.text()))), spans)
    base = dlg.body.document().defaultFont()
    base_size = base.pixelSize() if base.pixelSize() > 0 else base.pointSizeF()
    check("【快捷鍵】比內文大", bool(spans) and spans[0][3] and float(spans[0][3]) > base_size * 1.05,
          (spans, base_size))
    block, spans = formats(dlg, "◆ 左邊：")
    if block is not None:
        text = block.text()
        colon = text.index("：")
        check("「◆ 左邊」粗體", all(bold_at(spans, i) for i in range(text.index("◆"), colon)), spans)
        check("冒號後面不是粗體", not any(bold_at(spans, i) for i in range(colon + 1, len(text))), spans)
    else:
        check("（準備）介紹裡有「◆ 左邊：」", False)
    plain, plain_spans = formats(dlg, eg.INTRO.split("\n")[0][:6])
    check("開場白不是粗體", plain is not None and not plain_spans, plain_spans)

    # ----- 3 -----
    key_lines = [f"　{k}\t{w}" for k, w in eg.KEYS]
    body_lines = eg.body_text().split("\n")
    check("快捷鍵每一行：鍵與說明之間一個 Tab", all(line in body_lines for line in key_lines)
          and all(line.count("\t") == 1 for line in key_lines))
    xs = []
    doc = dlg.body.document()
    block = doc.begin()
    widest = 0
    metrics = dlg.body.fontMetrics()
    while block.isValid():
        text = block.text()
        if "\t" in text and block.layout().lineCount():
            tab = text.index("\t")
            xs.append(block.layout().lineAt(0).cursorToX(tab + 1)[0])
            widest = max(widest, metrics.horizontalAdvance(text[:tab]))
        block = block.next()
    check("快捷鍵說明欄對齊（起點 x 一樣）", len(xs) == len(eg.KEYS) and max(xs) - min(xs) <= 1, xs)
    check("說明欄在最長的鍵右邊", bool(xs) and min(xs) > widest, (xs[:1], widest))
    dlg.hide()

    # ----- 4 -----
    tabs_dlg = GuideDialog(None)
    tabs_dlg.show()
    wait(80)
    first = next(line for line in qtguide.body_text().split("\n") if line.startswith("【"))
    block, spans = formats(tabs_dlg, first)
    check("四頁籤導覽：段落標題也粗體", block is not None and bold_at(spans, 0), spans)
    tabs_dlg.close()

    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    p.shutdown()
    win.close()
    wait(50)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("版面介紹排版（E-18e）測試全數通過。")

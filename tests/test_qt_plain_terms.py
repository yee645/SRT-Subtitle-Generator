# -*- coding: utf-8 -*-
"""
剪輯器 E-11g：新手可讀性——字級可放大、術語補白話、右上角圖示按鈕加字。
1. 字級：檢視選單「字級」三項（標準／大／特大、一次只勾一個）；預設標準；設定壞掉當標準；
   換字級整個樣式表跟著放大、寫回 qt_font_scale、選單勾選跟著動；照設定開的視窗一開就是那個字級。
2. 術語：代理檔、字幕燒進畫面、入點工具、EDL 按鈕的提示都有一行「白話：…」；只補一次（再跑一次是 0）；
   換字級、換深淺色後還在；不含術語的提示（播放）不動。
3. 右上角四顆圖示按鈕旁邊有字（金鑰、查譯、說明、深淺色），提示照舊。
4. 特大字級下最小視窗不跑出橫向捲軸（頂列擠得下）。
"""
import copy
import os
import re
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication, QToolButton  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import plainterms  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def sizes(css):
        return sorted(set(int(x) for x in re.findall(r"font-size:\s*(\d+)px", css)))

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["qt_font_scale"] = "giant"
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel

    # ----- 1 -----
    acts = win.font_scale_actions
    check("檢視選單：字級三項", [a.text() for a in acts.values()] == ["標準", "大", "特大"]
          and any(a.menu() and a.menu().title() == "字級" for m in win.menuBar().actions() if m.menu()
                  for a in m.menu().actions()), str([a.text() for a in acts.values()]))
    check("設定壞掉：當標準、勾標準", win.font_scale == "standard" and acts["standard"].isChecked()
          and sum(a.isChecked() for a in acts.values()) == 1)
    std = sizes(win.styleSheet())
    check("標準：樣式表照原本的字級", std == [11, 12, 13, 14], str(std))
    acts["xlarge"].trigger()
    wait(20)
    big = sizes(win.styleSheet())
    check("特大：樣式表每個字級都放大", big == sorted({round(x * 1.3) for x in std}), str(big))
    check("特大：寫回設定、只勾特大", cfg["qt_font_scale"] == "xlarge" and acts["xlarge"].isChecked()
          and sum(a.isChecked() for a in acts.values()) == 1)
    check("特大：元件的字真的變大", win.mark_in_tool.fontInfo().pixelSize() >= 16,
          str(win.mark_in_tool.fontInfo().pixelSize()))
    check("不認得的字級：當標準", win.set_font_scale("huge") == "standard" and cfg["qt_font_scale"] == "standard"
          and acts["standard"].isChecked() and not acts["xlarge"].isChecked())
    win.set_font_scale("large")
    check("不經選單換字級：選單勾選跟著換", acts["large"].isChecked() and not acts["standard"].isChecked())
    win.set_font_scale("standard")
    check("標準：圖示列照原本 64", win.rail.width() == ed.RAIL_WIDTH == 64, str(win.rail.width()))

    # ----- 2 -----
    tips = {"代理檔": p.proxy_box.toolTip(), "燒進畫面": p.burn_box.toolTip(),
            "入點": win.mark_in_tool.toolTip(), "EDL": win.basket_list.edl_btn.toolTip()}
    for name, tip in tips.items():
        want = {"代理檔": "代理檔＝", "燒進畫面": "燒進畫面（燒錄）＝", "入點": "入點／出點＝", "EDL": "EDL＝"}[name]
        check(f"術語提示：{name} 有白話", plainterms.MARK in tip and want in tip, tip)
    check("只補一次：再跑是 0、提示裡只有一行白話", win.explain_terms() == 0
          and p.proxy_box.toolTip().count(plainterms.MARK) == 1)
    play_tip = next((b.toolTip() for b in win.findChildren(QToolButton) if b.toolTip().startswith("播放")), "")
    check("不含術語的提示不動", play_tip and plainterms.MARK not in play_tip, play_tip)
    win.set_font_scale("large")
    win.toggle_theme()
    wait(20)
    check("換字級、換深淺色後白話還在", plainterms.MARK in p.burn_box.toolTip()
          and plainterms.MARK in win.mark_in_tool.toolTip())

    # ----- 3 -----
    tools = {"轉寫與金鑰": win.transcription_tool, "查譯": win.lookup_tool, "說明": win.guide_tool, "深淺色": win.theme_tool}
    for text, btn in tools.items():
        check(f"右上角：{text} 有字、圖示旁邊", btn.text() == text
              and btn.toolButtonStyle() == Qt.ToolButtonTextBesideIcon and btn.toolTip() and not btn.icon().isNull())
    win.close()
    wait(50)

    # ----- 4 -----
    cfg2 = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg2["qt_font_scale"] = "xlarge"
    win2 = ed.EditorWindow(cfg2)
    win2.show()
    wait(50)
    check("特大：圖示列 ×1.3（83）、左右面板比標準（400／300）寬兩成以上", win2.rail.width() == 83
          and win2.hsplit.sizes()[0] >= 480 and win2.hsplit.sizes()[2] >= 360, f"{win2.rail.width()} {win2.hsplit.sizes()}")
    rail_btn = win2.rail_buttons["smart"] if "smart" in win2.rail_buttons else list(win2.rail_buttons.values())[2]
    check("特大：圖示列的字沒有被截（智慧剪輯）", rail_btn.fontMetrics().horizontalAdvance(rail_btn.text())
          <= win2.rail.width() - 8, f"{rail_btn.text()} {rail_btn.fontMetrics().horizontalAdvance(rail_btn.text())}")
    check("照設定開：一開就是特大", win2.font_scale == "xlarge" and win2.font_scale_actions["xlarge"].isChecked()
          and max(sizes(win2.styleSheet())) == 18, str(sizes(win2.styleSheet())))
    hint = win2.minimumSizeHint()
    win2.resize(hint)
    wait(50)
    top = win2.theme_tool.parentWidget()
    check("特大＋最小視窗：右上角按鈕整顆看得到（沒有被擠出頂列）",
          win2.theme_tool.isVisible() and win2.theme_tool.geometry().right() <= top.width(),
          f"{win2.theme_tool.geometry()} {top.width()} hint={hint}")
    check("特大：最小視窗還在一般螢幕放得下（≤1280x800）", hint.width() <= 1280 and hint.height() <= 800, str(hint))
    win2.close()
    wait(50)

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

# -*- coding: utf-8 -*-
"""
剪輯器 E-17h：剪輯器版面介紹跟真的剪輯器對得上（`subtitle/editorguide.py` 對 `gui_qt/editor.py`、`gui_qt/timeline.py`）。

之前介紹寫「圖示列切換四區」「六條軌」「Ctrl+S 存字幕」，後來多了文字、效果兩區、文字軌，Ctrl+S 改成存專案，介紹沒跟上。
1. 「左邊」講到圖示列的每一區，區數寫對（中文數字）；開頭那句、狀態列開場白也講到每一區（開場白寫的頂列按鈕名字是真的）。
2. 「下面」講到時間軸的每一條軌，軌數寫對。
3. 快捷鍵：介紹裡寫的每一個鍵，剪輯器真的有（快捷鍵表、選單上寫的、存檔鍵）；寫的意思對得上（存專案、存字幕、匯出）。
4. 介紹講到〔剪後檢視〕〔切片籃〕〔時間軸匯出 EDL〕，而且這幾個在剪輯器裡真的有。
"""
import os
import shutil
import sys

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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過介紹與剪輯器對照")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import editorguide as eg  # noqa: E402

    NUM = "零一二三四五六七八九十"
    areas = dict(eg.AREAS)
    # ----- 1 -----
    labels = [label for _k, _i, label, _t in ed.RAIL]
    check("「左邊」講到圖示列每一區", all(label in areas["左邊"] for label in labels),
          [label for label in labels if label not in areas["左邊"]])
    check(f"「左邊」區數寫對（{NUM[len(labels)]}區）", f"切換{NUM[len(labels)]}區" in areas["左邊"], areas["左邊"][:12])
    check("開頭那句也講到每一區", all(label in eg.INTRO for label in labels),
          [label for label in labels if label not in eg.INTRO])
    # ----- 2 -----
    tracks = [name for _k, name, _c in tl.TRACK_HEADERS]
    check("「下面」講到時間軸每一條軌", all(name in areas["下面"] for name in tracks),
          [name for name in tracks if name not in areas["下面"]])
    check(f"「下面」軌數寫對（{NUM[len(tracks)]}條軌）", f"{NUM[len(tracks)]}條軌" in areas["下面"], areas["下面"])
    # ----- 3 -----
    real = {k for keys in ed.KEYS.values() for k in keys}
    real |= {item[2] for _menu, items in ed.MENUS for item in items if item and item[2]}
    real |= {"Ctrl+S", "←", "→"}  # 存檔鍵綁在標準「存檔」上（save_shortcut）；選單寫的是箭頭
    real |= {"Left", "Right"}
    guide_keys = []
    for key, _what in eg.KEYS:
        for part in key.split("／"):
            guide_keys.append(part.strip())
    missing = [k for k in guide_keys if k not in real]
    check("介紹寫的每一個鍵剪輯器真的有", not missing, missing)
    meaning = {k: w for k, w in eg.KEYS}
    check("Ctrl+S 寫的是存專案", "存專案" in next(w for k, w in eg.KEYS if "Ctrl+S" in k.split("／")))
    check("Ctrl+Alt+S 寫的是存字幕", "存字幕" in next(w for k, w in eg.KEYS if "Ctrl+Alt+S" in k.split("／"))
          and "Ctrl+Alt+S" in ed.KEYS["save_subtitles"])
    check("Ctrl+E 寫的是匯出", meaning.get("Ctrl+E") == "匯出" and "Ctrl+E" in ed.KEYS["export"])
    check("B 寫的是切片籃", "切片籃" in meaning.get("B", "") and "B" in ed.KEYS["add_to_basket"])
    check("四頁籤位置表裡的存專案鍵寫 Ctrl+S", any("存專案 Ctrl+S）" in new for _o, new in eg.WHERE),
          [new for _o, new in eg.WHERE if "存專案" in new])
    check("狀態列開場白也講到每一區", all(label in ed.STATUS_INTRO for label in labels),
          [label for label in labels if label not in ed.STATUS_INTRO])
    check("狀態列開場白寫的頂列按鈕名字是真的（〔說明〕）", f"〔{ed.TOP_TOOL_TEXT['help']}〕" in ed.STATUS_INTRO
          and "〔?〕" not in ed.STATUS_INTRO)
    # ----- 4 -----
    body = eg.body_text()
    menu_names = {item[0] for _menu, items in ed.MENUS for item in items if item}
    check("介紹講到剪後檢視", "剪後檢視" in body)
    check("介紹講到切片籃（選單真的有）", "切片籃" in body and any("切片籃" in n for n in menu_names))
    check("介紹講到時間軸匯出 EDL（選單真的有）", "時間軸匯出 EDL" in body and any("時間軸匯出 EDL" in n for n in menu_names))

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("介紹與剪輯器對照（E-17h）測試全數通過。")

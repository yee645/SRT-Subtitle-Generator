# -*- coding: utf-8 -*-
"""
v3.2.0（E-13～E-17 發版）：發版與文件講的東西對得上程式。

1. APP_VERSION 是 3.2 系列（正式版那一套照舊）；打包的 zip 名稱跟著版本。
2. CHANGELOG 的 v3.2.0（Release notes 抽這一段）排在最前面：連到 WHATS_NEW_3.2.md（完整網址）、
   講一鍵完成輸出照時間軸、AI 助手預設關著、遊戲錄影只有 Windows、Ctrl+S 改存專案，
   而且**寫明還沒在 Windows 實機上試過的項目**（打開資料夾、EDL 匯進 Premiere／Resolve、長片速度）。
3. docs/WHATS_NEW_3.2.md：寫在〔〕裡的每一個按鈕、勾選框、選單項目，在程式裡都找得到同一串字；
   快捷鍵表逐列跟剪輯器版面介紹（editorguide.KEYS）一致；左邊六區與 editor.RAIL 一致；
   笑聲模型網址還沒填時，文件要寫「這一版還不能用」；打包流程沒帶 PyAudioWPatch 時，文件要寫打包版不能勾；
   講了會送出去什麼；沒有點擊數表。
4. README、使用說明指向 WHATS_NEW_3.2.md，3.2 排在 3.1 前面；一般版速覽提到 v3.2。

v3.3.0 發版時改：「3.2 系列」換成「3.x、3.2.0 以上」，確切的 3.3 系列由 tests/test_v330.py 釘住；CHANGELOG 改看
v3.2.0 那一段（不再要求它排最前面）；快捷鍵表與 editorguide.KEYS 的逐列比對搬到 test_v330，這裡改成 3.2 那份的每一列
現在都還在（3.2 的文件是當時的樣子，之後加的鍵寫在新的介紹）。
"""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "packaging"))

import qt_preview  # noqa: E402
import updater  # noqa: E402
from subtitle import editorguide, gamelaugh, qtguide  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fp:
        return fp.read()


# ----- 1 -----
version = updater.APP_VERSION
_vm = re.fullmatch(r"3\.(\d+)\.\d+", version)
check("APP_VERSION 是 3.x、3.2.0 以上", _vm is not None and int(_vm.group(1)) >= 2, version)
check("正式版那一套照舊", qtguide.is_formal(version))
check("zip 名稱跟著版本", qt_preview.zip_name(version, "win64") == f"SRT-Subtitle-Generator-Qt-v{version}-win64.zip")

# ----- 2 -----
changelog = read("CHANGELOG.md")
m = re.search(r"^## v3\.2\.0.*?$(.*?)(?=^## |\Z)", changelog, re.M | re.S)
notes = m.group(1).strip() if m else ""
check("CHANGELOG 有這一版的段落", bool(notes))
check("notes 連到 WHATS_NEW_3.2.md（完整網址）",
      "https://github.com/yee645/SRT-Subtitle-Generator/blob/main/docs/WHATS_NEW_3.2.md" in notes)
check("notes 沒有相對連結（Release 頁面上會壞）", not re.search(r"\]\((?!https?://)", notes))
check("notes 講一鍵完成輸出照時間軸", "一鍵完成輸出" in notes and "時間軸" in notes)
check("notes 講 AI 助手預設關著", "AI 助手（預設關著）" in notes)
check("notes 講遊戲錄影只有 Windows", "遊戲錄影（只有 Windows）" in notes)
check("notes 講 Ctrl+S 改存專案", "Ctrl+S 改成存專案" in notes and "Ctrl+Alt+S" in notes)
unverified = notes.split("還沒在 Windows 實機上試過")[1].split("\n- ")[0] if "還沒在 Windows 實機上試過" in notes else ""
for item in ("打開資料夾", "EDL", "Premiere", "Resolve", "長片"):
    check(f"notes 寫明還沒在 Windows 實機試過：{item}", item in unverified, item)
check("notes 講會送出去什麼", "會送出去的" in notes)

# ----- 3 -----
doc = read("docs", "WHATS_NEW_3.2.md")
src = "\n".join(open(p, encoding="utf-8").read() for d in ("gui_qt", "gui", "subtitle")
                for p in glob.glob(os.path.join(ROOT, d, "*.py")))
names = sorted(set(re.findall(r"〔([^〔〕]+)〕", doc)))
check("介紹裡有寫按鈕名稱", len(names) >= 30, str(len(names)))
for name in names:
    check(f"介紹寫的〔{name}〕在程式裡有", name in src, name)

table = doc.split("### 快捷鍵")[1].split("\n## ")[0] if "### 快捷鍵" in doc else ""
rows = re.findall(r"^\| ([^|]+?) \| ([^|]+?) \|$", table, re.M)
rows = [(k, w) for k, w in rows if k not in ("按鍵", "---")]
check("快捷鍵表每一列現在都還在剪輯器版面介紹裡（按鍵、動作一樣）",
      len(rows) >= 14 and all(r in list(editorguide.KEYS) for r in rows), f"{rows}")

editor_src = read("gui_qt", "editor.py")
rail = re.search(r"^RAIL = \((.*?)^\)", editor_src, re.M | re.S)
rail_names = re.findall(r'\("\w+", "\w+", "([^"]+)"', rail.group(1)) if rail else []
layout = doc.split("## 版面多了什麼")[1].split("\n## ")[0] if "## 版面多了什麼" in doc else ""
listed = re.findall(r"\*\*([^*]+)\*\*", layout.split("。")[0])
check("左邊圖示列幾區、順序跟 editor.RAIL 一致", listed == rail_names and len(rail_names) == 6,
      f"{listed} != {rail_names}")

limits = doc.split("## 已知的限制")[1] if "## 已知的限制" in doc else ""
for item in ("打開資料夾", "EDL", "Premiere", "Resolve", "長片", "遊戲錄影"):
    check(f"已知限制寫明還沒在 Windows 實機試過：{item}", item in limits.split("另外：")[0], item)
if not gamelaugh.MODEL.get("url"):
    check("笑聲模型網址還沒填：介紹寫這一版還不能用",
          "〔有人笑就自動存（笑聲辨識）〕這一版還不能用" in limits)
workflows = read(".github", "workflows", "release.yml") + read(".github", "workflows", "qt-preview.yml")
if "pyaudiowpatch" not in workflows.lower():
    check("打包沒帶 PyAudioWPatch：介紹寫打包版不能勾", "〔錄電腦播出的聲音〕在打包版不能勾" in limits)
check("講了會送出去什麼", "**會送出去的**" in doc)
check("沒有點擊數表（不會被拿去跟 2.x 速覽比）", not re.search(r"\|\s*點擊\s*\|", doc))
check("zip 檔名格式跟打包流程一樣", qt_preview.zip_name("3.2.0", "win64").replace("v3.2.0", "v<版本>") in doc)
check("指回 3.1、3.0 的介紹", "WHATS_NEW_3.1.md" in doc and "WHATS_NEW_3.0.md" in doc)

# ----- 4 -----
readme = read("README.md")
check("README：3.2 一節連到介紹", "見 **[3.2 新功能介紹](docs/WHATS_NEW_3.2.md)**" in readme)
check("README：3.2 一節排在 3.1 前面", "## 3.2：" in readme and readme.index("## 3.2：") < readme.index("## 3.1："))
check("README：介紹清單把 3.2 排在 3.1 前面", "(docs/WHATS_NEW_3.2.md)**" in readme
      and readme.index("[3.2 新功能介紹（") < readme.index("[3.1 新功能介紹（"))
guide = read("docs", "USER_GUIDE.md")
check("使用說明有 3.2 一節、排在 3.1 前面", "### 3.2 " in guide and "WHATS_NEW_3.2.md" in guide
      and guide.index("### 3.2 ") < guide.index("### 3.1 "))
check("一般版速覽提到 v3.2、指向 WHATS_NEW_3.2.md",
      "v3.2" in read("gui", "whatsnew_dialog.py") and "WHATS_NEW_3.2.md" in read("gui", "whatsnew_dialog.py"))

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("v3.2.0 發版與文件測試全數通過。")

# -*- coding: utf-8 -*-
"""
v3.3.0（E-18～E-21 發版）：發版與文件講的東西對得上程式。

1. APP_VERSION 是 3.3 系列（正式版那一套照舊）；打包的 zip 名稱跟著版本。
2. CHANGELOG 的 v3.3.0（Release notes 抽這一段）排在最前面：連到 WHATS_NEW_3.3.md（完整網址）、沒有相對連結、
   講用途、靜音偵測、術語表、Ctrl+G，**寫明還沒在 Windows 實機上試過的項目**（3.3 新的與 3.2 留下的），
   以及會送出去什麼（術語表跟字幕一起送）。
3. docs/WHATS_NEW_3.3.md：寫在〔〕裡的每一個按鈕名稱、「」裡寫的用途與選單名稱，在程式裡都找得到同一串字；
   快捷鍵表逐列跟剪輯器版面介紹（editorguide.KEYS）一致；笑聲模型網址還沒填、打包沒帶 PyAudioWPatch 時要照實寫；
   講了會送出去什麼；沒有點擊數表。
4. README、使用說明指向 WHATS_NEW_3.3.md，3.3 排在 3.2 前面；一般版速覽提到 v3.3。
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
from subtitle import cutmarks, editorguide, exportpurpose, gamelaugh, qtguide  # noqa: E402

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
check("APP_VERSION 是 3.3 系列", re.fullmatch(r"3\.3\.\d+", version) is not None, version)
check("正式版那一套照舊", qtguide.is_formal(version))
check("zip 名稱跟著版本", qt_preview.zip_name(version, "win64") == f"SRT-Subtitle-Generator-Qt-v{version}-win64.zip")

# ----- 2 -----
changelog = read("CHANGELOG.md")
first = re.search(r"^## (v[\d.]+)", changelog, re.M)
check("CHANGELOG 最前面一段就是這一版", first is not None and first.group(1) == f"v{version}",
      first.group(1) if first else "")
m = re.search(rf"^## v{re.escape(version)}.*?$(.*?)(?=^## |\Z)", changelog, re.M | re.S)
notes = m.group(1).strip() if m else ""
check("CHANGELOG 有這一版的段落", bool(notes))
check("notes 連到 WHATS_NEW_3.3.md（完整網址）",
      "https://github.com/yee645/SRT-Subtitle-Generator/blob/main/docs/WHATS_NEW_3.3.md" in notes)
check("notes 沒有相對連結（Release 頁面上會壞）", not re.search(r"\]\((?!https?://)", notes))
for word in ("用途", "靜音偵測", "術語表（固定譯法）", "Ctrl+G", "轉寫與金鑰"):
    check(f"notes 講到「{word}」", word in notes, word)
unverified = notes.split("還沒在 Windows 實機上試過")[1].split("\n- ")[0] if "還沒在 Windows 實機上試過" in notes else ""
for item in ("靜音偵測", "125%", "打開資料夾", "EDL", "Premiere", "Resolve", "長片", "遊戲錄影"):
    check(f"notes 寫明還沒在 Windows 實機試過：{item}", item in unverified, item)
check("notes 講會送出去什麼（術語表跟字幕一起送）", "會送出去的" in notes and "術語表" in notes.split("會送出去的")[1])

# ----- 3 -----
doc = read("docs", "WHATS_NEW_3.3.md")
src = "\n".join(open(p, encoding="utf-8").read() for d in ("gui_qt", "gui", "subtitle")
                for p in glob.glob(os.path.join(ROOT, d, "*.py")))
names = sorted(set(re.findall(r"〔([^〔〕]+)〕", doc)))
check("介紹裡有寫按鈕名稱", len(names) >= 12, str(len(names)))
for name in names:
    check(f"介紹寫的〔{name}〕在程式裡有", name in src, name)
for label in ("用途", "靜音偵測", "術語表（固定譯法）", "自訂"):
    check(f"介紹寫的「{label}」在程式裡有", f"「{label}」" in doc and label in src, label)
check("剪點種類的名稱跟程式一樣（靜音偵測）", cutmarks.SOURCE_LABELS[cutmarks.SILENCE] == "靜音偵測")
purposes = doc.split("**匯出照用途設好**")[1].split("\n- ")[0] if "**匯出照用途設好**" in doc else ""
for _key, label in exportpurpose.choices()[:-1]:
    short = label.split("（")[0]
    check(f"介紹列出用途「{short}」", short in purposes, label)

table = doc.split("### 快捷鍵")[1].split("\n## ")[0] if "### 快捷鍵" in doc else ""
rows = re.findall(r"^\| ([^|]+?) \| ([^|]+?) \|$", table, re.M)
rows = [(k, w) for k, w in rows if k not in ("按鍵", "---")]
check("快捷鍵表逐列跟剪輯器版面介紹一致（順序、按鍵、動作）", rows == list(editorguide.KEYS),
      f"{rows} != {editorguide.KEYS}")

limits = doc.split("## 已知的限制")[1] if "## 已知的限制" in doc else ""
for item in ("靜音偵測", "125%", "打開資料夾", "EDL", "Premiere", "Resolve", "長片", "遊戲錄影"):
    check(f"已知限制寫明還沒在 Windows 實機試過：{item}", item in limits.split("另外")[0], item)
if not gamelaugh.MODEL.get("url"):
    check("笑聲模型網址還沒填：介紹寫還不能用", "〔有人笑就自動存（笑聲辨識）〕還不能用" in limits)
workflows = read(".github", "workflows", "release.yml") + read(".github", "workflows", "qt-preview.yml")
if "pyaudiowpatch" not in workflows.lower():
    check("打包沒帶 PyAudioWPatch：介紹寫打包版不能勾", "〔錄電腦播出的聲音〕在打包版不能勾" in limits)
check("講了會送出去什麼（術語表）", "**會送出去的**" in doc and "術語表" in doc.split("**會送出去的**")[1])
check("沒有點擊數表（不會被拿去跟 2.x 速覽比）", not re.search(r"\|\s*點擊\s*\|", doc))
check("zip 檔名格式跟打包流程一樣", qt_preview.zip_name("3.3.0", "win64").replace("v3.3.0", "v<版本>") in doc)
check("指回 3.2、3.1、3.0 的介紹", all(f"WHATS_NEW_{v}.md" in doc for v in ("3.2", "3.1", "3.0")))

# ----- 4 -----
readme = read("README.md")
check("README：3.3 一節連到介紹", "見 **[3.3 新功能介紹](docs/WHATS_NEW_3.3.md)**" in readme)
check("README：3.3 一節排在 3.2 前面", "## 3.3：" in readme and readme.index("## 3.3：") < readme.index("## 3.2："))
check("README：介紹清單把 3.3 排在 3.2 前面", "[3.3 新功能介紹（" in readme
      and readme.index("[3.3 新功能介紹（") < readme.index("[3.2 新功能介紹（"))
guide = read("docs", "USER_GUIDE.md")
check("使用說明有 3.3 一節、排在 3.2 前面", "### 3.3 " in guide and "WHATS_NEW_3.3.md" in guide
      and guide.index("### 3.3 ") < guide.index("### 3.2 "))
try:
    import gui.whatsnew_dialog as wd
except ImportError as exc:  # 沒有 tkinter
    print(f"SKIP 一般版速覽（{exc}）")
else:
    title, detail = wd.NEW_FEATURES[0]
    check("一般版速覽第一條講 v3.3、指向 WHATS_NEW_3.3.md", "v3.3" in title and "WHATS_NEW_3.3.md" in detail, title)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("v3.3.0 發版與文件測試全數通過。")

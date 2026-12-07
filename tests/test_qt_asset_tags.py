# -*- coding: utf-8 -*-
"""
剪輯器 E-13a1b：全域素材的標籤、分類、星號，與專案素材〔加到全域〕（gui_qt/media_bin.py）。

規則（增刪標籤、改分類、星號、標籤用量）在 test_assetlib.py；這裡驗介面：

1. 〔標籤…〕只在全域分頁出現；沒選不能按。
2. 〔標籤…〕對話框：選的素材都有的標籤打勾、部分有的半勾、其他的不勾；勾掉＝拿掉、勾上＝加上、半勾＝不動；
   打新標籤、打新分類（自己加的分類進分類下拉）。取消不動。改了存進索引。
3. 右鍵選單：全域是加星號／拿掉星號、標籤與分類…、從全域素材庫刪掉…；星號的名字前面有 ★、排最前面、存進索引。
   右鍵點到沒選的素材先改選它。
4. 常用標籤：格子上面列最常用的標籤，點一下加進搜尋框、只看有那個標籤的；搜尋框已經有的不列；專案分頁不列。
5. 專案素材右鍵〔加到全域素材庫〕：複製一份進去（專案這邊不動），講一聲；已經有的講略過。
"""
import copy
import json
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過素材標籤介面（規則在 test_assetlib.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import media_bin as mb  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import assetlib  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    lib = os.path.join(tmp, "lib")
    mb.LIBRARY_ROOT = lib

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def run(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    src = os.path.join(tmp, "配樂")
    os.makedirs(src)
    piano = os.path.join(src, "piano calm.m4a")
    guitar = os.path.join(src, "guitar calm.m4a")
    logo = os.path.join(tmp, "logo.png")
    run("-f", "lavfi", "-i", "sine=frequency=220", "-t", "12", "-c:a", "aac", piano)
    run("-f", "lavfi", "-i", "sine=frequency=330", "-t", "13", "-c:a", "aac", guitar)
    run("-f", "lavfi", "-i", "testsrc2=size=160x90", "-frames:v", "1", logo)

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "dark"
    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    bin_ = win.media_bin
    win.show_section("media")
    wait(30)

    def names():
        return [bin_.list.item(i).text().split("\n")[0] for i in range(bin_.list.count())]

    def select(*names_):
        bin_.list.clearSelection()
        for i in range(bin_.list.count()):
            if bin_.list.item(i).text().split("\n")[0].lstrip(mb.STAR) in names_:
                bin_.list.item(i).setSelected(True)

    def disk():
        with open(os.path.join(lib, assetlib.INDEX_NAME), encoding="utf-8") as fp:
            return {i["name"]: i for i in json.load(fp)["items"]}

    def links():
        return bin_.tags_label.text().replace(mb.WORD_JOINER, "")

    def menu_texts(menu):
        return [a.text() for a in menu.actions() if not a.isSeparator()]

    def trigger(menu, text):
        for action in menu.actions():
            if action.text() == text:
                action.trigger()
                return True
        return False

    # ----- 1 -----
    bin_.add_files([logo])
    check("專案分頁沒有〔標籤…〕", not bin_.tag_btn.isVisible())
    bin_.set_scope("global")
    bin_.import_to_library([piano, guitar])
    wait(30)
    check("全域分頁有〔標籤…〕", bin_.tag_btn.isVisible())
    check("沒選：〔標籤…〕不能按", not bin_.tag_btn.isEnabled())
    select("piano calm", "guitar calm")
    check("選了能按", bin_.tag_btn.isEnabled())

    # ----- 2 -----
    seen = []

    def build_only(count, every, some):
        known = [t for t, _n in assetlib.tag_counts(bin_.library)]
        dlg = mb.TagDialog(count, every, some, known, assetlib.categories_in(bin_.library), bin_)
        seen.append(dlg)
        return None

    bin_._ask_tags = build_only
    before = json.dumps(disk(), sort_keys=True)
    check("取消：不動", bin_.edit_selected_tags() == 0 and json.dumps(disk(), sort_keys=True) == before)
    dlg = seen[-1]
    states = {dlg.tag_list.item(i).text(): dlg.tag_list.item(i).checkState() for i in range(dlg.tag_list.count())}
    check("都有的打勾、部分有的半勾", states.get("calm") == Qt.Checked and states.get("配樂") == Qt.Checked
          and states.get("piano") == Qt.PartiallyChecked and states.get("guitar") == Qt.PartiallyChecked, str(states))
    check("分類下拉第一個是不改、可以自己打", dlg.category_box.itemText(0) == mb.KEEP_CATEGORY
          and dlg.category_box.isEditable())
    # 勾掉 calm、piano 勾上、guitar 半勾不動、打新標籤、新分類
    for i in range(dlg.tag_list.count()):
        item = dlg.tag_list.item(i)
        if item.text() == "calm":
            item.setCheckState(Qt.Unchecked)
        elif item.text() == "piano":
            item.setCheckState(Qt.Checked)
    dlg.new_box.setText("放鬆, Lofi")
    dlg.category_box.setEditText("睡前")
    add, remove, category = dlg.values()
    check("對話框的結果：加、拿掉、分類", sorted(add) == sorted(["piano", "放鬆", "Lofi"]) and remove == ["calm"]
          and category == "睡前", f"{add} {remove} {category}")
    dlg.category_box.setCurrentIndex(0)
    check("分類選〔不改〕＝None", dlg.values()[2] is None)
    dlg.category_box.setCurrentIndex(dlg.category_box.findData("sfx"))
    check("選內建分類回傳名稱（核心換回代號）", assetlib.category_code(dlg.values()[2]) == "sfx")

    bin_._ask_tags = lambda count, every, some: (add, remove, category)
    select("piano calm", "guitar calm")
    check("套用：改到兩個", bin_.edit_selected_tags() == 2)
    idx = disk()
    check("存進索引：加的加、拿掉的拿掉、半勾的不動",
          "calm" not in idx["piano calm"]["tags"] and "piano" in idx["guitar calm"]["tags"]
          and "放鬆" in idx["guitar calm"]["tags"] and "guitar" in idx["guitar calm"]["tags"]
          and "guitar" not in idx["piano calm"]["tags"], str(idx["guitar calm"]["tags"]))
    check("自己加的分類存進去、進分類下拉", idx["piano calm"]["category"] == "睡前"
          and bin_.category_box.findData("睡前") > 0)
    bin_.category_box.setCurrentIndex(bin_.category_box.findData("睡前"))
    check("用自己加的分類篩", sorted(names()) == ["guitar calm", "piano calm"], str(names()))
    bin_.category_box.setCurrentIndex(0)
    check("講一聲", "改了 2 個" in bin_.empty_label.text(), bin_.empty_label.text())

    # ----- 3 -----
    menus = []
    bin_._exec_menu = lambda menu, pos: menus.append(menu)
    select("piano calm")
    rect = bin_.list.visualItemRect(bin_.list.selectedItems()[0])
    other = [bin_.list.item(i) for i in range(bin_.list.count()) if not bin_.list.item(i).isSelected()][0]
    bin_._show_item_menu(bin_.list.visualItemRect(other).center())
    check("右鍵點沒選的：改選它", [i.text().split("\n")[0] for i in bin_.list.selectedItems()] == [other.text().split("\n")[0]])
    select("piano calm")
    bin_._show_item_menu(rect.center())
    menu = menus[-1]
    check("全域右鍵選單", menu_texts(menu) == ["加星號", "標籤與分類…", "從全域素材庫刪掉…"], str(menu_texts(menu)))
    check("加星號", trigger(menu, "加星號") and disk()["piano calm"]["star"] is True)
    check("名字前面有星號、排最前面", names()[0] == mb.STAR + "piano calm", str(names()))
    select("piano calm")
    check("有星號的：選單寫拿掉星號", menu_texts(bin_.item_menu())[0] == "拿掉星號")
    select("piano calm", "guitar calm")
    check("選兩個（一個有星號）：都加上", bin_.set_selected_star() == 2
          and all(disk()[n]["star"] for n in ("piano calm", "guitar calm")))
    check("都有星號：再按都拿掉", bin_.set_selected_star() == 2
          and not any(disk()[n]["star"] for n in ("piano calm", "guitar calm")))
    check("沒選：沒有選單", (bin_.list.clearSelection() or bin_.item_menu()) is None)

    # ----- 4 -----
    check("常用標籤列出來", bin_.tags_label.isVisible() and "#calm" not in links()
          and "#睡前" not in links() and "#配樂" in links(), links())
    text = links()
    check("用得多的在前", text.index("#配樂") < text.index("#guitar"), text)
    check("一個標籤不折行（字中間放連接字元）", f"#{mb.WORD_JOINER}配{mb.WORD_JOINER}樂" in bin_.tags_label.text())
    bin_.tags_label.linkActivated.emit("guitar")
    check("點標籤：加進搜尋框、只看有的", bin_.search_box.text() == "guitar" and names() == ["guitar calm"], str(names()))
    check("搜尋框有的不再列", "#guitar<" not in links() and "#guitar\"" not in links()
          and ">#guitar</a>" not in links(), links())
    check("再點一次不重複", bin_.filter_tag("Guitar") == "guitar")
    bin_.filter_tag("放鬆")
    check("點第二個：兩個都要有", bin_.search_box.text() == "guitar 放鬆" and names() == ["guitar calm"])
    bin_.search_box.setText("")
    check("標籤裡的特殊字元不會壞掉", bin_.apply_tags([bin_.library[0]["id"]], add=["<b>&"]) == 1
          and "#&lt;b&gt;&amp;</a>" in links(), links())

    # ----- 5 -----
    bin_.set_scope("project")
    check("專案分頁不列常用標籤", not bin_.tags_label.isVisible())
    select("logo.png")
    menu = bin_.item_menu()
    check("專案右鍵選單", menu_texts(menu) == ["加到全域素材庫", "從素材庫拿掉"], str(menu_texts(menu)))
    count = len(bin_.library)
    check("加到全域：複製一份進去", trigger(menu, "加到全域素材庫") and len(bin_.library) == count + 1
          and "logo" in disk() and os.path.isfile(assetlib.path_of(lib, disk()["logo"])))
    check("專案這邊不動、講一聲", [e["path"] for e in bin_.entries] == [logo] and bin_.scope == "project"
          and "複製了 1 個" in bin_.empty_label.text() and bin_.empty_label.isVisible(), bin_.empty_label.text())
    select("logo.png")
    added, skipped = bin_.add_selected_to_global()
    check("已經有：講略過", not added and len(skipped) == 1 and "已經有" in bin_.empty_label.text())
    bin_.set_scope("global")
    check("全域裡看得到", "logo" in names(), str(names()))
    copy_path = [assetlib.path_of(lib, i) for i in bin_.library if i["name"] == "guitar calm"][0]
    bin_.set_scope("project")
    bin_.note_used([copy_path])
    check("專案裡有全域的複本（有標籤）也不列常用標籤", copy_path in [e["path"] for e in bin_.entries]
          and bin_.list.count() == 2 and not bin_.tags_label.isVisible())
    bin_.set_scope("global")

    win.toggle_theme()
    wait(30)
    check("換主題不出錯、常用標籤還在", bin_.tags_label.isVisible())
    win.toggle_theme()
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("素材標籤與星號（E-13a1b）測試全數通過。")

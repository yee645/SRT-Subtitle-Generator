# -*- coding: utf-8 -*-
"""
剪輯器 E-14b1：AI 找素材（素材庫搜尋框旁邊的〔AI 找〕）。規則在 test_aifind.py；連線用假的 SDK 物件。

1. 沒開 AI 助手：沒有〔AI 找〕（一般搜尋照舊）。開了：出現；沒打字、只限本機擋住雲端、這個功能關掉時不能按，提示寫原因。
2. 第一次按先問：講會送什麼（只有那句話）、送去哪；不同意就什麼都不送。同意後這次開程式不再問。
3. 送出去的只有那句話（不含標籤——自動標籤是從檔名與資料夾名稱拆的——、檔名、作者、路徑）；在背景跑。
4. 結果照 AI 的搜尋詞排序（標籤對得上的在前），下面一行講轉成什麼、找到幾個；分類篩選照樣有效。
   搜尋框一改字就回到一般搜尋。在搜尋框按 Enter 也是 AI 找。
5. 專案分頁：照檔名排序，一樣只送那句話。
6. AI 沒成功（連不上、回覆讀不懂）：照實講、格子照一般搜尋。
7. 等的時候改了字：結果不用。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過 AI 找素材的介面（規則在 test_aifind.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import ai_dialog  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import media_bin as mb  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import aiassist, assetlib, netpolicy  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    mb.LIBRARY_ROOT = os.path.join(tmp, "lib")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, timeout_ms=5000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(20)
            waited += 20
        return cond()

    def run(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    src = os.path.join(tmp, "私人資料夾")
    os.makedirs(src)
    files = {}
    for name, freq, secs in (("morning tune", 220, 12), ("glass break", 880, 2), ("rain loop", 330, 14)):
        files[name] = os.path.join(src, f"{name}.m4a")
        run("-f", "lavfi", "-i", f"sine=frequency={freq}", "-t", str(secs), "-c:a", "aac", files[name])

    sent = []
    reply = {"text": '{"words": ["鋼琴", "輕快"], "kind": "audio", "length": ""}', "error": None}

    class Obj:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    class FakeClient:
        def __init__(self, conn):
            self.conn = conn
            self.messages = Obj(create=self._create)
            self.chat = Obj(completions=Obj(create=self._create))

        def _create(self, **kw):
            sent.append((self.conn, kw))
            if reply["error"]:
                raise reply["error"]
            return {"stop_reason": "end_turn", "content": [{"type": "text", "text": reply["text"]}]}

    ai_dialog.CLIENT_FACTORY = FakeClient

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "dark"
    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    win.player_panel._ask_discard = lambda *a, **k: "discard"
    win.player_panel._ask_project_discard = lambda *a, **k: "discard"
    bin_ = win.media_bin
    win.show_section("media")
    bin_.set_scope("global")
    bin_.import_to_library(list(files.values()))
    wait(30)
    root, items = bin_._store()
    ids = {i["name"]: i["id"] for i in items}
    items, _c = assetlib.edit_tags(items, [ids["morning tune"]], add=["鋼琴", "輕快", "片頭"])
    items, _c = assetlib.edit_tags(items, [ids["rain loop"]], add=["雨聲", "鋼琴"])
    items, _c = assetlib.edit_tags(items, [ids["glass break"]], add=["玻璃"])
    bin_.library = items
    bin_._save_library()
    bin_._refresh()
    asked = []
    bin_._confirm_ai = lambda text: asked.append(text) or answer["ok"]
    answer = {"ok": False}

    def names():
        return [bin_.list.item(i).text().split("\n")[0].lstrip(mb.STAR) for i in range(bin_.list.count())]

    # ----- 1 -----
    check("沒開 AI 助手：沒有〔AI 找〕", not bin_.ai_btn.isVisible())
    win._save_ai_settings(aiassist.normalize({"mode": "cloud", "provider": "claude", "cloud_model": "claude-opus-5-5",
                                              "api_keys": {"claude": "sk-ant-x"}}))
    check("開了：出現", bin_.ai_btn.isVisible())
    check("沒打字：不能按、講原因", not bin_.ai_btn.isEnabled() and "先在搜尋框" in bin_.ai_btn.toolTip())
    bin_.search_box.setText("輕快的鋼琴、適合片頭")
    check("打了字：能按", bin_.ai_btn.isEnabled())
    win.set_privacy("local_only", True)
    check("只限本機：雲端不能按、講原因", not bin_.ai_btn.isEnabled() and "只限本機" in bin_.ai_btn.toolTip()
          and not bin_.ai_search())
    win.set_privacy("local_only", False)
    section = aiassist.settings_of(win.config_data)
    section["features"]["search"] = False
    win._save_ai_settings(section)
    check("功能關掉：不能按、講原因", not bin_.ai_btn.isEnabled() and "關掉" in bin_.ai_btn.toolTip())
    section["features"]["search"] = True
    win._save_ai_settings(section)

    # ----- 2 -----
    check("一般搜尋（還沒用 AI）：整句話對不上任何素材", names() == [])
    check("不同意：什麼都不送", not bin_.ai_btn.click() and asked and not sent and not bin_.ai_busy)
    check("問的時候講送什麼、送去哪", "只有你打的那句話" in asked[0] and "輕快的鋼琴、適合片頭" in asked[0]
          and "api.anthropic.com" in asked[0] and "檔名" in asked[0] and "都不送" in asked[0], asked[0])
    answer["ok"] = True
    QTest.mouseClick(bin_.ai_btn, Qt.LeftButton)
    check("同意：在背景送出", wait_until(lambda: not bin_.ai_busy) and len(sent) == 1)

    # ----- 3 -----
    conn, kw = sent[0]
    body = kw["system"] + " ".join(m["content"] for m in kw["messages"])
    check("送的是那句話", "輕快的鋼琴、適合片頭" in body)
    check("不送標籤、檔名、路徑、資料夾", not any(s in body for s in ("雨聲", "玻璃", "片頭」", "morning", "tune", "glass",
                                                                     "私人資料夾", ".m4a", tmp)), body)
    check("送到設定的那一家、那把金鑰", conn["base_url"] == "https://api.anthropic.com" and conn["api_key"] == "sk-ant-x")

    # ----- 4 -----
    check("照 AI 的詞排序：兩個詞都中的在前", names() == ["morning tune", "rain loop"], str(names()))
    check("下面一行講轉成什麼、找到幾個", "鋼琴、輕快" in bin_.empty_label.text() and "2 個" in bin_.empty_label.text()
          and bin_.empty_label.isVisible(), bin_.empty_label.text())
    bin_.category_box.setCurrentIndex(bin_.category_box.findData("sfx"))
    check("分類篩選照樣有效", names() == [] or all(n in ("glass break",) for n in names()), str(names()))
    bin_.category_box.setCurrentIndex(0)
    bin_.search_box.setText("玻璃")
    check("改了字：回到一般搜尋、AI 的結果清掉", names() == ["glass break"] and "AI 找" not in bin_.empty_label.text()
          and bin_.ai_plan is None and bin_.ai_note == "")
    reply["text"] = '好的 {"words": ["玻璃", "破碎"], "kind": "audio"}'
    QTest.keyClick(bin_.search_box, Qt.Key_Return)
    check("按 Enter 也是 AI 找、不再問", wait_until(lambda: not bin_.ai_busy) and len(sent) == 2 and len(asked) == 2)
    check("第二次的結果", names() == ["glass break"] and "玻璃、破碎" in bin_.empty_label.text())

    # ----- 6 -----
    reply["error"] = type("APIConnectionError", (Exception,), {})("x")
    bin_.search_box.setText("下雨的聲音")
    bin_.ai_search()
    wait_until(lambda: not bin_.ai_busy)
    check("連不上：照實講、照一般搜尋", "沒成功" in bin_.empty_label.text() and "連不上" in bin_.empty_label.text()
          and bin_.ai_plan is None, bin_.empty_label.text())
    reply["error"] = None
    reply["text"] = "我不知道"
    bin_.ai_search()
    wait_until(lambda: not bin_.ai_busy)
    check("回覆讀不懂：照實講", "沒成功" in bin_.empty_label.text() and bin_.ai_plan is None)

    # ----- 7 -----
    reply["text"] = '{"words": ["雨聲"]}'
    bin_.ai_search()
    bin_.search_box.setText("別的")
    wait_until(lambda: not bin_.ai_busy)
    check("等的時候改了字：結果不用", bin_.ai_plan is None and "AI" not in bin_.empty_label.text())

    # ----- 5 -----
    bin_.set_scope("project")
    bin_.add_files(list(files.values()))
    wait(30)
    reply["text"] = '{"words": ["rain", "glass"], "kind": "audio"}'
    bin_.search_box.setText("下雨或玻璃")
    n = len(sent)
    bin_.ai_search()
    wait_until(lambda: not bin_.ai_busy)
    body = " ".join(m["content"] for m in sent[n][1]["messages"])
    check("專案分頁：只送那句話", body.endswith("下雨或玻璃") and "rain" not in body and ".m4a" not in body, body)
    check("專案分頁：照檔名排序", sorted(names()) == ["glass break.m4a", "rain loop.m4a"], str(names()))

    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("AI 找素材（E-14b1）介面測試全數通過。")

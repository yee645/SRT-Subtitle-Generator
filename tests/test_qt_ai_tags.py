# -*- coding: utf-8 -*-
"""
剪輯器 E-14b2：AI 建議標籤（全域素材右鍵〔AI 建議標籤…〕）。規則在 test_aitags.py；連線用假的 SDK 物件。

1. 沒開 AI 助手：右鍵沒有這一項。開了：有；這個功能關掉或只限本機擋住時灰掉、提示寫原因。
2. 第一次先問（講送什麼、送去哪），不同意什麼都不送；同意後這次開程式不再問（跟 AI 找素材分開問）。
3. 送出去的只有名稱、種類、長度：不含路徑、資料夾、作者、現有標籤。
4. 建議列在勾選視窗（已經有的不列、預設勾著）；取消勾的不加；按〔取消〕什麼都不加。加了會存進索引。
5. 建議的都已經有了：講一聲、不開視窗。AI 沒成功：照實講、什麼都不改。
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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg：略過 AI 建議標籤的介面（規則在 test_aitags.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import ai_dialog  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import media_bin as mb  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import aiassist, assetlib  # noqa: E402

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

    def wait_until(cond, timeout_ms=5000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(20)
            waited += 20
        return cond()

    src = os.path.join(tmp, "私人資料夾")
    os.makedirs(src)
    files = []
    for name, freq, secs in (("morning tune", 220, 12), ("glass break", 880, 2)):
        files.append(os.path.join(src, f"{name}.m4a"))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}", "-t", str(secs),
                        "-c:a", "aac", files[-1]], check=True)

    sent = []
    reply = {"text": '{"1": ["鋼琴", "輕快", "片頭"], "2": ["玻璃", "破碎", "音效"]}', "error": None}

    class Obj:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    class FakeClient:
        def __init__(self, conn):
            self.conn = conn
            self.messages = Obj(create=self._create)

        def _create(self, **kw):
            sent.append(kw)
            if reply["error"]:
                raise reply["error"]
            return {"stop_reason": "end_turn", "content": [{"type": "text", "text": reply["text"]}]}

    ai_dialog.CLIENT_FACTORY = FakeClient

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "dark"
    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(cfg)
    win.show()
    wait(100)
    win.player_panel._ask_discard = lambda *a, **k: "discard"
    win.player_panel._ask_project_discard = lambda *a, **k: "discard"
    bin_ = win.media_bin
    win.show_section("media")
    bin_.set_scope("global")
    bin_.import_to_library(files)
    wait(30)
    ids = {i["name"]: i["id"] for i in bin_.library}
    items, _c = assetlib.edit_tags(bin_.library, [ids["glass break"]], add=["玻璃"])
    bin_.library = items
    bin_._save_library()
    bin_._refresh()
    asked, answer = [], {"ok": False}
    bin_._confirm_ai = lambda text: asked.append(text) or answer["ok"]
    picks = {"do": None}
    shown = []

    def exec_picks(dialog):
        shown.append(dialog)
        return picks["do"](dialog) if picks["do"] else False

    bin_._exec_tag_picks = exec_picks

    def select_all():
        bin_.list.selectAll()

    def menu_action():
        menu = bin_.item_menu()
        return next((a for a in menu.actions() if a.text() == "AI 建議標籤…"), None) if menu else None

    def disk_tags(name):
        with open(os.path.join(lib, assetlib.INDEX_NAME), encoding="utf-8") as fp:
            return next(i["tags"] for i in json.load(fp)["items"] if i["name"] == name)

    # ----- 1 -----
    select_all()
    check("沒開 AI 助手：右鍵沒有這一項", menu_action() is None)
    win._save_ai_settings(aiassist.normalize({"mode": "cloud", "provider": "claude", "cloud_model": "claude-opus-5-5",
                                              "api_keys": {"claude": "sk-ant-x"}}))
    select_all()
    check("開了：有、能按", menu_action() is not None and menu_action().isEnabled())
    section = aiassist.settings_of(win.config_data)
    section["features"]["tags"] = False
    win._save_ai_settings(section)
    check("功能關掉：灰掉、講原因", not menu_action().isEnabled() and "關掉" in menu_action().toolTip())
    check("功能關掉：直接叫也不送", not bin_.ai_suggest_tags() and not sent and "關掉" in bin_.empty_label.text())
    section["features"]["tags"] = True
    win._save_ai_settings(section)
    win.set_privacy("local_only", True)
    check("只限本機：灰掉、講原因", not menu_action().isEnabled() and "只限本機" in menu_action().toolTip())
    win.set_privacy("local_only", False)

    # ----- 2 -----
    select_all()
    check("不同意：什麼都不送", not bin_.ai_suggest_tags() and asked and not sent)
    check("問的時候講送什麼、送去哪", "2 個素材的名稱" in asked[0] and "api.anthropic.com" in asked[0]
          and "勾了才加" in asked[0], asked[0])
    bin_._ai_agreed = True  # AI 找素材答應過，建議標籤還是要另外問
    answer["ok"] = True
    picks["do"] = lambda dialog: False  # 先按〔取消〕
    check("同意：送出", bin_.ai_suggest_tags() and wait_until(lambda: not bin_.ai_busy) and len(sent) == 1
          and len(asked) == 2)

    # ----- 3 -----
    body = sent[0]["system"] + " ".join(m["content"] for m in sent[0]["messages"])
    check("送的是名稱、種類、長度", "morning tune" in body and "glass break" in body and "聲音" in body and "12 秒" in body,
          body)
    check("不送路徑、資料夾、作者、現有標籤", not any(s in body for s in ("私人資料夾", ".m4a", tmp, "玻璃｜", "#")), body)
    check("沒有送現有標籤（玻璃只在提示詞的例子以外不出現）", "玻璃" not in " ".join(m["content"] for m in sent[0]["messages"]))

    # ----- 4 -----
    dialog = shown[-1]
    check("勾選視窗：已經有的不列、預設勾著", {k: [t for t, _b in v] for k, v in dialog.boxes.items()}
          == {ids["morning tune"]: ["鋼琴", "輕快", "片頭"], ids["glass break"]: ["破碎", "音效"]}
          and all(b.isChecked() for v in dialog.boxes.values() for _t, b in v))
    check("按〔取消〕：什麼都不加", "鋼琴" not in disk_tags("morning tune") and "AI" not in bin_.empty_label.text())

    def uncheck_one(dialog):
        dict(dialog.boxes[ids["morning tune"]])["片頭"].setChecked(False)
        return True

    picks["do"] = uncheck_one
    select_all()
    check("再按一次：不再問", bin_.ai_suggest_tags() and wait_until(lambda: not bin_.ai_busy) and len(asked) == 2)
    check("取消勾的不加、勾著的加上、存進索引", disk_tags("morning tune")[-2:] == ["鋼琴", "輕快"]
          and "片頭" not in disk_tags("morning tune") and disk_tags("glass break")[-2:] == ["破碎", "音效"],
          str(disk_tags("morning tune")))
    check("講加了幾個", "加了 4 個" in bin_.empty_label.text(), bin_.empty_label.text())

    # ----- 5 -----
    select_all()
    reply["text"] = '{"1": ["鋼琴"], "2": ["玻璃"]}'
    n = len(shown)
    bin_.ai_suggest_tags()
    wait_until(lambda: not bin_.ai_busy)
    check("全都已經有：不開視窗", len(shown) == n and "已經有了" in bin_.empty_label.text(), bin_.empty_label.text())
    before = copy.deepcopy(bin_.library)
    reply["error"] = type("AuthenticationError", (Exception,), {})("x")
    bin_.ai_suggest_tags()
    wait_until(lambda: not bin_.ai_busy)
    check("沒成功：照實講、什麼都不改", "沒成功" in bin_.empty_label.text() and "金鑰" in bin_.empty_label.text()
          and bin_.library == before, bin_.empty_label.text())

    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("AI 建議標籤（E-14b2）介面測試全數通過。")

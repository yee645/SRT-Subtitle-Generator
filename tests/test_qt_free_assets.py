# -*- coding: utf-8 -*-
"""
剪輯器 E-13a3a：〔找免費素材…〕（gui_qt/free_assets.py、gui_qt/media_bin.py）。不打真網路：FETCH 換成假的。

規則（授權、查詢、下載、出處）在 test_freeassets.py；這裡驗介面：

1. 媒體頁素材庫有〔找免費素材…〕，檔案選單也有；「只限本機」開著時停用、提示寫原因、按了也不開、什麼都沒送。
2. 第一次搜尋先講會送什麼給誰：不同意就什麼都不送；同意了記進設定、下次不再問。
3. 送出去的只有關鍵字與篩選（打的是 api.openverse.org）；網站混進 NC 的照樣不列；說明寫授權與限制。
4. 勾〔也列 NC〕：記進設定、重新搜尋、送出的授權多 by-nc、結果寫明不可商用。
5. 〔下載到全域〕：存進全域素材庫（索引裡有作者、授權、出處；放在「音效」），暫存檔清掉；全域分頁看得到。
6. 〔下載到這個專案〕：存到設定檔旁邊的「線上素材」（專案還沒存），credits.json 記授權，加進專案素材庫。
7. 圖片：縮圖照網站給的縮圖網址讀；試聽：先下載到暫存資料夾再播。
8. 視窗開著時打開「只限本機」：搜尋與下載都停、寫原因，什麼都沒送。
9. 連線失敗寫原因、按鈕回復。
10. E-13a3b：Openverse 不顯示金鑰那排；選 Freesound、Pixabay 才顯示（遮起來、有申請連結）；沒金鑰不送也不問；
    〔存金鑰〕存進設定；Freesound 的金鑰放標頭、不在網址；Pixabay 影片有縮圖、下載到全域放「影片」、授權寫 Pixabay；
    401 寫金鑰可能不對。
"""
import copy
import json
import os
import shutil
import sys
import tempfile
import urllib.parse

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
    print("SKIP 這個環境沒有 PySide6：略過找免費素材的介面（規則在 test_freeassets.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QBuffer, QByteArray, QEventLoop, QIODevice, Qt, QTimer  # noqa: E402
    from PySide6.QtGui import QColor, QImage  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import free_assets as fad  # noqa: E402
    from gui_qt import media_bin as mb  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import assetlib, freeassets  # noqa: E402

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

    def wait_until(cond, timeout_ms=10000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(30)
            waited += 30
        return cond()

    img = QImage(64, 40, QImage.Format_RGB32)
    img.fill(QColor(200, 80, 40))
    buf = QByteArray()
    dev = QBuffer(buf)
    dev.open(QIODevice.WriteOnly)
    img.save(dev, "PNG")
    PNG = bytes(buf)

    def ov(n, license="by", source="freesound"):
        return {"id": f"id{n}", "title": f"Glass {n}", "foreign_landing_url": f"https://freesound.org/s/{n}",
                "url": f"https://cdn.freesound.org/previews/{n}-hq.mp3", "creator": f"user{n}",
                "license": license, "license_version": "4.0", "provider": source, "source": source,
                "filetype": "mp3", "duration": 2500, "tags": [{"name": "glass"}], "thumbnail": None}

    def page(results):
        return json.dumps({"result_count": len(results), "page_count": 1, "results": results}).encode()

    calls = []
    sent_headers = []
    state = {"fail": None}

    def fake_fetch(url, headers):
        calls.append(url)
        sent_headers.append(dict(headers))
        if state["fail"]:
            exc = OSError("連不上")
            exc.code = state["fail"]
            raise exc
        if url.startswith("https://api.openverse.org/v1/audio/"):
            lic = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["license"][0]
            res = [ov(1), ov(2, license="by-nc")]  # 網站混進 NC
            return page(res if "by-nc" in lic else res)
        if url.startswith("https://api.openverse.org/v1/images/") and "/thumb/" not in url:
            item = dict(ov(9), url="https://upload.wikimedia.org/9.png", filetype="png", duration=None,
                        width=64, height=40, thumbnail="https://api.openverse.org/v1/images/id9/thumb/")
            return page([item])
        if "/thumb/" in url or url.endswith(".png"):
            return PNG
        if url.startswith("https://freesound.org/apiv2/search/text/"):
            return json.dumps({"count": 1, "results": [
                {"id": 11, "name": "Door knock", "username": "fsuser", "duration": 1.5, "tags": ["door"],
                 "license": "http://creativecommons.org/publicdomain/zero/1.0/",
                 "url": "https://freesound.org/people/fsuser/sounds/11/",
                 "previews": {"preview-hq-mp3": "https://cdn.freesound.org/previews/0/11-hq.mp3"}}]}).encode()
        if url.startswith("https://pixabay.com/api/videos/"):
            return json.dumps({"totalHits": 1, "hits": [
                {"id": 21, "pageURL": "https://pixabay.com/videos/21/", "tags": "ocean, waves", "user": "pxuser",
                 "duration": 8, "videos": {"medium": {"url": "https://cdn.pixabay.com/video/21_m.mp4",
                                                      "width": 1280, "height": 720,
                                                      "thumbnail": "https://cdn.pixabay.com/video/21.png"}}}]}).encode()
        if url.startswith("https://cdn.pixabay.com/video/21_m.mp4"):
            return b"\0\0\0\x18ftypmp42" + b"\0" * 64
        if url.startswith("https://cdn.freesound.org/"):
            return b"ID3" + url.encode() + b"\0" * 64
        raise OSError(f"沒有這個網址 {url}")

    fad.FETCH = fake_fetch

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "dark"
    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    win.show_section("media")
    wait(50)
    bin_ = win.media_bin

    # ----- 1 -----
    check("素材庫有〔找免費素材…〕、可以按", bin_.free_btn.isVisible() and bin_.free_btn.isEnabled())
    check("檔案選單也有", any(a.text().startswith("找免費素材") for m in win.menuBar().actions()
                            for a in (m.menu().actions() if m.menu() else [])))
    check("提示寫只送關鍵字、只列可以合法用的", "只送出關鍵字" in bin_.free_btn.toolTip() and "CC0" in bin_.free_btn.toolTip())
    win.set_privacy("local_only", True)
    check("只限本機：按鈕停用、提示寫原因", not bin_.free_btn.isEnabled() and "只限本機" in bin_.free_btn.toolTip())
    check("只限本機：叫了也不開", bin_.open_free_assets() is None and bin_.free_dialog is None and not calls)
    win.set_privacy("local_only", False)
    check("關掉只限本機：又能按", bin_.free_btn.isEnabled())

    # ----- 2 -----
    dlg = bin_.open_free_assets()
    check("開得起來", dlg is not None and dlg.isVisible())
    check("隱私說明一直寫在視窗上", "api.openverse.org" in dlg.privacy_label.text())
    check("預設種類有音樂、音效、圖片", [dlg.kind_box.itemData(i) for i in range(dlg.kind_box.count())]
          == ["music", "sfx", "image"])
    dlg.kind_box.setCurrentIndex(dlg.kind_box.findData("sfx"))
    asked = []
    dlg._ask_notice = lambda provider: asked.append(provider) or False
    dlg.query_box.setText(" glass  break ")
    check("不同意就不送", dlg.start_search() is False and not calls and "什麼都沒送" in dlg.status_label.text())
    dlg._ask_notice = lambda provider: asked.append(provider) or True
    check("同意了才送", dlg.start_search() is True)
    check("同意記進設定", cfg[freeassets.CONFIG_KEY]["seen"] == ["openverse"])
    wait_until(lambda: dlg.list.count() > 0)

    # ----- 3 -----
    q = urllib.parse.parse_qs(urllib.parse.urlparse(calls[0]).query)
    check("只打 api.openverse.org、只送關鍵字與篩選", calls[0].startswith("https://api.openverse.org/v1/audio/")
          and q["q"] == ["glass break"] and q["license"] == ["cc0,pdm,by"]
          and set(q) <= {"q", "page", "page_size", "license", "mature", "source", "category"}, str(q))
    check("網站混進 NC 也不列", dlg.list.count() == 1, str(dlg.list.count()))
    dlg.list.item(0).setSelected(True)
    check("說明寫授權與限制、出處", "CC BY 4.0" in dlg.detail.text() and "要附出處" in dlg.detail.text()
          and "freesound.org/s/1" in dlg.detail.text())
    check("選了才能下載、試聽", dlg.global_btn.isEnabled() and dlg.project_btn.isEnabled() and dlg.preview_btn.isEnabled())
    dlg.start_search()
    check("第二次不再問", asked == ["openverse", "openverse"])
    wait_until(lambda: not calls or dlg.search_btn.isEnabled())
    wait(50)

    # ----- 4 -----
    n = len(calls)
    dlg.option_checks["nc"].setChecked(True)
    wait_until(lambda: dlg.list.count() == 2)
    q = urllib.parse.parse_qs(urllib.parse.urlparse(calls[n]).query)
    check("勾 NC：重新搜尋、多送 by-nc", len(calls) > n and q["license"] == ["cc0,pdm,by,by-nc"], str(q))
    check("勾 NC：記進設定", cfg[freeassets.CONFIG_KEY]["options"] == ["nc"])
    check("NC 的寫明不可商用", "不可商用" in dlg.list.item(1).toolTip())
    dlg.option_checks["nc"].setChecked(False)
    wait_until(lambda: dlg.list.count() == 1)

    # ----- 5 -----
    dlg.list.item(0).setSelected(True)
    check("〔下載到全域〕開始", dlg.download_selected("global") is True)
    check("下載中按鈕先停用（不重複下載）", not dlg.global_btn.isEnabled())
    wait_until(lambda: bin_.library)
    index = assetlib.load_index(lib)[0]
    check("全域素材庫索引有作者、授權、出處、來源", len(index) == 1 and index[0]["author"] == "user1"
          and index[0]["license"] == "CC BY 4.0" and index[0]["url"] == "https://freesound.org/s/1"
          and index[0]["source"].startswith("Openverse"), str(index))
    check("放在音效", index[0]["category"] == "sfx" and os.path.isfile(assetlib.path_of(lib, index[0])))
    check("暫存的下載資料夾清掉", not [d for d in os.listdir(dlg._preview_dir) if d.startswith("dl_")])
    check("視窗寫已存進", "已存進全域素材庫" in dlg.status_label.text())
    bin_.set_scope("global")
    wait(30)
    check("全域分頁看得到", bin_.list.count() == 1)
    dlg.download_selected("global")
    wait_until(lambda: "沒有存進" in dlg.status_label.text())
    check("同一個再下載：不重複收、寫原因", "已經有" in dlg.status_label.text() and len(bin_.library) == 1,
          dlg.status_label.text())
    bin_.set_scope("project")

    # ----- 6 -----
    check("〔下載到這個專案〕開始", dlg.download_selected("project") is True)
    folder = os.path.join(tmp, fad.UNSAVED_FOLDER)
    wait_until(lambda: bin_.entries)
    saved = os.path.join(folder, "Glass 1.mp3")
    check("專案沒存：放在設定檔旁邊的「線上素材」", os.path.isfile(saved), str(os.listdir(tmp)))
    check("credits.json 記授權", freeassets.load_records(folder).get("Glass 1.mp3", {}).get("license") == "CC BY 4.0")
    check("加進專案素材庫", [e["path"] for e in bin_.entries] == [saved])
    win.player_panel.project_path = os.path.join(tmp, "work", "片子.srtproj")
    check("專案存過：放在專案檔旁邊的「素材」", dlg.project_folder() == os.path.join(tmp, "work", "素材"))

    # ----- 7 -----
    played = []
    dlg._play = lambda path: played.append(path)
    check("試聽：開始", dlg.toggle_preview() is True)
    wait_until(lambda: played)
    check("試聽：先下載到暫存資料夾再播", played and played[0].startswith(dlg._preview_dir) and os.path.isfile(played[0]))
    dlg.kind_box.setCurrentIndex(dlg.kind_box.findData("image"))
    dlg.query_box.setText("sunset")
    dlg.start_search()
    wait_until(lambda: "id9" in dlg.thumbs)
    check("圖片：讀縮圖、放進格子", "id9" in dlg.thumbs and not dlg.list.item(0).icon().isNull())
    check("圖片沒有試聽", (dlg.list.item(0).setSelected(True) or True) and not dlg.preview_btn.isEnabled())

    # ----- 8 -----
    n = len(calls)
    win.set_privacy("local_only", True)
    dlg._update()
    check("視窗開著時開只限本機：搜尋停、寫原因", dlg.start_search() is False and "只限本機" in dlg.status_label.text())
    check("下載也停", dlg.download_selected("global") is False and not dlg.global_btn.isEnabled())
    check("什麼都沒送", len(calls) == n)
    win.set_privacy("local_only", False)

    # ----- 9 -----
    state["fail"] = 503
    dlg.start_search()
    wait_until(lambda: "搜尋失敗" in dlg.status_label.text(), 5000)
    check("連線失敗寫原因、按鈕回復", "503" in dlg.status_label.text() and dlg.search_btn.isEnabled(),
          dlg.status_label.text())
    state["fail"] = None

    # ----- 10 -----
    dlg.provider_box.setCurrentIndex(dlg.provider_box.findData("openverse"))
    check("Openverse：不顯示金鑰那排", not dlg.key_edit.isVisible() and not dlg.key_save_btn.isVisible())
    dlg.provider_box.setCurrentIndex(dlg.provider_box.findData("freesound"))
    check("Freesound：顯示金鑰（遮起來）與申請連結", dlg.key_edit.isVisible() and dlg.key_save_btn.isVisible()
          and dlg.key_edit.echoMode() == dlg.key_edit.EchoMode.Password
          and "freesound.org/apiv2/apply" in dlg.key_link.text())
    check("Freesound：種類是音效、音樂", [dlg.kind_box.itemData(i) for i in range(dlg.kind_box.count())]
          == ["sfx", "music"])
    check("Freesound：隱私寫金鑰放標頭", "標頭" in dlg.privacy_label.text() and "freesound.org" in dlg.privacy_label.text())
    n, asked_before = len(calls), len(asked)
    dlg.query_box.setText("door")
    check("沒金鑰：不送也不問", dlg.start_search() is False and len(calls) == n and len(asked) == asked_before
          and "金鑰" in dlg.status_label.text())
    dlg.key_edit.setText("  fs-key-1  ")
    check("〔存金鑰〕存進設定", dlg.save_key() == "fs-key-1"
          and cfg[freeassets.CONFIG_KEY]["keys"] == {"freesound": "fs-key-1"})
    check("第一次用 Freesound 先問", dlg.start_search() is True and asked[-1] == "freesound")
    wait_until(lambda: dlg.list.count() == 1 and dlg.results and dlg.results[0]["provider"] == "freesound")
    check("Freesound：金鑰放標頭、不在網址", sent_headers[n].get("Authorization") == "Token fs-key-1"
          and "fs-key-1" not in calls[n], str(sent_headers[n]))
    dlg.list.item(0).setSelected(True)
    check("Freesound：說明寫 CC0", "CC0" in dlg.detail.text() and "fsuser" in dlg.detail.text())
    n = len(calls)
    dlg.download_selected("global")
    wait_until(lambda: len(bin_.library) == 2)
    check("下載試聽檔時不帶金鑰", all("fs-key" not in str(h) for h in sent_headers[n:]) and len(calls) > n)
    dlg.provider_box.setCurrentIndex(dlg.provider_box.findData("pixabay"))
    check("換來源：清掉上一家的結果、金鑰欄換成那一家的", dlg.list.count() == 0 and dlg.key_edit.text() == "")
    check("Pixabay：CC 授權勾選停用（只有 Pixabay 授權）", not any(b.isEnabled() for b in dlg.option_checks.values()))
    dlg.key_edit.setText("px-key")
    dlg.save_key()
    dlg.kind_box.setCurrentIndex(dlg.kind_box.findData("video"))
    dlg.query_box.setText("ocean")
    dlg.start_search()
    wait_until(lambda: "21" in dlg.thumbs)
    px = [i for i, c in enumerate(calls) if c.startswith("https://pixabay.com/api/videos/?")]
    pq = urllib.parse.parse_qs(urllib.parse.urlparse(calls[px[-1]]).query) if px else {}
    check("Pixabay：送到 videos、金鑰只在網址、不帶標頭", px and pq.get("key") == ["px-key"] and pq.get("q") == ["ocean"]
          and "Authorization" not in sent_headers[px[-1]], str(pq))
    check("Pixabay：影片有縮圖", not dlg.list.item(0).icon().isNull())
    dlg.list.item(0).setSelected(True)
    check("Pixabay：說明寫 Pixabay 授權、影片沒有試聽", "Pixabay 授權" in dlg.detail.text()
          and not dlg.preview_btn.isEnabled())
    dlg.download_selected("global")
    wait_until(lambda: len(bin_.library) == 3)
    vid = [i for i in bin_.library if i["license"] == "Pixabay 授權"]
    check("Pixabay 影片下載到全域：放影片、作者、出處", vid and vid[0]["category"] == "video"
          and vid[0]["author"] == "pxuser" and vid[0]["url"] == "https://pixabay.com/videos/21/", str(vid))
    state["fail"] = 401
    dlg.start_search()
    wait_until(lambda: "搜尋失敗" in dlg.status_label.text(), 5000)
    check("401：寫金鑰可能不對", "金鑰" in dlg.status_label.text(), dlg.status_label.text())
    state["fail"] = None
    dlg.key_edit.setText("")
    dlg.save_key()
    check("清空再存＝拿掉金鑰", "pixabay" not in cfg[freeassets.CONFIG_KEY]["keys"])

    dlg.close()
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

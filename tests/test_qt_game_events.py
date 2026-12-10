# -*- coding: utf-8 -*-
"""
剪輯器 E-15f2：遊戲錄影的「遊戲事件自動存」（gui_qt/game_clip.py）。

錄影命令換成 lavfi 假畫面；遊戲換成測試自己用 HTTP POST 推 CS2 的狀態（跟真的遊戲一樣的格式）。

1. 對話框有〔擊殺、勝利就自動存〕、等級、〔裝到遊戲…〕；錄影中不能改。
2. 〔裝到遊戲…〕：不是遊戲資料夾講原因、不寫；CS2 資料夾寫進設定檔（驗證碼、埠號跟設定一樣），設定記住驗證碼；
   Dota 2 多講啟動選項。
3. 沒開：錄影中也不開伺服器。開了：錄影中只聽 127.0.0.1；停錄就關。
4. 推狀態：驗證碼不對回 403、不存；壞請求回 400；第一次當基準；三殺 → 存一支，標籤「遊戲事件」，狀態講三殺。
5. 等級「多殺與勝利」：一般擊殺不存。
6. 埠被占用：講原因，錄影照錄。
"""
import copy
import http.client
import json
import socket
import threading
import os
import shutil
import sys
import tempfile
import time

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
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg（規則在 test_gameclip.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import game_clip as gm  # noqa: E402
    from gui_qt import media_bin as mb  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import assetlib  # noqa: E402
    from subtitle import gameclip as gc  # noqa: E402
    from subtitle import gamestate as gs  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    mb.LIBRARY_ROOT = os.path.join(tmp, "lib")
    gm.BUFFER_ROOT = os.path.join(tmp, "gameclip")
    ffmpeg = shutil.which("ffmpeg")

    def free_port():
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        return port

    def post(port, payload, raw=None):
        """在另一條執行緒推一次狀態（Qt 那邊要跑事件迴圈才收得到）；回傳 HTTP 狀態碼或例外名稱。"""
        out = []

        def go():
            try:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                if raw is not None:
                    conn.connect()
                    conn.sock.sendall(raw)
                    out.append(conn.sock.recv(100).split(b" ")[1].decode())
                else:
                    conn.request("POST", "/cs2", body=json.dumps(payload), headers={"Content-Type": "application/json"})
                    out.append(str(conn.getresponse().status))
                conn.close()
            except Exception as exc:  # noqa: BLE001
                out.append(type(exc).__name__)
        th = threading.Thread(target=go)
        th.start()
        while th.is_alive():
            wait(20)
        return out[0]

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, timeout_ms=20000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = "light"
    PORT = free_port()
    cfg[gm.CONFIG_KEY] = {"source": "window", "window_exe": "cs2.exe", "keep": 10, "tray": False, "events_port": PORT}
    ed.apply_initial_theme(app, "light")
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    win.player_panel._ask_discard = lambda *a, **k: "discard"
    win.player_panel._ask_project_discard = lambda *a, **k: "discard"
    win.player_panel._show_project_message = lambda *a: None
    dlg = win.open_game_clip()
    rec = dlg.recorder
    gm.FORCE_AVAILABLE = True
    gm.COMMAND_FOR = lambda s, folder: gc.test_command(ffmpeg, folder, keep=s["keep"], fps=10, size="160x90")
    dlg._update_buttons()
    saved = []
    win.gameClipAdded.connect(saved.append)

    # ----- 1 -----
    check("有開關、等級、〔裝到遊戲…〕", not dlg.events_box.isChecked() and dlg.events_level_combo.currentData() == "big"
          and dlg.install_btn.isEnabled())

    # ----- 2 -----
    gm.INSTALL_DIR = lambda: tmp
    check("不是遊戲資料夾：講原因、不寫", dlg.install_btn.click() is None and "安裝資料夾" in dlg.status_label.text()
          and not os.path.exists(os.path.join(tmp, "game", "csgo", "cfg")))
    cs_dir = os.path.join(tmp, "Counter-Strike Global Offensive")
    os.makedirs(os.path.join(cs_dir, "game", "csgo", "cfg"))
    path = dlg.install_to_game(cs_dir)
    token = win.config_data[gm.CONFIG_KEY].get("events_token", "")
    check("裝進 CS2：設定記住驗證碼", path and len(token) == 32 and dlg.settings["events_token"] == token, token)
    text = open(path, encoding="ascii").read() if path else ""
    check("設定檔的驗證碼與埠號跟設定一樣", f'"token" "{token}"' in text and f"127.0.0.1:{PORT}/cs2" in text)
    check("狀態講裝好了、要重開遊戲", "裝好了（CS2）" in dlg.status_label.text() and "重開" in dlg.status_label.text())
    dota_dir = os.path.join(tmp, "dota 2 beta")
    os.makedirs(os.path.join(dota_dir, "game", "dota"))
    path2 = dlg.install_to_game(dota_dir)
    check("Dota 2：同一組驗證碼、多講啟動選項", path2 and f'"token" "{token}"' in open(path2, encoding="ascii").read()
          and "-gamestateintegration" in dlg.status_label.text())

    def state(kills, rnd=1, tok=None):
        return {"provider": {"appid": 730, "steamid": "7"}, "map": {"round": rnd}, "round": {"phase": "live"},
                "player": {"steamid": "7", "team": "CT", "state": {"round_kills": kills}},
                "auth": {"token": token if tok is None else tok}}

    # ----- 3 -----
    check("開始錄（沒開遊戲事件）", dlg.start())
    check("沒開：不聽", not rec.events.listening and post(PORT, state(0)) == "ConnectionRefusedError")
    dlg.stop()
    dlg.events_box.setChecked(True)
    dlg.events_level_combo.setCurrentIndex(dlg.events_level_combo.findData("all"))
    check("開始錄（開遊戲事件、每次擊殺）", dlg.start())
    check("照畫面上選的等級", rec.tracker.level == "all")
    check("錄影中不能改", not dlg.events_box.isEnabled() and not dlg.install_btn.isEnabled())
    check("錄影中在聽本機", rec.events.listening
          and rec.events.server.serverAddress() == gm.QHostAddress(gm.QHostAddress.LocalHost)
          and rec.events.server.serverPort() == PORT)
    check("緩衝有東西", wait_until(lambda: len(gc.segments(rec.buffer)) >= 3))

    # ----- 4 -----
    check("驗證碼不對：403、不存", post(PORT, state(5, tok="f" * 32)) == "403" and rec.state == "recording")
    check("壞請求：400", post(PORT, None, raw=b"GET / HTTP/1.1\r\n\r\n") == "400")
    check("第一次當基準：200、不存", post(PORT, state(0)) == "200" and rec.state == "recording")
    check("驗證碼不對的那一次沒當成基準", rec.tracker.last.get("kills") == 0)
    check("三殺：存", post(PORT, state(3)) == "200" and rec.state == "saving")
    check("狀態講三殺", "三殺" in dlg.status_label.text(), dlg.status_label.text())
    check("存好一支", wait_until(lambda: len(saved) == 1))
    tags = saved[0]["tags"] if saved else []
    check("標籤：遊戲事件、場次、遊戲", "遊戲事件" in tags and rec.session in tags and "cs2" in tags, str(tags))

    # ----- 5 -----
    dlg.stop()
    check("停錄就不聽", not rec.events.listening)
    dlg.events_level_combo.setCurrentIndex(dlg.events_level_combo.findData("big"))
    check("再開始（多殺與勝利）", dlg.start() and rec.tracker.level == "big")
    check("緩衝有東西（第二次）", wait_until(lambda: len(gc.segments(rec.buffer)) >= 3))
    post(PORT, state(0))
    check("一般擊殺不存", post(PORT, state(1)) == "200" and rec.state == "recording" and rec.tracker.last.get("kills") == 1)
    dlg.stop()

    # ----- 6 -----
    blocker = socket.socket()
    blocker.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # 剛關的伺服器還在 TIME_WAIT
    blocker.bind(("127.0.0.1", PORT))
    blocker.listen(1)
    check("埠被占用：照錄、講原因", dlg.start() and rec.recording and not rec.events.listening
          and f"埠 {PORT}" in dlg.status_label.text(), dlg.status_label.text())
    dlg.stop()
    blocker.close()

    gm.FORCE_AVAILABLE = False
    gm.COMMAND_FOR = None
    gm.INSTALL_DIR = None
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("遊戲錄影遊戲事件（E-15f2）測試全數通過。")

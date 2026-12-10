# -*- coding: utf-8 -*-
"""
剪輯器 E-15e2：遊戲錄影〔有人笑就自動存〕（gui_qt/game_clip.py）。

模型、下載、推論、ffmpeg 轉波形都換成假的；錄影命令用 lavfi。

1. 沒裝推論套件、模型來源沒設定：勾不起來，講原因。
2. 第一次勾：問要不要下載；先不要＝不勾、不下載；下載＝背景下載、進度、下載中鎖住、好了才記成開著。
3. 下載的檔案雜湊對不上：不勾、講原因、不留檔。已經下載好：直接勾，不再問。
4. 錄影：開模型、每一小段聽笑聲；笑了就存（標「有人笑」）、講還能存幾支；停止就不聽。
5. 模型不見了、開不了：照樣錄，狀態講原因；沒勾：不開模型。
"""
import copy
import math
import struct
import subprocess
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
    from subtitle import gamelaugh as glh  # noqa: E402
    import hashlib  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")
    mb.LIBRARY_ROOT = os.path.join(tmp, "lib")
    gm.BUFFER_ROOT = os.path.join(tmp, "gameclip")
    ffmpeg = shutil.which("ffmpeg")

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
    cfg[gm.CONFIG_KEY] = {"source": "window", "window_exe": "Apex Legends.exe", "keep": 10, "tray": False}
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
    gm.MODEL_DIR = os.path.join(tmp, "models")
    dlg._update_buttons()
    saved = []
    win.gameClipAdded.connect(saved.append)

    # ----- 0：核心設定 -----
    check("觸發方式有「有人笑」", gc.TRIGGER_NAMES.get("laugh") == "有人笑")
    check("設定：只有 True 才開", gc.normalize_settings({"laugh": True})["laugh"] is True
          and gc.normalize_settings({"laugh": "yes"})["laugh"] is False and gc.normalize_settings({})["laugh"] is False)

    # ----- 1 -----
    gm.LAUGH_AVAILABLE = False
    dlg.laugh_box.setChecked(True)
    check("沒裝推論套件：勾不起來、講怎麼裝", not dlg.laugh_box.isChecked() and "onnxruntime" in dlg.status_label.text()
          and win.config_data[gm.CONFIG_KEY].get("laugh") is False, dlg.status_label.text())
    gm.LAUGH_AVAILABLE = True
    dlg.laugh_box.setChecked(True)
    check("模型來源沒設定（現在的 MODEL）：勾不起來、講原因", not dlg.laugh_box.isChecked()
          and dlg.status_label.text() == glh.NOT_CONFIGURED and not glh.MODEL["url"], dlg.status_label.text())

    # ----- 2 -----
    blob = b"fake laugh model" * 100
    gm.LAUGH_MODEL = {"file": "laugh.onnx", "url": "https://models.example.test/laugh.onnx",
                      "sha256": hashlib.sha256(blob).hexdigest()}
    check("確認視窗講從哪個主機下載", gm.model_host() == "models.example.test")
    fetched, asked, progress = [], [], []

    def fetch(url, dest, prog=None):
        fetched.append(url)
        with open(dest, "wb") as f:
            f.write(fetch.data)
        if prog:
            prog(0.5)
            prog(1.0)
    fetch.data = blob
    gm.LAUGH_FETCH = fetch
    dlg.downloader.progress.connect(progress.append)
    dlg._confirm_laugh_download = lambda: asked.append(1) or False
    dlg.laugh_box.setChecked(True)
    check("第一次勾：先問；先不要＝不勾、不下載", asked == [1] and not fetched and not dlg.laugh_box.isChecked()
          and win.config_data[gm.CONFIG_KEY]["laugh"] is False)
    dlg._confirm_laugh_download = lambda: asked.append(2) or True
    gate = __import__("threading").Event()
    fetch_real = gm.LAUGH_FETCH

    def slow_fetch(url, dest, prog=None):
        gate.wait(10)
        fetch_real(url, dest, prog)
    gm.LAUGH_FETCH = slow_fetch
    dlg.laugh_box.setChecked(True)
    check("下載中：鎖住、還沒記成開著", asked == [1, 2] and dlg.downloader.busy and not dlg.laugh_box.isEnabled()
          and win.config_data[gm.CONFIG_KEY]["laugh"] is False and "下載" in dlg.status_label.text())
    gate.set()
    check("下載好：記成開著、檔案在、解鎖", wait_until(lambda: not dlg.downloader.busy and dlg.laugh_box.isEnabled())
          and dlg.laugh_box.isChecked() and win.config_data[gm.CONFIG_KEY]["laugh"] is True
          and glh.model_ready(gm.MODEL_DIR, gm.LAUGH_MODEL) and fetched == [gm.LAUGH_MODEL["url"]], dlg.status_label.text())
    check("講下載好了、有進度", "下載好了" in dlg.status_label.text() and "正在下載笑聲辨識模型…100%" in progress,
          str(progress))
    gm.LAUGH_FETCH = fetch

    # ----- 3 -----
    dlg.laugh_box.setChecked(False)
    check("取消勾：記成關著", win.config_data[gm.CONFIG_KEY]["laugh"] is False)
    dlg.laugh_box.setChecked(True)
    check("已經下載好：直接勾、不再問、不再下載", asked == [1, 2] and len(fetched) == 1 and dlg.laugh_box.isChecked()
          and win.config_data[gm.CONFIG_KEY]["laugh"] is True)
    dlg.laugh_box.setChecked(False)
    os.remove(glh.model_path(gm.MODEL_DIR, gm.LAUGH_MODEL))
    fetch.data = b"tampered"
    dlg.laugh_box.setChecked(True)
    check("雜湊對不上：不勾、講原因、不留檔", wait_until(lambda: not dlg.downloader.busy and not dlg.laugh_box.isChecked())
          and "對不上" in dlg.status_label.text() and win.config_data[gm.CONFIG_KEY]["laugh"] is False
          and not os.listdir(gm.MODEL_DIR), dlg.status_label.text())
    fetch.data = blob
    dlg.laugh_box.setChecked(True)
    check("重新下載成功", wait_until(lambda: not dlg.downloader.busy and dlg.laugh_box.isChecked())
          and glh.model_ready(gm.MODEL_DIR, gm.LAUGH_MODEL))

    dlg.laugh_box.blockSignals(True)
    dlg.laugh_box.setChecked(False)
    check("讀設定照畫面上勾的", dlg.read_settings()["laugh"] is False)
    dlg.laugh_box.setChecked(True)
    dlg.laugh_box.blockSignals(False)
    check("讀設定照畫面上勾的（勾著）", dlg.read_settings()["laugh"] is True)

    # ----- 4 -----
    opened, calls = [], []

    def infer_for(model_file):
        opened.append(model_file)

        def infer(wave):
            calls.append(len(wave))
            hot = len(calls) >= 4
            row = [0.0] * 521
            row[15] = 0.9 if hot else 0.05
            return [list(row), list(row)]
        return infer
    gm.LAUGH_INFER = infer_for
    gm.LAUGH_RUN = lambda cmd: (0, __import__("struct").pack("<16000f", *([0.1] * 16000)))
    dlg.loud_cap_spin.setValue(4)
    laughs = []
    rec.laughTriggered.connect(laughs.append)
    check("勾了：開始錄", dlg.start())
    check("開了模型、計時器在跑、上限照設定", opened == [glh.model_path(gm.MODEL_DIR, gm.LAUGH_MODEL)] and rec.laugh is not None
          and rec._loud_timer.isActive() and rec.laugh.cap == 4 and rec.loud is None)
    check("錄影中鎖住", not dlg.laugh_box.isEnabled())
    check("前面沒笑：不存", wait_until(lambda: len(calls) >= 3, 30000) and not laughs and not saved)
    check("有人笑：自動存", wait_until(lambda: laughs, 20000), str(len(calls)))
    check("講聽到笑聲、還能存幾支", "聽到有人在笑" in dlg.status_label.text() and "還能自動存 3 支" in dlg.status_label.text()
          and laughs[:1] == [3], dlg.status_label.text())
    check("存好、標「有人笑」", wait_until(lambda: saved, 15000) and "laugh" in rec.last_info.get("triggers", []),
          str(rec.last_info))

    # ----- 5 -----
    dlg.stop()
    check("停止：不再聽", rec.laugh is None and not rec._loud_timer.isActive() and rec.loud_tick() == 0)
    os.remove(glh.model_path(gm.MODEL_DIR, gm.LAUGH_MODEL))
    check("模型不見了：照樣錄", dlg.start() and rec.recording and rec.laugh is None)
    check("狀態講要重新下載", "還沒下載好" in dlg.status_label.text(), dlg.status_label.text())
    dlg.stop()
    glh.download(gm.MODEL_DIR, gm.LAUGH_MODEL, fetch=fetch)

    def broken(_path):
        raise RuntimeError("模型格式不對")
    gm.LAUGH_INFER = broken
    check("模型開不了：照樣錄", dlg.start() and rec.recording and rec.laugh is None)
    check("狀態講原因", "模型格式不對" in dlg.status_label.text(), dlg.status_label.text())
    dlg.stop()
    dlg.laugh_box.setChecked(False)
    opened.clear()
    gm.LAUGH_INFER = infer_for
    check("沒勾：不開模型、不看", dlg.start() and not opened and rec.laugh is None and not rec._loud_timer.isActive())
    dlg.stop()

    for name in ("LAUGH_AVAILABLE", "LAUGH_MODEL", "LAUGH_FETCH", "LAUGH_INFER", "LAUGH_RUN"):
        setattr(gm, name, None)
    gm.MODEL_DIR = ""
    gm.FORCE_AVAILABLE = False
    gm.COMMAND_FOR = None
    win.close()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("遊戲錄影〔有人笑就自動存〕（E-15e2）介面測試全數通過。")

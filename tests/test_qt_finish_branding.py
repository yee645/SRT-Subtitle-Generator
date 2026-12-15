# -*- coding: utf-8 -*-
"""
E-23e1：一鍵完成輸出做完接著套品牌套版（`subtitle/finishplan.py` 的 branding_step、`gui_qt/output_panel.py`）。

1. 核心：沒勾回傳空字串；沒有影片、沒設品牌套版、都好了三種說明。
2. 輸出設定多一個勾選「做完接著套品牌套版」：有提示、勾了寫進 automation.finish_branding；FEATURE_MAP 有這一項。
3. 「這次會輸出」那一句：勾了且設了浮水印→寫會接著套版；沒設→寫不會套；沒有影片要輸出→寫不會套。
4. 勾了、設了浮水印、燒錄硬字幕：按〔完成輸出〕做完自動接著套版，產生「_套版」那一支，狀態列寫接著套版。
5. 沒勾：做完不套版（品牌套版沒有輸出）。
6. 時間軸上有剪輯（照時間軸輸出剪好的影片）也一樣接著套版。
"""
import copy
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import finishplan  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
check("沒勾：空字串", finishplan.branding_step(False, True, True) == "")
check("沒有影片：不會套", finishplan.branding_step(True, True, False) == finishplan.BRAND_NO_VIDEO)
check("沒設：不會套", finishplan.branding_step(True, False, True) == finishplan.BRAND_NOT_SET)
check("都好了：會接著套", "接著套品牌套版" in finishplan.branding_step(True, True, True))
check("提示講會再編碼一次", "再編碼一次" in finishplan.BRAND_AFTER_TIP)

try:
    import PySide6  # noqa: F401
except ImportError:
    PySide6 = None

if PySide6 is None or not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg（畫面部分）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import cutmarks  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, timeout_ms=120000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    def ff(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    main = os.path.join(tmp, "主片.mp4")
    ff("-f", "lavfi", "-i", "color=c=red:s=320x180:r=30:d=2", "-f", "lavfi", "-i", "sine=duration=2",
       "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", main)
    logo = os.path.join(tmp, "logo.png")
    ff("-f", "lavfi", "-i", "color=c=white:s=40x40", "-frames:v", "1", logo)
    out_dir = os.path.join(tmp, "out")

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["automation"].update({"burn_video": False, "output_dir": out_dir})
    win = ed.EditorWindow(cfg)
    win.show()
    wait(50)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"
    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 1.5, 20000)
    p.set_cues([{"start": 0.1, "end": 1.0, "text": "第一句"}, {"start": 1.2, "end": 1.8, "text": "第二句"}])
    out = win.output_panel

    # ----- 2 -----
    box = out.brand_after_box
    check("有勾選、文字", box.text() == finishplan.BRAND_AFTER_LABEL)
    check("有提示", box.toolTip() == finishplan.BRAND_AFTER_TIP)
    check("預設沒勾", not box.isChecked())
    check("FEATURE_MAP 有這一項", any(path == "output_panel.brand_after_box" for _n, path, _w in ed.FEATURE_MAP))
    box.setChecked(True)
    check("勾了寫進設定", p._config["automation"].get("finish_branding") is True)

    # ----- 3 -----
    out.refresh()
    check("沒有影片要輸出：寫不會套", finishplan.BRAND_NO_VIDEO in out.plan_label.text(), out.plan_label.text())
    out.burn_box.setChecked(True)
    check("沒設品牌套版：寫不會套", finishplan.BRAND_NOT_SET in out.plan_label.text(), out.plan_label.text())
    out.branding.path_edits["watermark_path"].setText(logo)
    out.branding.collect_settings()
    out.refresh()
    check("設了浮水印：寫會接著套版", "做完接著套品牌套版" in out.plan_label.text(), out.plan_label.text())

    # ----- 4 -----
    check("（準備）按得下去", out.finish_output())
    check("完成輸出做完", wait_until(lambda: not out.busy()), out.status_label.text())
    check("接著套版開始了", "接著套品牌套版" in out.status_label.text(), out.status_label.text())
    check("套版做完", wait_until(lambda: not out.branding.busy()), out.branding.status_label.text())
    branded = out.branding.last_output or ""
    check("產生「_套版」那一支", "_套版" in os.path.basename(branded) and os.path.exists(branded), branded)
    check("來源是剛燒好的那一支", "_subtitled" in os.path.basename(branded), branded)

    # ----- 5 -----
    box.setChecked(False)
    out.branding.last_output = None
    check("（準備）再按一次", out.finish_output())
    check("做完", wait_until(lambda: not out.busy()))
    wait(300)
    check("沒勾：不套版", not out.branding.busy() and not out.branding.last_output, str(out.branding.last_output))
    check("沒勾：狀態列不寫套版", "套品牌套版" not in out.status_label.text(), out.status_label.text())

    # ----- 6 -----
    box.setChecked(True)
    out.burn_box.setChecked(False)
    p.manual_cuts = cutmarks.normalize_manual([(0.5, 0.9)])
    p.refresh_cut_marks()
    check("（準備）時間軸上有剪輯", bool(out.timeline_plan()))
    out.branding.source_edit.setText("")
    check("（準備）照時間軸按下去", out.finish_output())
    check("照時間軸做完", wait_until(lambda: not out.busy()), out.status_label.text())
    check("照時間軸：接著套版", "接著套品牌套版" in out.status_label.text(), out.status_label.text())
    check("照時間軸：套版做完", wait_until(lambda: not out.branding.busy()))
    branded = out.branding.last_output or ""
    check("照時間軸：來源是剪好的那一支", "_剪好" in os.path.basename(branded) and os.path.exists(branded), branded)

    p.shutdown()
    win.close()
    wait(50)

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

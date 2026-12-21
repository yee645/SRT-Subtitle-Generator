# -*- coding: utf-8 -*-
"""
E-28b：AI 建議清單的勾選框放不下時尾端省略（`gui_qt/elide_check.py`）。

1. ElidedCheckBox：text() 與提示文字都是完整文字；夠寬時畫完整文字，太窄時尾端是「…」；最小寬度遠小於整段文字。
2. 建議剪點、找精華片段、推薦配樂與音效：特大字級、原因很長時，清單不出現水平捲軸，
   每一列的〔聽聽看〕整顆都在清單可視範圍內，勾選框的 text() 仍是完整的描述。
"""
import copy
import os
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

if PySide6 is None:
    print("SKIP 這個環境沒有 PySide6")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QPoint, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

    import config  # noqa: E402
    from gui_qt import ai_dialog  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from gui_qt.elide_check import ElidedCheckBox  # noqa: E402
    from subtitle import aiassist  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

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

    # ----- 1 -----
    long_text = "第 3～4 句（4.2～7.8 秒）口誤重講：" + "講錯了重講一次" * 12
    box = ElidedCheckBox(long_text)
    box.resize(240, box.sizeHint().height())
    box.show()
    wait(20)
    shown = box.shown_text()
    check("太窄：尾端省略", shown.endswith("…") and len(shown) < len(long_text), shown)
    check("太窄：text() 仍是完整文字", box.text() == long_text)
    check("提示文字是完整文字", box.toolTip() == long_text)
    check("最小寬度遠小於整段文字", box.minimumSizeHint().width() < box.fontMetrics().horizontalAdvance(long_text) // 3,
          str(box.minimumSizeHint()))
    check("最小寬度至少留勾選框與幾個字", box.minimumSizeHint().width() >= box.fontMetrics().horizontalAdvance("字" * 4))
    box.resize(box.sizeHint().width() + 20, box.height())
    wait(20)
    check("夠寬：畫完整文字", box.shown_text() == long_text)
    box.close()

    # ----- 2 -----
    replies = []

    class Obj:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    class FakeClient:
        def __init__(self, conn):
            self.messages = Obj(create=self._create)

        def _create(self, **kw):
            return {"stop_reason": "end_turn", "content": [{"type": "text", "text": replies.pop(0)}]}

    ai_dialog.CLIENT_FACTORY = FakeClient
    why = "講錯重講，第二次講得比較清楚，" * 4
    jobs = {
        "建議剪點": ("open_ai_cuts", '{"cuts": [{"from": 3, "to": 4, "kind": "flub", "why": "%s"},'
                                   ' {"from": 10, "to": 12, "kind": "offtopic", "why": "聊午餐"}]}' % why),
        "找精華": ("open_ai_highlights", '{"clips": [{"from": 12, "to": 16, "title": "神回覆", "why": "%s"}]}' % why),
        "推薦配樂": ("open_ai_sound", '{"music": {"words": ["輕快", "ukulele", "陽光", "海邊"], "why": "%s"},'
                                   ' "sfx": [{"n": 4, "words": ["叮咚"], "why": "%s"}]}' % (why, why)),
    }
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    ed.apply_initial_theme(app, "dark")
    win = ed.EditorWindow(cfg)
    win.resize(1366, 768)
    win.set_font_scale("xlarge")
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a, **k: "discard"
    p._ask_project_discard = lambda *a, **k: "discard"
    win._save_ai_settings(aiassist.normalize({"mode": "cloud", "provider": "claude", "cloud_model": "claude-opus-5-5",
                                              "api_keys": {"claude": "sk-ant-x"}}))
    main = os.path.join(tmp, "主片.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=160x90:r=10:d=40",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", main], check=True)
    p.open_video(main)
    wait_until(lambda: p.media_duration() > 30)
    p.set_cues([{"start": i * 2.0 + 0.25, "end": i * 2.0 + 1.75, "text": f"第{i}句"} for i in range(20)], "")

    for name, (opener, reply) in jobs.items():
        dlg = getattr(win, opener)()
        wait(50)
        replies[:] = [reply]
        ok = dlg.start() and wait_until(lambda: not dlg.busy) and bool(dlg.rows)
        wait(100)
        check(f"{name}：有結果", ok, dlg.status.text())
        if not ok:
            dlg.close()
            continue
        scroll = dlg.list_host.parentWidget().parentWidget()
        check(f"{name}：結果在捲動區域裡", isinstance(scroll, QScrollArea))
        check(f"{name}：沒有水平捲軸", not scroll.horizontalScrollBar().isVisible()
              and scroll.horizontalScrollBar().maximum() == 0, str(scroll.horizontalScrollBar().maximum()))
        view = scroll.viewport()
        inside = all(view.rect().contains(btn.mapTo(view, QPoint(btn.width() - 1, btn.height() // 2)))
                     for btn in (r.go_btn for r in dlg.rows))
        check(f"{name}：每列〔聽聽看〕整顆看得到", inside)
        check(f"{name}：勾選框是會省略的那種", all(isinstance(r.box, ElidedCheckBox) for r in dlg.rows))
        longest = max(dlg.rows, key=lambda r: len(r.box.text()))
        check(f"{name}：最長那列畫的是省略的、text() 是完整的", longest.box.shown_text().endswith("…")
              and why[:10] in longest.box.text(), longest.box.shown_text())
        dlg.close()
    win.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

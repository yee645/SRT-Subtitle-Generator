# -*- coding: utf-8 -*-
"""
E-24a：AI 對話框直接開 AI 助手設定（`subtitle/aiassist.py` 的 fixable_in_settings、`gui_qt/ai_setup.py`）。

1. 核心：沒開、那項功能關掉、設定不完整 → 設定改得了；「只限本機」擋雲端、可以送 → 不是。
2. 六個 AI 對話框（建議剪點、找精華、推薦配樂、校對字幕、AI 指令、產生發佈資訊）：AI 沒開時灰字下面有〔AI 助手設定…〕。
3. 按下去打開同一個設定視窗；存成可以用的設定，回來對話框馬上重算：按鈕藏起來、灰字不再寫 AI 沒開。
4. 「只限本機」擋雲端：灰字照寫原因，但不顯示按鈕（AI 設定改不了）。
5. 對話框的主視窗沒有 AI 設定可開時，不顯示按鈕。
"""
import copy
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import aiassist  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


LOCAL = dict(aiassist.DEFAULT, mode="local", local_model="qwen3:8b")
CLOUD = dict(aiassist.DEFAULT, mode="cloud", provider="claude", cloud_model="claude-sonnet-5-5",
             api_keys={"claude": "sk-ant-測試"})


def cfg(section, local_only=False):
    return {aiassist.CONFIG_KEY: copy.deepcopy(section), "qt_privacy": {"local_only": local_only}}


# ----- 1 -----
check("沒開：設定改得了", aiassist.fixable_in_settings("edit", cfg(aiassist.DEFAULT)))
off_feature = dict(LOCAL, features=dict(LOCAL["features"], edit=False))
check("那項功能關掉：設定改得了", aiassist.fixable_in_settings("edit", cfg(off_feature)))
check("設定不完整（沒選模型）：設定改得了", aiassist.fixable_in_settings("edit", cfg(dict(LOCAL, local_model=""))))
check("可以送：不是", not aiassist.fixable_in_settings("edit", cfg(LOCAL))
      and aiassist.blocked_reason("edit", cfg(LOCAL)) == "")
check("只限本機擋雲端：不是（但照樣不能送）", not aiassist.fixable_in_settings("edit", cfg(CLOUD, True))
      and aiassist.blocked_reason("edit", cfg(CLOUD, True)) != "")

try:
    import PySide6  # noqa: F401
except ImportError:
    PySide6 = None

if PySide6 is None:
    print("SKIP 這個環境沒有 PySide6（畫面部分）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import ai_setup  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    win = ed.EditorWindow(copy.deepcopy(config.DEFAULT_CONFIG))
    p = win.player_panel
    p.set_cues([{"start": 0.0, "end": 1.0, "text": "大家好"}])
    opened = []

    def fake_exec(dlg):  # 打開設定視窗：存成本機模型
        opened.append(type(dlg).__name__)
        dlg.saved.emit(copy.deepcopy(LOCAL))

    win._exec_ai_dialog = fake_exec
    openers = {"建議剪點": win.open_ai_cuts, "找精華": win.open_ai_highlights, "推薦配樂": win.open_ai_sound,
               "校對字幕": win.open_ai_proof, "AI 指令": win.open_ai_command, "發佈資訊": win.open_ai_publish}

    # ----- 2、3 -----
    for name, opener in openers.items():
        win.config_data[aiassist.CONFIG_KEY] = copy.deepcopy(aiassist.DEFAULT)
        dlg = opener()
        btn = dlg.setup_btn
        check(f"{name}：AI 沒開，有〔AI 助手設定…〕", btn.isVisibleTo(dlg) and btn.text() == ai_setup.LABEL)
        check(f"{name}：按鈕排在灰字下面", dlg.layout().indexOf(btn) == dlg.layout().indexOf(dlg.privacy) + 1)
        before = len(opened)
        btn.click()
        check(f"{name}：按了打開 AI 助手設定", opened[before:] == ["AIDialog"], str(opened[before:]))
        check(f"{name}：存完回來按鈕藏起來", not btn.isVisibleTo(dlg))
        check(f"{name}：灰字不再寫 AI 沒開", "AI 助手沒開" not in dlg.privacy.text(), dlg.privacy.text())
        dlg.close()

    # ----- 4 -----
    win.config_data[aiassist.CONFIG_KEY] = copy.deepcopy(CLOUD)
    win.config_data["qt_privacy"] = {"local_only": True}
    dlg = win.open_ai_cuts()
    check("只限本機擋雲端：灰字寫原因", "只限本機" in dlg.privacy.text(), dlg.privacy.text())
    check("只限本機擋雲端：不顯示按鈕", not dlg.setup_btn.isVisibleTo(dlg))
    dlg.close()
    win.config_data["qt_privacy"] = {"local_only": False}

    # ----- 5 -----
    from gui_qt import ai_cuts  # noqa: E402
    from PySide6.QtWidgets import QWidget  # noqa: E402
    win.config_data[aiassist.CONFIG_KEY] = copy.deepcopy(aiassist.DEFAULT)
    host = QWidget()
    lone = ai_cuts.AICutsDialog(p, host)
    check("主視窗沒有 AI 設定可開：不顯示按鈕", not lone.setup_btn.isVisibleTo(lone)
          and "現在不能用" in lone.privacy.text())
    lone.close()
    win.close()

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)

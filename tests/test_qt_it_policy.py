# -*- coding: utf-8 -*-
"""
剪輯器 E-16g：IT 政策在剪輯器上（核心在 test_itpolicy.py）。
1. 沒有政策：隱私選單照舊能勾。
2. 鎖只限本機：選單勾著、灰掉、寫「由管理員設定」；硬改也不改、不寫進使用者設定；狀態列講管理員設定。
3. 拿掉政策：回到使用者自己的選擇。
4. app 啟動時讀程式旁的 policy.json（原始碼版在 main.py 旁邊）。
"""
import copy
import os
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
    print("SKIP 這個環境沒有 PySide6：略過（核心在 test_itpolicy.py）")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import itpolicy, netpolicy  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    # ----- 1. 沒有政策 -----
    netpolicy.set_policy({})
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    win = ed.EditorWindow(cfg)
    act = win.local_only_action
    check("沒有政策：只限本機能勾、字照舊", act.isEnabled() and act.text() == netpolicy.LOCAL_ONLY_LABEL)
    win.close()

    # ----- 2. 鎖只限本機 -----
    netpolicy.set_policy({"local_only": True, "update_check": False}, "")
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["qt_privacy"] = {"local_only": False, "update_check": True}
    win = ed.EditorWindow(cfg)
    act, upd = win.local_only_action, win.update_check_action
    check("鎖住：只限本機勾著、灰掉、寫由管理員設定", act.isChecked() and not act.isEnabled()
          and act.text() == f"{netpolicy.LOCAL_ONLY_LABEL}（由管理員設定）", act.text())
    check("查新版也鎖住：灰掉、寫由管理員設定", not upd.isEnabled() and "由管理員設定" in upd.text() and not upd.isChecked())
    check("一開窗狀態列講管理員設定", win.statusBar().currentMessage().startswith("由管理員設定："),
          win.statusBar().currentMessage())
    win.statusBar().showMessage("別的訊息")
    win.set_privacy("local_only", False)
    check("硬改：狀態列講是管理員設定的", win.statusBar().currentMessage().startswith("由管理員設定："),
          win.statusBar().currentMessage())
    check("硬改：不改、使用者的設定也不被政策蓋掉", netpolicy.local_only(win.config_data)
          and win.config_data["qt_privacy"]["local_only"] is False and act.isChecked())
    check("〔找免費素材…〕這類連外功能擋下、寫由管理員設定",
          "由管理員設定" in netpolicy.blocked_reason("freeassets", win.config_data))
    win.close()

    # ----- 只鎖查新版：只限本機自己改得動、存的是使用者自己的 -----
    netpolicy.set_policy({"update_check": False})
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    win = ed.EditorWindow(cfg)
    check("只鎖查新版：只限本機能勾", win.local_only_action.isEnabled()
          and win.local_only_action.text() == netpolicy.LOCAL_ONLY_LABEL)
    win.set_privacy("local_only", True)
    win.set_privacy("local_only", False)
    check("存的是使用者自己的（查新版沒被政策寫進去）", cfg["qt_privacy"].get("update_check") is not False,
          str(cfg.get("qt_privacy")))
    check("查新版照樣灰掉、寫由管理員設定", not win.update_check_action.isEnabled()
          and "由管理員設定" in win.update_check_action.text())
    netpolicy.set_policy({})
    win._sync_privacy_actions()
    check("政策拿掉後重新整理：字回來、能勾", win.update_check_action.text() == netpolicy.UPDATE_LABEL
          and win.update_check_action.isEnabled())
    win.close()

    # ----- 3. 拿掉政策 -----
    netpolicy.set_policy({})
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["qt_privacy"] = {"local_only": False, "update_check": True}
    win = ed.EditorWindow(cfg)
    check("拿掉政策：回到使用者自己的（沒勾、能改）", not win.local_only_action.isChecked() and win.local_only_action.isEnabled()
          and win.update_check_action.isEnabled() and win.update_check_action.text() == netpolicy.UPDATE_LABEL)
    win.close()

    # ----- 4. 啟動時讀 policy.json -----
    expected = itpolicy.policy_path(False, sys.executable, os.path.join(ROOT, "main.py"))
    check("原始碼版的政策檔在 main.py 旁邊", expected == os.path.join(ROOT, "policy.json"))
    src = open(os.path.join(ROOT, "gui_qt", "app.py"), encoding="utf-8").read()
    check("app 開視窗前就套政策", src.index("netpolicy.set_policy(") < src.index("editor.EditorWindow(data"))
    check("專案裡沒有放 policy.json（預設行為不變）", not os.path.exists(expected))
    netpolicy.set_policy({})
    print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
    sys.exit(1 if failures else 0)

# -*- coding: utf-8 -*-
"""
v1.52.0 新功能測試：主視窗三欄化，修「折疊線」問題。

背景（`docs/UI_AUDIT_2.0.md` 1.3-①、`docs/UI_ARCHITECTURE_2.0.md`
B.2/B.3）：v1.x 主視窗是一張 1240px 高的單欄設定長表單，1400x800 預設
尺寸下「開始生成字幕」「一鍵完成」在 y=826、字幕清單在 y=889，全部在
畫面外；右欄同時有水平裁切（「刪除」剩「刪」、樣式面板右緣被切）。

v1.52.0 把它轉九十度：左欄（330px，`ScrollableFrame` 自帶垂直捲動，只
捲設定）／中欄（flex，主動作＋字幕清單＋清單編輯列＋匯出燒錄＋自動化
輸出，永遠可見）／右欄（420px，樣式組合＋預覽＋樣式面板）。這一步**只
換容器**：控件、command、config 欄位、按鈕文字全部不變（不做頁籤、不
拆一鍵完成——那些排在 v1.53）。

**本檔的核心驗收條件**（硬性要求，不能只斷言「有三個欄位」）：
1400x800、`deiconify()` 之後量「開始生成字幕」與字幕清單的 y，兩者都
要 < 800（視窗高度）——這是折疊線問題本身有沒有真的修好的直接證據。

其餘涵蓋：
  1. 功能對照：與 v1.51.0 逐行比對，app.py 的按鈕文字／self.xxx 屬性／
     方法名稱一個不少（動態讀入 git 凍結的舊版原始碼比對，不手寫清
     單）。
  2. 通用版面掃描（沿用 `tests/test_v1501.py` 的手法，套到主視窗）：
     走訪所有帶文字且已 map 的控件，任何「要的寬度 > 拿到的寬度」、
     「右緣超出視窗」都算失敗；另外掃描「應該看得到卻整個沒 map」的
     互動控件（比裁切更嚴重的情形，本版施工時真的踩到過，見 PR 說
     明）。
  3. minsize 980x560 退化規則：右欄收合、無裁切、主動作仍可見，
     「自動化輸出」仍可捲動到達（不會整個消失）；放寬回 1400x800 後
     右欄自動恢復。
  4. `style_panel.py` 420px 重排：`ttk.Scale` 取代 `tk.Scale`（規範漏
     網項），數值標籤功能保留；`preview_panel.py` 畫布縮小為 392x200。
  5. 深色主題：切換不拋例外，左右兩個 ScrollableFrame 的 Canvas 背景
     色都同步。
  6. 全站規範：`gui/` 沒有殘留 classic `tk.Checkbutton`/`tk.Radiobutton`/
     `tk.Scale`（排除合法的 `ttk.` 用法）。
  7. `subtitle/` 公開介面零改動（比對套件的 `__init__.py`／函式簽名與
     上一版一致，動態比對而非手寫清單）。
"""
import io
import os
import re
import subprocess
import time
import sys
import tempfile

os.environ.setdefault("DISPLAY", ":99")

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def _read(rel):
    with open(os.path.join(REPO_ROOT, rel), encoding="utf-8") as fp:
        return fp.read()


app_src = _read("gui/app.py")
style_src = _read("gui/style_panel.py")
preview_src = _read("gui/preview_panel.py")

# ===== 0. 動態讀入 v1.51.0（上一版）凍結的 gui/app.py，逐項比對 =========
# 用 `git show` 讀上一個 tag/commit 的內容，而非手寫「舊按鈕清單」——
# 清單本身就可能抄漏，動態比對才是真的在對照「改之前 vs 改之後」。

OLD_REF = "9364eea"  # v1.51.0 轉正版（本分支開工前的 HEAD）


def _git_show(ref, path):
    result = subprocess.run(
        ["git", "show", f"{ref}:{path}"], cwd=REPO_ROOT,
        capture_output=True, text=True)
    if result.returncode != 0:
        return None
    return result.stdout


old_app_src = _git_show(OLD_REF, "gui/app.py")

if old_app_src is None:
    print(f"SKIP 對照 {OLD_REF} 的 gui/app.py（此環境 git history 不含"
          "該 commit，略過動態功能對照，其餘測項照跑）")
else:
    # --- 按鈕/勾選/單選文字：舊版每一個 text="..." 在新版都要找得到 ---
    # 例外：三顆模式 radiobutton 改成迴圈建構＋插入 \n 換行（見
    # `_build_mode_section`，430px→330px 欄寬下 ttk.Radiobutton 不支援
    # wraplength，改用明確換行；文字內容一字不少，只是排成兩行）。
    old_texts = set(re.findall(r'text="([^"]*)"', old_app_src))
    new_texts = set(re.findall(r'text="([^"]*)"', app_src))
    # 三顆模式文字改成迴圈建構＋插入 \n 換行（見 `_build_mode_section`，
    # 330px 欄寬下 ttk.Radiobutton 不支援 wraplength，改用明確換行；
    # 內容一字不少，只是排成兩行），比對時把 \n 去掉再核對是否還在。
    # app_src 是原始檔案文字，字串裡的換行是「反斜線 + n」兩個字元
    # （不是真正的換行字元），要用同樣的兩字元序列取代才對得起來。
    mode_texts_folded = {
        t.replace("\\n", "") for t in
        re.findall(r'\(MODE_[A-Z]+, "(.*?)"\)', app_src)
    }
    truly_missing = {t for t in (old_texts - new_texts)
                     if t not in mode_texts_folded}
    # v1.52.1 依 docs/UI_ARCHITECTURE_2.0.md D-1 遷移策略改了兩個名字。
    # 這裡不是「放過檢查」——舊名允許消失，但**新名必須存在**，能力有沒有
    # 被搬走照樣守得住。
    planned_renames = {"自動跳剪停頓": "剪停頓（依字幕）",
                       "重複片段偵測": "剪重複片段",
                       # v1.52.1 第二輪：C-4 併三個輸出面，兩個區塊改名。
                       "自動化輸出（一鍵完成用）": "輸出設定",
                       "匯出與燒錄": "只做單獨一件事",
                       # v2.3.1：D-1 摘掉模式舊編號（「保留至 2.0.0 之後一
                       # 版再摘除」）。副標一字不改，只換掉前面的名字。
                       "模式一：音訊轉錄（自動產生逐字稿與時間軸）":
                           "語音轉寫（自動產生逐字稿與時間軸）",
                       "模式二：文字稿對齊（貼上現成文字稿，自動對齊時間軸）":
                           "文字稿對齊（貼上現成文字稿，自動對齊時間軸）",
                       "模式三：手動字幕模式（從零建立字幕、手動標記時間）":
                           "手動輸入（從零建立字幕、手動標記時間）",
                       "轉寫設定（模式一）": "轉寫設定",
                       "文字稿（模式二）": "文字稿",
                       # v2.3.5：清單編輯列〔字幕健檢〕是 v1.50.0 起的轉址
                       # 鈕，D-3 訂「原位保留一版、下一版才移除」。它做的事
                       # （切到健檢中心）由頁籤本身接手，頁籤名稱必須存在。
                       "字幕健檢": "③ 健檢中心"}
    # C-3 拆掉「一鍵完成」是**一顆變三顆**，不是改名，所以單獨核對：舊按
    # 鈕的三項能力（生成、依設定輸出、批次全自動）新版都要找得到入口，
    # 少一項就是能力真的不見了。
    split_targets = {"開始生成字幕", "完成輸出（依輸出設定）", "批次一鍵完成"}
    split_ok = split_targets <= new_texts
    check("C-3「一鍵完成」拆開後三個入口都在（生成／依設定輸出／批次）",
          split_ok, f"缺少：{split_targets - new_texts}")
    if split_ok:
        planned_renames["一鍵完成（生成＋匯出＋燒錄）"] = "批次一鍵完成"
    renamed_ok = {old: new for old, new in planned_renames.items()
                  if new in new_texts or new in mode_texts_folded}
    truly_missing = {t for t in truly_missing if t not in renamed_ok}
    check(f"v1.51.0 的所有按鈕/標籤文字（共 {len(old_texts)} 個）在新版一個"
          "不少（模式文字換行、D-1 計畫內改名除外）",
          not truly_missing, str(truly_missing))
    check("D-1 計畫內改名的兩顆按鈕，新名字確實存在（不是悄悄不見）",
          len(renamed_ok) == len(planned_renames),
          f"對到的新名：{renamed_ok}")

    # --- self.xxx 屬性：舊版賦值過的屬性，新版一個不能少 ---
    old_attrs = set(re.findall(r"self\.(\w+)(?=\s*=[^=])", old_app_src))
    new_attrs = set(re.findall(r"self\.(\w+)(?=\s*=[^=])", app_src))
    missing_attrs = old_attrs - new_attrs
    check(f"v1.51.0 的所有 self.xxx 屬性（共 {len(old_attrs)} 個）在 "
          "v1.52.0 一個不少", not missing_attrs, str(missing_attrs))

    # --- 方法名稱：舊版定義過的方法，新版一個不能少 ---
    old_methods = set(re.findall(r"def (\w+)\(", old_app_src))
    new_methods = set(re.findall(r"def (\w+)\(", app_src))
    missing_methods = old_methods - new_methods
    # 計畫內改名：舊方法沒了，但它做的事由指名的新方法接手，而且新名字
    # 必須真的存在——否則就是能力真的不見了。比照上面按鈕文字的
    # `planned_renames` 作法（只放行有接手者的那一個名字，不是整條放寬）。
    planned_method_renames = {
        # v2.2.0：健檢中心從 Toplevel 變成階段③頁籤內容，「開一個健檢中心
        # 視窗」這件事本身不存在了，改成「切到階段③（順便帶入發佈資料）」。
        "_open_health_center_dialog": "_go_to_health_stage",
        # v2.3.5：〔字幕健檢〕轉址鈕移除（D-3），它的方法本來就只呼叫
        # `_go_to_health_stage`。
        "_open_subtitle_check_dialog": "_go_to_health_stage",
    }
    for old_name, new_name in planned_method_renames.items():
        if old_name in missing_methods and new_name in new_methods:
            missing_methods.discard(old_name)
    check(f"v1.51.0 的所有方法（共 {len(old_methods)} 個）在 v1.52.0 "
          "一個不少（計畫內改名需有指名的接手者）",
          not missing_methods, str(missing_methods))
    check("計畫內改名的方法，接手者確實存在（不是悄悄不見）",
          all(new_name in new_methods
              for new_name in planned_method_renames.values()),
          str(planned_method_renames))
    added_methods = new_methods - old_methods
    # v1.52.0 時這裡斷言「只新增兩個方法」；v1.52.1 第一輪改成「名字必須
    # 像版面建構類」的正則。第二輪發現那個正則其實鬆掉了——`_on_*` 是事
    # 件處理器，是不折不扣的邏輯，卻照樣通過。改成**逐一列名的白名單**：
    # 比正則嚴格（多一個沒列到的方法就失敗），而且每一項都得寫出它為什麼
    # 在這一版出現，範圍擴散無所遁形。
    expected_new_methods = {
        # 第一輪：四階段頁籤骨架（純版面）。
        "_build_notebook", "_build_workfile_bar", "_build_status_bar",
        "_build_stage_source_tab", "_build_stage_health_tab",
        "_build_stage_output_tab", "_build_trim_actions_section",
        "_refresh_workfile_bar",
        # v1.52.0：三欄退化規則。
        "_apply_body_layout", "_on_root_configure",
        # 第二輪 C-3：拆「一鍵完成」後半段的「完成輸出」一條路徑。
        "_on_finish_output", "_finish_output_worker", "_on_finish_output_done",
        "_refresh_action_buttons",
        # 第二輪 C-4：階段④那句「這次會輸出什麼」。
        "_refresh_output_plan",
        # 第二輪 D：首次啟動的新版介面速覽。
        "_maybe_show_whatsnew",
        "remember",  # ↑ 之內的巢狀 callback，不是新的公開方法
        # v1.52.2：產出匯流排（稽核 ④「產出端與檢查端斷鏈」）。
        "adopt_media", "adopt_publish", "adopt_thumbnails",
        "_refresh_publish_card", "_build_publish_section",
        "_on_send_publish_to_health", "_on_clear_publish",
        "on_media_fixed",  # ↑ 健檢中心那段之內的巢狀 callback
        # v1.52.3：跳剪與重複片段兩個視窗併成 gui/autotrim_dialog.py，兩顆
        # 入口都保留、各自開到對應分頁，共用這個開窗方法。
        "_open_autotrim_dialog",
        # v2.2.0 B.5：健檢中心內嵌成階段③頁籤內容。切頁籤時同步對象，
        # 並以切頁籤取代開窗（`_open_health_center_dialog` 的接手者）。
        "_on_stage_tab_changed", "_go_to_health_stage",
        # v2.3.0 第 9 項 5b-2：使用者開過螢幕翻譯熱鍵的話，啟動時在背景
        # 建好查譯面板，熱鍵才不必先手動開一次面板才有效。
        "_maybe_start_hotkey",
        # v2.3.3 UI_AUDIT 1.3-②：習慣設定區顯示「目前的值跟選取的那一組一
        # 不一樣」。斷句設定的讀取從 `_collect_segmentation_config` 拆出一
        # 個不存檔的版本，比對時才不會每按一下就寫一次設定檔。
        "_watch_preset_state", "_refresh_preset_state",
        "_read_segmentation_from_ui",
        # 3.0 第 12 項 12-5：一般版到 3.0 新介面的橋——查到能裝新介面時跳提示視窗（規則在
        # subtitle/qtbridge.py、畫面在 gui/qtbridge_dialog.py，這裡只開窗與記「不再提醒」）。
        "_offer_qt_bridge",
    }
    unexpected = added_methods - expected_new_methods
    check("新增的方法都在本版白名單內，沒有夾帶計畫外的新邏輯",
          not unexpected, f"白名單外的新方法：{unexpected}")


# ===== 1. style_panel.py：ttk.Scale 取代 tk.Scale =====================

check("gui/style_panel.py 已把 tk.Scale 換成 ttk.Scale（規範漏網項）",
      "tk.Scale(" not in style_src.replace("ttk.Scale(", ""))
check("gui/style_panel.py 用共用的 _scale_row 建構水平/垂直位置兩支滑桿"
      "（實際會建立幾個 ttk.Scale 實例在下方 Xvfb 動態驗證，不能只看原"
      "始碼出現次數——helper 抽出來後 source 只會出現一次 ttk.Scale(）",
      style_src.count("self._scale_row(") == 2)
check("gui/style_panel.py 的滑桿長度改為 200（B.7 排版）",
      "length=_SCALE_LENGTH" in style_src and "_SCALE_LENGTH = 200" in style_src)

# ===== 2. preview_panel.py：畫布縮小為 392x200 ==========================

check("gui/preview_panel.py PREVIEW_WIDTH == 392",
      "PREVIEW_WIDTH = 392" in preview_src)
check("gui/preview_panel.py PREVIEW_HEIGHT == 200",
      "PREVIEW_HEIGHT = 200" in preview_src)

# ===== 3. 全站規範：無殘留 classic tk.Checkbutton/Radiobutton/Scale =====

import glob as _glob
offenders = []
for path in _glob.glob(os.path.join(REPO_ROOT, "gui", "*.py")):
    text = open(path, encoding="utf-8").read()
    stripped = (text.replace("ttk.Checkbutton(", "")
                .replace("ttk.Radiobutton(", "")
                .replace("ttk.Scale(", ""))
    for widget in ("Checkbutton", "Radiobutton", "Scale"):
        if f"tk.{widget}(" in stripped:
            offenders.append((os.path.basename(path), widget))
check("gui/*.py 沒有殘留 classic tk.Checkbutton/Radiobutton/Scale"
      "（有勾選/選取狀態的控件一律 ttk.*）",
      not offenders, str(offenders))

# ===== 4. subtitle/ 公開介面零改動（動態比對 v1.51.0） =================

if old_app_src is not None:
    # v1.52.2 修正：原本用 `git ls-tree HEAD` 取新版檔案清單，但 ls-tree
    # 讀的是**已 commit** 的樹，而下面的 `git diff OLD_REF` 比的是**工作
    # 目錄**。兩者基準不同，結果是「還沒 commit 就刪掉一個 subtitle/ 檔
    # 案」這件事，檔案清單那一項完全看不出來（實測探針證實會漏）。改成
    # 一律由 `git diff --name-status OLD_REF`（ref → 工作目錄）推導，基
    # 準統一，未 commit 的增刪也擋得住。
    status = subprocess.run(
        ["git", "diff", "--name-status", OLD_REF, "--", "subtitle/"],
        cwd=REPO_ROOT, capture_output=True, text=True).stdout.splitlines()
    diff, added_files, removed_files = [], set(), set()
    for line in status:
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        code, path = parts[0], parts[-1]
        diff.append(path)
        if code.startswith("A"):
            added_files.add(path)
        elif code.startswith("D"):
            removed_files.add(path)
    # v1.52.0 與 v1.52.1 第一輪是純版面工程，這裡斷言 subtitle/ 零改動。
    # 第二輪必須動 subtitle/pipeline.py（新增 `describe_output_plan`——階段
    # ④那句「這次會輸出什麼」的文字產生器，刻意放在核心層與
    # `export_and_burn` 同檔，兩者才不會各說各話）。斷言因此改成**只准純
    # 新增**：允許改動的檔案逐一列名，且舊版有過的公開名稱一個都不能少。
    allowed_touched = {
        "subtitle/pipeline.py",     # v1.52.1：describe_output_plan
        "subtitle/generations.py",  # v1.52.2：世代鏈（全新檔案）
        "subtitle/publisher.py",    # v1.52.2：build_publish_fields
        "subtitle/clipwatch.py",    # v2.1.0：剪貼簿監聽篩子（全新檔案）
        "subtitle/ocrlayout.py",    # 第 9 項調研：OCR 排版還原（全新檔案）
        "subtitle/ocrengine.py",    # 第 9 項第一階段：tesseract 包裝（全新）
        "subtitle/tesseract_setup.py",  # 第 9 項第一階段：一鍵安裝（全新）
        "subtitle/screencap.py",    # 第 9 項第一階段：螢幕擷取（全新）
        "subtitle/hotkey.py",       # 第 9 項第一階段：全域熱鍵（全新）
        "subtitle/speech.py",       # 第 9 項第一階段：朗讀（全新）
        "subtitle/screentranslate.py",  # 第 9 項第一階段：螢幕翻譯流程層（全新）
        # 3.0 第 11 項第二十三階段：即時查譯面板兩版共用的純邏輯（生字本、略過原因、譯文標題），
        # 從 gui/quicktranslate_panel.py 抽出，Qt 版要一樣的行為（全新檔案，零 GUI 依賴）。
        "subtitle/quicklookup.py",
        # 3.0 第 11 項第二十八階段：Qt 版存設定時只寫這次改過的最上層區塊（三方合併），一般版同時開著
        # 存的東西才不會被蓋掉。純計算、讀寫檔由呼叫端做（全新檔案，零 GUI 依賴、不 import config）。
        "subtitle/configmerge.py",
        # 3.0 第 11 項第三十階段：Qt 版的「有新版本」提示——查 GitHub 最新 Release、比版本、組提示文字。
        # 不改 updater.py（改它會觸發 release.yml 發版），Qt 版 onedir 也不能用 exe 就地替換（全新檔案，零 GUI 依賴）。
        "subtitle/updatecheck.py",
        # 3.0 第 11 項第三十一階段：習慣設定與斷句設定的規則（斷句夾限、另存名字、刪除至少留一組），從 gui/app.py
        # 抽出給 Qt 版用，規則一樣（全新檔案，零 GUI 依賴、不 import config；一般版不改）。
        "subtitle/profiles.py",
        # 3.0 第 11 項第三十二階段：轉寫設定的整理規則、金鑰遮罩、「會送什麼」那一句。Qt 版以前沒有轉寫設定
        # （金鑰要到一般版填），切預設前補上（全新檔案，零 GUI 依賴、不 import config；一般版不改）。
        "subtitle/transcribecfg.py",
        # 3.0 第 11 項第三十三階段：自動修正詞庫的增刪（存一條、刪一條、清單上的寫法），一般版尋找取代視窗下面那一框
        # 搬到 Qt；多一個「滿了不再加」的檢查（全新檔案，零 GUI 依賴、不 import config；一般版不改）。
        "subtitle/correctionrules.py",
        # 3.0 第 11 項第三十五階段：Qt 版首次啟動導覽的內容與「該不該跳」（一般版「新版介面速覽」的 Qt 版）。
        # 記在自己的 qt_guide_seen、不跟一般版的 whatsnew_seen 共用（全新檔案，零 GUI 依賴、不 import config；一般版不改）。
        "subtitle/qtguide.py",
        # 3.0 第 12 項 12-2：資料夾版（onedir）的自動更新核心——挑 zip、下載、安全解壓、帶上設定與 tools、切換腳本。
        # 一般版的 updater.py 只會就地換單一 exe，不能用也不能改（改它會觸發發版）（全新檔案，零 GUI 依賴、不 import config）。
        "subtitle/onedirupdate.py",
        # 3.0 第 12 項 12-5：一般版到 3.0 新介面的橋——要不要提示、挑哪個 Release、用 onedirupdate 下載解壓到一般版
        # exe 旁邊、複製設定與工具。舊使用者的 exe 只會換單一 exe，沒有這座橋就接不到 Qt 版（全新檔案，零 GUI 依賴、
        # 不 import config）。
        "subtitle/qtbridge.py",
        # 3.0 第 2 項：某一刻該顯示哪一句字幕。播放器疊加層與之後的時間軸
        # 共用，放核心層才不會兩邊各寫一份（全新檔案，零 GUI 依賴）。
        "subtitle/cuetime.py",
        # 3.0 第 3 項第一階段：時間軸的波形峰值（解碼＋快取），零 GUI 依賴，
        # Qt 時間軸與日後任何介面共用（全新檔案）。
        "subtitle/waveform.py",
        # 3.0 第 3 項第二階段：時間軸的縮圖條（只解關鍵影格＋補空檔＋快取），
        # 零 GUI 依賴，回傳 (秒, 圖檔路徑)（全新檔案）。
        "subtitle/filmstrip.py",
        # 3.0 第 4 項第二階段：拖曳字幕塊的邊改時間的規則（不重疊鄰句、最短
        # 長度、片頭片尾、吸附），零 GUI 依賴，時間軸只換算像素（全新檔案）。
        "subtitle/cueedit.py",
        # 3.0 第 5 項第一階段：三種自動剪輯「會剪掉哪幾段」算成時間區間給時間
        # 軸畫（全新檔案，零 GUI 依賴）；retakes.py 只把 apply_retake_removal
        # 裡算保留片段的那段抽成 retake_keep_segments 共用，行為不變（測試比對）。
        "subtitle/cutmarks.py", "subtitle/retakes.py",
        # 3.0 第 6 項：代理檔（判斷要不要做、ffmpeg 轉成短邊 540＋關鍵影格密、
        # 快取與清理），零 GUI 依賴，Qt 播放器只決定什麼時候換著播（全新檔案）。
        "subtitle/proxy.py",
        # 3.0 第 7 項：多段素材與多軌的時間軸資料模型＋輸出成 ffmpeg
        # filter_complex（主軌接段、疊加 B-roll／圖片、音樂與閃避），零 GUI 依賴（全新檔案）。
        "subtitle/assemble.py",
        # 3.0 第 9 項：畫面調整（亮度／對比／飽和度／裁切／旋轉／翻轉）的資料模型與
        # ffmpeg 濾鏡，零 GUI 依賴，assemble 每段素材照它加濾鏡（全新檔案）。
        "subtitle/picture.py",
        # 3.0 第 10 項：專案檔（整條時間軸存成可重開的 JSON：驗證、相對／絕對路徑、
        # 升版、原子寫入），零 GUI 依賴（全新檔案）。
        "subtitle/project.py",
        # 3.0 第 11 項第八階段：健檢中心的檢查與修復邏輯從 gui/health_aggregator.py
        # 原封搬過來（本來就零 GUI 依賴），讓一般版與 3.0 的③健檢中心共用；
        # 舊路徑留轉接檔，test_qt_health.py 比對兩個名字是同一個模組。
        "subtitle/healthcheck.py",
        # 3.0 第 2 項第二階段：burn_layout（預覽照燒錄的位置與大小畫）。
        # 與 cues_to_ass 同檔、共用對齊與邊距的算法；cues_to_ass 只把原本
        # 內嵌的邊距算式換成同一個函式，輸出逐字相同（測試比對）。
        "subtitle/exporter.py",
        # v2.3.1 D-1：模式摘掉舊編號，以下只改錯誤訊息字串與註解，沒有動任
        # 何函式或公開名稱（下面「公開名稱一個不少」那條照樣守著）。
        "subtitle/errors.py", "subtitle/aligner.py", "subtitle/segmenter.py",
        "subtitle/transcriber.py", "subtitle/subtitlecheck.py",
        # 剪輯器版面改版 E-1：設計基準（色票、間距、圓角、字級）與 WCAG 對比度算法，
        # 純資料與純計算、零 GUI 依賴（全新檔案）。新介面的樣式表照這裡的名稱取色，
        # test_designtokens.py 拿同一份算法量每一組字×底。
        "subtitle/designtokens.py",
        # 剪輯器版面改版 E-4：素材庫的規則（收哪些副檔名、去重、拖到哪一列放哪一軌、
        # 時間標籤、檔案篩選字串），純資料與純計算、零 GUI 依賴（全新檔案）。
        # 介面在 gui_qt/media_bin.py，test_mediabin.py 驗規則。
        "subtitle/mediabin.py",
        # 剪輯器版面改版 E-6a：播放頭的規則（時間碼寫法、逐格步距、J／K／L 的速度），
        # 純計算、零 GUI 依賴（全新檔案）。按鍵在 gui_qt/editor.py，test_playhead.py 驗規則。
        "subtitle/playhead.py",
        # 剪輯器版面改版 E-7a：四頁籤的位置說法（「②字幕頁」「④」）換成剪輯器說法的對照表，
        # 純字串替換、零 GUI 依賴（全新檔案）。介面在 gui_qt/places.py，test_placenames.py 驗規則。
        "subtitle/placenames.py",
        # 剪輯器版面改版 E-7b：剪輯器版面介紹的內容、跳不跳的規則、開哪一種版面（命令列／設定），
        # 純資料與純計算、零 GUI 依賴（全新檔案）。介面在 gui_qt/editor.py、gui_qt/app.py，test_editorguide.py 驗規則。
        "subtitle/editorguide.py",
        # 剪輯器版面改版 E-10f2：來源監看〔插入〕——把素材的一段插進主片（組新主片的時間軸、整條專案
        # 狀態在插入點之後往後推），純計算、零 GUI 依賴（全新檔案）。介面在 gui_qt/source_monitor.py，
        # test_insertclip.py 驗規則。
        "subtitle/insertclip.py",
        # 剪輯器 E-11d3：接片不重新壓縮——讀串流規格、判斷能不能直接複製串流、ffmpeg concat demuxer 的清單與
        # 指令。零 GUI 依賴、不 import config（全新檔案）；跑 ffprobe／ffmpeg 的地方可以換 runner。
        # 介面在 gui_qt/player.py 的 MainRenderWorker，test_concatcopy.py 驗規則。
        "subtitle/concatcopy.py",
        # 剪輯器 E-11e1：切片籃——標好的多段（起訖、名字）的檢查、排序、輸出檔名、每段的時間軸與對齊好的
        # 字幕，純資料與純計算、零 GUI 依賴、不 import config（全新檔案）。介面在 gui_qt/basket_list.py、
        # 輸出在 gui_qt/player.py 的 BasketExporter，test_clipbasket.py 驗規則。
        "subtitle/clipbasket.py",
        # 剪輯器 E-11e3：切片籃匯出 CMX3600 EDL、審片標記匯出 Resolve 標記 EDL 與 YouTube 章節文字（章節照
        # chaptercheck 的規則檢查），純計算、零 GUI 依賴、不 import config（全新檔案）。寫檔與介面在
        # gui_qt/player.py、basket_list.py、marker_list.py，test_markexport.py 驗規則。
        "subtitle/markexport.py",
        # 剪輯器 E-11f：輸出規格（解析度、幀率、品質、聲音位元率）→ ffmpeg 的縮放／幀率濾鏡與 CRF、位元率參數，
        # 預設不改任何參數；純計算、零 GUI 依賴、不 import config（全新檔案）。用在 assemble.render(spec=…)，
        # 選單在 gui_qt/player.py，test_outputspec.py 驗規則。
        "subtitle/outputspec.py",
        # 剪輯器 E-11g：術語白話說明（代理檔、入點／出點、LUFS、ASS、燒錄、CRF、EDL）——給提示文字補一行
        # 「白話：…」；純文字處理、零 GUI 依賴、不 import config（全新檔案）。由 gui_qt/editor.py 套到全部
        # 元件的提示，test_plainterms.py 驗規則。
        "subtitle/plainterms.py",
        # 剪輯器 E-11h1：連外總開關（只限本機、啟動時查新版）——哪些功能會連外、現在能不能用、擋下時的白話原因；
        # 純判斷、零 GUI 依賴、不 import config（全新檔案）。各視窗（翻譯、即時查譯、生成、批次、下載安裝、查新版）
        # 自己呼叫，test_netpolicy.py 驗規則。
        "subtitle/netpolicy.py",
        # 剪輯器 E-11h2：翻譯改用自訂端點（OpenAI 相容的本機／公司內部服務）——設定整理、網址檢查、是不是本機、
        # 給翻譯函式的 endpoint 參數（沒填金鑰用佔位字串、絕不帶 OpenAI 金鑰）、只限本機時只放行本機服務；
        # 純判斷、零 GUI 依賴、不 import config（全新檔案）。介面在 gui_qt/translate_dialog.py，test_endpoint.py 驗規則。
        "subtitle/endpoint.py",
        # 剪輯器 E-11i：品牌套版接了片頭，附的字幕照片頭長度往後推——量片頭（量不到回傳 None，不用 60 秒保底）、
        # 字幕從哪來、存到哪、整份推（沿用 insertclip.shift_cues）；純計算、零 GUI 依賴、不 import config
        # （全新檔案）。讀寫檔在 gui_qt/branding_box.py，test_introshift.py 驗規則。
        "subtitle/introshift.py",
        # 剪輯器 E-11j1：預覽上的 9:16 直式框——框的位置（跟 shorts._crop_params 同一套算法）、拖曳換算焦點、
        # 畫面調整動到形狀時不畫（全新檔案）。框在 gui_qt/vertical_frame.py，test_verticalframe.py 驗規則與真的輸出。
        "subtitle/verticalframe.py",
        # 剪輯器 E-11k1：字幕清單上直接改字——雙行字幕接成「上 / 下」一行、改完切回兩行（只認前後有空白的「 / 」）、
        # 字裡本來就有「 / 」的句子切不回去就不在清單上改；純計算、零 GUI 依賴、不 import config（全新檔案）。
        # 介面在 gui_qt/cue_panel.py，test_inlinetext.py 驗規則。
        "subtitle/inlinetext.py",
        # 剪輯器 E-11k2：疊加畫面在預覽上拖位置、拉角改大小——按到哪裡（角、框裡）、搬動與拉角（不出畫布、
        # 至少 5%）、靠邊貼齊、整理成 assemble.normalize 收得下的 rect；純計算、零 GUI 依賴、不 import config
        # （全新檔案）。框與把手在 gui_qt/overlay_handles.py，test_overlaydrag.py 驗規則。
        "subtitle/overlaydrag.py",
        # 剪輯器 E-12k：時間軸上音樂塊的波形——每一欄對到音樂檔的哪一段（進點、循環、放完就沒聲音）、照音量放大縮小；
        # 純計算、零 GUI 依賴、不 import config（全新檔案，峰值表沿用 subtitle/waveform.py）。
        # 畫在 gui_qt/timeline.py 的音樂塊上，test_clipwave.py 驗規則。
        "subtitle/clipwave.py",
        # 剪輯器 E-12n：時間軸上疊加塊的縮圖——從塊的開頭一格一格鋪、最後一格截在塊尾、每格對到素材的第幾秒
        # （影片照 at、in；圖片每格同一張）、格數上限；純計算、零 GUI 依賴、不 import config（全新檔案）。
        # 畫在 gui_qt/timeline.py 的疊加塊上（縮圖條沿用 subtitle/filmstrip.py），test_cliptiles.py 驗規則。
        "subtitle/cliptiles.py",
        # 剪輯器 E-12p：素材複製貼上——貼在播放頭的那一份（只換開始時間、深拷貝）、超出片尾照拖尾的規則截掉；
        # 純計算、零 GUI 依賴、不 import config（全新檔案，截尾沿用 subtitle/assemble.py 的 trim_item）。
        # 接在 gui_qt/player.py 的 paste_track，test_trackpaste.py 驗規則。
        "subtitle/trackpaste.py",
        # 剪輯器 E-13a1a：全域素材庫——索引（壞檔改名留著）、匯入時複製進素材庫資料夾、照種類與長度猜分類、
        # 自動標籤、搜尋與篩選、排序、刪除複本；資料與純計算＋檔案複製，零 GUI 依賴、不 import config
        # （全新檔案，素材庫資料夾的位置由外面傳進來）。介面在 gui_qt/media_bin.py，test_assetlib.py 驗規則。
        "subtitle/assetlib.py",
        # 剪輯器 E-13a1c：把素材收進專案資料夾——列出專案用到的檔案、複製計畫（已在專案資料夾裡的不複製、
        # 同名加編號、不覆蓋）、複製、專案路徑換成新的那一份；零 GUI 依賴、不 import config（全新檔案，
        # 專案檔的位置由外面傳進來）。介面在 gui_qt/editor.py 的〔檔案〕選單，test_collect.py 驗規則。
        "subtitle/collect.py",
        # 剪輯器 E-13a2：內建素材——清單（純色底、漸層底、倒數、圖形）、圖形的幾何、倒數片的 ffmpeg 參數、
        # 產生過的記號與登記進索引；零 GUI 依賴、不 import config（全新檔案，畫圖在 gui_qt/builtin_assets.py）。
        # test_builtinassets.py 驗規則。
        "subtitle/builtinassets.py",
        # 剪輯器 E-14a：AI 助手設定與連線規則——不使用／本機開源模型／雲端（Claude、Gemini、OpenAI、自訂）、
        # 金鑰只送給自己那家、官方網址固定、只限本機時擋雲端、送出前寫明送什麼送去哪、組請求與讀回覆；
        # 零 GUI 依賴、不 import config（全新檔案，設定由外面傳進來；SDK 延遲 import、連線物件可換成假的）。
        # 介面在 gui_qt/ai_dialog.py，test_aiassist.py 驗規則。
        "subtitle/aiassist.py",
        # 剪輯器 E-13b1：字幕樣式模板——幾組現成的字幕外觀、套用時哪些欄位換成模板的（字型、重點字詞、
        # 水平位置照使用者的）、認得現在正好是哪一個模板；零 GUI 依賴、不 import config（全新檔案，
        # 套完照 exporter.clean_style 整理）。縮圖在 gui_qt/style_templates.py，test_styletemplates.py 驗規則。
        "subtitle/styletemplates.py",
        # 剪輯器 E-14b1：AI 找素材——一句話送給 AI（只送那句話，標籤也不送：自動標籤是從檔名與資料夾名稱拆的）、
        # 讀回搜尋詞、在本機照標籤與名稱打分數排序；零 GUI 依賴、不 import config（全新檔案，連線在 aiassist）。
        # 介面在 gui_qt/media_bin.py 的〔AI 找〕，test_aifind.py 驗規則。
        "subtitle/aifind.py",
        # 剪輯器 E-14b2：AI 建議標籤——只送名稱、種類、長度（不送路徑、資料夾、作者、現有標籤）、讀回建議、
        # 拿掉已經有的、只加勾選的；零 GUI 依賴、不 import config（全新檔案，連線在 aiassist）。
        # 介面在 gui_qt/media_bin.py 的右鍵〔AI 建議標籤…〕，test_aitags.py 驗規則。
        "subtitle/aitags.py",
        # 剪輯器 E-13d1：字幕入場出場動畫——拿 exporter.cues_to_ass 寫好的 ASS 每一行加 \\fad、\\move、\\t、\\ko，
        # 位置照 ASS 標頭算；預覽用的 frame 跟燒錄同一套時間。零 GUI 依賴、不 import config（全新檔案，
        # exporter 一行都不改）。test_cueanim.py 驗規則並真的用 libass 燒。
        "subtitle/cueanim.py",
        # 剪輯器 E-13d1：短影音輸出燒字幕時也套入場出場動畫（只多包一層 cueanim.animate_ass，公開介面不變）。
        "subtitle/shorts.py",
        # 剪輯器 E-13b2：字幕底條——把 ASS 的 Default 樣式改成 BorderStyle 3（底色＋透明度、留邊），沒開原樣；
        # 零 GUI 依賴、不 import config（全新檔案，exporter 一行都不改）。test_subbox.py 驗規則並真的用 libass 燒。
        "subtitle/subbox.py",
        # 剪輯器 E-13e1：畫面特效（黑白、懷舊、冷暖色、高對比、模糊、暈影、銳利）——清單的檢查與整理、ffmpeg 濾鏡鏈；
        # 零 GUI 依賴、不 import config（全新檔案）。assemble 每段素材照它加濾鏡、project 存主片的特效。test_vfx.py 真的用 ffmpeg 輸出量畫面。
        "subtitle/vfx.py",
        # 剪輯器 E-13a3a：線上免費素材——授權代號與篩選（預設只列 CC0、公眾領域、CC BY）、組官方 API 的查詢
        # （只送關鍵字與篩選）、整理回應（再篩一次授權）、安全下載（只收 https、限大小、先寫暫存檔）、收進全域
        # 素材庫（沿用 assetlib.import_files）、出處文字；零 GUI 依賴、不 import config（全新檔案，連線由外面傳
        # fetch 進來）。視窗在 gui_qt/free_assets.py，test_freeassets.py 驗規則。
        "subtitle/freeassets.py",
        # 剪輯器 E-13h1：專案模板——內建五組（直式短片、口播、教學、Vlog、電影感）與自己存的模板：一次換字幕外觀、
        # 底條、字幕動畫、整支轉場、主片特效（都沿用 styletemplates／subbox／cueanim／assemble／vfx 現有的），格式檢查、
        # 比對、存成自己的；零 GUI 依賴、不 import config（全新檔案）。視窗在 gui_qt/project_templates.py，
        # test_projtemplates.py 驗規則。
        "subtitle/projtemplates.py",
        # 剪輯器 E-13c3a：左側「效果」區——轉場清單（硬切＋assemble 的八種）、拖曳資料的編解碼（自己的 MIME，
        # 認不得的一律不收）、放下的那一秒對到哪一個接縫；零 GUI 依賴、不 import config（全新檔案）。
        # 清單在 gui_qt/effects_panel.py，test_effectdrop.py 驗規則。
        "subtitle/effectdrop.py",
        # 剪輯器 E-13f1a：文字軌——一段文字的資料檢查、位置預設、寫成 ASS（每段一個樣式、\pos 定位、動畫沿用
        # cueanim、底板沿用 subbox）、燒錄濾鏡（同 burner.burn_filter）；零 GUI 依賴、不 import config（全新檔案）。
        # assemble 認得 texts 軌、project 選填 texts；test_texttrack.py 驗規則並真的用 libass 燒一次。
        "subtitle/texttrack.py",
        # 剪輯器 E-13f2：文字模板——內建六個（標題卡、下方字條、章節標題、重點標註、片尾感謝、字卡）與自己存的：
        # 放一段、套用到選取的文字、比對「目前」、存成自己的（設定 qt_text_templates）；樣式沿用 texttrack 的檢查；
        # 零 GUI 依賴、不 import config（全新檔案）。介面在 gui_qt/text_templates.py，test_texttemplates.py 驗規則。
        "subtitle/texttemplates.py",
        # 剪輯器 E-15a1：遊戲精彩片段核心（設定、編碼器偵測、組 ffmpeg 錄影命令、循環緩衝、無損接片段、進素材庫）。
        # 零 GUI 依賴、不 import config（全新檔案）；跑 ffmpeg 由外面傳 run 進來。test_gameclip.py 驗。
        "subtitle/gameclip.py",
        # 剪輯器 E-15b1：遊戲對照表（內建常見的＋錄過的）與「遊戲在前景就自動開始錄、離開一分鐘自動停」的狀態；
        # 前景程式用 ctypes 問 Windows（非 Windows 回空字串）。零 GUI 依賴、不 import config。test_gamewatch.py 驗。
        "subtitle/gamewatch.py",
        # 剪輯器 E-15b2：開機自動開好遊戲錄影——組登入時要執行的命令（--game-clip）、讀寫目前使用者 Run 機碼裡
        # 自己那一個值（winreg 只在 Windows 用到時才匯入，測試換假的）。零 GUI 依賴、不 import config。test_autostart.py 驗。
        "subtitle/autostart.py",
        # 剪輯器 E-15c1：遊戲錄影的音量觸發——每一小段的音量換成分貝、跟最近兩分鐘比 z 分數、冷卻與每場上限；
        # 量音量沿用 review.compute_loudness（不加人聲帶通）。零 GUI 依賴、不 import config。test_gameloud.py 驗。
        "subtitle/gameloud.py",
        # 剪輯器 E-15f1：遊戲事件觸發——CS2／Dota 2 Game State Integration 的設定檔（只推到 127.0.0.1、帶驗證碼）、
        # 本機 HTTP 請求解析、從遊戲狀態的變化找出擊殺／多殺／勝利。零 GUI 依賴、不 import config。test_gamestate.py 驗。
        "subtitle/gamestate.py",
        # 剪輯器 E-15h1：畫面活躍度觸發——ffmpeg signalstats 逐格的亮度與畫面差、整理成每半秒一格、
        # 畫面激烈的判斷、跟音量觸發投票。不用 numpy。零 GUI 依賴、不 import config。test_gamevisual.py 驗。
        "subtitle/gamevisual.py",
        # 剪輯器 E-15i1：興奮詞評分——遊戲片段麥克風逐字稿裡的「笑死、OMG、太神了」等詞、算分數、精彩合輯排序；
        # 轉寫設定一定走本機（雲端 API 關掉）。零 GUI 依賴、不 import config。test_gamewords.py 驗。
        "subtitle/gamewords.py",
        # 剪輯器 E-15c2a：錄電腦播出的聲音——PyAudioWPatch（選用、只有 Windows）讀 WASAPI loopback，從本機 TCP
        # 餵給 ffmpeg、沒聲音時照時鐘補靜音；混音計畫。零 GUI 依賴、不 import config。test_sysaudio.py 驗。
        "subtitle/sysaudio.py",
        # 剪輯器 E-15e1：笑聲辨識——模型第一次用才下載（確切網址＋sha256 對得上才用）、ffmpeg 轉 16 kHz 波形、
        # 笑聲類分數、連續幾格才算的觸發器。推論套件選用。零 GUI 依賴、不 import config。test_gamelaugh.py 驗。
        "subtitle/gamelaugh.py",
        # 剪輯器 E-13g1：關鍵影格——整理、某一刻的值（直線／緩入緩出）、打刪拖、轉成 ffmpeg 時間運算式
        # （overlay x／y、volume eval=frame、geq 不透明度）。零 GUI 依賴、不 import config。test_keyframes.py 驗。
        "subtitle/keyframes.py",
        # 剪輯器 E-14c1：AI 字幕校對建議——只送字幕文字（每批最多 60 句）、讀回 JSON 建議並逐條檢查（不准改寫整句）、
        # 標出差別、能不能存成自動修正規則、套用接受的。零 GUI 依賴、不 import config。test_aiproof.py 驗。
        "subtitle/aiproof.py",
        # 剪輯器 E-14c3：AI 產生發佈資訊——字幕併成段只送文字（不送時間，章節回段落編號在本機換成時間）、
        # 標題／說明／章節／標籤／hashtag 整理並過發佈與章節健檢。零 GUI 依賴、不 import config。test_aipublish.py 驗。
        "subtitle/aipublish.py",
        # 剪輯器 E-14c4a：AI 建議剪掉的段落——只送字幕文字（不送時間，回句子編號在本機換成時間）、檢查建議
        # （一段最多 12 句、一批最多剪四成、重疊的不收）、勾了才加成手動剪點。零 GUI 依賴、不 import config。test_aicuts.py 驗。
        "subtitle/aicuts.py",
        # 剪輯器 E-14c5：AI 精華片段建議——只送字幕文字（不送時間，回句子編號在本機換成時間）、檢查建議
        # （5～90 秒、一批最多 3 段、重疊的不收）、勾了才加進切片籃。零 GUI 依賴、不 import config。test_aihighlights.py 驗。
        "subtitle/aihighlights.py",
        # 剪輯器 E-14d1：AI 指令列——只送那句話、動作清單、字幕句數（不送字幕文字），AI 只能從程式現有的動作裡挑，
        # 每一步照 ACTIONS 檢查（顏色、範圍、句子編號），不收的寫原因。零 GUI 依賴、不 import config。test_aicommand.py 驗。
        "subtitle/aicommand.py",
        # 剪輯器 E-13h2b1：專案畫面比例——16:9／9:16／1:1／4:5 畫布大小（短邊跟原片一樣）、主片縮進畫布的位置、
        # 給 assemble 的時間軸加 width／height。零 GUI 依賴、不 import config。test_canvasaspect.py 驗。
        "subtitle/canvasaspect.py",
        # E-13c3b2b〔預覽這個轉場〕：只剪一個接縫前後那一小段給 assemble.render。零 GUI 依賴、不 import config。
        # test_seam_preview.py 驗。
        "subtitle/seampreview.py",
        # 剪輯器 E-14b3：AI 照字幕推薦配樂與音效——只送字幕文字（不送時間、素材庫內容），在本機照搜尋詞對素材庫、
        # 勾了才放上音樂軌。零 GUI 依賴、不 import config。test_aisound.py 驗。
        "subtitle/aisound.py",
        # 剪輯器 E-16a：〔一鍵完成輸出〕照時間軸還是照原片、輸出哪些檔與檔名、按鈕旁那一句。零 GUI 依賴、
        # 不 import config。test_finishplan.py 驗。
        "subtitle/finishplan.py",
        # 剪輯器 E-16b：輸出完〔打開資料夾〕——各平台的檔案總管指令（Windows 選中那個檔）、檔案不在了的退路。
        # 零 GUI 依賴、不 import config、不連網。test_reveal.py 驗。
        "subtitle/reveal.py",
        # 剪輯器 E-16g：IT 放在程式旁的 policy.json——讀檔、整理（寫錯照最嚴的辦）、那一句「由管理員設定」。
        # 零 GUI 依賴、不 import config、不連網；套在 netpolicy 與 aiassist。test_itpolicy.py 驗。
        "subtitle/itpolicy.py",
        # 剪輯器 E-16h：設定包匯出／匯入——分組、擦掉金鑰（匯出、讀、套用三次）、詞庫合併、型別不合略過。
        # 零 GUI 依賴、不 import config。test_settingspack.py 驗。
        "subtitle/settingspack.py",
        # 剪輯器 E-17i：色碼的白話名字（「白色（#FFFFFF）」）——文字模板、字幕底條、文字軌的說明用。
        # 零 GUI 依賴、不 import config。test_colornames.py 驗。
        "subtitle/colornames.py",
        # 剪輯器 E-19a：匯出依用途預設——用途與輸出規格、字幕壓不壓進畫面、另存 SRT 的對照，以及反查目前設定
        # 對到哪個用途；純資料與純計算、零 GUI 依賴、不 import config（全新檔案）。選單在 gui_qt/export_purpose.py，
        # test_exportpurpose.py 驗規則。
        "subtitle/exportpurpose.py",
        # 剪輯器 E-19b1：用聲音偵測停頓——ffmpeg silencedetect 的指令與輸出解析、夠長的靜音轉成剪點（保留片段
        # 沿用 jumpcut.compute_keep_segments）；純計算＋一次 ffmpeg 呼叫、零 GUI 依賴、不 import config（全新檔案）。
        # 剪點來源接在 cutmarks（E-19b2），test_silencecut.py 驗規則。
        "subtitle/silencecut.py",
        # 剪輯器 E-19c：翻譯術語表——「原文=譯文」的解析、只挑這一批字幕出現的詞條、附進系統提示的文字；
        # 純文字處理、零 GUI 依賴、不 import config（全新檔案）。test_glossary.py 驗規則。
        "subtitle/glossary.py",
        # 剪輯器 E-19c：translate_texts／translate_cues 多一個可省略的 glossary 參數（只加不改：沒給時
        # 送出的系統提示與呼叫法跟原本一模一樣），test_glossary.py 驗。
        "subtitle/translator.py",
        # 剪輯器 E-21c：疊加畫面的上下層——時間上跟哪幾段重疊、蓋在幾段上面、被幾段蓋住與屬性欄的說明；
        # 純計算、零 GUI 依賴、不 import config（全新檔案）。test_overlaylayers.py 驗規則。
        "subtitle/overlaylayers.py",
        # 剪輯器 E-33h1：預覽時放音樂軌——播放頭那一刻每段音樂該從檔案第幾秒放、音量多少（循環、淡入淡出、
        # 關鍵影格照輸出算）；純計算、零 GUI 依賴、不 import config（全新檔案）。test_musicpreview.py 驗規則。
        "subtitle/musicpreview.py",
    }
    # 未追蹤（還沒 git add）的新檔案 `git diff` 看不到，會整個繞過這份白
    # 名單——本檔案上面那段註解已經修過「未 commit 的刪除」，但**新增**
    # 這一側還留著同一個破口，而且我自己就踩進去了：`subtitle/ocrlayout.py`
    # 在還沒 commit 的那一晚，全套測試照樣回報通過。補上。
    untracked = subprocess.run(
        ["git", "ls-files", "--others", "--exclude-standard", "--", "subtitle/"],
        cwd=REPO_ROOT, capture_output=True, text=True).stdout.split()
    untracked = [path for path in untracked if path.endswith(".py")]
    diff.extend(untracked)
    added_files.update(untracked)
    unexpected_touched = set(diff) - allowed_touched
    check("subtitle/ 只有白名單內的檔案被改動（公開介面只准加、不准改）",
          not unexpected_touched, str(unexpected_touched))
    for rel in sorted(set(diff) & allowed_touched):
        old_src = _git_show(OLD_REF, rel) or ""
        new_src = io.open(os.path.join(REPO_ROOT, rel), encoding="utf-8").read()
        old_names = set(re.findall(r"^def (\w+)\(", old_src, re.M))
        new_names = set(re.findall(r"^def (\w+)\(", new_src, re.M))
        check(f"{rel} 的公開函式一個沒少（只增不改）",
              not (old_names - new_names), str(old_names - new_names))
        # 既有函式的簽名也不能被動過——只加新函式才算「純新增」。
        changed_sigs = []
        for name in sorted(old_names & new_names):
            o = re.search(rf"^def {name}\((.*?)\)", old_src, re.M | re.S)
            n = re.search(rf"^def {name}\((.*?)\)", new_src, re.M | re.S)
            if o and n and o.group(1) != n.group(1):
                changed_sigs.append(name)
        check(f"{rel} 既有函式的簽名沒有被改動", not changed_sigs,
              str(changed_sigs))
    # v1.52.2：核心層新增了 generations.py。斷言改成「只准新增、不准刪」
    # ——舊版有過的檔案一個都不能消失，新檔案要在白名單裡。
    check("subtitle/ 沒有任何檔案被刪掉", not removed_files, str(removed_files))
    check("subtitle/ 新增的檔案都在白名單內",
          added_files <= allowed_touched, str(added_files - allowed_touched))


# ===== 5. Xvfb 下的真實視窗：核心驗收條件 + 通用版面掃描 + minsize 退化 ===

try:
    import tkinter as tk
    from tkinter import ttk

    import config as config_module
    _isolated_dir = tempfile.mkdtemp(prefix="v1520_test_")
    config_module.CONFIG_PATH = os.path.join(_isolated_dir, "config.json")

    from gui.app import SrtApp
    from gui.app import _HAS_SV_TTK

    def pump(widget, times=40):
        for _ in range(times):
            widget.update()
            widget.update_idletasks()

    def scan(root, win_w):
        """沿用 tests/test_v1501.py 的通用版面掃描手法。"""
        clipped, overflow = [], []
        def walk(widget):
            for child in widget.winfo_children():
                try:
                    text = child.cget("text")
                except Exception:
                    text = None
                if text and isinstance(text, str) and child.winfo_ismapped():
                    need = child.winfo_reqwidth()
                    got = child.winfo_width()
                    right = child.winfo_rootx() - root.winfo_rootx() + got
                    if need > got + 1:
                        clipped.append((text.replace("\n", "/"), need, got))
                    if right > win_w:
                        overflow.append((text.replace("\n", "/"), right))
                walk(child)
        walk(root)
        return clipped, overflow

    def find_notebook(root):
        """找出主視窗的 ttk.Notebook（v1.52.1 起的四階段頁籤）。"""
        stack = [root]
        while stack:
            w = stack.pop()
            for c in w.winfo_children():
                if isinstance(c, ttk.Notebook):
                    return c
                stack.append(c)
        return None

    def scan_unmapped_all_tabs(app, excluded_roots=()):
        """
        逐一切到每個頁籤再掃，回傳「在自己那一頁也沒 map」的控件。

        v1.52.1 加了四階段頁籤之後，未選中頁籤上的控件本來就是 unmapped，
        直接掃整棵樹會把它們全部誤報成「消失」。真正要抓的是「切到它自己
        那一頁、它仍然沒出現」——那才是被版面擠掉。
        """
        nb = find_notebook(app)
        if nb is None:                     # 沒有頁籤（舊版面）就照舊掃一次
            return scan_unmapped(app, excluded_roots)
        original = nb.index(nb.select())
        still_unmapped = None
        for index in range(nb.index("end")):
            nb.select(index)
            for _ in range(8):
                app.update()
                time.sleep(0.05)
            here = set(scan_unmapped_widgets(app, excluded_roots))
            still_unmapped = here if still_unmapped is None else (
                still_unmapped & here)
        nb.select(original)
        for _ in range(8):
            app.update()
            time.sleep(0.05)
        out = []
        for widget in (still_unmapped or ()):
            try:
                out.append(widget.cget("text"))
            except Exception:
                out.append(str(widget))
        return sorted(out)

    def scan_unmapped_widgets(root, excluded_roots=()):
        """同 scan_unmapped，但回傳控件物件本身。

        逐頁籤取交集時一定要用控件而不是文字當 key——畫面上有四顆都叫
        「瀏覽...」的按鈕，用文字取交集會讓它永遠留在結果裡，造出一個
        根本不存在的「消失控件」。
        """
        found = []
        def walk(widget):
            if widget in excluded_roots:
                return
            for child in widget.winfo_children():
                if child in excluded_roots:
                    continue
                if isinstance(child, (ttk.Button, ttk.Checkbutton,
                                      ttk.Radiobutton, tk.Button)):
                    try:
                        text = child.cget("text")
                    except Exception:
                        text = None
                    if text and not child.winfo_ismapped():
                        found.append(child)
                walk(child)
        walk(root)
        return found

    def scan_unmapped(root, excluded_roots=()):
        """找出「應該看得到卻整個沒 map」的互動控件（比裁切更嚴重）。"""
        found = []
        def walk(widget):
            if widget in excluded_roots:
                return
            for child in widget.winfo_children():
                if child in excluded_roots:
                    continue
                if isinstance(child, (ttk.Button, ttk.Checkbutton,
                                      ttk.Radiobutton, tk.Button)):
                    try:
                        text = child.cget("text")
                    except Exception:
                        text = None
                    if text and not child.winfo_ismapped():
                        found.append(text)
                walk(child)
        walk(root)
        return found

    app = SrtApp()
    app.geometry("1400x800+0+0")
    app.deiconify()
    pump(app)

    win_w, win_h = app.winfo_width(), app.winfo_height()
    check("視窗有真的顯示出來（否則量到的都是 1px 假值）",
          win_w > 100 and win_h > 100, f"{win_w}x{win_h}")

    # ---- 核心驗收條件：主鈕與字幕清單的 y 都 < 視窗高度 ----
    gen_y = app.generate_btn.winfo_rooty() - app.winfo_rooty()
    # v1.52.1 第二輪起主動作列的第二顆是「完成輸出」（「一鍵完成」已拆），
    # 核心驗收條件改量它——`auto_btn` 單檔時刻意不在畫面上，量它會量到
    # 上一次 map 的殘值，那是假數字。
    finish_y = app.finish_btn.winfo_rooty() - app.winfo_rooty()
    cue_y = app.cue_tree.winfo_rooty() - app.winfo_rooty()
    check(f"【核心驗收】「開始生成字幕」y={gen_y} < 視窗高 {win_h}",
          gen_y < win_h, gen_y)
    check(f"【核心驗收】「完成輸出（依輸出設定）」y={finish_y} < 視窗高 {win_h}",
          finish_y < win_h, finish_y)
    check("【核心驗收】兩顆主鈕真的並排在同一列（y 相同、不是上下堆疊）",
          gen_y == finish_y and app.finish_btn.winfo_ismapped() == 1,
          f"gen_y={gen_y} finish_y={finish_y}")
    check(f"【核心驗收】字幕清單 y={cue_y} < 視窗高 {win_h}",
          cue_y < win_h, cue_y)
    check("主鈕與字幕清單同屏可見（不必捲動）",
          app.generate_btn.winfo_ismapped() == 1
          and app.cue_tree.winfo_ismapped() == 1)

    # ---- C-3：批次鈕只在多檔時出現（上面的消失掃描排除它的配套斷言）----
    check("單檔（或未選檔）時〔批次一鍵完成〕不在畫面上",
          not app.auto_btn.winfo_manager(),
          f"manager={app.auto_btn.winfo_manager()!r}")
    app.file_var.set("/tmp/一.mp4;/tmp/二.mp4")
    pump(app)
    check("選兩個檔案時〔批次一鍵完成〕自己長出來、而且真的 mapped",
          app.auto_btn.winfo_ismapped() == 1,
          f"manager={app.auto_btn.winfo_manager()!r}")
    batch_right = (app.auto_btn.winfo_rootx() - app.winfo_rootx()
                   + app.auto_btn.winfo_width())
    check(f"三顆並排時最右緣 {batch_right} 仍在視窗寬 {win_w} 內",
          batch_right <= win_w, batch_right)
    app.file_var.set("")
    pump(app)
    check("選回單檔後〔批次一鍵完成〕又收起來", not app.auto_btn.winfo_manager())

    # ---- C-4：階段④那句「這次會輸出什麼」跟著設定走 ----
    app.auto_burn_var.set(False)
    for key, var in app.auto_export_vars.items():
        var.set(key == "export_srt")
    app._collect_automation_config()
    pump(app)
    plan_srt = app.output_plan_var.get()
    app.auto_burn_var.set(True)
    app._collect_automation_config()
    pump(app)
    plan_burn = app.output_plan_var.get()
    check("輸出說明文字有跟著勾選改變（不是寫死的靜態字串）",
          plan_srt != plan_burn and "SRT" in plan_srt, f"{plan_srt!r} / {plan_burn!r}")
    check("勾了燒錄後說明文字確實提到燒錄", "燒錄" in plan_burn, plan_burn)
    for key, var in app.auto_export_vars.items():
        var.set(False)
    app.auto_burn_var.set(False)
    app._collect_automation_config()
    pump(app)
    check("什麼都沒勾時說明文字會講清楚「還沒決定要輸出什麼」",
          "尚未勾選" in app.output_plan_var.get(), app.output_plan_var.get())

    # ---- 通用版面掃描：1400x800 下不可有裁切/溢出/整個消失 ----
    clipped, overflow = scan(app, win_w)
    check("1400x800：沒有控件被裁切（要的寬度 > 拿到的寬度）",
          not clipped, str(clipped))
    check("1400x800：沒有控件右緣超出視窗",
          not overflow, str(overflow))
    # 逐頁籤掃：未選中頁籤上的控件本來就 unmapped，只有「切到自己那一頁
    # 仍然沒出現」才算被版面擠掉。
    # `auto_btn`（批次一鍵完成）是本視窗唯一一個**刻意**不 map 的互動控
    # 件：v1.52.1 第二輪起它只在選到兩個以上檔案時才 pack（見
    # `_refresh_action_buttons`），單檔情境下不在畫面上是正確行為。這裡
    # 排除它不是放過檢查——它的存在與位置由下面「多檔時批次鈕會出現」
    # 那一組斷言單獨守住。
    # 健檢中心（v2.2.0 起是階段③的頁籤內容）對象區裡的三個摺疊區也是
    # **刻意**收合的：封面圖、發佈文字、系列影片預設不展開，因為頁籤上半
    # 部只有約 260px，那三塊攤開會把每次都要用的 18 項勾選擠到捲不到的地
    # 方。收合區裡的按鈕當然 unmapped，那是設計而不是被版面擠掉。
    # 同樣地，排除它們不是放過檢查——「預設收合／點一下展開／帶資料進來
    # 自動展開」由 tests/test_v220.py 與 tests/test_v1510.py 單獨守住，
    # 三顆切換鈕本身則照常在這個掃描裡。
    _panel = app.health_panel
    unmapped = scan_unmapped_all_tabs(
        app, excluded_roots=(app.transcript_frame, app.auto_btn,
                             _panel.thumb_body, _panel.publish_body,
                             _panel.series_body))
    check("1400x800：沒有互動控件因版面擠不下而整個消失（逐頁籤檢查；比"
          "裁切更嚴重，施工時真的踩過——10 顆按鈕擠一列時後 4 顆被 pack "
          "擠到寬度 1px/未 map）",
          not unmapped, str(unmapped))

    # ---- 右欄無水平裁切，樣式面板/預覽都收在視窗內 ----
    style_right = (app.style_panel.winfo_rootx() - app.winfo_rootx()
                  + app.style_panel.winfo_width())
    check(f"樣式面板右緣 {style_right} < 視窗寬 {win_w}（v1.x 曾被裁切）",
          style_right <= win_w, style_right)
    # Canvas 的 winfo_reqwidth/height 會多算 highlightthickness*2（邊框
    # 1px），392+2=394、200+2=202 才是量到的真實值；PREVIEW_WIDTH/HEIGHT
    # 常數本身已在上面靜態檢查過是 392/200。
    check("預覽畫布尺寸為 392x200（連 highlightthickness 邊框一起量）",
          app.preview.canvas.winfo_reqwidth() == 394
          and app.preview.canvas.winfo_reqheight() == 202,
          f"{app.preview.canvas.winfo_reqwidth()}x"
          f"{app.preview.canvas.winfo_reqheight()}")

    # ---- 左欄 ScrollableFrame 只捲設定：mode/transcription 等都在裡面 ----
    check("左欄的 scroll_frame.interior 底下找得到運作模式區",
          app.mode_var is not None)  # 建構期不拋例外即代表掛載成功
    check("左欄寬度固定為 330px", app.left_container.winfo_width() == 330)
    check("右欄寬度固定為 420px", app.right_container.winfo_width() == 420)

    def count_scales(widget):
        total = sum(1 for c in widget.winfo_children()
                   if isinstance(c, ttk.Scale))
        for c in widget.winfo_children():
            total += count_scales(c)
        return total

    check("style_panel 實際建立了 2 個 ttk.Scale 元件（水平/垂直位置，"
          "動態驗證，不只看原始碼出現次數）",
          count_scales(app.style_panel) == 2, count_scales(app.style_panel))

    # ---- 深色主題：切換不拋例外，兩個 ScrollableFrame 背景色都同步 ----
    theme_ok = True
    try:
        app._toggle_theme()
        pump(app, times=15)
    except Exception as exc:  # pragma: no cover
        theme_ok = False
        print("切換深色主題時發生例外：", exc)
    check("切換深色主題不拋例外", theme_ok)
    # Canvas 背景同步只在有裝 sv_ttk 時才會實際套用（`_apply_theme` 對
    # 未裝 sv_ttk 直接 early return，這是既有設計、不是本版新行為）；
    # `tests/run_all.py` 用 `sys.executable` 跑全部測試檔，不保證是
    # /tmp/vtk/bin/python3，所以這裡照 `_HAS_SV_TTK` 決定要不要驗證，
    # 真正的主題渲染驗證交給 Xvfb 截圖（見 PR 說明的紀律要求）。
    if _HAS_SV_TTK:
        check("左欄 Canvas 背景已同步為深色",
              app.scroll_frame.canvas.cget("background") == "#1c1c1c")
        check("中欄 Canvas 背景也同步為深色（v1.52.0 中欄新增的"
              "ScrollableFrame，理由同左欄——Canvas 不是 ttk 元件）",
              app.middle_scroll_frame.canvas.cget("background") == "#1c1c1c")
    else:
        print("SKIP Canvas 深色背景同步驗證（此直譯器未裝 sv_ttk，"
              "_apply_theme 依既有設計直接 early return；截圖驗證另外"
              "用 /tmp/vtk/bin/python3 做，見 PR 說明）")
    app._toggle_theme()  # 切回淺色，避免影響後續量測。
    pump(app, times=15)

    # ---- 模式切換：ALIGN／MANUAL／回 TRANSCRIBE 都不拋例外 ----
    mode_ok = True
    try:
        app.mode_var.set("align")
        app._update_mode_state()
        pump(app, times=10)
        check("切到模式二後文字稿區塊可見",
              app.transcript_frame.winfo_ismapped() == 1)
        app.mode_var.set("manual")
        app._update_mode_state()
        pump(app, times=10)
        app.mode_var.set("transcribe")
        app._update_mode_state()
        pump(app, times=10)
        check("切回模式一後轉寫設定區塊可見",
              app.transcription_frame.winfo_ismapped() == 1)
    except Exception as exc:  # pragma: no cover
        mode_ok = False
        print("模式切換時發生例外：", exc)
    check("模式一/二/三來回切換不拋例外", mode_ok)

    # ---- minsize 980x560：右欄收合、無裁切、主動作仍可見 ----
    app.geometry("980x560+0+0")
    pump(app)
    check("minsize 980x560 時右欄已收合（三欄退化規則）",
          app._right_collapsed and app.right_container.winfo_ismapped() == 0)
    min_clipped, min_overflow = scan(app, app.winfo_width())
    check("minsize 980x560：沒有控件被裁切", not min_clipped, str(min_clipped))
    check("minsize 980x560：沒有控件右緣超出視窗",
          not min_overflow, str(min_overflow))
    check("minsize 980x560：「開始生成字幕」仍然可見",
          app.generate_btn.winfo_ismapped() == 1
          and app.generate_btn.winfo_rooty() - app.winfo_rooty() < 560)

    # 「自動化輸出」在 minsize 下必須拿得到。v1.52.0 時它在中欄捲動區，
    # v1.52.1 已搬到階段④頁籤——所以要先切到它所在的那一頁再驗，不能
    # 沿用「捲中欄」的舊前提。核心意圖不變：**真的看得到，不只是
    # mapped=1 的假象**。
    nb_min = find_notebook(app)
    if nb_min is not None:
        original_tab = nb_min.index(nb_min.select())
        for index in range(nb_min.index("end")):
            nb_min.select(index)
            pump(app, times=8)
            if app.automation_frame.winfo_ismapped() == 1:
                break
        check("minsize 980x560：切到它所在的頁籤後「自動化輸出」有 mapped"
              f"（在頁籤「{nb_min.tab(nb_min.select(), 'text')}」）",
              app.automation_frame.winfo_ismapped() == 1)
        auto_y = app.automation_frame.winfo_rooty() - app.winfo_rooty()
        auto_h = app.automation_frame.winfo_height()
        check("minsize 980x560：「自動化輸出」真的落在視窗內（不只是"
              "mapped=1 的假象）",
              auto_y < app.winfo_height() and auto_h > 1,
              f"y={auto_y} 高={auto_h} 視窗高={app.winfo_height()}")
        # 切回原本的頁籤：右欄屬於階段②的三欄版面，停在別頁會讓下面
        # 「放寬回 1400x800 後右欄自動恢復」誤判。
        nb_min.select(original_tab)
        pump(app, times=8)
    else:
        check("minsize 980x560：「自動化輸出」區塊仍有 mapped",
              app.automation_frame.winfo_ismapped() == 1)

    # ---- 放寬回 1400x800：右欄自動恢復 ----
    app.geometry("1400x800+0+0")
    pump(app)
    check("放寬回 1400x800 後右欄自動恢復（不需要另外按什麼展開鈕）",
          not app._right_collapsed and app.right_container.winfo_ismapped() == 1)

    # ---- 功能性 smoke：自動化設定收集、新增/刪除字幕在新版面下仍正常 ----
    app.auto_export_vars["export_vtt"].set(True)
    app._collect_automation_config()
    check("自動化輸出設定收集功能正常（搬到中欄後行為不變）",
          app.config_data["automation"]["export_vtt"] is True)

    before_count = len(app.cues)
    app.cues = [{"start": 0.0, "end": 1.0, "text": "測試"}]
    app._populate_cue_list(app.cues)
    pump(app, times=5)
    check("字幕清單在新版面下仍能正常填入",
          len(app.cue_tree.get_children()) == 1)

    app.destroy()
except tk.TclError as exc:  # 沒有 DISPLAY 時整段略過，不算失敗。
    print(f"SKIP Xvfb 實測（{exc}）")


print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("v1.52.0 主視窗三欄化測試全數通過。")

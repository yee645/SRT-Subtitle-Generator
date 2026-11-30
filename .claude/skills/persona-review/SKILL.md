---
name: persona-review
description: MiroFish-style simulated user review of the SRT-Subtitle-Generator editor — several distinct user personas independently try the editor from real screenshots and code, post reviews, argue with each other over three forum rounds and vote, then a report pass verifies claims against the code and turns the result into ranked ROADMAP candidates. Use when the user asks for a user/persona/focus-group/群體模擬/試用評估 of the editor or app, or wants to know what still needs polishing from a user's point of view.
---

# 群體試用評估（MiroFish 式）

用途：找出「使用者角度」還要推敲的地方——功能找不到、流程斷掉、跟剪映／Premiere 比缺什麼、誰會因為什麼不用。
規模遠小於 MiroFish（6 人 vs. 200 人），是**質化焦點小組**，不是民調；報告裡要寫明。

## 流程（照順序，結果都放 scratchpad 的 `mirofish/`，不要放 repo）

1. **種子資料**
   - 截最新的深淺兩色截圖（`srt-verify` 第 3 節），複製到 `<scratchpad>/mirofish/shots/`；`mkdir -p <scratchpad>/mirofish/posts`。
   - 功能來源：`gui_qt/editor.py` 的 `KEYS`、`MENUS`、`FEATURE_MAP`，`docs/ROADMAP_EDITOR.md`。
2. **角色**：預設用 `personas.md` 的 6 位（背景、用過的工具、在意的事、要走的流程都寫好了）。
   使用者指定對象（例如只評新手、只評企業）就照那個改，維持「彼此差異大、有人會互相衝突」。
3. **獨立試用（平行）**：每位一個背景 agent，提示詞用 `prompts.md` 的〈試用〉樣板，填角色與輸出檔名。
   一次全部送出（`run_in_background`），彼此看不到對方——獨立性是這個方法的重點。
4. **社群互動**：6 篇都回來後，一個 agent 用〈討論〉樣板：讀全部心得、模擬同一討論串互相回覆 3 輪、
   改評分、投票選「最希望先做的 3 件事」、列共識／分歧、糾正誤解。
5. **報告（自己做，不外包）**：
   - **親自查證**票數高與嚴重的論點：grep／讀程式碼確認「真的沒有」或「真的做不到」，附 `檔案:行號`。
     角色常把「藏起來」說成「沒有」——那要改寫成「不好找」，也是有效回饋。查不到證據的論點標未查證、不排進優先清單。
   - 照 `prompts.md` 的〈報告格式〉寫 `<scratchpad>/mirofish/report.md`：方法、評分表、價值與潛力、
     優先修改清單（票數＋查證）、分歧與取捨、被糾正的誤解、建議的下一批 ROADMAP。
6. **回覆使用者**（中文）：評分、肯定的、前 5 個問題、分歧、建議的 ROADMAP 列；問要不要寫進 ROADMAP。
   使用者同意後才改 `docs/ROADMAP_EDITOR.md`：新系列的列（狀態空白）＋一段系列說明（來源、評分、定位、刻意不做的事），
   然後照 `srt-ship` 開 PR、等 CI、合併。

## 規則

- 角色 agent **不准改 repo**，只寫自己的輸出檔；說「沒有某功能」必須先 grep，標【已查證：…】或【未查證】。
- 不要替角色預設結論，也不要在提示詞裡暗示哪裡有問題——讓他們自己找。
- 報告裡的優先順序看「票數 × 影響人數 ÷ 改動大小」，並寫出取捨：會讓新手更困惑的專業功能、跟主流軟體正面硬拚的功能，
  要明寫「不做／最後做／放進階」。
- 大的項目（動到資料模型、播放、輸出的）在 ROADMAP 那一列就註明「動手前先評估要不要拆」。
- 這是評估，不是實作：這個技能不改程式；實作照平常的階段流程。

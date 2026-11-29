---
description: 執行 TASKS.md 中的一個階段（例如 /phase P3）。先規劃、取得同意、再實作與驗收，最後更新 PROGRESS 並 commit。
argument-hint: <階段代號，第四輪用 R1…R10（舊代號 P0…P13 仍可）> [補充說明]
disable-model-invocation: true
---
# 執行階段 $0

目前狀態：
!`python scripts/status.py --brief`

步驟：
1. 讀 `TASKS.md` 中「$0」整節、`PROGRESS.md` 的「現在／下一步／待使用者確認／已知問題」，以及該階段對應的 `docs/context/` 檔案（CLAUDE.md 的索引表）。
   若前一階段有未完成的驗收項，先列出來，問使用者要先補還是繼續。
2. 用 plan mode 的方式提出計畫（不要先改檔）：
   - 要新增／修改的檔案（路徑）與每個檔案的用途
   - 會交給哪個子代理、交辦內容（輸入、輸出、驗收）
   - 每個驗收條件要用什麼指令或數字證明
   - 預估要跑多久、會不會用到付費 API（若會：估算金額）
   - 本階段內的風險與退路（docs/plans/10 的降級階梯）
3. 等使用者同意後才實作。每完成一個小步驟：跑相關測試 → 簡短回報 → commit（訊息 `$0: …`）。
4. 收尾：逐項勾選驗收條件（附證據：數字、檔案路徑）；未完成的寫進 PROGRESS「下一步」；然後執行 /handoff 的內容。

使用者補充：$ARGUMENTS

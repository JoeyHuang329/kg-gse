---
description: 檢查研究實際進度（依檔案狀態判斷 R1–R10 做到哪、哪裡有完整性問題），並建議下一個指令。回到專案時第一件事。
argument-hint: [--deep] [--tests]
disable-model-invocation: true
---
!`python scripts/check_progress.py $ARGUMENTS`

請讀 `results/progress_check.md`，用 10 行以內回報：
1. 現在在哪個階段、哪些必要項沒過（只列名稱）；
2. 任何 ❌ 的完整性問題（雜湊、切分重疊、鎖定前跑 test、身分證格式字串）——有的話這是第一優先；
3. 與 `PROGRESS.md` 記載不一致的地方（例如 PROGRESS 說完成但檔案不存在）；
4. 依 `docs/plans/60_回來後的下一步_12月7日起.md` 的時程，今天應該執行的指令。
不要修改任何檔案。

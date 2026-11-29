---
description: 執行一個實驗設定檔（例如 /run-exp configs/t1_box_val.yaml）：檢查、執行或產生 Colab 指令、評估、記錄。
argument-hint: <config 路徑> [local|colab]
disable-model-invocation: true
---
實驗設定：$0　執行地點：$1（未指定時：需要 > 12GB 顯存或預估 > 30 分鐘 → colab，否則 local）
1. 讀 config；確認 split 不是 test（是 test 時：必須已有 results/TEST_LOCK.json，且該 config 在 LOCK 清單中，且 runs/<run_id>/ 不存在）。
2. 確認 run_id 唯一；資料版本存在；所需的 candidates／模型檔存在。
3. local：執行對應的 `python -m kggse.stages.<stage> --config $0`，長時間的工作在背景跑並定期回報進度。
   colab：產生 notebooks/colab_bootstrap.md 格式的 cell（含 git commit hash），寫進 PROGRESS「要在 Colab 執行的指令」，提醒使用者先 push。
4. 結束後跑評估（`python -m kggse.stages.evaluate --run runs/<run_id>`），用 5 行回報主要指標與耗時、花費。

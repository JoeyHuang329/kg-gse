---
description: 鎖定最終設定並允許執行 test（每個設定只鎖一次）：審查、雜湊、寫入 results/TEST_LOCK.json。支援分階段鎖定（先 T1、後 T3）。
argument-hint: [t1|t3]（預設 t1；第一次鎖定用 configs/final/，第二次用 configs/final_t3/）
disable-model-invocation: true
---
這個指令之後，被鎖定的設定不可再修改，對應的 test 只能各跑一次。階段：$ARGUMENTS（預設 t1）

設定檔位置：
- t1 → `configs/final/*.yaml`（T1、T1-meta、評估加權 eval.yaml）
- t3 → `configs/final_t3/*.yaml`（T3 本方法、baselines、消融）。hook 只保護 `configs/final/`，所以第二階段放在另一個資料夾；
  鎖定後**同樣不可修改**（由 TEST_LOCK 的雜湊與 scripts/check_progress.py --deep 檢查）。

步驟：
1. 列出該階段的設定檔；確認每一個都指向凍結的資料版本，並附上 val_tune 上選擇依據的 run_id。
2. 交給 leakage-auditor 子代理做「test 使用」與「調參來源」審查；報告存 `results/audit_lock_<階段>.md`。有不通過 → 停止。
3. 向使用者顯示要鎖定的檔案清單與審查結論，**等使用者明確回覆「鎖定」**。
4. 寫入 `results/TEST_LOCK.json`（用 `python scripts/lock_final.py --stage <階段>`；另寫入 `run_ids`（每個 stage 唯一允許的 test run_id，t1 → t1_test）與 `aux_manifests`（t1：`data/interim/frozen_aux/t1_inputs.SHA256SUMS` 的雜湊））：
   - 檔案不存在：`{"locked_at": <ISO>, "git_commit": <HEAD>, "data_version": ..., "configs": {<檔名>: <sha256>}, "stages": [{"stage": "<階段>", "locked_at": <ISO>, "configs": [<檔名>...]}]}`
   - 檔案已存在（第二階段）：**只新增**本階段的設定到 `configs` 與 `stages`；不得改動既有項目與最上層的 `locked_at`。
     檔名不得與既有項目重複（重複就停止並詢問）。
5. commit `P11: lock <階段> configs`；`git tag test-lock-<階段>`。
6. 輸出本階段的 test 執行清單（本機與 Colab 指令），寫進 PROGRESS「要在 Colab 執行的指令」。
7. 執行 `python scripts/check_progress.py --deep`，確認「TEST_LOCK 與 final 設定一致」通過。

---
description: 鎖定最終設定並允許執行 test（只做一次）：審查、雜湊 configs/final、寫入 results/TEST_LOCK.json。
disable-model-invocation: true
---
這個指令之後，configs/final/ 不可再修改，test 只能各跑一次。
1. 列出 `configs/final/*.yaml`；確認每一個都指向凍結的資料版本與 val_tune 上選出的設定（附上選擇依據的 run_id）。
2. 交給 leakage-auditor 子代理做「test 使用」與「調參來源」審查；報告存 `results/audit_lock.md`。有不通過 → 停止。
3. 向使用者顯示要鎖定的檔案清單與審查結論，**等使用者明確回覆「鎖定」**。
4. 寫入 `results/TEST_LOCK.json`：`{"locked_at": <ISO 時間>, "git_commit": <HEAD>, "data_version": ..., "configs": {<檔名>: <sha256>}}`。
5. commit `P11: lock final configs`；`git tag test-lock`。
6. 輸出 test 執行清單（本機與 Colab 各自的指令），寫進 PROGRESS「要在 Colab 執行的指令」。

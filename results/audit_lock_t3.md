# /lock-final t3 審查（leakage-auditor，唯讀；2026-12-09）

結論：T3 的設計與資料**沒有 test 洩漏**；1 項會擋鎖定（B-1）與其餘 7 項，已於鎖定前全部處理（commit 175169d；CC-33、CC-34）。

## 通過
- `configs/final_t3/` 5 檔（g1 η=4、b11、b8、b12、qual）：run_id 為 `t3_<方法>_test`、split 為 test_t3_150、輸入為 data/interim/t3/test_t3_150；沒有 g1_fine（CC-31）。η 取自 results/t3_val.json（val_tune 引用 F1 最高）。
- 評分邏輯在第二輪 val（ccdf5b8）之後沒有改：common.yaml、prompt_system.txt、t3.py、gen_select.py 為 0 行差異；run_t3.py 只改執行機制。
- t3_inputs（145 檔）、t3_sources（6 檔）、t1_inputs 的雜湊全部一致。test 輸入不含 gold、順序與 v1 test_t3_150 相同；G1／B8 候選與 T1 test 輸出一致；few-shot 只有 train 案件。
- score_t3.py 在本機重算第二輪 val，結果與 t3_val.md 完全相同。lock_final 的 t3 路徑只新增項目、不改動 t1。
- 時間順序（報告照實寫）：CC-30 與第二輪 val 都發生在 T1 test 結果出來之後，但兩者都沒有使用 test；η 網格事前固定。

## 問題與處理
| # | 嚴重度 | 問題 | 處理 |
|---|---|---|---|
| B-1 | 擋鎖定 | test 輸入有未遮蔽的全名（parse_cases 未涵蓋的句型） | 新句型掃描；test_t3_150 的 2 個在 T3 輸入層遮蔽；已送出的 val 20 案、B12 val 5 案為 0；v1 其他切分的殘留只計數（CC-34） |
| B-2 | 不擋 | B12 超過預算後不能續跑；上限未預檢 | 開始前預檢費用上限 ≤ 剩餘預算；stopped_budget 可續跑 |
| B-3 | 不擋 | test 未拒絕 --inputs | 已拒絕 |
| B-4 | 不擋 | h3_40 的 G1 不在 gold 引用可能不足 20 筆 | CC-33：不足就全取並記錄 |
| B-5 | 不擋 | qual 的 test 路徑沒有實際執行過 | 前提檢查移到建立 run 之前；0.6B 在 val 冒煙測試通過 |
| B-6 | 不擋 | apply_time_rule.py 不存在 | 已完成；只用含時區的每案 done_at；以 val 測試 |
| B-7 | 不擋 | score_t3 --first 遇到缺案會靜默略過 | 缺案時拒絕 |
| B-8 | 輕微 | eval.yaml 的 b12 寫 temperature 0（CC-29 不送）；PROGRESS 的花費數字錯；工作樹未 commit | 報告註明；已更正；已 commit |

# /lock-final t1 審查（leakage-auditor，唯讀；2026-12-08，HEAD 2389a7c → 修正後 e1aecf0）

結論：**沒有阻擋鎖定的問題**。5 項注意事項中，第 1–3 點已在鎖定前修正（e1aecf0），第 4–5 點寫進 PROGRESS「報告用：限制」。

## 通過
- data-v1 SHA256SUMS 12 檔、kg-v1 80 檔全部一致。
- 切分互斥（train 627／val_tune 125／calib 125／test 368）；test_t3_150 ⊂ test；test_t3_60＝test_t3_150 前 60；dup_group 不跨切分；
  test 對 train 5-gram Jaccard 最大 0.41。
- X_main 四個切分都沒有「第N條」。
- 統計只用 train：hier_pairs（n_train_cases＝627）、B0／共現（train；train 候選 5 折，CC-25）；legal_edges 沒有由案件產生的邊。
- configs/final 11 個 t1_*.yaml 記錄的雜湊（v1、kg-v1、docs_ctx、nodes_ctx、retrieval.yaml、7 個 checkpoint、7 個訓練設定）全部一致。
- k、Platt、λ̂ 全部可追溯到 val_tune／calib（results/t1_val_tune.json）；每法選的都是 val_tune 最佳；沒有 test run。
- 最佳 baseline＝B1（0.504 > B5 0.481 > RRF 0.442 …；CC-27）；本方法＝BOX＋φ（0.584 ≥ B5 0.481；CC-26）。
- eval.yaml 的主要比較、探索性比較、已知限制都已事前寫入，與 62 §7＋CC-26／27 一致。
- test 保護：管線每一步都呼叫 guard_split；沒有任何 test 產物；results 沒有 test 指標。

## 注意事項與處理
1. 「只跑一次」只綁 run_id，前置步驟在 open_run 之前 → **已修**：TEST_LOCK run_ids（t1_test）；guard 檢查唯一 run_id、沒有完成的 test run、
   begin／step 狀態；失敗標 crashed，只能同一 run_id 續跑（kggse.stages.test_run）。
2. guard 只驗 eval.yaml → **已修**：infer_t1 對每個 configs/final/t1_*.yaml 呼叫 require_test_lock。
3. test 會讀的其他輸入沒有雜湊 → **已修**：data/interim/frozen_aux/t1_inputs.SHA256SUMS（154 檔，含本機句向量模型），雜湊寫進 TEST_LOCK aux_manifests；
   guard 與 check_progress --deep 驗證。
4. 鎖定前有三處讀過 test 標籤（資料卡 concept 覆蓋率、V-07 對齊抽查抽樣、表 1b 引用核對；皆描述性）→ 報告用語改為「test 的模型輸出只計算一次」。
5. X_main 原因分析含改寫自條文的句子（四個切分都有）→ 寫進限制；X_hard 列未來規劃。預演只涵蓋 calib（2017 osha）。

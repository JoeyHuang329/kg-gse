---
description: 凍結資料版本（例如 /freeze-data v1）：重建 processed 檔、雜湊、資料卡、洩漏測試、審查，並打 git tag。
argument-hint: <版本，如 v1>
disable-model-invocation: true
---
凍結資料版本 $0：
1. 確認 `data/processed/$0/` 不存在（存在就停止並詢問：應該升版本號）。
2. 從 `data/interim/` 依序執行資料階段的 CLI（parse_laws → build_graph → parse_cases → build_labels → make_splits），
   輸出到 `data/processed/$0/`：legal_nodes.jsonl、legal_edges.jsonl、aliases.json、cases_$0.jsonl、splits_$0.json。
3. 產生 `SHA256SUMS`（每個檔案）與 `DATA_CARD.md`（docs/context/03 §8 的全部項目，數字由程式計算）。
4. `python -m pytest -q`（含 tests/test_leakage.py，指向 $0）。
5. 交給 leakage-auditor 子代理審查；把報告存成 `results/audit_data_$0.md`。審查有「不通過」→ 停止，回報使用者。
6. 通過後：更新 PROGRESS「資料版本」；`git add` 程式與報告（data/ 不進 git）；commit `P5: freeze data $0`；`git tag data-$0`。

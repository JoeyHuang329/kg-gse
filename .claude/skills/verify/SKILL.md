---
description: 完整驗證：全部單元測試、洩漏測試、資料版本雜湊、schema 檢查。commit 前或凍結前使用。
disable-model-invocation: true
---
依序執行並回報每一步的結果（通過／失敗＋失敗摘要，不要貼完整 log）：
1. `python -m pytest -q`
2. 若存在 `tests/test_leakage.py`：`python -m pytest -q tests/test_leakage.py -v`（列出每個測試名稱與結果）
3. 若存在 `data/processed/`：對每個版本比對 `SHA256SUMS`（寫一段 Python 驗證，不要修改任何檔案）
4. 若存在 `candidates_*.jsonl` 或 `runs/*/predictions.jsonl`：抽前 3 行檢查欄位是否符合 `docs/context/01_data_contract.md`
5. `python scripts/status.py --brief`
失敗時：說明最可能的原因與修正方式，但**先不要修**，等使用者確認。

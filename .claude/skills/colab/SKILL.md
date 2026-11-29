---
description: 產生在 Google Colab 執行某個設定檔所需的 cell（clone 指定 commit、安裝、掛載 Drive、執行、回傳結果）。
argument-hint: <config 路徑> [GPU 類型 L4|A100]
disable-model-invocation: true
---
為 `$0` 產生 Colab cell（GPU：$1，預設 L4），格式依 `notebooks/colab_bootstrap.md`：
1. 取得目前 `git rev-parse HEAD`；若工作目錄有未 commit 的變更，提醒使用者先 commit 並 push。
2. cell：檢查 GPU → clone 該 commit → `pip install -e .` 與 colab 額外套件 → 掛載 Drive 並連結 data/ 與 runs/ →
   設定 HF 快取到 Drive → 執行 stage（可續跑）→ 印出 metrics 摘要 → 記錄 Colab 運算單元（請使用者手動填 meta.json 的 compute_units）。
3. 估計耗時與運算單元（依 PROGRESS 中記錄的每案秒數；沒有就說明無法估計）。
4. 把 cell 寫進 `notebooks/run_<run_id>.md`，並在 PROGRESS「要在 Colab 執行的指令」加一行。

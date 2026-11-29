# Colab 執行範本（/colab 會依此產生每個 run 的 cell）

> 前提：程式已 push 到 GitHub（私有 repo 需要 token；建議用 Colab「密鑰」功能存 `GH_TOKEN`，不要寫在 cell 裡）。
> data/ 與 runs/ 放在 Google Drive：`MyDrive/kg-gse/{data,runs}`（第一次請把本機的 data/processed 與需要的 interim 檔上傳）。

```python
# 1. GPU
!nvidia-smi --query-gpu=name,memory.total --format=csv
```
```python
# 2. 取得程式（指定 commit，確保可追溯）
from google.colab import userdata
import os
token = userdata.get('GH_TOKEN')            # 公開 repo 可省略
COMMIT = "<填入 git rev-parse HEAD>"
!git clone -q https://{token}@github.com/<帳號>/kg-gse.git /content/kg-gse
%cd /content/kg-gse
!git checkout -q {COMMIT}
!pip install -q -e ".[ml]"
```
```python
# 3. 資料與快取放 Drive（斷線不遺失）
from google.colab import drive
drive.mount('/content/drive')
!mkdir -p /content/drive/MyDrive/kg-gse/{data,runs,hf_cache}
!rm -rf data runs && ln -s /content/drive/MyDrive/kg-gse/data data && ln -s /content/drive/MyDrive/kg-gse/runs runs
os.environ["HF_HOME"] = "/content/drive/MyDrive/kg-gse/hf_cache"
os.environ["HF_TOKEN"] = userdata.get('HF_TOKEN') or ""
# 需要外部 API 的 run（B12、抽取）才設定；金鑰放 Colab 密鑰
for k in ("GROQ_API_KEY", "ANTHROPIC_API_KEY", "CLAUDE_BUDGET_USD"):
    try: os.environ[k] = userdata.get(k)
    except Exception: pass
```
```python
# 4. 執行（可續跑：重新執行同一個 cell 會跳過已完成的案件）
!python -m kggse.stages.run_t3 --config configs/<run>.yaml
```
```python
# 5. 評估與摘要
!python -m kggse.stages.evaluate --run runs/<run_id>
!cat runs/<run_id>/metrics.json | head -40
```
記得在 `runs/<run_id>/meta.json` 手動補上 `compute_units_before/after`（Colab 右上角的資源面板）。

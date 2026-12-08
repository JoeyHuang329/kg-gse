# Colab：T3 val（G1 η 掃描、B11、B8）— 5-1

> 執行環境：Colab **L4 GPU**（24 GB）。每一格都可以重跑；斷線後**從第 1 格依序重跑到中斷的那一格**即可續跑
> （`run_t3.py` 每 10 案寫一次檔，已完成的案件會跳過；輸出在 Drive 上，不會遺失）。
> 這份 notebook 只跑 **val_tune 的 20 案**，不碰任何 test。B12（Claude API）在本機執行，不在這裡。

## 事前準備（本機，一次）
1. 把 `data/interim/colab/bundle_val.tar.gz` 與 `bundle_val.tar.gz.sha256` 上傳到 Google Drive 的 `MyDrive/kg-gse/bundles/`。
2. Colab「密鑰」設定 `GH_TOKEN`（私有 repo 的 GitHub token，只需 read 權限）、`HF_TOKEN`（可省略；有的話下載較快）。
3. 記下 PROGRESS.md「待使用者執行」中寫的 commit（下面的 `COMMIT`）。

---

```python
# 1. GPU 與 Drive（約 30 秒）
#    預期：NVIDIA L4, 23034 MiB；Drive 掛載成功
!nvidia-smi --query-gpu=name,memory.total --format=csv
from google.colab import drive, userdata
import os
drive.mount('/content/drive')
D = "/content/drive/MyDrive/kg-gse"
!mkdir -p {D}/runs {D}/hf_cache {D}/bundles
os.environ["HF_HOME"] = f"{D}/hf_cache"          # Qwen3-8B 快取在 Drive（第二次起不用重新下載）
try: os.environ["HF_TOKEN"] = userdata.get("HF_TOKEN")
except Exception: pass
```

```python
# 2. 取得指定 commit 的程式並安裝（約 1–2 分鐘）
#    預期：HEAD is now at <COMMIT 前 7 碼>；transformers 5.24.1
COMMIT = "<填入 PROGRESS 中的 commit>"
token = userdata.get("GH_TOKEN")
if not os.path.exists("/content/kg-gse"):
    !git clone -q https://{token}@github.com/JoeyHuang329/kg-gse.git /content/kg-gse
%cd /content/kg-gse
!git fetch -q origin && git checkout -q {COMMIT} && git log -1 --oneline
!pip install -q -e . "transformers==5.24.1" accelerate
!python -c "import transformers, torch; print(transformers.__version__, torch.__version__, torch.cuda.is_available())"
!rm -rf runs && ln -s {D}/runs runs                # 輸出直接寫到 Drive（斷線不遺失）
```

```python
# 3. 解壓資料包並驗證 SHA256（約 10 秒）
#    預期：bundle_val.tar.gz: OK，以及包內 143 個檔都是 OK（最後一行顯示 0 個 FAILED）
!cd {D}/bundles && sha256sum -c bundle_val.tar.gz.sha256
!tar -xzf {D}/bundles/bundle_val.tar.gz -C /content/kg-gse
!sha256sum -c --quiet bundle_val.SHA256SUMS && echo "包內檔案全部 OK"
!wc -l data/interim/t3/val_tune/cases.jsonl     # 預期：20
```

```python
# 4. 下載／載入 Qwen3-8B（第一次約 10–15 分鐘、約 16 GB 寫進 Drive；之後約 1–3 分鐘）
#    預期：最後印出 ok 與參數數（約 8.2B）
from huggingface_hub import snapshot_download
p = snapshot_download("Qwen/Qwen3-8B", allow_patterns=["*.json", "*.safetensors", "*.txt", "tokenizer*", "merges.txt", "vocab.json"])
print("ok", p)
```

```python
# 5. 冒煙測試：G1（η=1）只跑 1 案（約 2–3 分鐘，含載入模型）
#    預期：最後一行是 {"run": "colab_smoke_g1", "n_cases": 1, ...}，parse_failure_rate 0.0、h1_rate 0.0、h2_rate 0.0
!python scripts/run_t3.py --config configs/t3/g1_eta1_val.yaml --limit 1 --run-id colab_smoke_g1
```

```python
# 6. G1 η 掃描（20 案 × 3；每個 η 約 3–5 分鐘＋載入 1–3 分鐘，合計約 15–25 分鐘）
#    預期：每個 run 最後印出 {"run": "t3_g1_eta…_val", "n_cases": 20, "cite_f1": …}
#    斷線：重跑本格即可（已完成的 run 會印「已完成 20 案，剩 0 案」並跳過）
for cfg in ["g1_eta0.5_val", "g1_eta1_val", "g1_eta2_val"]:
    !python scripts/run_t3.py --config configs/t3/{cfg}.yaml
```

```python
# 7. B11（G1、η=0）與 B8（自由生成）（各約 3–5 分鐘＋載入）
#    預期：{"run": "t3_b11_val", "n_cases": 20, …}、{"run": "t3_b8_val", "n_cases": 20, …, "parse_failure_rate": …}
!python scripts/run_t3.py --config configs/t3/b11_val.yaml
!python scripts/run_t3.py --config configs/t3/b8_val.yaml
```

```python
# 8. 摘要（結果已在 Drive：MyDrive/kg-gse/runs/t3_*_val/{meta.json,outputs.jsonl}）
#    預期：5 列（η 0.5／1／2、B11、B8），每列有 cite_f1、not_in_gold_rate、h1_rate、h2_rate、parse_failure_rate、avg_seconds
import json, glob
for m in sorted(glob.glob("runs/t3_*_val/meta.json")):
    d = json.load(open(m)); s = d.get("metrics", {})
    print(d["run_id"], d["status"], {k: round(v, 4) if isinstance(v, float) else v for k, v in s.items()})
```

## 跑完之後（本機）
把 Drive 的 `MyDrive/kg-gse/runs/t3_*_val/` 下載回本機的 `runs/`（或用 Drive 桌面版同步），然後告訴 Claude「T3 val 完成」。
η 依事前規則在 val 上選（62 §5：引用 F1 最高者）；η 決定後才寫 `configs/final_t3/`。

# Colab：T3 val（G1 η 掃描、B11、B8）— 依 docs/plans/67（帳號 A 算、帳號 B 存）

> **帳號 A** 執行這份 notebook（Colab Pro，L4 GPU）；結果寫到帳號 B 擁有、共享給 A 的 `kg-gse-colab/`。
> 這份只跑 **val_tune 的 20 案**（`data/interim/t3/val_tune/`，seed 20261127），不碰任何 test。B12（Claude API）在本機執行，不上 Colab。
> Colab Pro 不支援背景執行：分頁保持開啟、電腦不要休眠。
> **斷線續跑**：從格 1 重跑到格 5，再重跑格 6（run_t3 每 10 案寫檔並 fsync；已完成的案件與已完成的 run 會跳過）。
> 先看 67 第 2 節決定方案：帳號 A 剩餘空間 ≥ 300 MB → **方案甲**（本頁格 0–7）；不足 → **方案乙**（本頁最後：格 1′、5′、7′ 取代格 1、5、7）。

## 事前準備（本機與帳號 B，一次）
1. repo 改 Private 並 push（V-14）；Colab 用的 commit 寫在 PROGRESS「待使用者執行」。
2. 把本機的 `data/interim/colab/bundle_val.tar.gz` 與 `bundle_val.tar.gz.sha256` 放到帳號 B 的 `kg-gse-colab/bundles/`（67 第 6 節）。
3. 帳號 A 的 Colab Secrets：`GITHUB_TOKEN`（fine-grained、只限本 repo、Contents 唯讀）、`HF_TOKEN`（Read），都開啟 Notebook access（67 第 3 節）。

---

**格 0：確認 GPU**（數秒）
預期：`NVIDIA L4, 23034 MiB`（或相近的數字）。不是 L4 →「執行階段」→「變更執行階段類型」改成 L4。
```python
!nvidia-smi --query-gpu=name,memory.total --format=csv
```

**格 1：掛載 Drive，確認共享資料夾**（約 30 秒）
預期：列出 `bundles`、`runs`、`logs`，以及 `bundles/` 內的 `bundle_val.tar.gz`、`bundle_val.tar.gz.sha256`。
```python
from google.colab import drive
drive.mount('/content/drive')
IO = '/content/drive/MyDrive/kg-gse-colab'
import os
assert os.path.isdir(IO), '找不到 kg-gse-colab：請確認帳號 A 已在「我的雲端硬碟」新增捷徑'
!ls -la "{IO}" "{IO}/bundles"
```

**格 2：讀取權杖、clone 指定 commit**（約 20 秒；權杖不會印出）
預期：最後印出 `<COMMIT 前 7 碼> P9: …` 一行。
```python
from google.colab import userdata
import os, subprocess
os.environ['HF_TOKEN'] = userdata.get('HF_TOKEN')
COMMIT = 'XXXXXXX'   # ← 改成 PROGRESS「待使用者執行」寫的 commit（val 用；test 必須是 /lock-final t3 之後的 commit）
REPO = '/content/kg-gse'
if not os.path.isdir(REPO):
    gh = userdata.get('GITHUB_TOKEN')
    subprocess.run(['git', 'clone', '--quiet', f'https://x-access-token:{gh}@github.com/JoeyHuang329/kg-gse.git', REPO], check=True)
    subprocess.run(['git', '-C', REPO, 'remote', 'set-url', 'origin', 'https://github.com/JoeyHuang329/kg-gse.git'], check=True)
    del gh
subprocess.run(['git', '-C', REPO, 'fetch', '--quiet'], check=False)
subprocess.run(['git', '-C', REPO, 'checkout', '--quiet', COMMIT], check=True)
print(subprocess.run(['git', '-C', REPO, 'log', '-1', '--oneline'], capture_output=True, text=True).stdout)
```
> 第二次以後的 `fetch` 會失敗（remote 已移除權杖），是預期行為。要換 commit：「中斷連線並刪除執行階段」後從格 0 重來。

**格 3：安裝（不覆蓋 Colab 內建的 torch）**（約 1–2 分鐘）
`requirements-colab.txt` 固定 transformers 5.24.1、tokenizers 0.23.3、huggingface-hub 2.6.0（本機冒煙測試的版本），其餘不固定；
用一般的 pip install（不加 --no-deps），讓 pip 解析間接相依、不覆蓋 Colab 內建且相容的套件。
預期：最後一行印出 torch 版本、`5.24.1` 與 `NVIDIA L4`；pip 若印出相依衝突的警告，把訊息貼給 Claude Code。
```python
%cd /content/kg-gse
!pip install -q -e . --no-deps
!pip install -q -r requirements-colab.txt
!python -c "import torch, transformers; print(torch.__version__, transformers.__version__, torch.cuda.get_device_name(0))"
```

**格 4：解壓 bundle 並驗證雜湊**（約 10 秒）
預期：`bundle_val.tar.gz: OK`、`bundle OK`、`20 data/interim/t3/val_tune/cases.jsonl`。
解壓到 repo 根目錄：`data/interim/t3/val_tune/`（6 個檔）、`data/interim/{versions,laws,alignment}/…`、`data/interim/compat_chars.json`，
雜湊清單在 `bundle_manifest/bundle_val.SHA256SUMS`（143 個檔）。
```python
BUNDLE = 'bundle_val.tar.gz'   # test 階段改為 bundle_test.tar.gz
!cd "{IO}/bundles" && sha256sum -c {BUNDLE}.sha256
!tar -xzf "{IO}/bundles/{BUNDLE}" -C /content/kg-gse/
!cd /content/kg-gse && sha256sum -c --quiet bundle_manifest/{BUNDLE.replace('.tar.gz','')}.SHA256SUMS && echo "bundle OK"
!wc -l /content/kg-gse/data/interim/t3/val_tune/cases.jsonl
```

**格 5：下載 Qwen3-8B 到本機磁碟；把 runs、logs 連到共享資料夾**（第一次約 2–5 分鐘；同一個執行階段重跑幾秒）
預期：印出快取路徑，以及 `runs -> /content/drive/MyDrive/kg-gse-colab/runs`。
權重放在 Colab 本機磁碟 `/content/hf`（HF 快取），**不存 Drive**；run_t3 以模型名稱 `Qwen/Qwen3-8B` 讀同一個快取，不會重複下載。
```python
import os
os.environ['HF_HOME'] = '/content/hf'
from huggingface_hub import snapshot_download
print(snapshot_download('Qwen/Qwen3-8B'))
os.makedirs(f'{IO}/runs', exist_ok=True); os.makedirs(f'{IO}/logs', exist_ok=True)
!rm -rf /content/kg-gse/runs && ln -sfn "{IO}/runs" /content/kg-gse/runs
!ls -la /content/kg-gse/runs
```
> run_t3 會檢查 runs 這個符號連結的目標存在；Drive 沒掛載時會停下，不會把結果寫到暫存磁碟。

**格 6：執行 val — CC-30 第二輪（模板 v2）**（20 案；G1 四個 η＋B11 各約 2.5–7 分鐘，B8 約 2–3 分鐘，各加模型載入約 1 分鐘；合計約 20–45 分鐘）
預期：每個 run 先印「t3_r2_…_val：0 案已完成，剩 20 案」，最後印一行
`{"run": "t3_r2_…_val", "n_cases": 20, "cite_f1": …, "not_in_gold_rate": …, "h1_rate": 0.0, "h2_rate": 0.0, …}`
（G1／B11 的 H1、H2 必定是 0；B8 可能不是 0）。輸出在 `kg-gse-colab/runs/t3_r2_*_val/{meta.json,outputs.jsonl}`；第一輪的 `t3_*_val/` 保留、不要刪。
CC-30 後不應再出現大量 `CUDACachingAllocator … OOM` 警告；若仍出現，把 log 帶回本機。G1-fine 這輪不跑。
```python
%cd /content/kg-gse
import datetime; TS = datetime.datetime.now().strftime('%m%d_%H%M')
LOG = f"{IO}/logs/val_r2_{TS}.log"
!python scripts/run_t3.py --method g1  --split val_tune --config configs/t3/g1_eta0.5_val.yaml 2>&1 | tee -a "{LOG}"
!python scripts/run_t3.py --method g1  --split val_tune --config configs/t3/g1_eta1_val.yaml   2>&1 | tee -a "{LOG}"
!python scripts/run_t3.py --method g1  --split val_tune --config configs/t3/g1_eta2_val.yaml   2>&1 | tee -a "{LOG}"
!python scripts/run_t3.py --method g1  --split val_tune --config configs/t3/g1_eta4_val.yaml   2>&1 | tee -a "{LOG}"
!python scripts/run_t3.py --method b11 --split val_tune --config configs/t3/b11_val.yaml       2>&1 | tee -a "{LOG}"
!python scripts/run_t3.py --method b8  --split val_tune --config configs/t3/b8_val.yaml        2>&1 | tee -a "{LOG}"
```
摘要（可選，數秒）：
```python
import json, glob
for m in sorted(glob.glob('/content/kg-gse/runs/t3_r2_*_val/meta.json')):
    d = json.load(open(m)); s = d.get('metrics', {})
    print(d['run_id'], d['status'], {k: round(v, 4) if isinstance(v, float) else v for k, v in s.items()})
```

**格 7：結束前一定要執行（把寫入確實送到 Drive）**
預期：`已同步，可以關閉`。
```python
from google.colab import drive
drive.flush_and_unmount()
print('已同步，可以關閉')
```

---

## 方案乙（帳號 A 空間不足）：格 1′、5′、7′ 取代格 1、5、7；格 0、2、3、4、6 相同
> 本機一次性的 rclone 設定與 `RCLONE_CONF` Secret，照 67 第 5 節。格 6 的 `LOG` 改為 `/content/io/logs/val_{TS}.log`。

**格 1′：安裝並設定 rclone，取得 bundle**（約 1 分鐘）
預期：`rclone lsd` 列出 bundles、runs、logs；bundles 複製到 `/content/io/bundles`。
```python
!curl -fsSL https://rclone.org/install.sh | bash > /dev/null
from google.colab import userdata
import os
os.makedirs('/root/.config/rclone', exist_ok=True)
open('/root/.config/rclone/rclone.conf', 'w').write(userdata.get('RCLONE_CONF'))
!rclone lsd gdriveB:kg-gse-colab
!mkdir -p /content/io/bundles && rclone copy gdriveB:kg-gse-colab/bundles /content/io/bundles --progress
IO = '/content/io'          # 格 4 從這裡讀 bundle
```

**格 5′：模型下載；runs 留在本機磁碟，每 5 分鐘自動上傳**（同格 5）
斷線續跑時：先執行最後一行（註解拿掉）把 Drive 上已完成的部分拉回，再執行格 6。
```python
import os
os.environ['HF_HOME'] = '/content/hf'
from huggingface_hub import snapshot_download
print(snapshot_download('Qwen/Qwen3-8B'))
os.makedirs('/content/kg-gse/runs', exist_ok=True); os.makedirs('/content/io/logs', exist_ok=True)
!nohup bash -c 'while true; do rclone copy /content/kg-gse/runs gdriveB:kg-gse-colab/runs --quiet; rclone copy /content/io/logs gdriveB:kg-gse-colab/logs --quiet; sleep 300; done' > /content/sync.log 2>&1 &
# !rclone copy gdriveB:kg-gse-colab/runs /content/kg-gse/runs
```

**格 7′：結束前最後同步一次**
```python
!rclone copy /content/kg-gse/runs gdriveB:kg-gse-colab/runs --progress
!rclone copy /content/io/logs gdriveB:kg-gse-colab/logs --progress
```

---

## 跑完之後（本機）
照 67 第 6 節把 `kg-gse-colab/runs/t3_r2_*_val/` 取回本機 `runs/`，回覆「T3 val 完成」。本機執行 `python scripts/summarize_t3.py` 產生第二輪的表（含 CC-30 備案的判定）。
η 依事前規則在 val 上選（62 §5：引用 F1 最高者），之後才寫 `configs/final_t3/`。

---

# test（T3；/lock-final t3 之後；docs/plans/68 階段 4）
> **只能在 T3 鎖定之後執行**。COMMIT 用鎖定後的 commit（PROGRESS「待使用者執行」會寫明 `COMMIT_TEST`）。
> 每個方法只有一個 test run：`t3_g1_test`、`t3_b8_test`、`t3_b11_test`、`t3_qual_test`；B12 的 `t3_b12_test` 在本機跑。
> 狀態：`--stop-after 60` 跑到第 60 案停下（paused）→ 之後不加 `--stop-after` 的同一指令會從第 61 案續跑，跑完是 done。done 之後任何再執行都會被拒絕。
> **Colab 上沒有 gold**：每案只寫預測與 H1／H2 判定；P／R／F1、不在 gold 引用率由本機的 `scripts/score_t3.py` 計算。每案都記錄 `done_at`（V-12 依此判定）。
> 不要為了趕時間改 `--stop-after` 的數字或順序。斷線：重跑格 0–5（COMMIT_TEST、bundle_test）→ 格 T0 → 重跑中斷的那一格（已完成的案件會跳過）。

**開新的執行階段**：「執行階段」→「中斷連線並刪除執行階段」→ 確認 L4 → 依序執行格 0–5，只改兩處：
- 格 2：`COMMIT = 'COMMIT_TEST'`（PROGRESS 寫的值）
- 格 4：`BUNDLE = 'bundle_test.tar.gz'`；最後一行改成 `!wc -l /content/kg-gse/data/interim/t3/test_t3_150/cases.jsonl`，預期 `150`

**格 T0：共用設定**（秒）
```python
%cd /content/kg-gse
import datetime; TS = datetime.datetime.now().strftime('%m%d_%H%M')
LOG = f"{IO}/logs/test_{TS}.log"
RUN = "python scripts/run_t3.py --split test_t3_150"
```

**格 T1：前 60 案，依 G1 → B8 → B11 的順序（V-12）**（約 30 分鐘：G1 約 9 分、B8 約 7 分、B11 約 9 分，各加載入約 1 分鐘）
預期：每個 run 最後印 `{"run": "t3_…_test", "status": "paused", "n_done": 60, …}`；G1／B11 的 `h1_rate`、`h2_rate` 為 0.0。
```python
!{RUN} --config configs/final_t3/t3_g1.yaml  --stop-after 60 2>&1 | tee -a "{LOG}"
!{RUN} --config configs/final_t3/t3_b8.yaml  --stop-after 60 2>&1 | tee -a "{LOG}"
!{RUN} --config configs/final_t3/t3_b11.yaml --stop-after 60 2>&1 | tee -a "{LOG}"
```

**格 T2：qual（需要 G1 的前 60 案；約 5–8 分鐘）**
對 G1 前 60 案中有選出條文的案件各生成 3–5 句理由（Colab 沒有 gold；qual_3 的 3 案在本機依 eval.yaml 的規則挑）。預期最後一行 `"status": "done"`。
```python
!{RUN} --config configs/final_t3/t3_qual.yaml 2>&1 | tee -a "{LOG}"
```

**格 T3：續跑到 150 案（同樣順序；不加 --stop-after）**（約 35–40 分鐘）
預期：每個 run 最後印 `"status": "done", "n_done": 150`。
```python
!{RUN} --config configs/final_t3/t3_g1.yaml  2>&1 | tee -a "{LOG}"
!{RUN} --config configs/final_t3/t3_b8.yaml  2>&1 | tee -a "{LOG}"
!{RUN} --config configs/final_t3/t3_b11.yaml 2>&1 | tee -a "{LOG}"
```

**格 T4**：G1-fine 不做（CC-31），沒有這一格。

**格 T5：進度（隨時可執行；不影響 run）**
```python
import json, glob
for m in sorted(glob.glob('/content/kg-gse/runs/t3_*_test/meta.json')):
    d = json.load(open(m)); print(d['run_id'], d.get('status'), d.get('n_done'), '/', d.get('n_cases'))
```

**格 T6／格 8：打包並下載（RUNS 變數＋打包前檢查）**
> 2026-12-09 曾發生：檔名是 `colab_test_*`，內容卻是 val 的 run（打包那一行沿用了 val 的寫法）。
> 這一格先列出要打包的 run，**和預期清單不一致就停止，不產生打包檔**；打包後再檢查一次內容。val 階段把 `STAGE` 改成 `'val'`、`RUNS` 改成第二輪的 6 個 run。
```python
STAGE = 'test'
RUNS = ['t3_g1_test', 't3_b8_test', 't3_b11_test', 't3_qual_test']   # B12 在本機跑，不在這裡
import os, glob, json, datetime, subprocess
# 打包前檢查：每個 run 都存在、名稱以 _{STAGE} 結尾、有 meta 與 outputs
bad = [r for r in RUNS if not r.endswith(f'_{STAGE}')]
missing = [r for r in RUNS if not (os.path.isfile(f'{IO}/runs/{r}/meta.json') and os.path.isfile(f'{IO}/runs/{r}/outputs.jsonl'))]
assert not bad and not missing, f'停止：名稱不符 {bad}；缺少 {missing}'
for r in RUNS:
    d = json.load(open(f'{IO}/runs/{r}/meta.json')); print(r, d.get('status'), d.get('n_done'), '/', d.get('n_cases'))
LOGS = sorted(os.path.relpath(p, IO) for p in glob.glob(f'{IO}/logs/{STAGE}_*.log'))
print('logs:', LOGS)
TS2 = datetime.datetime.now().strftime('%m%d_%H%M')
os.makedirs(f'{IO}/exports', exist_ok=True)
NAME = f'colab_{STAGE}_{TS2}.tar.gz'; OUT = f'/content/{NAME}'
# -h：runs 是指向 Drive 的符號連結，打包時取實際內容；只打包 RUNS 與 LOGS 列出的項目
subprocess.run(['tar', '-czhf', OUT, '-C', IO] + [f'runs/{r}' for r in RUNS] + LOGS, check=True)
# 打包後檢查：內容的 run 目錄必須恰好等於 RUNS
top = {m.split('/')[1] for m in subprocess.run(['tar', '-tzf', OUT], capture_output=True, text=True, check=True).stdout.split() if m.startswith('runs/') and m.count('/') >= 1 and m.split('/')[1]}
assert top == set(RUNS), f'停止：打包內容 {sorted(top)} ≠ {sorted(RUNS)}'
!cd /content && sha256sum "{NAME}" > "{NAME}.sha256" && cat "{NAME}.sha256" && du -h "{NAME}"
!cp "{OUT}" "{OUT}.sha256" "{IO}/exports/"
from google.colab import files
files.download(OUT); files.download(OUT + '.sha256')
```
預期：印出 4 行 run 狀態（test 時都是 `done`，qual 為 `37 / 150`）、log 清單、一行雜湊與大小；任一檢查不符會以 `AssertionError: 停止：…` 結束且不下載。之後執行格 7。

---

# P2：第二階段（docs/plans/74 §2.8、§3；75 §2.1）
> run_id 命名：val＝`t3p2_g1v2_<設定>_p2val`；test＝`t3p2_<方法>_rest_p2test`、`t3p2_<方法>_t150_p2test`。打包時 `STAGE='p2val'` 或 `'p2test'`。
> **P2-4（test）只能在 /lock-final p2 之後執行**；COMMIT 用鎖定後的 commit（PROGRESS 會寫 `COMMIT_P2TEST`）。GPU 與 val 相同（L4），不要中途更換。
> 斷線續跑：重跑 P2-1、P2-2 → 重跑中斷的那一格（同一 run_id 會從斷點續跑；已完成的 run 會跳過或被拒絕）。

**P2-0：Drive 連結檢查（P2-1 之後、每次 P2-3／P2-4 開跑前都要執行；斷線續跑也一樣）**
12/09 val 時格 5 沒執行，7 個 run 寫在 Colab 本機磁碟（事後手動複製到 Drive 才打包）。為避免再發生：`runs` 不是連到 Drive 的符號連結就停止。
預期：印出 `runs -> /content/drive/MyDrive/kg-gse-colab/runs`；否則 `AssertionError: 停止：…`，回到 P2-1 執行格 5。
```python
import os
assert os.path.islink('/content/kg-gse/runs'), '停止：/content/kg-gse/runs 不是符號連結（格 5 沒執行）→ 先跑格 5'
assert os.path.realpath('/content/kg-gse/runs') == os.path.realpath(f'{IO}/runs') and os.path.isdir(f'{IO}/runs'), \
    '停止：runs 沒有連到 Drive 的 kg-gse-colab/runs（Drive 沒掛載？）'
print('runs ->', os.readlink('/content/kg-gse/runs'))
```

**P2-1：環境**（同格 0–3、格 5；約 5 分鐘）
「中斷連線並刪除執行階段」→ 確認 L4 → 依序執行格 0、1、2、3、5，只改一處：
- 格 2：`COMMIT = 'COMMIT_P2VAL'`（val；PROGRESS 寫的值）／`'COMMIT_P2TEST'`（test；p2 鎖定後的 commit）

**P2-2：解壓資料包並驗證 sha256**（約 10 秒；取代格 4）
預期：`bundle_p2val.tar.gz: OK`、`bundle OK`、`60 …/val60/cases.jsonl`（test：`bundle_p2test.tar.gz: OK`、`218 …/test_rest_218/cases.jsonl`、`150 …/test_t3_150/cases.jsonl`）。
```python
BUNDLE = 'bundle_p2val.tar.gz'   # test 階段改為 'bundle_p2test.tar.gz'
!cd "{IO}/bundles" && sha256sum -c {BUNDLE}.sha256
!tar -xzf "{IO}/bundles/{BUNDLE}" -C /content/kg-gse/
!cd /content/kg-gse && sha256sum -c --quiet bundle_manifest/{BUNDLE.replace('.tar.gz','')}.SHA256SUMS && echo "bundle OK"
!wc -l /content/kg-gse/data/interim/t3/val60/cases.jsonl 2>/dev/null; wc -l /content/kg-gse/data/interim/t3/test_rest_218/cases.jsonl /content/kg-gse/data/interim/t3/test_t3_150/cases.jsonl 2>/dev/null
```

**P2-3：val60 的 7 個網格設定（依序，可續跑）**（每個約 8–10 分鐘，含載入；合計約 60–70 分鐘）
設定（74 §3.2；t*＝0.30，results/p2/qend_calibration.json）：1–3＝min_k 0、q_end 0.30／0.20／0.10；4–6＝min_k 1、同樣三個 q_end；7＝min_k 1、q_end 0.30、max_k 2。η 固定 4。
預期：每個 run 最後印 `{"run": "t3p2_g1v2_…_p2val", "status": "done", "n_done": 60, …}`；`h1_rate`、`h2_rate` 為 0.0。
```python
%cd /content/kg-gse
import os; assert os.path.islink('/content/kg-gse/runs'), '停止：runs 沒連到 Drive（先跑格 5 與 P2-0）'
import datetime; TS = datetime.datetime.now().strftime('%m%d_%H%M')
LOG = f"{IO}/logs/p2val_{TS}.log"
for c in ['g1v2_q030_k0', 'g1v2_q020_k0', 'g1v2_q010_k0', 'g1v2_q030_k1', 'g1v2_q020_k1', 'g1v2_q010_k1', 'g1v2_q030_k1_m2']:
    !python scripts/run_t3.py --config configs/t3p2/{c}_val60.yaml 2>&1 | tee -a "{LOG}"
```
（11:00 前還沒跑完：直接打包已完成的部分；74 §3.1 的停損規則會採 q_end＝t*、min_k＝1、max_k＝8。）

**P2-4：test（只在 p2 鎖定之後；75 §2.1 的優先順序）**（1–5 約 2.4 小時；13:30 時 5 還沒結束就跳過 6；14:15 時 7–9 還沒結束就中止並打包）
```python
%cd /content/kg-gse
import os; assert os.path.islink('/content/kg-gse/runs'), '停止：runs 沒連到 Drive（先跑格 5 與 P2-0）'
import datetime; TS = datetime.datetime.now().strftime('%m%d_%H%M')
LOG = f"{IO}/logs/p2test_{TS}.log"
for c in ['t3p2_g1v2_rest', 't3p2_g1_rest', 't3p2_b8_rest', 't3p2_b11v2_rest', 't3p2_b8c_rest']:      # 1–5：P1、P2 與探索
    !python scripts/run_t3.py --config configs/final_p2/{c}.yaml 2>&1 | tee -a "{LOG}"
```
```python
import os; assert os.path.islink('/content/kg-gse/runs'), '停止：runs 沒連到 Drive（先跑格 5 與 P2-0）'  # 格 5 一定要跑（W-19）
!python scripts/run_t3.py --config configs/final_p2/t3p2_g1v2a1q_rest.yaml 2>&1 | tee -a "{LOG}"      # 6（選做）
```
```python
import os; assert os.path.islink('/content/kg-gse/runs'), '停止：runs 沒連到 Drive（先跑格 5 與 P2-0）'  # 格 5 一定要跑（W-19）
for c in ['t3p2_g1v2_t150', 't3p2_b11v2_t150', 't3p2_b8c_t150']:                                        # 7–9（事後對照）
    !python scripts/run_t3.py --config configs/final_p2/{c}.yaml 2>&1 | tee -a "{LOG}"
```
B12、B12C（`t3p2_b12_rest`、`t3p2_b12c_rest`）在本機由使用者執行（77 的 U-2），不在 Colab。

**P2-5／P2-6：打包並下載（STAGE／RUNS 檢查沿用格 T6）**
```python
STAGE = 'p2val'          # test 階段改為 'p2test'
EXPECT = {'p2val': ['t3p2_g1v2_q030_k0_p2val', 't3p2_g1v2_q020_k0_p2val', 't3p2_g1v2_q010_k0_p2val', 't3p2_g1v2_q030_k1_p2val',
                    't3p2_g1v2_q020_k1_p2val', 't3p2_g1v2_q010_k1_p2val', 't3p2_g1v2_q030_k1_m2_p2val'],
          'p2test': ['t3p2_g1v2_rest_p2test', 't3p2_g1_rest_p2test', 't3p2_b8_rest_p2test', 't3p2_b11v2_rest_p2test',
                     't3p2_b8c_rest_p2test', 't3p2_g1v2a1q_rest_p2test', 't3p2_g1v2_t150_p2test', 't3p2_b11v2_t150_p2test',
                     't3p2_b8c_t150_p2test']}[STAGE]
import os, glob, json, datetime, subprocess
RUNS = sorted(os.path.basename(p) for p in glob.glob(f'{IO}/runs/t3p2_*_{STAGE}'))
extra = [r for r in RUNS if r not in EXPECT]
missing = [r for r in EXPECT if r not in RUNS]
incomplete = [r for r in RUNS if not (os.path.isfile(f'{IO}/runs/{r}/meta.json') and os.path.isfile(f'{IO}/runs/{r}/outputs.jsonl'))]
assert RUNS and not extra and not incomplete, f'停止：多出 {extra}；缺 meta／outputs {incomplete}'
print('未執行（照實回報，不補）：', missing)
for r in RUNS:
    d = json.load(open(f'{IO}/runs/{r}/meta.json')); print(r, d.get('status'), d.get('n_done'), '/', d.get('n_cases'), d.get('gpu'))
LOGS = sorted(os.path.relpath(p, IO) for p in glob.glob(f'{IO}/logs/{STAGE}_*.log'))
print('logs:', LOGS)
TS2 = datetime.datetime.now().strftime('%m%d_%H%M')
os.makedirs(f'{IO}/exports', exist_ok=True)
NAME = f'colab_{STAGE}_{TS2}.tar.gz'; OUT = f'/content/{NAME}'
subprocess.run(['tar', '-czhf', OUT, '-C', IO] + [f'runs/{r}' for r in RUNS] + LOGS, check=True)
top = {m.split('/')[1] for m in subprocess.run(['tar', '-tzf', OUT], capture_output=True, text=True, check=True).stdout.split() if m.startswith('runs/') and m.count('/') >= 1 and m.split('/')[1]}
assert top == set(RUNS), f'停止：打包內容 {sorted(top)} ≠ {sorted(RUNS)}'
!cd /content && sha256sum "{NAME}" > "{NAME}.sha256" && cat "{NAME}.sha256" && du -h "{NAME}"
!cp "{OUT}" "{OUT}.sha256" "{IO}/exports/"
from google.colab import files
files.download(OUT); files.download(OUT + '.sha256')
```
預期：val 印出 7 行 `done 60 / 60 NVIDIA L4`、`未執行： []`、log 清單、一行雜湊。之後執行格 7。下載的檔案放到本機 `data/interim/colab_in/<STAGE>/`。

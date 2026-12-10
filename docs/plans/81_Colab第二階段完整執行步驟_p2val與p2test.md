# 81｜Colab 第二階段完整執行步驟：p2val（調參）與 p2test（測試）

> **依據**：`notebooks/colab_t3.md`（含 P2 段落的最新版）、74 §3、75 §2.1。
> **做法**：帳號 A（Colab Pro，L4）負責計算；結果寫到帳號 B 的 `kg-gse-colab/`（方案甲：Drive 掛載）。全部在瀏覽器中操作。
> **本文件的儲存格可以直接複製**。只有標 ✏️ 的地方要改值。
> **全程**：Colab 分頁保持開啟，電腦不要休眠（Colab Pro 不支援背景執行）。

---

## 總覽
| 階段 | 時間 | 你做的事 | 用到的 commit | 資料包 |
|---|---|---|---|---|
| A. p2val | 12/10 早上，約 80 分鐘 | push → 上傳資料包 → Colab P2-1～P2-3 → 打包下載 → 放到本機 | `ccf8764` | `bundle_p2val.tar.gz`（SHA256 開頭 `cde25522`） |
| （中間） | 約 09:00–10:30 | 貼 P14-1 給 Claude Code → 回覆「鎖定」 → Claude Code 產生 test 資料包 | — | — |
| B. p2test | 鎖定後，約 4 小時 | push → 上傳新資料包 → **新的執行階段** → Colab P2-1、P2-2、P2-4 → 打包下載 | 鎖定後的 commit（Claude Code 會告訴你，以下稱 `COMMIT_P2TEST`） | `bundle_p2test.tar.gz` |

---

# A. p2val（調參，60 案 × 7 個設定）

## A-0　本機準備（約 5 分鐘）
1. 在本機 repo 執行：
   ```bash
   git log --oneline -1        # 應該是 ccf8764 或更新
   git push
   ```
2. 回覆 Claude Code：「人名遮蔽照 CC-34，確認。」
3. 在檔案總管找到這兩個檔案：
   - `data/interim/colab/bundle_p2val.tar.gz`
   - `data/interim/colab/bundle_p2val.tar.gz.sha256`

## A-1　上傳資料包到帳號 B 的 Drive（瀏覽器，約 2 分鐘）
1. 用**帳號 B** 打開 drive.google.com → `kg-gse-colab` → `bundles`。
2. 把上面兩個檔案拖進去，等上傳完成（右下角顯示「上傳完成」）。
3. 確認 `bundles/` 內有 `bundle_p2val.tar.gz` 與 `bundle_p2val.tar.gz.sha256`。
   - 若有同名的舊檔，Drive 會建立「(1)」副本。請先刪除舊檔，或改名後再上傳，**檔名必須完全一致**。

## A-2　開 Colab（帳號 A）
1. 用**帳號 A** 打開 notebook。
2. 「執行階段」→「中斷連線並刪除執行階段」（確保是乾淨的環境）。
3. 「執行階段」→「變更執行階段類型」→ GPU 選 **L4** → 儲存。

## A-3　P2-1：環境（依序執行下面 5 格，約 5 分鐘；之後執行 P2-0）

**格 0：確認 GPU**（預期 `NVIDIA L4, 23034 MiB`）
```python
!nvidia-smi --query-gpu=name,memory.total --format=csv
```

**格 1：掛載 Drive**（會跳出授權視窗，用帳號 A 同意；預期列出 `bundles`、`runs`、`logs`，以及 bundles 內的 p2val 兩個檔）
```python
from google.colab import drive
drive.mount('/content/drive')
IO = '/content/drive/MyDrive/kg-gse-colab'
import os
assert os.path.isdir(IO), '找不到 kg-gse-colab：請確認帳號 A 已在「我的雲端硬碟」新增捷徑'
!ls -la "{IO}" "{IO}/bundles"
```

**格 2：clone 指定 commit**（✏️ `COMMIT`；預期最後印出 `ccf8764 P14: …`）
```python
from google.colab import userdata
import os, subprocess
os.environ['HF_TOKEN'] = userdata.get('HF_TOKEN')
COMMIT = 'ccf8764'   # ✏️ p2val 用 ccf8764；p2test 改成 COMMIT_P2TEST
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
> - 若出現 `pathspec 'ccf8764' did not match`：代表還沒 push。回本機 `git push`，然後「中斷連線並刪除執行階段」，從格 0 重來。
> - 第二次以後的 `fetch` 失敗是預期行為。

**格 3：安裝**（約 1–2 分鐘；預期最後印出 torch 版本、`5.24.1`、`NVIDIA L4`）
```python
%cd /content/kg-gse
!pip install -q -e . --no-deps
!pip install -q -r requirements-colab.txt
!python -c "import torch, transformers; print(torch.__version__, transformers.__version__, torch.cuda.get_device_name(0))"
```
pip 若印出相依衝突的警告，先截圖，繼續執行；最後一行正常就沒問題。

**格 5：下載模型、把 runs 連到 Drive**（第一次約 2–5 分鐘；預期 `runs -> /content/drive/MyDrive/kg-gse-colab/runs`）
```python
import os
os.environ['HF_HOME'] = '/content/hf'
from huggingface_hub import snapshot_download
print(snapshot_download('Qwen/Qwen3-8B'))
os.makedirs(f'{IO}/runs', exist_ok=True); os.makedirs(f'{IO}/logs', exist_ok=True)
!rm -rf /content/kg-gse/runs && ln -sfn "{IO}/runs" /content/kg-gse/runs
!ls -la /content/kg-gse/runs
```
> **格 5 一定要跑**：沒跑的話 run 會寫在 Colab 本機磁碟，斷線即消失。

**P2-0：Drive 連結檢查（格 5 之後、每次 P2-3／P2-4 開跑前都要執行；斷線續跑也一樣）**
12/09 val 時格 5 沒執行，7 個 run 寫在 Colab 本機磁碟（事後手動複製到 Drive 才打包）。`runs` 不是連到 Drive 的符號連結就停止。
預期：印出 `runs -> /content/drive/MyDrive/kg-gse-colab/runs`；否則 `AssertionError: 停止：…`，回去執行格 5。
```python
import os
assert os.path.islink('/content/kg-gse/runs'), '停止：/content/kg-gse/runs 不是符號連結（格 5 沒執行）→ 先跑格 5'
assert os.path.realpath('/content/kg-gse/runs') == os.path.realpath(f'{IO}/runs') and os.path.isdir(f'{IO}/runs'), \
    '停止：runs 沒有連到 Drive 的 kg-gse-colab/runs（Drive 沒掛載？）'
print('runs ->', os.readlink('/content/kg-gse/runs'))
```

## A-4　P2-2：解壓資料包並驗證（約 10 秒）
預期：`bundle_p2val.tar.gz: OK`、`bundle OK`、`60 /content/kg-gse/data/interim/t3/val60/cases.jsonl`。
```python
BUNDLE = 'bundle_p2val.tar.gz'   # ✏️ p2test 改為 'bundle_p2test.tar.gz'
!cd "{IO}/bundles" && sha256sum -c {BUNDLE}.sha256
!tar -xzf "{IO}/bundles/{BUNDLE}" -C /content/kg-gse/
!cd /content/kg-gse && sha256sum -c --quiet bundle_manifest/{BUNDLE.replace('.tar.gz','')}.SHA256SUMS && echo "bundle OK"
!wc -l /content/kg-gse/data/interim/t3/val60/cases.jsonl 2>/dev/null; wc -l /content/kg-gse/data/interim/t3/test_rest_218/cases.jsonl /content/kg-gse/data/interim/t3/test_t3_150/cases.jsonl 2>/dev/null
```
- 出現 `FAILED` 或 `No such file`：資料包沒有完整上傳，或檔名不對。回 A-1 重新上傳。**不要跳過驗證**。

## A-5　P2-3：跑 7 個設定（約 60–70 分鐘）
預期：每個 run 最後印 `{"run": "t3p2_g1v2_…_p2val", "status": "done", "n_done": 60, …}`，而且 `h1_rate`、`h2_rate` 為 0.0。
```python
%cd /content/kg-gse
import os; assert os.path.islink('/content/kg-gse/runs'), '停止：runs 沒連到 Drive（先跑格 5 與 P2-0）'
import datetime; TS = datetime.datetime.now().strftime('%m%d_%H%M')
LOG = f"{IO}/logs/p2val_{TS}.log"
for c in ['g1v2_q030_k0', 'g1v2_q020_k0', 'g1v2_q010_k0', 'g1v2_q030_k1', 'g1v2_q020_k1', 'g1v2_q010_k1', 'g1v2_q030_k1_m2']:
    !python scripts/run_t3.py --config configs/t3p2/{c}_val60.yaml 2>&1 | tee -a "{LOG}"
```
**在這 60–70 分鐘內**，回到本機做 A-8 的 U-1（不需要等 Colab）。

**進度查看**（隨時可執行，不影響執行中的 run；但這一格要等上一格跑完才會執行。想在執行中看進度，請到 Drive 看 `runs/` 下各資料夾的 `meta.json`）
```python
import json, glob
for m in sorted(glob.glob('/content/kg-gse/runs/t3p2_*_p2val/meta.json')):
    d = json.load(open(m)); print(d['run_id'], d.get('status'), d.get('n_done'), '/', d.get('n_cases'))
```

**斷線時**：
1. 重新連線（不要刪除執行階段）。
2. 依序重跑格 1、2、3、5、P2-0，以及 A-4。
3. 再重跑 A-5。已完成的 run 會跳過，中斷的 run 會從斷點續跑。
4. 若執行階段已被回收，就從 A-2 開始；不影響已寫到 Drive 的結果。

**停損**：11:00 時還沒跑完，就停止這一格（方塊按鈕），直接做 A-6，打包已完成的部分。

## A-6　P2-5／P2-6：打包並下載（✏️ `STAGE`；約 1 分鐘）
預期：
- 7 行 `done 60 / 60 NVIDIA L4`；
- `未執行（照實回報，不補）： []`；
- log 清單；
- 一行雜湊與檔案大小；
- 瀏覽器下載兩個檔案：`colab_p2val_<時間>.tar.gz` 與 `.sha256`。

```python
STAGE = 'p2val'          # ✏️ p2test 改為 'p2test'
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
- 出現 `AssertionError: 停止：…`：**不要修改這一格**，把訊息截圖貼給我或 Claude Code。
- 瀏覽器沒有跳出下載：到帳號 B 的 Drive `kg-gse-colab/exports/` 手動下載同名的兩個檔。

**格 7：結束前一定要執行**（預期 `已同步，可以關閉`）
```python
from google.colab import drive
drive.flush_and_unmount()
print('已同步，可以關閉')
```
執行後再「中斷連線並刪除執行階段」，不要繼續消耗運算單元。

## A-7　把下載的檔案放到本機
1. 在本機 repo 建立資料夾 `data/interim/colab_in/p2val/`（沒有就新建）。
2. 把瀏覽器下載資料夾中的 `colab_p2val_<時間>.tar.gz` 與 `.sha256` **移**過去。
3. 不需要自己解壓，Claude Code 會驗證並解壓。

## A-8　（與 A-5 同時）本機執行 U-1：裁定器驗證，約 USD 0.16
```bash
python scripts/judge_citations.py --validate h3_40 --dry-run
python scripts/judge_citations.py --validate h3_40 --allow-paid
python scripts/status.py --brief
```
記下最後的帳本累計（預期約 USD 2.45）。

## A-9　交給 Claude Code
貼 77 的 P14-1，把開頭改成：
```
val60 的 Colab 輸出已下載到 data/interim/colab_in/p2val/colab_p2val_<時間>.tar.gz（＋.sha256）。
U-1 已跑完，帳本累計 USD <數字>（或：U-1 失敗，錯誤訊息如下：…）。
judge_prompt 與 strict_precision 已在 ccf8764 處理。
```
其餘照 77 的 P14-1。看完它列的鎖定前審查清單後，回覆「**鎖定**」。
鎖定後，Claude Code 會回報：
- `COMMIT_P2TEST`（鎖定後的 commit）；
- `bundle_p2test.tar.gz` 的 SHA256；
- U-2 的指令。

---

# B. p2test（測試，鎖定後才能做）

## B-0　本機準備
1. `git push`（**一定要**，否則 Colab 拿不到鎖定後的 commit）。
2. 找到 `data/interim/colab/bundle_p2test.tar.gz` 與 `.sha256`。

## B-1　上傳到帳號 B 的 Drive
同 A-1，放到 `kg-gse-colab/bundles/`。p2val 的舊檔可以留著，名稱不同。

## B-2　開新的執行階段（帳號 A）
「中斷連線並刪除執行階段」→ 確認 GPU 是 **L4**（和 p2val 相同，**不要換成 A100**）。

## B-3　P2-1：依序執行格 0、1、2、3、5，再執行 P2-0
**格 5 一定要跑**；跑完格 5 後執行 A-3 的 **P2-0**（runs 必須是連到 Drive 的符號連結，否則停止）。斷線續跑時也要再跑格 5 與 P2-0。
只改格 2 一處：
```python
COMMIT = 'COMMIT_P2TEST'   # ✏️ 換成 Claude Code 給的 7 碼
```
預期印出 `<7碼> P14: p2 鎖定…`。

## B-4　P2-2：解壓並驗證
執行 A-4 那一格，只改一處：
```python
BUNDLE = 'bundle_p2test.tar.gz'
```
預期：`bundle_p2test.tar.gz: OK`、`bundle OK`、`218 …/test_rest_218/cases.jsonl`、`150 …/test_t3_150/cases.jsonl`。

## B-5　P2-4：依優先順序執行（共 3 格）

> **格 5 一定要跑**（W-19：12/10 凌晨的 p2test 因格 5 沒跑、runs 沒連到 Drive，9 個 run 的輸出隨執行階段回收而遺失）。每一格開頭都有 islink 檢查；斷線或換執行階段後，先重跑格 5 與 P2-0。

**格 P2-4a：方法 1–5**（約 2.4 小時；P1、P2 與探索性比較的必要項目）
```python
%cd /content/kg-gse
import os; assert os.path.islink('/content/kg-gse/runs'), '停止：runs 沒連到 Drive（先跑格 5 與 P2-0）'
import datetime; TS = datetime.datetime.now().strftime('%m%d_%H%M')
LOG = f"{IO}/logs/p2test_{TS}.log"
for c in ['t3p2_g1v2_rest', 't3p2_g1_rest', 't3p2_b8_rest', 't3p2_b11v2_rest', 't3p2_b8c_rest']:
    !python scripts/run_t3.py --config configs/final_p2/{c}.yaml 2>&1 | tee -a "{LOG}"
```
預期：每個 run 最後印 `"status": "done", "n_done": 218`。G1 系列的 `h1_rate`、`h2_rate` 為 0.0；B8 可能不是 0。

**格 P2-4b：方法 6（選做）**：**只有在 13:30 前 P2-4a 已經結束才執行**，否則跳過。
```python
import os; assert os.path.islink('/content/kg-gse/runs'), '停止：runs 沒連到 Drive（先跑格 5 與 P2-0）'  # 格 5 一定要跑（W-19）
!python scripts/run_t3.py --config configs/final_p2/t3p2_g1v2a1q_rest.yaml 2>&1 | tee -a "{LOG}"
```

**格 P2-4c：方法 7–9（test_t3_150 上的事後對照，約 60 分鐘）**
```python
import os; assert os.path.islink('/content/kg-gse/runs'), '停止：runs 沒連到 Drive（先跑格 5 與 P2-0）'  # 格 5 一定要跑（W-19）
for c in ['t3p2_g1v2_t150', 't3p2_b11v2_t150', 't3p2_b8c_t150']:
    !python scripts/run_t3.py --config configs/final_p2/{c}.yaml 2>&1 | tee -a "{LOG}"
```
**14:15 時還沒結束**：停止這一格，直接打包（B-6）。未完成的 run 會出現在「未執行」或狀態為 paused，照實回報即可。

**test 的規則**：
- **不要**為了趕時間修改設定檔、`--stop-after` 或順序；
- 斷線時依 A-5 的方式續跑，同一 run_id 會從斷點繼續；
- 已經 done 的 run 再執行會被拒絕，這是正常的保護。

## B-6　打包下載、同步
1. 執行 A-6 那一格，只改 `STAGE = 'p2test'`。
   預期：已完成的 run 各一行 `done 218 / 218`（t150 是 `150 / 150`）；`未執行` 列出跳過的項目。
2. 執行格 7。
3. 「中斷連線並刪除執行階段」。

## B-7　放到本機並交給 Claude Code
1. 把下載的檔案移到 `data/interim/colab_in/p2test/`。
2. 確認 U-2（B12、B12C）已經在本機跑完（見 B-8）。
3. 貼 77 的 P15-1。

## B-8　（與 B-5 同時）本機執行 U-2：B12、B12C，各約 USD 3.2
```bash
python scripts/run_t3.py --config configs/final_p2/t3p2_b12_rest.yaml --dry-run
python scripts/run_t3.py --config configs/final_p2/t3p2_b12_rest.yaml --allow-paid
python scripts/status.py --brief
python scripts/run_t3.py --config configs/final_p2/t3p2_b12c_rest.yaml --allow-paid
python scripts/status.py --brief
```
- 以 Claude Code 鎖定後回報的指令為準。
- 每個約 5 分鐘。中斷後再執行同一指令即可續跑，不會重複扣費。

---

## 附錄：常見狀況
| 狀況 | 處理 |
|---|---|
| 格 0 不是 L4 | 變更執行階段類型；L4 沒有配額時，等幾分鐘再試。p2val 與 p2test 必須同一種 GPU |
| 格 1 找不到 `kg-gse-colab` | 帳號 A 的「與我共用」→ 對 `kg-gse-colab` 按右鍵 → 「新增捷徑」→「我的雲端硬碟」 |
| 格 2 `pathspec … did not match` | 本機還沒 push；push 後刪除執行階段，從格 0 重來 |
| 格 3 出現 pip 相依衝突警告 | 最後一行正常就繼續；截圖給 Claude Code 備查 |
| sha256 `FAILED` | 重新上傳資料包，不要跳過 |
| 出現 CUDA OOM 而且 run 中止 | 重跑同一格（會續跑）；連續兩次中止就截圖停下，問我 |
| 打包時 `AssertionError` | 不要改那一格；截圖回報 |
| Drive 上 `runs/` 有第一階段的 `t3_*` 資料夾 | 正常；P2 的打包只抓 `t3p2_*_{STAGE}` |

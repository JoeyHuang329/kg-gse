# 68｜Colab 時期執行手冊：T3 val → 鎖定 → T3 test → 交付（方案甲；v3：加入第二輪 val〔CC-30〕）
> **2026-12-09 註**：附錄 A 的打包方式已由 notebooks/colab_t3.md 格 T6 取代。

> 依據：repo commit 23fbce2 的 `notebooks/colab_t3.md`、`configs/t3/`、`scripts/run_t3.py --help`、`lock-final` SKILL，以及 67（雙帳號）。
> **分工**：帳號 A 跑 Colab（L4）；帳號 B 擁有 `kg-gse-colab/`；B12 與所有鎖定、評估都在本機做。
> **舊檔作廢**：`notebooks/colab_bootstrap.md` 是第一輪的範本（`GH_TOKEN`、HF 快取放 Drive），**不要用**；一律以 `notebooks/colab_t3.md` 與本手冊為準。
> 標 ⌨️ 的步驟在本機終端機（WSL），標 ☁️ 的在 Colab（帳號 A），標 🖱️ 的在瀏覽器手動操作，標 🤖 的是貼給 Claude Code 的提示詞。
> **檔案進出方式（v2）**：Drive 只用瀏覽器操作，不需要安裝 Google 雲端硬碟電腦版。
> - 本機 → Drive：在瀏覽器以帳號 B 上傳。repo 在 WSL 的 `/mnt/d/Projects/kg-gse`，等於 Windows 的 `D:\Projects\kg-gse`。
> - Colab → 本機：Colab 把結果打包成**單一 tar.gz**，用瀏覽器下載到 Windows 的「下載」資料夾，再用本機指令解壓進 repo（見附錄 A、B）。
>   不要直接在 Drive 網頁下載整個 runs 資料夾：Drive 會自動壓成 zip、有時拆成多個檔，也無法驗證雜湊。

## 時程總覽
| 階段 | 時間 | 地點 | 產出 |
|---|---|---|---|
| 0 事前準備 | 12/9 早上（約 20 分鐘） | 本機、Drive | 共享資料夾、Secrets、bundle_val |
| 1 val 執行 | 12/9 上午（約 40 分鐘） | ☁️ | runs/t3_*_val |
| 2 val 收尾＋B12 val＋選 η | 12/9 中午 | ⌨️🤖 | η、B12 單價實測 |
| 3 T3 final＋鎖定＋test 資料包 | 12/9 下午 | ⌨️🤖 | configs/final_t3、TEST_LOCK（t3）、bundle_test |
| 4 test 執行 | 12/9 晚上 → 12/10 上午 | ☁️＋⌨️（B12） | runs/t3_*_test |
| 5 12:00 時間規則 | 12/10 12:00 | ⌨️🤖 | t3_sample_decision.json |
| 6 交付 | 12/10 中午 | ⌨️🤖 | h3_40、qual3、--deep ✅ |

---

## 階段 0：事前準備（一次）
| # | 步驟 | 完成？ |
|---|---|---|
| 0.1 | ⌨️ repo 改成 **Private**，再執行 `git push && git push --tags`（GitHub 上要看得到 23fbce2） | |
| 0.2 | 帳號 B：data/ 的「一般存取權」為「限制」；建立 `kg-gse-colab/{bundles,runs,logs}`；以「編輯者」共享給帳號 A（67 §1） | |
| 0.3 | 帳號 A：在「與我共用」中把 `kg-gse-colab` 新增捷徑到「我的雲端硬碟」（67 §2）。採**方案甲** | |
| 0.4 | 帳號 A 的 Colab Secrets：`GITHUB_TOKEN`、`HF_TOKEN`，都開啟 Notebook access（已完成） | ✅ |
| 0.5 | ⌨️ 上傳 bundle 的兩個檔到 `kg-gse-colab/bundles/`（見下） | |
| 0.6 | ⌨️ 本機 `.env` 有 `ANTHROPIC_API_KEY`、`CLAUDE_BUDGET_USD=5`（B12 用；不上 Colab） | |

0.5 的做法：
```bash
# ⌨️ 先確認檔案正確
cd /mnt/d/Projects/kg-gse
sha256sum data/interim/colab/bundle_val.tar.gz     # 必須等於 78cdff62c4648594…91b7
```
🖱️ 瀏覽器以**帳號 B** 開啟 Google 雲端硬碟 → 進入 `kg-gse-colab/bundles/` →「新增」→「檔案上傳」→
到 `D:\Projects\kg-gse\data\interim\colab\` 選取 `bundle_val.tar.gz` 與 `bundle_val.tar.gz.sha256` 兩個檔。
上傳完成後，在 Colab 格 4 會再驗證一次雜湊。

---

## 階段 1：☁️ T3 val（帳號 A；約 40 分鐘）
1. 帳號 A 開啟 Colab →「檔案」→「上傳筆記本」或新建，依 `notebooks/colab_t3.md` 建立格 0–7。
   最快的方式：在 GitHub 網頁開啟該檔，逐格複製。
2. 「執行階段」→「變更執行階段類型」→ **L4 GPU** → 儲存。
3. 依序執行格 0–7。格 2 的 `COMMIT = '23fbce2'`。

| 格 | 預期輸出 | 時間 | 不符合時 |
|---|---|---|---|
| 0 | `NVIDIA L4, 23034 MiB` | 秒 | 改執行階段類型 |
| 1 | 列出 bundles、runs、logs；bundles 內有兩個檔 | 30 s | 帳號 A 的捷徑沒建好（0.3） |
| 2 | `23fbce2 P9: requirements-colab 固定版本…` | 20 s | 權杖錯誤或 repo 未 push（0.1） |
| 3 | 最後一行：torch 版本、`5.24.1`、`NVIDIA L4` | 1–2 min | 相依衝突的警告 → 貼給 Claude Code |
| 4 | `bundle_val.tar.gz: OK`、`bundle OK`、`20 …/cases.jsonl` | 10 s | 上傳不完整 → 重傳 |
| 5 | 快取路徑；`runs -> /content/drive/MyDrive/kg-gse-colab/runs` | 2–5 min | HF 403 → 檢查 HF_TOKEN |
| 6 | 5 個 run，每個最後印 `{"run": "t3_…_val", "n_cases": 20, …}`；G1、B11 的 `h1_rate`、`h2_rate` 為 0.0 | 20–30 min | 見故障排除 |
| 7 | `已同步，可以關閉` | 秒 | — |

4. **（選做，約 5–10 分鐘）在格 6 之後、格 7 之前**新增一格，量 G1-fine 的耗時，用來決定 V-03：
```python
!python scripts/run_t3.py --config configs/t3/g1_fine_val.yaml 2>&1 | tee -a "{LOG}"
```
5. 記下 Colab 右上角「資源」面板的運算單元餘額（開始與結束各一次），之後寫進 meta。

**故障排除（val 與 test 共用）**
| 症狀 | 處理 |
|---|---|
| 分頁斷線、執行階段被回收 | 從格 0 開始重跑到格 5，再重跑格 6。已完成的案件與 run 會自動跳過 |
| `CUDA out of memory` | 不要改設定。把錯誤訊息（含案件 ID）貼給 Claude Code |
| run 停在「runs 目標不存在」 | Drive 沒掛載：重跑格 1、格 5 |
| G1 或 B11 的 `h1_rate`／`h2_rate` ≠ 0 | 停止，把該 run 的 meta.json 與前 3 筆 outputs 貼給 Claude Code（約束有漏洞） |
| pip 衝突警告 | `datasets … requires huggingface-hub<2.0` 這一則可以忽略（本研究不使用 datasets）；其他警告貼給 Claude Code |

---

## 階段 1b：☁️ 第二輪 val（CC-30；commit ccdf5b8）
> 第一輪的結果：G1 從未選擇結束選項，所以三個 η 的結果相同。CC-30 修正了提示模板、改用逐 token 平均的 LM 分數、修正 OOM。
> 第一輪的 run（`t3_*_val`）保留在 Drive，不要刪除；第二輪的 run_id 是 `t3_r2_*`，不會互相覆蓋。
> **用的是 `colab_t3`（您已建立的 notebook），不是 bootstrap。** `colab_bootstrap.md` 一律不用。

**1b.0 事前（本機與瀏覽器）**
1. ⌨️ `git push`（GitHub 上要看得到 ccdf5b8）。
2. 🖱️ 用瀏覽器以帳號 B 把新的 `bundle_val.tar.gz` 與 `bundle_val.tar.gz.sha256`（`D:\Projects\kg-gse\data\interim\colab\`）上傳到 `kg-gse-colab/bundles/`，**取代同名的舊檔**。
   新 sha256 為 `1444dbcc919f…0671`。若 Drive 把它存成「bundle_val (1).tar.gz」，先刪除舊檔，再把新檔改名。
3. ⌨️ 取得第二輪的格 6 指令，複製輸出的內容：
   ```bash
   cd /mnt/d/Projects/kg-gse
   git show ccdf5b8:notebooks/colab_t3.md | awk '/^\*\*格 6/,/^\*\*格 7/'
   ```
   也可以在 GitHub 網頁開啟 `notebooks/colab_t3.md`，切到 ccdf5b8，複製格 6。

**1b.1 ☁️ 在 colab_t3 notebook 中修改四處，再執行**
| 位置 | 修改 |
|---|---|
| 執行前 | 「執行階段」→「**中斷連線並刪除執行階段**」（一定要做：舊執行階段裡的 repo 無法 fetch 新 commit）→ 確認 L4 |
| 格 2 | `COMMIT = 'ccdf5b8'` |
| 格 6 | 整格內容換成 1b.0 第 3 步取得的第二輪指令（6 條 run，run_id 為 `t3_r2_*`） |
| 刪除 | 第一輪加的「g1_fine_val」那一格，第二輪不跑 G1-fine |
| 附錄 A（格 8） | 打包那一行改成只打包第二輪：`!cd "{IO}" && tar -czhf "{OUT}" runs/t3_r2_*_val logs/val_*.log` |

接著依序執行：格 0 → 1 → 2 → 3 → 4 → 5 → 6 → 格 8（附錄 A，`STAGE = 'val'`）→ 格 7。

| 格 | 第二輪的預期 |
|---|---|
| 2 | `ccdf5b8 …` |
| 4 | `bundle_val.tar.gz: OK`（新雜湊）、`bundle OK`、`20 …/cases.jsonl` |
| 6 | 每個 run 最後印一行 `{"run": "t3_r2_…_val", "n_cases": 20, …}`；**OOM 警告應該大幅減少或消失**；G1 各 η 的結果應該互不相同，平均引用數應明顯少於 5.85 |
| 8 | 打包檔內只有 `runs/t3_r2_*_val/…` 與 logs |

預估：開機 5–8 分鐘，格 6 約 20–45 分鐘，約 2–3 個運算單元。
若格 6 仍出現大量 OOM，或 G1 各 η 的結果仍然完全相同，打包後照樣取回，並把格 6 的輸出貼給 Claude Code。

**1b.2 ⌨️ 取回**：附錄 B（`STAGE=val`）。解壓後 `ls runs | grep t3_r2` 應有 6 個資料夾。

---

## 階段 2：val 收尾、B12 val、選 η（本機）
**2.1 取回 val 結果**
1. ☁️ 在 Colab 格 6 之後、格 7 之前，執行附錄 A 的「格 8」（`STAGE = 'val'`），瀏覽器會下載 `colab_val_<時間>.tar.gz` 與 `.sha256`。
2. ⌨️ 依附錄 B，解壓到 repo（`STAGE=val`）。
3. ☁️ 再執行格 7。
**2.2 ⌨️ B12 val（付費，約 USD 0.08；第二輪必做，因為模板已更新）**
指令以 PROGRESS「待使用者執行」中第二輪的 B12 指令為準（run_id `t3_r2_b12_val`）。格式如下：
```bash
python scripts/run_t3.py --config <PROGRESS 寫的第二輪 b12 設定檔> --dry-run      # 只印提示與預估；確認提示含結束選項規則
python scripts/run_t3.py --config <PROGRESS 寫的第二輪 b12 設定檔> --allow-paid   # 實際呼叫（5 案）
```
**2.3 🤖 貼給 Claude Code（5-2）**
```
▶ 5-2（第二輪）｜T3 val 結果與 η（Colab 第二輪結果已取回本機 runs/t3_r2_*_val/；B12 第二輪 val 已在本機跑完）
1. 驗證 runs/t3_r2_*_val 的 meta（commit ccdf5b8、設定雜湊、n_cases=20、status done）；B12 的實際費用與解析失敗。
   用 8B 的 trace 複核 CC-30 的診斷（結束選項被選中的案件比例、各項分數的範圍）。
2. η ∈ {0.5, 1, 2, 4}：以引用 F1 選擇，同分取較小的 η。若觸發 CC-30 的備案（結束選項被選中的案件 < 25%），照備案執行，並說明。
3. val 表（results/tables/t3_val.md）：G1（三種 η）、B11、B8、B12：H1、H2、引用 P/R/F1、不在 gold 引用率、解析失敗、秒／案。
4. 依 Colab 實測的秒數，推估 test_t3_150 各方法的 Colab 時數、前 60 案完成時刻；B12 推估 60／150 案的費用。
   有跑 g1_fine_val 的話，一併推估 G1-fine 的時數。
5. 停下來問我：G1／B11 的 H1 或 H2 ≠ 0；B12 推估 150 案 > USD 5。
回報 val 表、η、時數與費用推估。
```

---

## 階段 3：T3 final、鎖定、test 資料包（本機）
**3.1 🤖 貼給 Claude Code（5-3，修訂版；取代 64 的 5-3）**
```
▶ 5-3｜T3 final 設定、test 執行機制、鎖定準備（CC-4；V-12；62 §5）

1. configs/final_t3/：t3_g1.yaml（選定 η）、t3_b11.yaml、t3_b8.yaml、t3_b12.yaml、t3_qual.yaml；
   G1-fine：若 5-2 推估「12/10 12:00 前，G1／B8／B11 的 150 案＋G1-fine 的 60 案」都做得完，加 t3_g1_fine.yaml，否則不做並記錄（V-03）。
   split 一律為 test_t3_150（固定順序）；輸入資料夾 data/interim/t3/test_t3_150/。
2. run_t3 的 test 執行機制：
   - 新增 --stop-after N：依固定順序處理到第 N 案就停止，run 狀態記為 paused（不是 done）；同一 run_id 下次執行從第 N+1 案續跑。
     test 時允許 --stop-after，但仍禁止 --limit、--model、--run-id。加上測試。
   - test 的 run_id 固定：t3_g1_test、t3_b11_test、t3_b8_test、t3_b12_test、t3_qual_test（、t3_g1_fine_test）。
     begin／crash／paused／done 狀態沿用 t1 的 test_run 機制；done 之後拒絕任何再執行。
   - qual 依 eval.yaml 的 qual_3 規則，從 t3_g1_test 的前 60 案結果挑選，所以只能在 G1 完成前 60 案後執行；否則拒絕並說明。
3. lock_final.py 的 t3 階段：TEST_LOCK 只「新增」t3 的設定雜湊、run_ids、t3 輸入清單
   （prompt_system.txt、common.yaml、few-shot、runs/t1_test/g1_candidates_test_t3_150.jsonl、T1 test 的 RRF 候選），
   不得改動 t1 的任何項目。先用 --dry-run 印出將寫入的內容。
4. make_colab_bundle.py --split test_t3_150：TEST_LOCK 中沒有 t3 階段時拒絕。
   內容：150 案的 X_main（不含 gold）、G1／B8 候選、證據卡、few-shot、版本登錄等，結構與 val 相同。
   gold 不放進 bundle，H1／H2／不在 gold 引用率在本機計算；若目前 run_t3 必須讀 gold，改成 Colab 只輸出預測，本機另算指標，並說明。
5. notebooks/colab_t3.md 新增「test」一節，格 T1–T6 照 docs/plans/68 階段 4 的指令與順序，填入實際參數。
6. 更新 check_progress 的 M5、M6。commit 前跑全套 pytest。
回報：final_t3 清單、G1-fine 做或不做、lock_final --stage t3 --dry-run 的輸出。先不要鎖定。
```
**3.2 🤖 鎖定 T3**（審查結果出來後，由您回覆「鎖定」）
```
▶ /lock-final t3：leakage-auditor 審查（final_t3 全部、t3 輸入清單、bundle 規格、run_t3 的 test 機制），審查結果給我看，等我回覆「鎖定」。
鎖定後：commit、tag test-lock-t3；產生 bundle_test.tar.gz 與 .sha256；PROGRESS 寫明 Colab test 要用的 COMMIT（鎖定後的 commit）。
```
**3.3 ⌨️ 鎖定後**
```bash
git push && git push --tags                       # Colab 要 clone 鎖定後的 commit
git log -1 --format=%h                            # 記下 COMMIT_TEST
sha256sum data/interim/colab/bundle_test.tar.gz   # 和 .sha256 檔的內容比對
```
🖱️ 用瀏覽器以帳號 B 把 `D:\Projects\kg-gse\data\interim\colab\` 中的 `bundle_test.tar.gz` 與 `bundle_test.tar.gz.sha256` 上傳到 `kg-gse-colab/bundles/`。

---

## 階段 4：T3 test（☁️＋⌨️；12/9 晚上 → 12/10 上午）
### 4.1 ☁️ 開新的執行階段
「執行階段」→「中斷連線並刪除執行階段」→ 確認是 L4 → 依序執行格 0–5，修改兩處：
- 格 2：`COMMIT = 'COMMIT_TEST'`（3.3 記下的值）
- 格 4：`BUNDLE = 'bundle_test.tar.gz'`；最後一行改為 `!wc -l /content/kg-gse/data/interim/t3/test_t3_150/cases.jsonl`，預期 150

### 4.2 ☁️ 依序執行（每格一個；實際參數以 notebook 的「test」一節為準）
```python
# 格 T0：共用設定
%cd /content/kg-gse
import datetime; TS = datetime.datetime.now().strftime('%m%d_%H%M')
LOG = f"{IO}/logs/test_{TS}.log"
RUN = "python scripts/run_t3.py --split test_t3_150"
```
```python
# 格 T1：前 60 案，依 G1 → B8 → B11 的順序（V-12）
!{RUN} --config configs/final_t3/t3_g1.yaml  --stop-after 60 2>&1 | tee -a "{LOG}"
!{RUN} --config configs/final_t3/t3_b8.yaml  --stop-after 60 2>&1 | tee -a "{LOG}"
!{RUN} --config configs/final_t3/t3_b11.yaml --stop-after 60 2>&1 | tee -a "{LOG}"
```
```python
# 格 T2：qual_3（需要 G1 的前 60 案；約 5 分鐘）
!{RUN} --config configs/final_t3/t3_qual.yaml 2>&1 | tee -a "{LOG}"
```
```python
# 格 T3：續跑到 150 案（同樣順序；不加 --stop-after，跑完狀態為 done）
!{RUN} --config configs/final_t3/t3_g1.yaml  2>&1 | tee -a "{LOG}"
!{RUN} --config configs/final_t3/t3_b8.yaml  2>&1 | tee -a "{LOG}"
!{RUN} --config configs/final_t3/t3_b11.yaml 2>&1 | tee -a "{LOG}"
```
```python
# 格 T4（只有 5-3 決定做 G1-fine 時）：前 60 案
!{RUN} --config configs/final_t3/t3_g1_fine.yaml --stop-after 60 2>&1 | tee -a "{LOG}"
```
```python
# 格 T5：進度（隨時可執行；不影響 run）
import json, glob
for m in sorted(glob.glob('/content/kg-gse/runs/t3_*_test/meta.json')):
    d = json.load(open(m)); print(d['run_id'], d.get('status'), d.get('n_done'), '/', d.get('n_cases'))
```
```python
# 格 7：每次要離開前、以及全部完成後執行
from google.colab import drive
drive.flush_and_unmount(); print('已同步，可以關閉')
```
> 打包下載：見附錄 A（`STAGE = 'test'`）。
> 斷線時：格 0–5（用 COMMIT_TEST 與 bundle_test）→ 格 T0 → 重跑「中斷的那一格」。已完成的案件會自動跳過，`--stop-after 60` 的 run 若已達 60 會直接結束。
> **不要**為了趕時間改 `--stop-after` 的數字或順序；V-12 的判定只看「依固定順序完成了幾案」。

### 4.3 ⌨️ B12（本機，與 Colab 同時進行）
```bash
python scripts/run_t3.py --config configs/final_t3/t3_b12.yaml --split test_t3_150 --dry-run
python scripts/run_t3.py --config configs/final_t3/t3_b12.yaml --split test_t3_150 --allow-paid --stop-after 60
python scripts/run_t3.py --config configs/final_t3/t3_b12.yaml --split test_t3_150 --allow-paid      # 續跑到 150；預算不足時會停止，狀態為 stopped_budget
```

### 4.4 時程檢查點
| 時刻 | 應完成 | 未完成時 |
|---|---|---|
| 12/10 02:00 | 格 T1 全部（三個方法各 60 案）、格 T2 | 繼續；不改任何設定 |
| 12/10 11:30 | 格 T5 看一次進度；把結果同步回本機（階段 5.1） | — |
| 12/10 12:00 | 時間規則判定（階段 5） | — |

---

## 階段 5：12:00 時間規則（本機）
**5.1 取回 test 結果（11:30–12:00 之間）**
1. ☁️ 在 Colab 執行附錄 A 的「格 8」（`STAGE = 'test'`）。即使還有 run 在跑也可以打包：打包的是當下已寫入 Drive 的部分，run 本身不受影響。
   要打包時，先按「中斷執行」停止正在跑的格；打包完後若還要續跑，重新執行那一格即可（從斷點續跑）。
2. ⌨️ 依附錄 B 解壓（`STAGE=test`）。
3. 12:00 判定之後，如果 Colab 又多跑完一些案件，不需要再取回；判定只看 12:00 的狀態（由 apply_time_rule 依各案的完成時間戳記判定）。
**5.2 🤖 貼給 Claude Code（6-3 修訂版）**
```
▶ 6-3｜時間規則、指標、h3_40（V-12、V-06）
1. 驗證 runs/t3_*_test 的 meta（COMMIT_TEST、TEST_LOCK 的 t3 雜湊、run_id、狀態），回報各方法依固定順序完成的案數。
2. scripts/apply_time_rule.py：依 eval.yaml 判定 150 或 60，寫 results/t3_sample_decision.json（判定時刻、各方法完成數、結論）。之後不得更改。
3. 本機計算 T3 指標（H1、H2、引用 P/R/F1、不在 gold 引用率、解析失敗、秒／案），只用判定的樣本。
4. sample_h3.py → data/interim/human_eval/h3_40.csv＋key.csv＋README_評分說明.md（不進 git）；G1 不在 gold 的引用不足 20 筆就全取並記錄。
5. qual_3 的輸出整理成 data/interim/qual/qual3.md（不進 git），附我要勾選的欄位。
6. check_progress --deep；commit 前跑全套 pytest。回報判定結果、T3 點估計表、h3_40 筆數。
```
**5.3 判定之後**：若判定為 60 案，Colab 上還在跑的 run 可以停止（「執行階段」→「中斷執行」），之後執行格 7。判定為 150 時，所有 run 應該都已經是 done。

---

## 階段 6：交付
| # | 步驟 | 誰 |
|---|---|---|
| 6.1 | 把 `h3_40.csv` 與 `README_評分說明.md` 交給法律系同學，當晚回收 | 您 |
| 6.2 | 看 `qual3.md` 的 3 案並勾選（15 分鐘） | 您 |
| 6.3 | 🤖 貼 64 的 6-4、7-1、7-2；收到人工結果後貼 7-3 | 您→Claude Code |
| 6.4 | Drive 的 `kg-gse-colab/runs` 保留到交件後；12/11 交件後撤銷帳號 A 的共享、刪除 GitHub 權杖 | 您 |

**完成的定義**：
- `runs/t3_*_test/` 各方法的狀態為 done（或依判定停在 60）；
- `results/t3_sample_decision.json` 已產生；
- `check_progress --deep` 全部 ✅；
- h3_40 已交給評分者。

---

## 附：Claude Code 需要在 5-3 確認的事（已寫進 3.1 的提示詞）
- `--stop-after` 是本手冊的前提。若 Claude Code 認為用其他機制比較好，以它的實作為準，並同步修改本手冊階段 4 的指令。
- bundle_test 不含 gold。若目前的 run_t3 必須讀 gold，改成 Colab 只輸出預測，指標一律在本機計算。這也讓 test 的標籤不會離開本機。


---

## 附錄 A：☁️ Colab「格 8」——把結果打包成單一檔並下載
放在格 6（val）或格 T5（test）之後、格 7 之前執行。打包檔同時存一份在 `kg-gse-colab/exports/`（帳號 B 的資料夾），瀏覽器下載失敗時可以從 Drive 網頁單獨下載這個檔。
```python
STAGE = 'val'      # test 階段改為 'test'
import os, datetime, subprocess
TS2 = datetime.datetime.now().strftime('%m%d_%H%M')
os.makedirs(f'{IO}/exports', exist_ok=True)
NAME = f'colab_{STAGE}_{TS2}.tar.gz'
OUT = f'/content/{NAME}'
# -h：runs 是指向 Drive 的符號連結，打包時取實際內容
!cd "{IO}" && tar -czhf "{OUT}" runs/t3_*_{STAGE} logs/{STAGE}_*.log
!cd /content && sha256sum "{NAME}" > "{NAME}.sha256" && cat "{NAME}.sha256"
!tar -tzf "{OUT}" | head -20 && du -h "{OUT}"
!cp "{OUT}" "{OUT}.sha256" "{IO}/exports/"
from google.colab import files
files.download(OUT); files.download(OUT + '.sha256')
```
預期：印出一行雜湊、前 20 個檔名（`runs/t3_..._val/meta.json` 等）與檔案大小（val 約數 MB）。瀏覽器會下載兩個檔；若跳出「允許下載多個檔案」，請按允許。

## 附錄 B：⌨️ 本機解壓進 repo
先在 Windows 檔案總管確認兩個檔在「下載」資料夾。WSL 中的路徑是 `/mnt/c/Users/<Windows 使用者名稱>/Downloads/`；不確定使用者名稱時，執行 `ls /mnt/c/Users/`。
```bash
cd /mnt/d/Projects/kg-gse
STAGE=val                                   # test 階段改為 test
DL=/mnt/c/Users/<Windows使用者名稱>/Downloads
F=$(ls -t $DL/colab_${STAGE}_*.tar.gz | head -1); echo "$F"
(cd "$(dirname "$F")" && sha256sum -c "$(basename "$F").sha256")      # 必須顯示 OK
TMP=$(mktemp -d) && tar -xzf "$F" -C "$TMP"
ls "$TMP/runs"                              # 應列出 t3_*_${STAGE}
rsync -av "$TMP/runs/" runs/                # 放進 repo 的 runs/（已存在的檔會以新版覆蓋）
mkdir -p runs/_colab_logs && cp "$TMP"/logs/*.log runs/_colab_logs/
ls runs | grep "_${STAGE}" && rm -rf "$TMP"
```
完成後回覆 Claude Code「T3 val 完成」（或 test 階段貼 6-3），它會再驗證每個 run 的 meta 與雜湊。
**下載資料夾中的 tar.gz 請保留到 12/11 交件後**，作為原始輸出的備份。

## 附錄 C：☁️ 第二階段 Colab 步驟（P14–P15；docs/plans/74 §2.8、§3.1；75 §2.1）
格子定義在 `notebooks/colab_t3.md` 的「P2」段落；順序如下（與 notebook 一致）。

**C.1 val60（12/10 早上；p2 鎖定前）**
1. ⌨️ 上傳：本機 `data/interim/colab/bundle_p2val.tar.gz` 與 `bundle_p2val.tar.gz.sha256` → 帳號 B 的 `kg-gse-colab/bundles/`。
   （repo 已改 Private 並 push 到 P14 的 commit；PROGRESS 寫 `COMMIT_P2VAL`。）
2. ☁️ P2-1：「中斷連線並刪除執行階段」→ L4 → 格 0、1、2（`COMMIT = 'COMMIT_P2VAL'`）、3、5。
3. ☁️ P2-2：`BUNDLE = 'bundle_p2val.tar.gz'`；預期 `60 …/val60/cases.jsonl`。
4. ☁️ P2-0（Drive 連結檢查）→ P2-3：7 個網格設定依序執行（約 60–70 分鐘）。
5. ☁️ P2-5／P2-6：`STAGE = 'p2val'`（RUNS 由 `runs/t3p2_*_p2val` 取得，必須恰好等於 7 個預期 run）→ 下載 → 格 7。
6. ⌨️ 附錄 B 的指令把 `STAGE=p2val`，並把下載檔另放一份到 `data/interim/colab_in/p2val/`；回覆 77 的 P14-1。

**C.2 test（p2 鎖定之後；75 §2.1）**
1. ⌨️ 上傳 `bundle_p2test.tar.gz`（＋`.sha256`；鎖定後由 Claude Code 產生，SHA256 寫在 PROGRESS）。
2. ☁️ P2-1（`COMMIT = 'COMMIT_P2TEST'`，**格 5 一定要跑**）→ P2-2（`BUNDLE = 'bundle_p2test.tar.gz'`；預期 218 與 150）→ **P2-0**（`runs` 必須是連到 Drive 的符號連結，否則停止；斷線續跑後也要再跑）。
   12/09 val 時格 5 沒執行，run 寫在 Colab 本機磁碟，事後才手動複製到 Drive；P2-0 與 P2-3／P2-4 開頭的 assert 就是為此加的。
   **P2-4 只能在 p2 鎖定之後執行**（12/09 曾誤跑，9 個設定都被 run_t3 以「不在 TEST_LOCK 中」拒絕，沒有產生任何 p2test 目錄）。
3. ☁️ P2-4：先跑 1–5（rest 的 G1v2、G1、B8、B11v2、B8C），再視時間跑 6（G1v2-A1q，選做）與 7–9（t150 事後對照）。
4. ☁️ P2-5／P2-6：`STAGE = 'p2test'`（未執行的 run 會列在「未執行」，照實回報、不補跑）→ 下載 → 格 7。
5. ⌨️ 附錄 B 的指令把 `STAGE=p2test`，下載檔另放 `data/interim/colab_in/p2test/`；回覆 77 的 P15-1。
B12、B12C 在本機由使用者執行（77 的 U-2），不在 Colab。

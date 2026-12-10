# KG-GSE：知識圖譜驅動之約束生成

**結合版本化法規圖譜與幾何空間嵌入抑制法規引用幻覺之研究**（臺灣職業安全衛生法規 × 重大職災檢查報告）

給定一則職災案情與事故日，輸出違反的條文。本研究提出**候選空間約束生成**：

1. 版本化法規知識圖譜界定事故日有效的條文全集 $U(t)$；
2. 幾何適用度模型（圖聚合＋盒子嵌入）與符合風險控制（CRC）把它縮成小而高涵蓋的候選集合 $C(x)$；
3. 語言模型只能在 $C(x)$ 內選擇引用。

捏造條文與版本錯置因此**依構造排除**，而且這個保證不依賴所用的語言模型。

- 成果報告：`report/KG-GSE_TANET.pdf`（Word 原檔 `report/KG-GSE_TANET.docx`）
- 研究主張與範圍：`docs/context/00_brief.md`；專案全貌與交接：`docs/plans/78`、`79`
- 資料來源：`DATA_SOURCES.md`。**本 repo 不含任何原始 PDF、案情文字或模型輸出**

## 主要結果

測試集為 2018 年以後的案件，依事前時間規則切分；兩個階段的主要比較都在看測試集之前登記並鎖定。

| 比較 | 指標 | 結果 |
|---|---|---|
| ① 本方法 vs BM25（測試集 368 案） | example-F1 | 0.561 vs 0.511 |
| ③ 約束生成 vs 開源模型自由生成（150 案） | 非標註引用率 | 0.116 vs 0.491 |
| P1 修正停止準則 vs 第一階段設定（218 案） | 引用 F1 | 0.594 vs 0.456 |
| P2 修正停止準則 vs 自由生成＋事後過濾（218 案） | 非標註引用率 | 0.327 vs 0.477 |
| P3 商用模型＋幾何候選集合 vs 商用模型（218 案） | 引用 F1（不劣性） | 0.748 vs 0.698 |

④（盒子 vs 點向量的長尾 F1）方向與假設相反、不顯著。完整表格見 `results/tables/`；每個數字的來源由 `scripts/check_report_numbers.py` 核對。

---

## repo 裡有什麼、沒有什麼

| 在 git 中 | 不在 git 中（只在研究者本機） |
|---|---|
| 程式：`src/kggse/`（函式庫）、`scripts/`（各步驟 CLI）、`tools/` | 原始 PDF 與 JSON：`data/raw/`（只有 manifest 與 README 進 git） |
| 設定：`configs/`；已鎖定的 `configs/final*/` | 處理後資料與標籤：`data/interim/`、`data/processed/v1/` |
| 鎖定紀錄：`results/TEST_LOCK.json`（29 個設定檔的 SHA-256、各段 commit、輸入清單的雜湊） | 模型 checkpoint、句向量、執行輸出：`runs/` |
| 統計與表格：`results/`（只有彙總數字，不含案情） | API 帳本：`runs/_ledger/`；人工評估：`data/interim/human_eval/` |
| 決策紀錄：`DECISIONS.md`；進度與每一步的指令：`PROGRESS.md` | `.env`（API 金鑰） |
| 句向量模型設定：`models/Qwen3-Embedding-0.6B/`（不含權重） | |

不重新散布原文的理由與授權說明見 `DATA_SOURCES.md`。git tag：`data-v1`（資料凍結）、`test-lock-t1`、`test-lock-t3`（第一階段的兩段鎖定）。第二階段的鎖定（p2）記在 `results/TEST_LOCK.json` 的 `stages`。

---

## 重現的四個層級

### 層級 0：不需要任何資料（幾分鐘，CPU）

```bash
python3 -m venv .venv && source .venv/bin/activate     # Windows：.venv\Scripts\activate
pip install -e ".[dev]"
python -m pytest -q                                    # 單元測試（不需 GPU、不需模型、不需資料）
python tools/verify_lock.py                            # 鎖定的 29 個設定檔與 TEST_LOCK 的 SHA-256 一致、鎖定 commit 在歷史中
python scripts/check_report_numbers.py                 # 報告中每個數字都能在 results/ 或 configs/final* 找到來源
python tools/check_refs.py report/report_tanet.md      # 內文引用與參考文獻一一對應
```

以上四個指令已在一份全新的 clone（沒有 `data/`、`runs/`）上驗證：pytest 全部通過，需要本機資料的測試會自動略過（約 26 個）；報告的 394 個數字都在 repo 內找得到來源。
資料集的彙總計數（收錄 1,410 案、去重後 1,245 案、gold 2,956 條次等）由 `scripts/export_data_summary.py` 匯出到 `results/data_summary_v1.json`，因為完整的資料卡含個別案件的核對紀錄，不公開。

`git checkout test-lock-t1`（或 `test-lock-t3`、TEST_LOCK 中 p2 的 `git_commit`）可以看到每段鎖定當下的程式與設定。

### 層級 1：從原始資料重建資料集與知識圖譜（CPU）

1. 依 `DATA_SOURCES.md` 與 `docs/plans/41` 下載法規與職災報告，依 `data/raw/README.md` 的命名放到 `data/raw/`。
2. `python scripts/inventory.py`：逐檔核對 manifest 的 SHA-256。**雜湊不符代表檔案與本研究使用的版本不同**，下游數字不保證相同。
3. 依序執行（設定都是 `configs/data.yaml`）：

```bash
# 法規 → 版本化知識圖譜
python -m kggse.stages.parse_laws     --config configs/data.yaml
python -m kggse.stages.build_registry --config configs/data.yaml
python -m kggse.stages.align_versions --config configs/data.yaml
python -m kggse.stages.build_kg       --config configs/data.yaml
# 案件 → 標籤 → 事前切分 → 凍結 v1
python scripts/parse_cases.py
python scripts/build_labels.py
python scripts/verify_citations.py
python scripts/make_splits.py
python scripts/make_datacard.py
python scripts/freeze_data.py v1        # data/processed/v1/ 與 SHA256SUMS
python scripts/make_splits_p2.py        # 第二階段切分（data/processed/v1_p2/；v1 不改）
```

重建結果應與報告第 4 章的計數相同：61 部法規、133 個版本、1,245 案；train／val_tune／calib／test＝627／125／125／368。
`freeze_data.py` 產生的 `data/processed/v1/SHA256SUMS`、`kg-v1` 圖譜快照的雜湊都記在 `configs/final/t1_*.yaml`，可用來判斷重建是否逐位元相同。
人名遮蔽中有研究者人工確認的部分（`name_decisions.csv`，在 `data/interim/` 下，不公開），第三方重建時這一步的結果可能略有差異。

### 層級 2：條文推論 T1（GPU；研究者使用 RTX 5070 Laptop、Python 3.14）

```bash
pip install -e ".[ml]"                  # PyTorch 請依官方說明安裝符合 CUDA 版本的 wheel；句向量模型 Qwen/Qwen3-Embedding-0.6B 從 Hugging Face 下載
python scripts/make_node_texts.py
python scripts/embed.py --what nodes    # 以及 --what docs／cases，見 scripts/embed.py 的說明
python scripts/build_candidates_universe.py
python scripts/retrieve.py --split val_tune
python scripts/train_t1.py --config configs/t1/box2_phi_a_b_c.yaml     # 本方法；各對照的訓練設定見下
python scripts/summarize_t1.py          # val_tune 選 k；calib 擬合 Platt 與 CRC λ̂ → results/t1_val_tune.json
python scripts/make_final_t1.py         # → configs/final/t1_*.yaml（鎖定後不可再執行）
python scripts/freeze_t1_inputs.py && python scripts/lock_final.py --stage t1
bash   scripts/run_t1_test.sh test      # 測試集推論（受 TEST_LOCK 保護，見下）
```

每個 `configs/final/t1_*.yaml` 記錄它的訓練設定檔（`train_config`）、checkpoint 路徑，以及兩者的 SHA-256；重新訓練後可以用來比對。
超參數只在 val_tune 上選定（`results/tables/t1_val_tune.md`）；種子 20261127。GPU 訓練不保證逐位元相同，重新訓練的 checkpoint 雜湊可能不同。第二階段的穩健性分析：`scripts/t1_rolling.py`（時間滾動驗證，不使用測試集）。

### 層級 3：約束生成 T3（Colab L4 GPU＋付費 API）

- 輸入：`scripts/make_t3_inputs.py` → `data/interim/t3/<split>/`；測試集的輸入**不含 gold**，打包時再檢查一次（`scripts/make_colab_bundle.py`）。
- 開源模型（Qwen/Qwen3-8B，bf16，thinking 關閉；設定在 `configs/t3/common*.yaml`）在 Colab 上執行：`notebooks/colab_t3.md` 列出每一格的指令與使用的設定檔（第一階段 `configs/final_t3/`，第二階段 `configs/final_p2/`）。
  Colab 上的套件：`pip install -e . --no-deps && pip install -r requirements-colab.txt`（transformers、tokenizers、huggingface-hub 固定版本；torch 用 Colab 內建）。
  研究者的環境記在每個 run 的 `runs/<run_id>/meta.json`：Python 3.13、torch 2.14.1+cu130、transformers 5.24.1、NVIDIA L4。
- 商用模型（Claude Sonnet 5.5）與 LLM 裁定器只經 `kggse.llm_client` 呼叫（快取、帳本、預算上限）；**必須加 `--allow-paid` 才會真的花錢**，先用 `--dry-run` 估算。
  全部研究的 API 花費為 USD 9.93（`results/api_cost.json`）。金鑰放在 `.env`（範本：`.env.example`；變數名稱見 `configs/llm.yaml` 的 `api_key_env`）。
- 計分只在本機以 gold 進行：`scripts/score_t3.py`。

### 層級 4：統計、表格、圖、報告

```bash
bash scripts/run_m7.sh test             # 第一階段：計分、①–④＋Holm、表 1–7
bash scripts/run_p15_1.sh               # 第二階段：計分、P1–P3＋Holm、表 8／8b／10、錯誤分解與長尾圖
python scripts/judge_eval_p2.py         # LLM 裁定的統計（附錄表 A1）
python scripts/error_analysis_p2.py     # 依災害類型與法規的錯誤分析、版本化的反事實（事後描述）
```

統計方法：案件層級成對 bootstrap 10,000 次（seed 20261127）、Holm 校正、單尾；P3 為不劣性檢定（邊界 −0.05）。
報告：`scripts/tanet_build.py` 把 `report/report_tanet.md` 轉成 TANET 格式的 docx，`scripts/docx_to_pdf.ps1` 以 Word 轉 PDF（Windows）。
**最終版的 docx 含研究者在 Word 中的手動修訂**（措辭、作者序上標、參考文獻擷取日期），以 docx 為準；重新以 `tanet_build.py` 產生會失去這些修訂。

---

## 測試集只執行一次：鎖定機制

- `scripts/lock_final.py --stage t1|t3|p2` 把該段的設定檔與輸入清單雜湊寫進 `results/TEST_LOCK.json`；之後該段的設定不可修改（`tools/verify_lock.py` 可核對）。
- 測試集上的每個 run 由 `python -m kggse.stages.test_run begin|crash` 記錄狀態；已完成（done）的 run_id 不能重跑，只有 crashed 才能以同一 run_id 續跑。
- 本機的凍結輸入清單（`data/interim/frozen_aux/*.SHA256SUMS`）的雜湊也在 TEST_LOCK 中；第三方重建資料後，若這些清單的雜湊相同，就表示輸入與原研究逐位元相同。
- 鎖定前後的所有例外（讀過測試集 gold 的描述性統計、確定性的重推論、雲端執行遺失後的重跑），逐項列在報告附錄 B 與 `DECISIONS.md`（W-19、W-20）。

## 已知的重現限制

- **原始資料不重新散布。** 政府網站可能更新或下架檔案；以 manifest 的 SHA-256 判斷取得的檔案是否相同。
- **模型版本。** Qwen 模型以 Hugging Face 名稱載入，沒有固定 revision；Claude Sonnet 5.5 是商用 API，未來可能下架或行為改變。開源模型的生成為確定性解碼，但不同 GPU、驅動與函式庫版本仍可能造成細微差異。
- **人工步驟。** 人名遮蔽的部分判斷、人工抽查（一位外部評分者）與資料抽查都需要人工，結果檔不公開（含案情）。
- **第一階段只訓練一個種子**；種子變異見報告 §7.6。
- **第二階段的雲端重跑**（W-19）：第一次執行的輸出遺失，以相同鎖定設定重跑，非 gold 摘要逐項一致（`results/p2/w19_log_compare.md`）。

## 使用 Claude Code 開發

本專案以 Claude Code 協助開發：`CLAUDE.md`（專案規則）、`TASKS.md`、`PROGRESS.md`、`.claude/`（agents、skills、hooks）。
`.claude/hooks/guard.py` 在工具層阻擋：讀取 `.env`、修改 `data/raw/`、修改已鎖定的設定、`git push`。研究設計、法律判斷與人工評估由研究者執行。

## 授權

程式碼：MIT（暫定）。衍生標籤：CC BY 4.0（暫定）。原始報告與法規不在本 repo 中。

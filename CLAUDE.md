# KG-GSE — Claude Code 專案記憶

研究：知識圖譜驅動之約束生成：結合版本化法規圖譜與幾何空間嵌入抑制法規引用幻覺之研究（職業安全衛生領域，台灣；W-16）（原登記題目：知識圖譜驅動之約束生成：利用幾何空間嵌入抑制法規推論幻覺之研究）。
輸入一則職災案情 → 輸出「違反哪些條文（條→項／款）＋要件判斷＋事實引用」，且引用只能出自
「事故發生日當時有效的法規版本」。**最低限度衝刺 v2**：12/10（含）前完成實驗（TASKS.md 的 M1–M7），12/11 寫完並繳交學生組成果報告。
MVS 的主張限定在「條文引用層面」（V-04）：輸出＝條（主）＋選做的項款；要件判斷與事實引用列未來規劃。
範圍以 TASKS.md 開頭的「不做」清單與 `DECISIONS.md` 的 V、CC 系列為準。

## 開工前必讀（每次新工作階段）
1. `PROGRESS.md` 的「現在」與「下一步」。2. `TASKS.md` 中目前階段（P*）的驗收條件。
3. 只讀與本階段有關的規格：`docs/context/` 的索引如下（不要一次全讀）。

| 檔案 | 何時讀 |
|---|---|
| `docs/context/00_brief.md` | 第一次、或不確定研究主張時 |
| `docs/context/01_data_contract.md` | 任何讀寫 data/ 的工作（檔案格式、ID、manifest） |
| `docs/context/02_law_parsing.md` | P1–P2：法規 PDF、附表、版本、對齊、別名 |
| `docs/context/03_cases_labels.md` | P3–P5：案件切分、引用解析、角色、標籤、核對、切分、洩漏 |
| `docs/context/04_retrieval_geo.md` | P6–P8：召回、RGAT、盒子／點、校準、conformal |
| `docs/context/05_generation.md` | P9–P11：骨幹、G1、項款子選擇、驗證器、外部 API |
| `docs/context/06_eval.md` | P11–P13：指標、baseline、消融、統計、test 只跑一次 |
| `docs/context/07_glossary.md` | 中文法律用語 ↔ 程式識別字 |
| `docs/plans/15_第四輪_資料來源重估與法規知識圖譜建構.md` | **第四輪主文件**：資料三層、圖譜結構、內容一致連結（任何資料或圖譜工作前讀 §0） |
| `DECISIONS.md` | 已裁決事項（⚠ 標記＝使用者未實質裁決，可提出修改建議但不可自行更改） |
| `docs/plans/61_階段任務地圖_從資料到實驗.md` | **MVS 主文件**：每階段的目的、做法、驗收（開始任何 M 階段前讀對應章節） |
| `docs/plans/62_實驗規格書_最低限度版.md` | MVS 的精確規格：標籤、切分、超參數、指標、主要比較、表格、設定檔清單（寫設定與評估程式前讀） |
| `docs/plans/63_檔案修正清單_依V裁決與61_62.md` | 程式、測試、設定、流程檔的修改清單與順序 |
| `docs/plans/22_裁決清單_最低限度版與預期對齊分析.md` | V 系列裁決的理由（只在需要理由時讀） |
| `docs/plans/74`、`75`、`76` | **第二階段主文件**（P14–P16；74 階段 0–1、75 階段 2–3、76 階段 4–5；與 70、71、73 衝突時以 74–76 為準） |
| `docs/plans/77`；`78`、`79` | 提示詞與使用者執行的付費指令（U-1～U-3）；交接（專案全貌、接手指南） |

完整的人類版計畫在 `docs/plans/`（08、10–14、20、30、41）。衝突時的優先順序：`DECISIONS.md`（V、CC 系列最優先）> `docs/plans/61`、`62` > `docs/context/` 各檔開頭的「MVS v2」區塊 > `docs/context/` 其餘內容 > 其他 `docs/plans/`。

## 程式結構
- `src/kggse/`：核心函式庫（已有測試的模組：citations, cases（格式 A/B/C）, segment, law_pdf, box_table, appendix（含附表分類）,
  versions, version_align, citation_verify, labels, law_kg（數值／用詞／公式／參照／但書）, linking（內容一致連結）,
  pacs（公開網母體）, join（母體×處分×報告）, weighting（代表性加權）, geo, conformal, gen_select, trie_poe, metrics, llm_client）。
- `src/kggse/stages/`：每個資料／實驗步驟一支 CLI（`python -m kggse.stages.<name> --config configs/<x>.yaml`），由你在各階段新增。
- `scripts/`：盤點與狀態工具（`inventory.py`, `law_demand.py`, `status.py`, `make_data_sources.py`）。`tests/`：pytest。`configs/`：YAML。
- 產物：`data/interim/`（可重建）、`data/processed/v<N>/`（凍結版本）、`runs/<run_id>/`、`results/`。

## 指令
- 安裝：`pip install -e ".[dev]"`（GPU 相關另見 `docs/context/05_generation.md`）
- 測試：`python -m pytest -q`（全部要綠才能 commit）；只跑相關：`python -m pytest -q tests/test_<x>.py`
- 狀態：`python scripts/status.py`；盤點原始資料：`python scripts/inventory.py`；
  案例引用了哪些法規／年份（下載指引）：`python scripts/law_demand.py`；檢查 API 金鑰與模型：`python -m kggse.llm_check`

## 硬規則（違反＝研究無效）
1. **`data/raw/` 唯讀**。manifest 由使用者維護；需要修改時寫建議到 `data/interim/` 並告訴使用者。
2. **不讀、不印、不 commit `.env`**；金鑰只經由環境變數。不要 `git push`（使用者自己 push）。含報告原文、案情段落或人工評估內容的檔案只放在 `data/` 下（已被 .gitignore 排除），`results/` 只放統計與摘要（V-14）。
3. **test 只跑一次**：所有超參數只用 val_tune 決定；`results/TEST_LOCK.json` 存在之前，任何 `test` 開頭的 split（`test`、`test_t3_150`、`test_t3_60`）都不准跑，**包括計算 test 案件的句向量**（CC-1）。T1 與 T3 分段鎖定（CC-4）。
4. **不使用前期研究的程式、checkpoint 或其 repo 的資料**。
5. **付費 API 只能經 `kggse.llm_client`**（免費優先、快取、帳本、預算上限）；不要另寫 requests 呼叫。
6. 資料變更＝升版本（`data/processed/v1 → v2`），並重跑下游；不要就地修改已凍結的版本。
7. 不確定法律解讀（角色、版本適用、條號對照）時：**不要猜**，列進 `PROGRESS.md` 的「待使用者確認」。

## 工作方式
- 先在 plan mode 提計畫（列出要改的檔案與驗收方式），使用者同意後再改。
- 每完成一個可驗收的小步驟：跑測試 → 更新 `PROGRESS.md` → `git commit`（訊息以 `P<階段>: ` 開頭）。
- **commit 前必須執行 `python -m pytest -q`，exit code 不是 0 就不准 commit**；也不准事後用 amend 補救當作沒事（失敗要照實回報）。
  回報時附上 pytest 的最後一行（例：`307 passed, 1 skipped in 114.83s`）。
- 大量輸出（PDF 文字、表格、log）寫到檔案，只在對話中顯示摘要與前幾行。
- 長時間計算（訓練、Colab）：寫成可續跑的 CLI，並把要在 Colab 執行的指令寫進 `PROGRESS.md`。
- 可用的子代理：law-parser, case-curator, geo-modeler, gen-engineer, evaluator, leakage-auditor, report-writer。
  交給子代理時說清楚：輸入檔、輸出檔、驗收條件。重要資料變更後，請 leakage-auditor 審查。

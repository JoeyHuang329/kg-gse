# TASKS — 第四輪（2026-11-29 起剩餘 10 個工作階段）

> 第四輪的資料現實：公開網 JSON 沒有敘述與條文（docs/plans/15）。主任務需要 D-rep（勞檢報告）；D-pen（處分紀錄）供 T1-meta。
> 每個工作階段 4–5 小時。驗收全部打勾才算完成；沒完成寫進 PROGRESS「下一步」。👥＝可交給隊友。
> 已預先啟用的降級：骨幹試點改為「Qwen3-8B 為預設，時間夠才試 Qwen3.5-9B」；G2、B13、案件小盒子取消；掃描只做 9 組。

## R1｜11/29 下午｜P0＋P1：環境、盤點、法規解析（主代理＋law-parser）
- [ ] `pip install -e ".[dev]"`；`python -m pytest -q` 全綠（54）
- [ ] 依 docs/plans/41 第四輪 B 搬移 os_docs 的 JSON 到 frame_pacs/（使用者手動；Claude 只檢查）
- [ ] `python scripts/inventory.py`、`python scripts/law_demand.py`（若已有報告）→ 回報 manifest_problems、frame_summary
- [ ] `stages/parse_laws.py`：133 個版本 → `data/interim/laws/<版本ID>.json`；188 個附表 → 分類＋抽表（`data/interim/appendix/`）
- [ ] 標題只有編號的附表用內文再分類；SCANNED 清單
- 驗收：每版本條號無未解釋跳號；10 條（含 2 條表格、1 條公式、1 條附表）人工對照全對；附表類型分布表

## R2｜11/29 晚上｜P2：版本、對齊、圖譜細節節點（law-parser，effort high）
- [ ] VersionRegistry（manifest 完整日期）；`# 沿革` 缺版本清單
- [ ] 相鄰版本對齊（2014-07-03 以後）＋concept_id；`alignment_review.md`（👥 確認）
- [ ] `law_kg` 抽取：用詞、數值門檻、公式／變數／LOOKUP_IN、參照、但書 → `data/interim/kg/`
- [ ] 母法款別節點（從 PDF 抽第 6 條第 1 項各款；不用記憶）
- [ ] `legal_nodes.jsonl`、`legal_edges.jsonl`（含新邊類型）；`text_with_context`（用詞展開）；aliases.json（含 law_classes.yaml 的 aliases）
- 驗收：各邊類型數量；REFERS_TO／DEFINES 各抽 20 條正確率；公式抽查 5 條

## R3｜11/30 下午｜P3：案例三層資料（case-curator）
- [ ] frame：`pacs.load_frame` → `data/interim/frame/frame.jsonl`（＋可公開版）
- [ ] reports：FORMAT_A/B/C 切分、event_date、去重 → `cases_raw.jsonl`；只留 event_date ≥ 2014-07-03
- [ ] penalties：各來源轉換器 → `penalties.jsonl`（統一欄位，docs/context/01）
- [ ] joins：frame⨝penalties（`join.join_frame_penalties`）、frame⨝reports（日期＋機構＋災害類型；名稱多遮蔽）→ `joins.jsonl`；可連結比例
- 驗收：20 個報告案件人工對照；join 抽 20 筆人工確認；可連結比例 × 年 × 災害類型表

## R4｜11/30 晚上｜P4：標籤與內容一致連結（case-curator，effort high）
- [ ] 報告引用 → 版本綁定 → 條／項款；角色（⚠ B5、B9）；UNRESOLVED 清單
- [ ] `ContentLinker`：報告改寫句核對（取代純文字 verify）、D-pen 違反法規內容 → 具體條文、FORMAT_B/C → silver
- [ ] 連結器自我評估（CONSISTENT 句遮條號；train 調權重，val 報準確率）
- [ ] AMBIGUOUS → Groq 初判（llm_client，task=verify_adjud）
- [ ] 👥 人工：100 引用區塊、50 SUSPECT、100 D-pen 連結
- 驗收：解析 ≥ 95%；連結器 val top-1 準確率已報告；BASIS_KUAN、LINKED 標籤已寫入

## R5｜12/1 下午｜P5＋P6 開始：切分、洩漏、凍結 v1；句向量（case-curator → leakage-auditor；geo-modeler）
- [ ] 切分（03 §6 規則；T1-meta 共用年份界線）；`test_t3` 150 案；X_main／X_hard／X_meta
- [ ] `tests/test_leakage.py`（含：silver 與 LINKED 未經人工確認者不在 test；frame 可公開版無人名）
- [ ] `/freeze-data v1`；審查報告
- [ ] 句向量 CLI 交給使用者在終端機執行
- 驗收（G1）：洩漏測試全過；資料卡含連結器準確率與可連結比例

## R6｜12/1 晚上｜P6＋P7：召回、RGAT、盒子（geo-modeler，effort high）
- [ ] BM25、稠密、代碼共現、RRF；B0–B2；Recall@K
- [ ] RGAT（含新邊類型）、盒子（條＋項款＋款別層）、A1、A15；9 組掃描（使用者在終端機跑，可過夜）
- 驗收：val_tune 表；選定 configs/t1_main.yaml

## R7｜12/2 下午｜P8＋P9：校準、CRC、候選；G1 管線（geo-modeler → gen-engineer）
- [ ] Platt、CRC（α=0.1→0.2）、candidates（含 children）；B3、B4；T1-meta 在 val 跑通
- [ ] G1 兩階段、證據卡（含公式／附表摘要）、要件與事實約束；Qwen3-8B（時間夠才試 Qwen3.5-9B）
- [ ] 事實／要件抽取（Groq；用量估算 → 使用者同意才 Haiku）
- 驗收（G2）：val_tune T1 表；10 案端到端輸出

## R8｜12/2 晚上｜P10：baselines、驗證器、調參、final 設定（gen-engineer＋evaluator）
- [ ] B7、B8、B11、G3、B12（先 5 案確認花費）；驗證器；η×q_end×PMI 掃描（Colab）
- [ ] `configs/final/*.yaml`；👥 T2 30 組標註
- 驗收：val_tune T3 表；final 清單

## R9｜12/3 下午｜P11：鎖定與 test（主代理＋leakage-auditor）
- [ ] `/lock-final`（使用者回覆「鎖定」）；T1、T1-meta（本機）、T3（Colab）、B12（API）
- 驗收（G3）：全部 test run 的 meta.json 完整

## R10｜12/3 晚上｜P12＋P13：評估、統計、凍結、重現（evaluator＋report-writer）
- [ ] 表格、bootstrap＋Holm、敏感度、加權評估、錯誤分解、個案；人工評估試算表
- [ ] `git tag v1.0-results`；README 重現步驟；`make_data_sources.py`；乾淨 clone 跑 P1–P5
- 驗收（G4）：之後只寫作（若 N1 允許，12/4 上午作為緩衝）

## 選做（只在超前時）
1. D-insp：非事故違規 → 連結 → 訓練補強
2. Qwen3.5-9B 骨幹試點
3. 高雄第 49 條名單 silver

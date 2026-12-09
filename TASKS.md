# TASKS — 最低限度衝刺 v2（MVS）：12/7 晚 → 12/10 完成實驗；12/11 寫報告並繳交

> 學生組成果報告期限 **2026-12-11**。範圍與裁決：`DECISIONS.md` 的 V、CC 系列。
> 每階段「為什麼、怎麼做」見 `docs/plans/61`；精確規格（標籤、切分、超參數、指標、表格、設定檔）見 `docs/plans/62`；程式修改清單見 `docs/plans/63`。
> 進度以 `python scripts/check_progress.py`（或 `/progress`）為準。`/phase M1` … `/phase M7` 讀本檔對應段落。
> **不做**（寫進「研究限制與未來規劃」）：要件與事實約束、驗證器、T2、T1-meta 與處分紀錄、X_hard、正式三人盲評（改 h3_40）、
> 骨幹試點、bge-m3 對照、B3 重排序、B4、B7、G3、RGAT（改簡化關係聚合）、2014 改名、附表抽表（只分類）、大型參數掃描（每法 ≤3 組）、多種子。
> **選做**（有時間才做）：G1 項款第 2 階段（V-03）、用詞展開消融（V-11）。

## M1 ✅｜法規解析
- [x] 133 版本 → `data/interim/laws/*.json`；188 附表分類
- [ ] （補）`scripts/count_compat_chars.py`：法規 JSON 的康熙部首／部首補充／相容表意字統計 → 產生 `RADICAL_SUPPLEMENT_FOLD` 候選（61 §1.1）

## M2 ✅｜法規圖譜
- [x] VersionRegistry、concept_id、`legal_nodes/edges.jsonl`、`text_with_context`
- [ ] 👤 REFERS_TO 抽 10 條人工勾選
- [ ] （凍結後）`kg_stats` → `results/tables/t1_kg.md`；`export_fig2.py` → `results/figures/fig2_formula_appendix.{json,md}`（V-11）

## M3｜12/8｜案例、標籤、核對、切分、凍結 v1（case-curator）
- [ ] P0 程式修改批次一、二（docs/plans/63 §7）：textnorm、guard、common、.gitignore；cases、citations、labels、citation_verify、version_align
- [ ] `parse_cases.py`：全文 NFKC＋部首折疊 → 格式偵測（含 FORMAT_A 變體）→ 切案 → event_date → source、period（CC-2）
  - 驗收：UNKNOWN ≤ 3 並逐份列原因；👤 `sample10.csv` 對照 10 案
- [ ] `build_labels.py`：只從原因分析＋對策的括號區塊解析；四層標籤（V-03）；UNRESOLVED 計數；`review50.csv`
  - 驗收：👤 50 筆解析正確率 ≥ 95%
- [ ] `verify_citations.py`（**必做**，V-02）：`results/tables/t1b_citation_verify.md`（來源 × 時期）；`suspect20.csv`
  - 驗收：👤 SUSPECT 20 筆判定
- [ ] `make_splits.py`：兩步去重（CC-3）＋`dedup_review.csv`（👤 看 0.5–0.8 的配對）；依 62 §2 切分；test_t3_150／test_t3_60
- [ ] `sample_align_check.py`：👤 10 組版本對齊（V-07）；錯 ≥3 → `concept_min_score: 0.7`
- [ ] `tests/test_leakage.py`（62 §2、63 §5 的條件）；`make_datacard.py`（61 §1.8，不含原文）
- [ ] `/freeze-data v1`
- 驗收：`check_progress` M3 ✅、`--deep` 全過

## M4｜12/9 白天｜表示、召回、T1（geo-modeler）
- [ ] P1 程式修改：graph_agg、geo（PointApplicability、母法依據共用編碼器）、metrics（tail_f1、比例型 bootstrap、Wilson、κ）
- [ ] `embed.py`：條文（text_with_context；選做 text_plain）＋train／val 案件（**test 案件向量鎖定後才算**，CC-1）——使用者在終端機跑
- [ ] `retrieve.py`：B0、B1、B2、concept 共現、RRF（K ∈ {30, 50}）；val_tune Recall@{20,50}（頭／尾／新條文）
- [ ] 包含對統計 `data/interim/hier_pairs.jsonl`（V-01）
- [ ] `train_t1.py`：BOX、A1、A15 各 ≤3 組（62 §4）；BOX-topk；`calibrate_crc.py`（α=0.1→0.2）
- [ ] `configs/final/t1_*.yaml`（≥7 個）＋`configs/final/eval.yaml`（62 §7、§10；含時間規則）
- 驗收：val 表（Recall、ex-F1、tail-F1、FNR、集合大小、包含對數與包含機率）

## M5｜12/9 晚上｜T3 val（gen-engineer，Colab L4）
- [ ] P1 程式修改：gen_select（select_children，選做用）、llm_client（B12）
- [ ] `run_t3.py`：G1（η ∈ {0.5, 1, 2}，val_tune 20 案）、B11、B8；B12 先跑 5 案確認花費
- [ ] `configs/final_t3/t3_{g1,b11,b8,b12,qual}.yaml`（CC-4）；（選）`t3_g1_fine.yaml`
- 驗收：val 表（H1、H2、引用 P/R/F1、不在 gold 引用率、解析失敗、每案秒數、B12 花費）

## M6｜12/10 上午｜鎖定＋test
- [ ] P2 程式修改：apply_time_rule、sample_h3、merge_h3
- [ ] `/lock-final t1`（leakage-auditor 審查一次；👤 回覆「鎖定」）→ T1 test（本機）→ test 案件句向量 → T1 test 候選與 CRC 集合
- [ ] `/lock-final t3` → T3 test（Colab）：前 60 案依序 G1 → B8 → B11；B12（API）；有餘裕續跑到 150
- [ ] 12:00 `apply_time_rule.py` → `results/t3_sample_decision.json`（V-12）；qual_3（V-04）
- [ ] `sample_h3.py` → `data/interim/human_eval/h3_40.csv`＋`key.csv`（不進 git）；👤 交給法律系同學（V-06）
- 驗收：`check_progress` M6 ✅、`--deep` 全過

## M7｜12/10 下午–晚上｜評估、表格、草稿（evaluator＋report-writer）
- [ ] P2 程式修改：representativeness、make_tables
- [ ] 表 1（圖譜＋資料）、1b（引用核對）、2（T1）、3（消融＋2×2）、4（T3）、5（h3_40）、6（代表性）；圖 2
- [ ] 四項主要比較（62 §7）：成對 bootstrap＋Holm；比較 3 用比例型 bootstrap、越低越好
- [ ] 同期來源比較（V-09）；錯誤案例 3 例（只寫摘要）
- [ ] `git tag v1.0-results`；report-writer → `results/draft_results.md`、`results/draft_method.md`
- 驗收：`check_progress` M7 ✅

## M8｜12/10｜第二階段 T3（P14–P15；docs/plans/74、75）
- [ ] 74 §2.1–2.8：W 系列紀錄、G1v2（min_k、q_end 校準）、test_rest_218／val60 輸入、B8C／B12C／事後過濾、零成本事後結果、LLM 裁定器、p2 鎖定機制、Colab P2 段落
- [ ] 74 §3：val60 網格 → 選定設定 → eval_p2.yaml → `/lock-final p2`
- [ ] 75 §2.1–2.2、§3：p2test 執行（Colab＋使用者付費）、計分、P1–P3＋Holm、裁定、表 8–9
- 驗收：results/TEST_LOCK.json 有 p2 且 t1、t3 不變；P1–P3 結果與表 8、8b、9；results/draft_phase2.md

## M9｜12/10｜T1 穩健性（P15；docs/plans/75 §2.3、71）
- [ ] P0：滾動驗證 F1、F2；公平的盒子 vs 點（參數量對齊、3 種子）
- [ ] P1：種子變異；加權 CRC（F2 模擬、test 事後）
- [ ] P2（條件式，W-11）：結構化階層盒子；X_hard（只在滾動驗證）
- 驗收：results/p2/rolling/ 與表 10a–10c（10d、10e 視時間）；不碰 test（加權 CRC 的 test 部分標「事後」）

## M10｜12/10–12/11｜TANET 報告（P16；docs/plans/76）
- [ ] report/report_tanet.md 第 1–9 章、摘要與 Abstract；scripts/check_report_numbers.py 無找不到來源的數字
- [ ] 參考文獻逐筆核對；10–12 頁；轉 docx
- 驗收：76 的驗收欄

## （參考）完整版 R1–R10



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
- [ ] T3 的 final 設定寫進 `configs/final_t3/*.yaml`（T1 的已在 configs/final/ 鎖定）；👥 T2 20 組標註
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

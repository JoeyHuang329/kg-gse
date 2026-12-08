# 64｜給 Claude Code 的分段提示詞（P0 批次二 → M7）

> **用法**：一次貼一段（每段以 `▶` 開頭的程式碼區塊）。Claude Code 回報後，先看該段「您要檢查的事」，再貼下一段。
> 每段都寫明：目標、範圍、驗收、什麼時候必須停下來問您、回報格式。
> 規格依據：DECISIONS（V、CC 系列）＞ 61、62 v3 ＞ docs/context 的 MVS v2 區塊 ＞ 63。
> 標 👤 的是您的人工工作。可以在 Claude Code 跑下一段時並行做，除非該段寫「等我」。
>
> **時程參考**（60 的節奏）：
> - 12/7 晚：3-1、3-1b
> - 12/8：3-2～3-4
> - 12/9 白天：4-1～4-4；12/9 晚上：5-1～5-3
> - 12/10 上午：6-1～6-4；12/10 下午到晚上：7-1～7-3

---

## 0. 通用片段（需要時加在任何一段的最後）

**0-A 新工作階段開頭**（每次開新 session，或用過 /clear、/compact 後）
```
▶ 新工作階段。請依序讀：PROGRESS.md 的「現在／下一步」、TASKS.md 中目前的 M 階段、DECISIONS.md 的 V 與 CC 系列。
不要讀 docs/plans 全文，需要時只讀我指定的章節。
讀完用 5 行以內告訴我：目前在哪一段、上次停在哪裡、這段的驗收條件。然後等我貼下一段指示。
```

**0-B 停損**（某段做超過預定時間時）
```
▶ 停損：這段已超過預定時間。請停止擴充功能，只把已完成的部分收尾：
測試要綠、結果寫檔、PROGRESS.md 記下「未完成項目＋原因＋建議的降級做法」，然後 commit。
降級方案請引用 docs/plans/61 各節的「縮減」或 60 的停損規則，不要自己發明新範圍。
```

**0-C 交接**（context 快滿、或要離開時）
```
▶ 執行 /handoff：更新 PROGRESS.md（完成、未完成、下一段的第一個指令、需要我確認的事），commit，不要 push。
```

---

## M3｜資料（12/8）

### 3-1　P0 批次二之一：正規化接線＋FORMAT_A 變體＋案件切分（預估 1.5–2 小時）
```
▶ 3-1｜P0 批次二之一（依 docs/plans/63 §1.2、§1.3、§1.6，以及 61 §1.3）

目標：所有讀文字的地方都改用 textnorm.norm_text；報告能穩定切成案件，並帶有正確的 event_date、source、period。

1. 接線（只改呼叫點，不改演算法）：
   - cases.pdf_text、citations.normalize（先 norm_text，再做原本的斷行處理）、citation_verify、version_align._clean、linking；
   - 法規 JSON 的載入函式；text_with_context 的產生處。
   接完跑全套測試；若有既有測試因正規化改變而失敗，先回報哪幾個、為什麼，不要直接改測試的期望值。
2. scripts/count_compat_chars.py：掃描 data/interim/laws/*.json 與所有報告的抽取文字，
   輸出 data/interim/compat_chars.json，以及終端機摘要（三類各幾個、前 20 個字元與次數）。
   新出現的部首補充字只列為「候選」，不自動加進折疊表。
3. cases.py：
   - FORMAT_A 加入段落起點的變體（一、行業種類／行業別；五、災害發生經過／發生經過等；全形、半形與空白都要容許），
     每個變體一個合成測試；
   - first_event_date 排除「延至」「送醫後」「於…死亡」之後的日期；
   - Case 加 source、period（依事故日，2019-01-01 為界，CC-2）、deaths、accident_type、agent；
   - 單案 PDF 的頁首頁尾：同一行出現在 ≥3 頁就刪除；
   - 一份 PDF 有兩個「一、」起點時拆成兩案，並記錄在 flags。
4. scripts/parse_cases.py → data/interim/cases/cases_raw.jsonl、unknown_formats.md、sample10.csv（隨機 10 案，seed 20261127）。
   只收 event_date ≥ 2014-07-03；跳過 FORMAT_B、reports/pacs/、沒有任何條號的檔案（記錄原因）。

驗收：
- pytest 全綠；
- UNKNOWN ≤ 3 份，unknown_formats.md 逐份寫明原因；
- 終端機印出：案件數 × source × period 表、NO_EVENT_DATE 數、DATE_MISMATCH 數。

必須停下來問我：UNKNOWN 仍 > 3 份，而且 /inspect-pdf 花了超過 30 分鐘；或你需要判斷某段文字是不是事故日。
完成後：更新 PROGRESS.md，commit「P3: 正規化接線、FORMAT_A 變體、parse_cases」。
inventory.py 的修改一起 commit。docs/claude/ 的刪除不要放進這次 commit。
回報：上面三個表，加上 compat_chars 摘要（≤ 15 行）。
```
**👤 您要檢查的事**：
- 打開 `sample10.csv`，對照原 PDF 的案名、事故日、段落邊界（15 分鐘）；
- 看 compat_chars 的候選字，決定哪些要折疊。
- 回覆格式：「sample10：9/10 正確，#7 事故日錯（應為…）；折疊：⺟→母 同意，其他不要」。

---

### 3-1b　切案修正：頁碼、側欄標籤、案名（12/7 晚加入；預估 45–60 分鐘）
> 依據：您用原 PDF 核對 sample10 的結果。事故日 10/10 正確、段落邊界 10/10 正確，但有三類問題：
> - 案名 3/10 正確：6 案前面黏著側欄的災害類型標籤（如「物體飛落4」），1 案抓成「核備文號:(104)1012007」；
> - 6/10 有頁碼混入：5 案在對策結尾（如「…第1項)244」），1 案插在句子中間（osha-105-003-91「不在此〔224〕限」）；
> - 換頁處的照片說明混進原因分析（osha-103-003-60）。
>
> 頁碼如果剛好落在括號引用中間（「第32條〔224〕第1項」），條號就會解析錯誤，所以必須在 3-2 之前修好。
```
▶ 3-1b｜切案修正（sample10 人工核對的結果）

我用原 PDF 核對了 sample10：事故日 10/10 正確、段落邊界 10/10 正確，但有以下問題要先修，再進 3-2。

1. 頁碼混入（6/10）：
   osha-105-003-04 對策結尾「…措施。10」、osha-107-003-80「…第1項)244」、osha-104-003-131「…第1項)353」、
   osha-105-003-51「…第1款)127」、osha-106-003-21「…第3款)64」；
   osha-105-003-91 頁碼插在句中：「…不在此 224 限。」（原文跨頁）。
   修法：彙編不能用「重複行刪除」（你已發現會刪掉引用），改成「逐頁抽取，只檢查每頁的第一行與最後一行」：
   - 符合 ^\s*[-－]?\s*\d{1,4}\s*[-－]?\s*$ 就刪除（含「- 18 -」這種格式）；
   - 單案 PDF 也套用同一規則。
2. 側欄災害類型標籤（6/10 的案名前綴）：
   「物體飛落4」「墜落、滾落1」「物體倒塌、崩塌5」等，在 PDF 上是側欄，可能出現在頁首、頁尾或案名前。
   修法：整行符合「^(災害類型名稱)\s*\d{1,2}$」就從文字中移除，另存為 type_tab 欄位（可以和「二、災害類型」交叉檢查）。
   類型名稱表取自資料中「二、災害類型」欄位實際出現過的值，不要憑記憶列。
3. 案名：往回找案名時，跳過「核備文號」開頭的行與 type_tab 行。
   osha-104-003-131 的正確案名是「從事模板物料整備作業發生被撞致死災害」。
4. 照片說明：刪除以「說明照片」「說明一／二…」「說 明」開頭的單行。
   跨頁時插在句中的照片說明內容（例如「斷掉之桃花心木樹幹」）無法可靠判斷，保留，並在資料卡寫成已知雜訊。
5. 每一項都加合成測試，包括「頁碼落在括號引用中間」的情況。

修完後：
- 重跑 parse_cases.py，回報修正前後的差異：案件數、各欄位有改變的案件數；
- 統計 measures_raw 與 cause_raw 中符合 條\s*\d{2,4}\s*第 或 \)\d{1,4}$ 的案件數（修正前 → 修正後，修正後應接近 0，殘留的逐筆列出）；
- 重新產生 sample10.csv（同一 seed，讓我確認同樣 10 案已修好），並新增 sample10_taichung.csv：
  臺中市 ge2019 抽 7 案、le2018 抽 3 案，seed 20261127。上一輪 10 案全是職安署，但 test 的近年案件全來自臺中市，必須另外核對。

你在 PROGRESS 列的 3 個待確認事項，我的決定：
(1) 同意你的建議：知識圖譜欄位維持原樣，M4 計算 BM25 和句向量時，案件與條文的輸入端一起做 NFKC。記為 DECISIONS CC-5。
(2) 抓不到事故日的 182 案：維持排除，不用檔案年度近似。理由：版本綁定是本研究的核心（H2），近似日期會在法規版本的界線上
    引入標籤錯誤。數量與類型寫進資料卡，列為限制。記為 CC-6。
(3) osha-103-002-143：維持排除。

驗收：pytest 全綠；sample10 的 10 案案名與結尾都正確；上面的統計表。
完成後 commit「P3: 頁碼、側欄標籤、案名修正」。回報上面的統計，並告訴我 sample10_taichung.csv 已產生。
```
**👤 您要檢查的事**：
- 看修正後的 `sample10.csv`（5 分鐘，只看案名與結尾）；
- 對照原 PDF 核對 `sample10_taichung.csv`（15 分鐘）。
- 有問題就回覆「taichung：#3 事故日錯…」；都正確就直接貼 3-2。

---

### 3-2　標籤＋引用核對（預估 1.5 小時）
```
▶ 3-2｜四層標籤與引用核對（63 §1.4、§1.5、§2；61 §1.4、§1.5；62 §1）

前置：若我對 sample10_taichung.csv 回報了錯誤，先修正並重跑 parse_cases.py；沒有回報就表示全部正確。
先把 CC-5、CC-6 寫進 DECISIONS.md。

1. labels.build_gold(refs, event_date, versions, verify_status=None)，回傳：
   gold_specific、gold_specific_fine、gold_basis、gold_specific_consistent、unresolved[(原字串, 原因)]。
   引用只從原因分析＋對策的括號區塊抽取（citations.find_blocks_in_sections），不得用全文。加測試。
2. scripts/build_labels.py → data/interim/cases/cases_labeled.jsonl；
   data/interim/citations/review50.csv（50 個引用區塊，seed 20261127，依 source 分層）。
   欄位：區塊原文、解析結果、角色、綁定版本 ID、我要填的「正確？」欄。
3. citation_verify：
   - 門檻改從 data.yaml 的 verify 讀取；
   - 新增 verify_case() 與 summarize(by=("source","period"))。
   scripts/verify_citations.py 產生：
   - results/tables/t1b_citation_verify.md（只有數字）；
   - data/interim/citations/suspect20.csv（seed 20261127）。suspect20 每筆附：改寫句、引用條文全文、核對器認為更像的條文全文、
     以及我要填的「判定」欄（確實不一致／其實一致／無法判斷）。
   回填 gold_specific_consistent。gold_specific 不修改。
4. 統計（寫進 data/interim/cases/label_stats.json，之後資料卡使用）：
   - 每案 SPECIFIC 數；
   - 項款比例（gold_specific_fine ÷ gold_specific）；有項款的條文平均項數；
   - 角色分布；UNRESOLVED 依原因的計數；
   - gold_basis 的覆蓋率（有母法依據的案件比例）。

驗收：pytest 全綠；t1b 表的四類加總等於配對總數；SPECIFIC 為 0 的案件數已列出（這些案件不進評估）。
必須停下來問我：角色判定遇到 B5 規則沒有涵蓋的法規或條號，先列清單給我，不要猜（硬規則 7）。
完成後：commit「P4: 四層標籤、引用核對」。回報：label_stats 摘要、t1b 表、UNRESOLVED 前 5 大原因。
```
**👤 您要做的事**（可以和 3-3 並行）：
- 填 `review50.csv`（約 40 分鐘）；
- 填 `suspect20.csv`（約 15 分鐘）。
- 填完回覆「review50、suspect20 已填」。

---

### 3-3　去重、切分、洩漏測試（預估 1–1.5 小時）
```
▶ 3-3｜去重、切分、洩漏測試（63 §2、§5；61 §1.6；62 §2；data.yaml 的 dedup、split_rule）

1. scripts/make_splits.py：
   - 兩步去重（CC-3）：區塊鍵（event_date, accident_type, deaths）→ 區塊內 5-gram Jaccard > 0.8 合併。
     保留有明確條號、欄位較完整者；同一 dup_group 整組進同一切分。
   - 同區塊、Jaccard 在 0.5–0.8 的配對寫進 data/interim/cases/dedup_review.csv
     （兩案的 case_id、source、事故日、案名、前 80 字、Jaccard，以及我要填的「同一事故？」欄）。先不合併。
   - 切分依 62 §2：依事故日排序、以 dup_group 為單位、界線落在年份上；val 依 dup_group 對半分成 val_tune 與 calib。
   - test_t3_150：依（period × accident_type）分層，產生固定順序；test_t3_60＝前 60，min_ge2019_in_first 依 data.yaml。
   - 輸出 data/processed/v1/{train,val_tune,calib,test,test_t3_150,test_t3_60}.jsonl，
     每案只含 X_main 與標籤欄位（62 §3：移除括號引用、殘留條號遮成〔條號〕；不含對策）。
2. tests/test_leakage.py（63 §5、§6）：
   - 切分與 dup_group 互斥；calib ∩ val_tune = ∅；test_t3_60 ⊂ test_t3_150 ⊂ test；
   - X_main 中沒有「第\s*\d+\s*條」；
   - test 對 train 的最大 5-gram Jaccard < 0.8（另輸出分布）；
   - 共現統計的來源只有 train；
   - period 與 event_date 一致；
   - processed 檔中沒有 [A-Z][12]\d{8}。
3. 先不要 freeze。

驗收：
- 印出切分表（切分 × source × period 的案件數）、實際年份界線、test 比例；
- test_t3_60 中 ge2019 的案件數；dedup 合併組數；review 配對數。
預期（依 3-1 的年份分布：2014 下半年 112、2015 310、2016 292、2017 280、2018 282、2019 以後 126）：
test＝2018＋2019 以後（約 29%），val＝2017，train＝2014 下半年–2016。若程式算出不同的界線，先說明原因。
必須停下來問我：test 比例在任何年份界線下都落在 25–30% 以外；或去重後 test 中 ge2019 少於 30 案。
完成後：commit「P5: 去重、切分、洩漏測試」。
```
**👤 您要做的事**：
- 填 `dedup_review.csv`（數量通常不多）；
- 看切分表是否合理（特別是 test 的年份）。
- 回覆「dedup_review 已填」，或「切分 OK」。

---

### 3-4　版本對齊抽查、套用人工結果、資料卡、凍結（預估 1 小時）
```
▶ 3-4｜套用人工結果、版本對齊抽查、資料卡、凍結 v1（61 §1.7、§1.8；63 §5）

1. 讀我填好的 review50.csv、suspect20.csv、dedup_review.csv：
   - review50：計算解析正確率。若 < 95%，列出錯誤類型，修正解析器後重跑 build_labels（這屬於凍結前的修正，可以做）。
   - suspect20：統計三類判定 → 寫進 label_stats。gold 不修改。
   - dedup_review：「同一事故」的配對合併成同一 dup_group，重跑 make_splits。
2. scripts/sample_align_check.py → data/interim/kg/align_check10.csv：
   test gold 中「train 出現過的 concept → 不同版本 ID 的條文」抽 10 組（seed 20261127）。
   附兩版條文全文，以及我要填的「同一義務？」欄。產生後**等我填完**再做第 3 步。
3. 依 align_check10 的結果：錯 ≥3 組 → data.yaml 的 concept_min_score 改 0.7，重跑受影響的統計；否則維持 0.5。
4. scripts/make_datacard.py → data/processed/v1/DATA_CARD.md（61 §1.8 全部項目；不含原文）。
5. check_progress.py 更新 M3 檢查項目（63 §5），並把人工核對改成只認 review50.csv。
6. /freeze-data v1 → SHA256SUMS；再跑 check_progress --deep。

驗收：pytest 全綠；check_progress 顯示 M3 ✅；--deep 全部 ✅。
完成後：commit「P5: 資料卡、凍結 v1」，git tag data-v1。回報：DATA_CARD 的摘要表（≤ 20 行）、--deep 結果。
```
**👤**：`align_check10.csv`（10 分鐘）。M3 結束時，請把 repo 改成 Private（V-14）再 push。

---

## M4｜表示、召回、T1（12/9 白天）

### 4-1　P1 模組：圖聚合、點模型、指標（預估 1–1.5 小時）
```
▶ 4-1｜P1 模組（63 §1.7–§1.9；61 §4；62 §4、§6）

1. src/kggse/graph_agg.py：RelMeanAgg（1 層；關係 HAS_PART、REFERS_TO、DELEGATED_BY、SAME_CONCEPT；
   用 torch.sparse，不要 PyG）。docstring 稱「簡化的 R-GCN 式關係聚合」。
   測試：孤立節點的輸出、鄰居順序置換不變。
2. geo.py：
   - 新增 PointApplicability（介面同 BoxApplicability；log_contain = logsigmoid(z·e/T + b)）；
   - 新增鄰近損失 hierarchy_loss_point；
   - log_vmax 改由設定讀取。
   測試：形狀一致；包含對訓練 200 步後 exp(log_cond_prob) 的平均上升。
3. metrics.py：tail_labels、tail_f1、paired_bootstrap_ratio（比例型；重抽案件後算 Σnum/Σden）、wilson_ci、cohen_kappa、
   parse_failure_rate；paired_bootstrap 加參數 lower_is_better。每個都要有小例子的測試。
4. scripts/count_hier_pairs.py → data/interim/hier_pairs.jsonl：train 中（SPECIFIC 條, 同案母法依據款）共現 ≥2 的配對。
   回報配對數與涵蓋的條文數；< 30 對時照做，但在 PROGRESS.md 記下這個限制。

驗收：pytest 全綠。完成後 commit「P6: graph_agg、點模型、指標」。
```

### 4-2　句向量與召回（預估 1 小時＋句向量計算）
```
▶ 4-2｜句向量與召回（61 §2、§3；62 §3、§4；data.yaml）

1. scripts/embed.py（可續跑的 CLI）：
   - 條文：候選全集內的條文＋母法依據款節點，用 text_with_context；另外產生 text_plain 版本（用詞展開消融的選做項目）；
   - 案件：只算 train、val_tune、calib。test 開頭的 split 一律拒絕（CC-1；guard 也會攔）；
   - Qwen3-Embedding-0.6B；查詢前綴照 62 §3；輸出 data/interim/emb/*.npy＋id 清單。
   寫好後**不要自己跑**：把完整的終端機指令寫進 PROGRESS.md，然後停下來，由我在本機終端機執行。
2. 同時寫 scripts/retrieve.py：
   - B0（train 中 concept 頻率，映射到事故日版本的條文）、B1 BM25（字元二元組）、B2 餘弦、concept 共現、RRF（k=60）；
   - 候選全集依 62 §4（排除 procedure 類、職安法的 BASIS／MANAGEMENT／PENALTY）；
   - 輸出 data/interim/cand/candidates_<split>.jsonl（ranked 與各路分數）。
3. 我跑完句向量後：在 val_tune 計算 Recall@{20,50}，分頭部、尾部、新版才有的條文；並比較 K ∈ {30, 50}。

驗收：val_tune 召回表；依 C7 判定 CRC 用 α=0.1 還是 0.2（規則：Recall@50 < 0.9 時改 0.2）。
回報召回表與 α 的決定。完成後 commit「P6: 句向量 CLI、召回」。
```
**👤**：在本機終端機執行 PROGRESS.md 中的句向量指令，跑完回覆「embed 完成」。

### 4-3　T1 訓練、校準、CRC（預估 1.5–2 小時）
```
▶ 4-3｜T1 訓練（62 §4；61 §4.2、§4.3）

1. scripts/train_t1.py（可續跑）：
   - 參數：--model box|point、--no-agg、--config；
   - 損失：L_app＋0.1·L_sub（hier_pairs；point 用鄰近損失）＋0.01·L_vol；
   - 負例：召回到的非 gold＋同章兄弟條文，每個正例配 8 個；
   - lr 1e-3、最多 40 個 epoch、val_tune early stop（patience 5）；1 個種子。
2. 每個方法最多 3 組超參數，都只看 val_tune：
   - BOX：(d, T) ∈ {(64, 0.1), (64, 0.2), (32, 0.1)}
   - A1：d ∈ {64, 128, 256}
   - A15：與 BOX 相同的 3 組
3. scripts/calibrate_crc.py：Platt 用 calib；CRC 依 4-2 的 α 決定；BOX-topk 的 k 用 val_tune 上 F1 最佳者。
4. 產生 val_tune 表：B0、B1、B2、RRF、BOX、A1、A15、BOX-topk 的 ex-F1、macro-F1、tail-F1、平均集合大小、實際 FNR；
   另報包含對在 val 上的平均包含機率。
5. （選做，≤ 20 分鐘）B2-plain 的 Recall@50。

必須停下來問我：BOX 在 val_tune 上比 A1 和 RRF 都差超過 5 個百分點。不要為了追結果加大搜尋範圍，先回報，我來決定。
完成後 commit「P7: T1 訓練、CRC」。回報 val 表。
```

### 4-4　T1 final 設定與 eval.yaml（預估 30–45 分鐘）
```
▶ 4-4｜T1 final 設定與 eval.yaml（62 §7、§10；CC-4）

1. configs/final/：t1_b0、t1_b1、t1_b2、t1_rrf、t1_box、t1_a1、t1_a15、t1_box_topk（＋若有做 t1_b2_plain）。
   每個都寫明選定的超參數、Platt 參數、CRC λ̂ 與 α、候選 K、資料版本與 SHA。
2. configs/final/eval.yaml：
   - 4 項主要比較（比較 1 的 baseline＝val 上最佳者，寫死名稱）及方向；比較 3 用 ratio bootstrap、越低越好；
   - bootstrap 10,000 次、seed 20261127、Holm α=0.05；
   - V-12 時間規則（截止 2026-12-10T12:00+08:00）；
   - 2×2 分析定義；敏感度標籤；
   - qual_3 與 h3_40 的抽樣規則與種子；
   - B12 預算上限 USD 5。
3. 更新 check_progress 的 M4 檢查（63 §5），然後跑 check_progress。

先不要 /lock-final（M6 才鎖）。完成後 commit「P7: T1 final 設定、eval.yaml」。
回報：final 清單，以及 eval.yaml 的主要比較段落原文。
```
**👤**：讀 eval.yaml 的主要比較段落，確認它和 62 §7 一致。

---

## M5｜T3 val（12/9 晚上，Colab）

### 5-1　T3 程式與 Colab 準備（預估 1 小時，本機）
```
▶ 5-1｜T3 程式（63 §1.10、§1.11；62 §5；docs/context/05 的 MVS v2 區塊）

1. scripts/run_t3.py（可續跑，每 10 案 append）：
   - --method g1|b11|b8|b12|qual|g1_fine、--split、--config、--limit；
   - G1 與 B11 讀 val 的 BOX＋CRC 集合；
   - B8 與 B12 讀 RRF 前 10；
   - 證據卡依 05 的 MVS 區塊；few-shot 用 2 個固定 train ID；
   - B8／B12 的輸出用 citations.py 解析，解析失敗要計數；
   - 每案記錄 H1、H2 判定所需的欄位、秒數、token 數。
2. gen_select.select_children（G1-fine 選做用）；llm_client 加 claude-sonnet-5-5。
   價格請查 docs.claude.com 的定價頁；查不到就停下來問我，不要猜。B12 系統提示與 B8 共用同一個模板檔。
3. 本機用小模型（例如 Qwen3-0.6B）跑 val_tune 3 案的 G1、B11、B8 冒煙測試，確認流程與輸出格式（不看分數）。
4. notebooks/colab_bootstrap.md：
   - clone 指定 commit → 安裝 → 掛 Drive → 下載 Qwen3-8B → 依序執行 val 的指令（含續跑方式）；
   - 寫進 PROGRESS.md「Colab 指令」。

完成後 commit「P9: run_t3、B12、Colab 指令」，告訴我可以 push 並開 Colab 的 commit hash。
```
**👤**：push → 開 Colab L4 → 依 PROGRESS.md 的指令執行。

### 5-2　T3 val 調參（Colab 跑完後；預估 30 分鐘）
```
▶ 5-2｜T3 val 結果（62 §5）

Colab 的 runs/t3_*_val/ 已同步到 Drive／本機（路徑：＿＿＿）。
1. 讀取 G1（η ∈ {0.5, 1, 2}）、B11、B8 在 val_tune 20 案的結果；以引用 F1 選 η（同分選較小的 η）。
2. B12：先跑 val_tune 5 案（本機 API；CLAUDE_BUDGET_USD=5），回報實際花費與解析失敗數，並推算 60 案與 150 案的費用。
3. val 表：H1、H2、引用 P/R/F1、不在 gold 引用率、解析失敗、秒／案（G1 另外估算 150 案的 Colab 時數）。
4. 依時數估計，告訴我 12/10 12:00 前完成 150 案的可能性（只是資訊，時間規則照 eval.yaml 執行，不改）。

必須停下來問我：G1 的 H1 或 H2 不是 0（代表約束有漏洞，先修）；或 B12 推估的 60 案費用超過 USD 5。
完成後回報 val 表與 η 的選擇。
```

### 5-3　T3 final 設定（預估 20 分鐘）
```
▶ 5-3｜T3 final 設定（CC-4；62 §5、§10）

1. configs/final_t3/：t3_g1（選定的 η）、t3_b11、t3_b8、t3_b12、t3_qual（qual_3 的選取規則；理由 max_new_tokens 300）；
   如果 M5 準時完成，再加 t3_g1_fine（V-03 選做）。
2. 每個設定寫明：test split 的執行順序（test_t3_150 的固定順序，先跑前 60）、續跑方式、輸出路徑。
3. 更新 check_progress 的 M5 檢查。先不要鎖定。

完成後 commit「P10: T3 final 設定」。回報清單，並說明 G1-fine 做或不做。
```

---

## M6｜鎖定與 test（12/10 上午）

### 6-1　鎖定 T1，跑 T1 test（預估 45 分鐘）
```
▶ 6-1｜/lock-final t1 → T1 test（CC-1、CC-4；61 §6）

1. 請 leakage-auditor 審查一次：資料 v1、configs/final/ 全部檔案、eval.yaml。
   審查清單照 63 §4，另外確認包含對數量與 V-12 時間規則已寫入。把審查結果給我看，**等我回覆「鎖定」**。
2. 我回覆後才執行 /lock-final t1。
3. 依序執行：
   - test 案件句向量（embed.py --split test；如果要在本機跑很久，就把指令給我）；
   - retrieve；
   - T1 全部方法的 test run；
   - 產生 test 的 BOX＋CRC 集合，供 T3 使用。
4. 失敗的 run 標 crashed 並寫明原因；只允許從斷點續跑，不得修改設定。

驗收：check_progress --deep 中「鎖定前沒有 test run」與「test runs 都使用已鎖定的設定」兩項都是 ✅。
完成後 commit「P11: T1 test」。回報 test 的 ex-F1 總表（只要點估計，統計留到 M7）。
```

### 6-2　鎖定 T3，開始 T3 test（預估 15 分鐘＋Colab）
```
▶ 6-2｜/lock-final t3 → T3 test 指令（V-12；CC-4）

1. 確認 T1 test 的 CRC 集合已存在並計算雜湊。執行 /lock-final t3（審查只需確認 final_t3 與 val 調參一致；等我回覆「鎖定」）。
2. 產生 Colab 指令：依 test_t3_150 的固定順序，先跑前 60 案的 G1 → B8 → B11，再各自續跑 61–150。
   寫進 PROGRESS.md，並告訴我要 push 的 commit。
3. 本機同時執行 B12：先跑 test_t3_60，預算還夠且時間允許再續跑。
4. qual_3：G1 前 60 案跑完後，才在 Colab 執行。

完成後回報：B12 的進度與花費、Colab 指令。
```
**👤**：push → Colab 依序執行。11:30 左右回報各方法完成了幾案。

### 6-3　時間規則判定與人工抽查表（12/10 12:00 後；預估 30 分鐘）
```
▶ 6-3｜時間規則與 h3_40（V-12、V-06；63 §2）

Colab 的 runs 已同步（路徑：＿＿＿）。
1. scripts/apply_time_rule.py：讀取各 run 的完成案件數與時間戳記，依 eval.yaml 判定使用 150 或 60；
   寫 results/t3_sample_decision.json（判定時間、各方法的完成數、結論）。這個判定不能事後更改。
2. scripts/sample_h3.py：從選定樣本中 G1 與 B8「不在 gold 的引用」各抽 20 筆（seed 20261127），隨機排列、不顯示方法名稱。
   - data/interim/human_eval/h3_40.csv：每筆附案情摘要（≤ 200 字）、引用條文全文、gold 條文；另有判定欄與說明欄；
   - key.csv 另外存放；
   - 另寫一頁評分說明 data/interim/human_eval/README_評分說明.md（三類的定義與例子）。
   確認這兩個檔案沒有被 git 追蹤。
3. 若 G1 不在 gold 的引用不足 20 筆，就全取，並記錄實際數量。

完成後 commit「P12: 時間規則判定、h3_40」。回報判定結果與 h3_40 的實際筆數。
```
**👤**：把 `h3_40.csv`＋評分說明交給法律系同學，約晚上回收。

### 6-4　qual_3 與收尾（預估 20 分鐘）
```
▶ 6-4｜qual_3 與 test 收尾

1. 確認 qual_3 的輸出已同步；整理成 data/interim/qual/qual3.md：
   每案的案情摘要、G1 選出的條文、生成的理由，以及我要勾選的「是否有捏造的事實或錯誤的要件判斷」欄（不進 git）。
2. 列出所有 test run 的狀態（done／crashed／續跑次數）與 meta 是否完整；跑 check_progress --deep。

驗收：M6 ✅、--deep 全部 ✅。完成後 commit「P12: test 完成」。
```
**👤**：看 `qual3.md`（15 分鐘）。

---

## M7｜評估、表格、草稿（12/10 下午到晚上）

### 7-1　評估與統計（預估 1–1.5 小時）
```
▶ 7-1｜評估（62 §6–§8；eval.yaml）

1. scripts/evaluate.py → results/metrics/*.json：
   - 所有 T1、T3 指標，含 bootstrap 95% CI；
   - 4 項主要比較的差值、CI、單尾 p、Holm 結果；比較 3 用 paired_bootstrap_ratio、lower_is_better；
   - source × period 2×2（格子 n < 10 只報 n 與點估計）；
   - 敏感度：以 gold_specific_consistent 重算 T1 ex-F1 與 T3 指標；
   - 同期來源比較（只用 train＋val）；
   - （若有）G1-fine 的項款一致率。
2. scripts/representativeness.py → results/tables/t6_repr.md（weighting.tvd、coverage_gaps；公開網 107–115）。
3. 錯誤案例 3 例（61 §7.6 的選取規則），只寫摘要，放 data/interim/error_cases.md（不進 git）。

不要在這一步解讀結果或改寫主張。完成後 commit「P13: 評估」。
回報：主要比較 4 列（差值 [CI]、p、Holm 是否顯著）＋各表的檔名。
```

### 7-2　表格與圖（預估 45 分鐘）
```
▶ 7-2｜表格與圖（62 §9；61 §7.1）

1. scripts/make_tables.py → results/tables/：
   t1_kg、t1_data、t1b_citation_verify、t2_t1_main、t3_t1_ablation_2x2、t4_t3、t6_repr；
   百分比保留一位小數，CI 用方括號。表 5 等 7-3 有人工結果後再產生。
2. 圖 2：export_fig2.py → results/figures/fig2_formula_appendix.md（Mermaid）。
   另外畫系統架構圖（Mermaid）：資料 → 圖譜 → 召回 → 盒子＋CRC → G1。
3. 每張表底下附一行註腳：樣本數、split、是否探索性。

完成後 commit「P13: 表格與圖」。
```

### 7-3　人工結果合併與草稿（晚上；預估 1 小時）
```
▶ 7-3｜人工結果與草稿

1. 讀取法律系同學（與隊友，若有）填好的 h3_40.csv：merge_h3.py → results/tables/t5_h3.md
   （各方法三類比例＋Wilson CI；兩位評分者時加 Cohen's κ）。
2. 把我在 qual3.md、suspect20、align_check10 的判定加進資料卡與表格註腳。
3. git tag v1.0-results。
4. report-writer：
   - results/draft_method.md（方法；圖結構稱「簡化的 R-GCN 式關係聚合」；主張限定為「條文引用層面」）；
   - results/draft_results.md（依表 1–6 敘述；四項主要比較以外的結果都標「探索性」；負面結果照實寫）；
   - results/draft_limitations.md：依 22 的 V-04、V-05、V-07、V-09、V-10、V-12 改寫，
     並加入 TASKS「不做」清單作為未來規劃。
   草稿不得出現報告原文段落、人名、事業單位名稱。

完成後 commit「P13: 人工結果、草稿」。回報三份草稿的字數與各節標題。
```

---

## 附：每段的預估與累計（供您對照時程）
| 段 | 預估 | 主要由誰 | 您的人工 |
|---|---|---|---|
| 3-1 | 1.5–2 h | Claude | sample10 ✅（已完成） |
| 3-1b | 0.75–1 h | Claude | 修正後的 sample10、sample10_taichung |
| 3-2 | 1.5 h | Claude | review50、suspect20 |
| 3-3 | 1–1.5 h | Claude | dedup_review |
| 3-4 | 1 h | Claude | align_check10；repo 改 Private |
| 4-1 | 1–1.5 h | Claude | — |
| 4-2 | 1 h＋句向量 | 您跑句向量 | 執行指令 |
| 4-3 | 1.5–2 h | Claude | 只在需要時 |
| 4-4 | 0.5–0.75 h | Claude | 確認 eval.yaml |
| 5-1 | 1 h | Claude | push、開 Colab |
| 5-2、5-3 | 1 h＋Colab | Colab | — |
| 6-1～6-4 | 2 h＋Colab | 兩者 | 兩次「鎖定」、交 h3_40、qual3 |
| 7-1～7-3 | 3–3.5 h | Claude | 回收 h3_40 |

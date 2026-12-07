# 03 案件、引用、標籤、核對、切分、洩漏（P3–P5）

> ## MVS v2（2026-12-07；本區塊優先於下文，規格細節見 docs/plans/62 §1–§3）
> - **來源**：只用 FORMAT_A（職安署彙編＋臺中市單案）；不用 D-frame／D-pen、FORMAT_B／C、silver、X_meta、X_hard。
> - **正規化**：報告全文先 `textnorm.norm_text`（NFKC＋部首補充折疊）再偵測格式；法規端在讀取時正規化。FORMAT_A 加入「一、行業種類」「五、災害發生經過」等變體。
> - **每案欄位**：另加 `source`（osha／taichung）、`period`（依事故日：< 2019-01-01 → le2018，否則 ge2019；CC-2）、`deaths`。
> - **納入**：event_date ≥ 2014-07-03，且至少一個 SPECIFIC 可在事故日版本解析；無條號者排除。
> - **去重（§1）**：維持兩步規則；另把同區塊 Jaccard 0.5–0.8 的配對寫進 `dedup_review.csv` 給使用者看，不自動合併（CC-3）。
> - **引用（§2）**：只從原因分析與對策的括號區塊解析（不得用全文）；角色規則不變。
> - **標籤（§3）**：四層 `gold_specific`（條，主評估）、`gold_specific_fine`（條＋項款）、`gold_basis`（母法依據款，供 V-01 包含對）、`gold_specific_consistent`（敏感度）；舊名 → UNRESOLVED（V-03）。
> - **核對（§4）**：M3 必做（V-02）。門檻用 data.yaml 預設值、不調參；SUSPECT 抽 **20** 筆（非 50）給使用者判定，結果只用於估計比例與核對器精確度，**不產生 corrections.csv、不改 gold**。
> - **輸入（§5）**：只有 X_main。
> - **切分（§6）**：規則不變；`test_t3_150` 依（period × 災害類型）分層，固定順序；`test_t3_60`＝前 60，ge2019 至少 30（data.yaml `split_rule.test_t3`）。
> - **洩漏（§7）**：刪去 X_hard、silver、共現邊以外的項目照做；另加 test_t3_60 ⊂ test_t3_150 ⊂ test、period 與 event_date 一致、衍生資料無身分證格式字串。
> - **資料卡（§8）**：另加 來源 × 時期 × 切分案件數、項款比例、引用核對分布與 SUSPECT 判定、版本對齊抽查 10 組、dedup_review 處理結果（docs/plans/61 §1.8）。


> **第四輪（優先）**：資料分三層（`docs/plans/15` §3）——D-frame 公開網（母體、連結鍵、X_meta；`kggse.pacs`）、
> D-pen 處分紀錄（違反法規法條＝母法款別精確標籤；違反法規內容 → `kggse.linking.ContentLinker` 推具體條文）、
> D-rep 勞檢報告（主任務 gold）。連結：`kggse.join.join_frame_penalties`（名稱 NFKC＋後綴正規化、處分日 ≥ 事故日、縣市、地點）。
> 新增報告格式 FORMAT_C（一、災害發生經過／二、肇災原因／三、防災對策）。事件期間：event_date ≥ 2014-07-03。
> 連結器自我評估：D-rep 中 CONSISTENT 的改寫句遮掉條號 → 量 top-1/top-3，寫進資料卡（silver 與 D-pen 推得標籤的品質）。

## 1. 案件切分（`kggse.cases`，已測）
- 先跑 `scripts/inventory.py`，看 `inventory.csv` 的 `format` 欄：A（一～八）、B（壹～肆）、UNKNOWN。
- UNKNOWN：抽 2–3 頁文字給使用者看，新增 `FORMATS` 規則＋測試（用合成文字，不要把整份 PDF 放進 tests）。
- 每案：case_id、publisher、fmt、title、codes、event_date（發生經過中第一個民國日期）、段落欄位、flags。
  `event_date` 與報告年度差 > 1 年 → `DATE_MISMATCH`；抓不到日期 → `NO_EVENT_DATE`（無法綁版本，不進 val/test）。
- 去重：區塊鍵 (event_date, accident_type, 罹災人數) → 區塊內字元 5-gram Jaccard > 0.8 視為同案（dup_group）。
  同一事故同時出現在地方單案與全國彙編時，保留**有明確條號**且欄位較完整者。

## 2. 引用解析與角色（`kggse.citations`，已測）
- 只從 `countermeasures_raw` 與 `causes_raw` 的括號區塊解析（`find_blocks` → `parse_citation_block`）。
- 角色規則（⚠ B5 使用者未實質裁決，沿用建議；**不得自行更改，可提出修改建議**）：
  - 「暨」之後的職安法條文 → BASIS；職安法第 6 條 → BASIS；第 40–49 條 → PENALTY；
  - 管理辦法、教育訓練規則、勞工健康保護規則 → MANAGEMENT；職安法第 20、21、23、32、34 條 → MANAGEMENT；
  - 職安法其他直接義務條文（如第 5、26、27、37 條）→ SPECIFIC，但結果另報「母法直接義務」子集；
  - 勞動基準法等 → OUT_OF_SCOPE；其餘子法條文 → SPECIFIC。
  - 注意：2025 年 12 月職安法修正可能改變上述條號的內容 → 角色判定要用**版本內的 concept**，P4 要檢查。
- 主任務只算 SPECIFIC（⚠ B9 未實質裁決）；MANAGEMENT 另設子任務。

## 3. 標籤：版本綁定與階層
1. 每個解析出的引用 → (正規法規名, 條, 之, 項, 款, 目)；
2. 以案件 event_date 綁定版本 → 條文 ID `<版本 ID>/a<條>`；不存在於該版本 → `UNRESOLVED_IN_VERSION`；
3. 若報告用舊名（OLD_NAME）或舊條號：經版本對齊表找到對應條文；
4. 階層標籤：`SPECIFIC`（條，主評估）＋ `SPECIFIC_fine`（條＋項＋款，次評估；只有 gold 寫到項款時才有）；
5. 每案 SPECIFIC 為 0 → 不進 T1/T3 主評估（資料卡要報告數量）。

## 4. 引用核對（`kggse.citation_verify`，已測）
- `pair_sentences_with_blocks(countermeasures)` → (改寫句, 引用區塊)；`ArticleMatcher.verify(...)`：
  CONSISTENT / SUSPECT_NUMBER（同法另一條更像）/ SUSPECT_VERSION（別的版本同條號更像）/ UNVERIFIABLE / NOT_FOUND。
- **gold 不自動改**：標籤照報告；核對結果存在 `label_quality.verify`。
  - 主結果：全部 gold；敏感度分析：只用 CONSISTENT 的 gold 再算一次（兩個數字都報告）。
  - SUSPECT_* 隨機抽 50 筆整理成表給使用者（或請 Groq/Claude 先做初判，人工確認），確認錯誤者寫入
    `data/interim/citations/corrections.csv`（由使用者核准後才在下一個資料版本套用）。
- 門檻（tau_ok、margin）只用 train 的 50 筆人工核對結果調整，不看 test。
- FORMAT_B（無條號）的改寫句 → `infer_silver` → `labels.SILVER`，**只用於 train**。

## 5. 輸入與遮蔽
- X_meta（第四輪）：`FrameCase.x_meta()`＝行業＋災害類型＋工程名稱＋場所；不含事業單位、業主、地址。用於 T1-meta（標籤來自 D-pen）。
- X_main：案名＋行業／災害類型／媒介物（文字與代碼）＋發生經過＋原因分析（移除括號引用；殘留的「第 N 條」遮成〔條號〕）。
- X_hard：只有發生經過。永遠排除：對策、照片說明。

## 6. 切分（規則事前固定，B3 的年份界線在資料到齊後由此規則算出）
- 依 event_date 排序，以 dup_group 為單位：最新的約 25–30% → test；其前約 15–20% → val（再依 dup_group 隨機分成
  val_tune 與 calib 各半）；其餘 → train。界線取在「年份」邊界上，選最接近上述比例者；把規則與實際比例寫進資料卡。
- `test_t3`：從 test 依災害類型分層抽 150 案（固定 seed=20261127）；不足 150 就全取。
- 只有 FORMAT_A（有明確條號）的案件能進 val/test；FORMAT_B 與 silver 來源只進 train。

## 7. 洩漏測試（`tests/test_leakage.py`，P5 必須新增並全過）
- 三個切分的 case_id 與 dup_group 互斥；calib ⊆ val；
- CO_CITED、BASIS_OF、共現統計只用 train（檢查統計檔的來源清單）；
- X_main／X_hard 不含 `第\s*\d+\s*條`；
- test 對 train 的最大 5-gram Jaccard < 0.8（並輸出分布）；
- silver 標籤只出現在 train；
- 凍結版本的 SHA256SUMS 與檔案一致。

## 8. 資料卡（`data/processed/v<N>/DATA_CARD.md`）
各切分案件數、來源與年份分布、災害類型分布、每案 SPECIFIC 數、不同條文數、頭／尾部條文數、角色分布、
UNRESOLVED／OLD_NAME／核對結果分布、人工核對正確率、已知限制。

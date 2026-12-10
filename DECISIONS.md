# DECISIONS（裁決紀錄；完整版與理由見 docs/plans/20_裁決清單.md；最低限度版見 docs/plans/22）

> **最低限度版（MVS v2，2026-12-07）優先**：本檔最後的「V 系列」與「CC 系列」取代前面衝突的項目；被取代者在「狀態」欄標 ↪。
> 範圍與規格以 `docs/plans/61`（階段任務）、`docs/plans/62`（實驗規格）為準；程式修改清單見 `docs/plans/63`。

圖例：✅ 使用者已裁決　⚠ 使用者表示「沒懂，先照建議」＝**未實質裁決**（可提出修改建議，但不可自行更改）　⏳ 待資料或試點決定

| ID | 狀態 | 決定 |
|---|---|---|
| A1 | ✅↪ | 交付物：政大 AI 中心 115 年 AI 跨域研究構想補助計畫成果文件（學生組）。日期由 MVS-1 取代（原寫 12-14／01-15 屬教師組） |
| A2/A3 | ✅ | 一人＋Claude Code Pro，2026-11-27～12-03，每天兩個完整時段（共 14 個工作階段）；隊友之後分擔較單純的人工作業 |
| A4 | ✅ | 最小可行研究；報告需完整寫研究限制與未來規劃 |
| A5 | ✅ | 題目「消弭」改為「抑制」 |
| B1 | ✅ | 不使用前期 repo 的 PDF；使用者重新手動下載（含歷史修法版本與附表） |
| B2 | ✅ | 由使用者下載的資料決定（含地方勞檢單位彙編） |
| B3 | ⏳ | 切分年份界線：資料整理完後依 03 §6 的事前規則計算 |
| B4 | ✅↪ | 階層標籤：條為主要指標；條＋項＋款為次要；LLM 在選定的條之下選項／款。MVS：見 V-03 |
| B5 | ⚠ | 角色規則：(i) 勞工健康保護規則＝MANAGEMENT；(ii) 職安法第 5、26、27、37 條＝SPECIFIC，另報「母法直接義務」子集；(iii) 第 20、21 條＝MANAGEMENT |
| B6 | ✅↪ | X_main 為主，X_hard 為困難設定。MVS：只做 X_main（X_hard 列未來規劃） |
| B7 | ✅ | 使用者手動下載並標註修法日期；需處理跨版本對齊與報告中條號可能錯誤（引用核對） |
| B8 | ✅ | 2014 舊法名條號對照：全部做（以版本對齊產生） |
| B9 | ⚠ | 主任務只算 SPECIFIC；MANAGEMENT 另設子任務 |
| B10 | ✅ | 高雄第 49 條名單：進度正常才做，只用於訓練 |
| B11 | ✅ | 公開解析器、別名表、標籤、切分等；第三方下載同樣 PDF 放到同樣位置即可執行；寫明資料來源與連結 |
| C1 | ⏳↪ | 骨幹：不沿用前期（前期實際為 Qwen2.5-7B）；P9 試點 Qwen3.5-9B／Qwen3-8B／Qwen3.5-4B 後依事前規則決定；排除近期宣稱勝過前沿模型的台灣在地化約 20B 模型。MVS：見 V-13 |
| C2 | ✅ | G1 為主，G2 補充 |
| C3 | ✅ | 不做 SFT |
| C4 | ✅ | 抽取可用 API 模型（Groq 免費優先；Claude Haiku 5.5 備援，需預估並經同意） |
| C5 | ✅↪ | 法規圖 RGAT 列入主設定，且必做消融（列為主要比較之一）。MVS：見 V-05（簡化關係聚合；消融仍為主要比較 2） |
| C6 | ✅ | 案件＝點（盒子版本作為延伸） |
| C7 | ⚠ | CRC 主要 α＝0.1；不可行改 0.2 並報告 |
| C8 | ⚠ | 句向量：Qwen3-Embedding-0.6B；與 bge-m3 在 val 比 Recall@50。MVS：不比 bge-m3 |
| C9 | ⚠ | 主設定不把 q 顯示給 LLM；顯示作為消融 |
| D1 | ⚠↪ | 事前指定的主要比較（06 §3 四項）——使用者以為是前期設定；這是新研究的事前指定，尚待確認。MVS：由 V-01、V-12 與 docs/plans/62 §7 取代 |
| D2 | ✅↪ | 人工評估：團隊 2 人＋外部法律系學生 1 人。MVS：見 V-06 |
| D3 | ✅ | 可用 Claude API；整份研究預算約新台幣 1,000 元（上限 新台幣 2,000 元）；B12 使用 Claude API |
| D4 | ✅ | 完全不載入前期 checkpoint；T0 取消 |
| D5 | ✅ | 前期研究只在動機段簡述 |
| E* | ⏳ | 作業系統、CUDA、Groq 金鑰：見 docs/plans/20 的 N 項 |

## 第四輪（2026-11-29；⏳＝待使用者確認，見 docs/plans/20 的 R4 項）
| ID | 狀態 | 決定（預設） |
|---|---|---|
| R4-1 | ⏳ | 資料三層：D-frame（公開網）＝母體與連結鍵；D-pen（處分紀錄）＝T1-meta 標籤；D-rep（勞檢報告）＝主任務 gold |
| R4-2 | ⏳ | 事件期間：event_date ≥ 2014-07-03；2014 改名對照降為次要（B8 調整） |
| R4-3 | ✅ | 法規檔名沿用使用者命名（「_NNN年修正」的「修正」是使用者手動加的；`機械類產品型式驗證實施及監督管理辦法_103年.pdf` 也視為修正版）；附表**確認是最新版**，一律綁該法規最新版本（2026-11-29） |
| R4-4 | ⏳ | `configs/law_classes.yaml` 分類；procedure 類不進候選 |
| R4-5 | ⏳ | 新增 T1-meta（探索性）；是否加為第五項主要比較，LOCK 前決定 |
| R4-6 | ⏳ | 已預先啟用的降級：Qwen3-8B 預設、G2／B13／案件小盒子取消、掃描 9 組 |
| R4-7 | ⏳ | 個資：衍生資料不含人名、統編、地址、身分證格式字串（docs/plans/52） |
| R4-8 | ✅ | 「船舶清艙解體勞工安全規則」（PDF 表頭）＝「船舶清艙解體職業安全規則」（檔名）：同一部法規，修法改名；正規名用現名，舊名為 OLD_NAME 別名（2026-11-29） |
| R4-9 | ✅ | manifest 暫以 PDF 表頭日期往下做（EFFECTIVE_DATE_ASSUMED）；產生沿革範本，使用者／隊友填完後一次重跑；缺版本檢查待範本填好（2026-11-29） |
| R4-10 | ✅ | 職安法 effective_from 用 PDF 施行日：102 年版 2013-07-03（PDF 無施行日，暫用公布日並打旗標；事件期間從 2014-07-03 起，無實質影響）、108 年版 2019-06-15、114 年版 2026-07-01；公布日（102/7/3、108/5/15、114/12/19）記為 promulgated_on（2026-11-29） |
| R4-11 | ✅ | 表頭註記「部分或全部條文尚未生效」的版本**納入**；以 2026-11-29 為基準，未到施行日的版本／條文另標 NOT_YET_EFFECTIVE（2026-11-29） |
| R4-12 | ✅ | 條文引用但沒有檔案的附表（多為申請表單類）不補下載（2026-11-29） |
| R4-13 | ✅ | 用詞定義只套用到定義它的那部法規；跨法規只標候選，不進 text_with_context（2026-11-29） |
| R4-14 | ✅ | 來源 PDF 的錯字與缺漏（例：吊籠標準 §9「材枓」、容許暴露標準 §3「mg/m」缺上標）：保留原文於 `text`，校正版另存於 `text_norm` 並打 SOURCE_CORRECTED 旗標（2026-11-29） |


## 最低限度衝刺（2026-12-07）
| ID | 狀態 | 決定 |
|---|---|---|
| MVS-1 | ✅ | 學生組成果報告期限 2026-12-11；實驗在 12/10（含）前完成（先前寫的 12/14、1/15 屬教師組，不適用） |
| MVS-2 | ↪ V-03、V-05 | 範圍與簡化以 TASKS.md 開頭與 docs/plans/60 §1 為準；RGAT 改為 1 層關係平均聚合；只到「條」；不做要件／事實／驗證器／T2／T1-meta |
| MVS-3 | ↪ V-01 | 主要比較三項（docs/plans/60 §1.3），Holm 校正 |

## 最低限度版 v2：預期對齊裁決（2026-12-07 21:30；理由見 docs/plans/22）
| ID | 狀態 | 決定 |
|---|---|---|
| V-01 | ✅ | 盒子保留階層包含損失 L_sub（包含對＝train 中「SPECIFIC 條文 ⊑ 同案母法依據款」，共現 ≥2）；母法依據節點與條文共用編碼器、不進候選。A1 點向量用鄰近損失作為對應版本。主要比較加第 4 項：BOX vs A1，T1 tail-F1（共 4 項 Holm） |
| V-02 | ✅ | 引用核對（名稱一致 vs 內容一致）為 M3 必做：分布表 t1b＋SUSPECT 20 筆人工判定；gold 不修改；CONSISTENT-only 為敏感度分析 |
| V-03 | ✅ | 標籤保留四層（gold_specific／gold_specific_fine／gold_basis／gold_specific_consistent）；主評估只到條；資料卡報告項款比例；G1 項款第 2 階段為選做（12/9 晚 M5 完成才做） |
| V-04 | ✅ | 主張限定為「推論輸出中的條文引用層面」幻覺；要件與事實（H4）列未來規劃；加 3 個質性理由案例（qual_3，不算指標） |
| V-05 | ✅ | 圖結構＝1 層關係平均聚合（HAS_PART、REFERS_TO、DELEGATED_BY、SAME_CONCEPT；不用 PyG）；報告稱「簡化的 R-GCN 式關係聚合」，不稱 RGAT；A15 消融為主要比較 2 |
| V-06 | ✅ | 人工抽查 h3_40：G1、B8 不在 gold 的引用各 20 筆，系統盲化；評分者為外部法律系學生（主），隊友（若有，算 κ） |
| V-07 | ✅ | 版本對齊抽查 10 組（test gold 相關的跨版本 concept 對應）；錯 ≥3 組 → concept_min_score 0.5→0.7（鎖定前一次）；施行日＝修正日假設寫入限制 |
| V-08 | ✅ | 做 B12：Claude Sonnet 5.5（claude-sonnet-5-5），提示同 B8，temperature 0，CLAUDE_BUDGET_USD=5 |
| V-09 | ✅ | 所有 T1／T3 指標做「來源（osha／taichung）× 時期（le2018／ge2019）」分析；加同期（104–107）來源比較（只用 train＋val）；限制寫明時期與來源部分混淆 |
| V-10 | ✅ | 表 6：test vs 公開網 107–115 災害類型分布（weighting.tvd、coverage_gaps），只描述、不加權主結果 |
| V-11 | ✅ | 圖 2「公式 → 附表」子圖必做；B2 用詞展開消融（text_with_context vs text_plain）選做 |
| V-12 | ✅ | T3 樣本時間規則：12/10 12:00 前 G1、B11、B8、B12 都依固定順序完成 test_t3_150 → 主結果用 150；否則用 test_t3_60（四法皆完成前 60）；由 apply_time_rule.py 判定並記錄 |
| V-13 | ✅ | 骨幹 Qwen3-8B（bf16、Colab L4、thinking 關閉），不做試點；理由＝單張 L4 可逐 token 計分、工具鏈成熟，非沿用前期 |
| V-14 | ✅ | repo 改 Private 至繳交後；含原文的 CSV／錯誤案例不進 git（.gitignore＋check_progress 檢查） |
| V-15 | ⏳ | 繳交時間點與格式、篇幅：使用者向 AI 中心確認 |

## Claude Code 提出、使用者採納（2026-12-07 21:45）
| ID | 狀態 | 決定 |
|---|---|---|
| CC-1 | ✅ | test 案件的句向量也在 TEST_LOCK 之後才計算（硬規則 3 優先）；所有 `test` 開頭的 split（test、test_t3_150、test_t3_60）都受鎖定保護 |
| CC-2 | ✅ | period 一律依事故日（< 2019-01-01 → le2018）；source 另外記錄；taichung ≠ ge2019（臺中市有 104–107 年案件） |
| CC-3 | ✅ | 去重兩步：區塊鍵（event_date, accident_type, 罹災人數）→ 區塊內 5-gram Jaccard > 0.8 合併；同區塊 Jaccard 0.5–0.8 列入 dedup_review.csv 給使用者看，不自動合併 |
| CC-4 | ✅ | 分段鎖定：T1 設定與 eval.yaml 在 `configs/final/`（/lock-final t1），T3 設定在 `configs/final_t3/`（/lock-final t3）；兩次都在 M6，順序 t1 → T1 test → t3 → T3 test |
| CC-5 | ✅ | 知識圖譜欄位（text_with_context 等）維持原樣（只轉相容字元 norm_compat，不做完整 NFKC）；M4 計算 BM25 與句向量時，案件與條文的輸入端一起做 NFKC（textnorm.norm_text）（2026-12-07） |
| CC-6 | ✅ | 抓不到事故日的案件（182 案）維持排除，不用檔案年度或年月近似：版本綁定是核心（H2），近似日期會在版本界線上引入標籤錯誤；數量與類型寫進資料卡並列為限制。osha-103-002-143（只有死亡日期）亦排除（2026-12-07） |
| CC-7 | ✅ | 人名遮蔽採「規則＋停用詞＋使用者抽查」，不逐筆人工確認（V-14、R4-7）：角色詞＋姓名＋陳述動詞、角色詞＋姓氏開頭 3 字（目擊者／證人不限結尾字）、列舉句型相鄰項、「姓名(下稱X員)」；停用詞排除醫院名／醫學名詞／器材與傷害詞；單姓＋員／罹災者／君保留；`data/interim/cases/name_decisions.csv` 的 y／n 覆蓋規則。使用者抽查 name_mask_sample20.csv；殘留風險寫進資料卡（2026-12-08） |
| B5-ext | ✅ | 使用者裁決（2026-12-08）補 B5：職安法第 16、24 條＝SPECIFIC（計入「母法直接義務」子集 parent_direct）；第 25 條＝MANAGEMENT；第 51 條＝BASIS；第 23、32、34 條維持 MANAGEMENT（不在「暨」後時）；「暨」後的母法條文一律 BASIS（優先於管理類條文表，review50 核對者亦如此判讀）；施行細則各條跟著同一括號「暨」後母法條文的條文表角色（第 31 條暨第 23 條 → MANAGEMENT），沒有「暨」→ role_undecided（目前 7 筆） |
| CC-8 | ✅ | 報告中的法規名錯字以 configs/law_classes.yaml 的 typo_aliases 對應（旗標 TYPO_ALIAS，照常綁版本）：職業安全管理辦法／…管理辦法第辦法／…管理辨法 → 職業安全衛生管理辦法；職業安全衛教育訓練規則 → 職業安全衛生教育訓練規則；營造業安全衛生設施標準、營造安全衛生設施規則（suspect20 人工判定）→ 營造安全衛生設施標準；職業安全衛生設施規定 → 職業安全衛生設施規則；勞工安全健康保護規則 → 勞工健康保護規則；固定式起重機安全構造標準 → 固定式起重機安全檢查構造標準（data/raw/laws 有）；職業全衛生法等母法錯字 → 職業安全衛生法。「職業安全衛生規則」維持無法解析。勞工保險條例、就業服務法、勞工職業災害保險及保護法改歸 OUT_OF_SCOPE（與勞動基準法同類），label_stats 依法規分開計數（2026-12-08） |
| CC-9 | ✅（覆寫表待使用者看過定案） | 條文施行日以施行條款為準：scripts/make_article_effective_overrides.py 掃描所有版本（施行條＋一般條文中的「自…施行」）→ configs/article_effective_overrides.yaml（scope：version／article／paragraph 套用；subpart（附表、款、目、「所定…」、「已另定」）與 conditional（「…者，自…施行」）只列出不套用）。綁版本：該條（項）施行日＝max(版本表頭日期, 最具體覆寫日)；事故日早於它 → 前一版本；沒有前一版本 → UNRESOLVED_NO_VERSION（計數，不猜）。PDF 沒有施行條款 → 假設修正日即施行日（寫進資料卡）（2026-12-08） |
| CC-10 | ✅ | 引用核對逐項逐款：引用寫到項、款 → 只和那些項、款（含項首句）比；只寫到條 → 各項取最大值；SUSPECT_VERSION 另需兩版本對應項款文字相似度 < verify.version_text_same（0.90）；同一（改寫句, 條）只算一次。舊 suspect20 改名 suspect20_dev.csv（開發樣本，不估精確度）；suspect20_v2.csv 由新 SUSPECT 抽樣（seed 20261128，排除 dev 配對）（2026-12-08） |
| CC-11 | ✅ | 其餘法規名錯字加入 typo_aliases；非職安法體系（屋內線路裝置規則、用戶用電設備裝置規則、電業法、勞動基準法施行細則、就業保險法、勞動檢查法、吊籠作業通報自治條例）→ OUT_OF_SCOPE；勞工作業場所容許濃度標準＝2014 年前舊名（OLD_NAME）；「職業安全衛生規則」維持 UNRESOLVED。施行細則第 31 條沒有「暨」→ MANAGEMENT（B5-ext）（2026-12-08） |
| CC-12 | ✅ | configs/article_effective_overrides.yaml 定案（status: final）：已套用的 144 筆照用；subpart（26）與 conditional（3）不套用。資料卡寫明「附表、款、目層級與依事業規模分段施行的條款未納入版本判定」（2026-12-08） |
| CC-13 | ✅ | dedup_review 3 組皆「同一事故」（osha-104-002-162＝taichung-104-007-01、osha-107-003-05＝taichung-107-006-01、osha-103-001-02＝osha-103-002-133），寫入 data.yaml dedup.manual_same。新增自動規則：同 event_date＋正規化後案名相同＋Jaccard ≥ 0.5 → 直接合併；dedup_review 只列不符合此規則的配對（2026-12-08） |
| CC-14 | ✅ | val＝2017（約 20%）接受；移除 VAL_FRAC_OUTSIDE_RANGE 警告（data.yaml split_rule.val_accepted），資料卡寫明實際比例（2026-12-08） |
| CC-15 | ✅ | test_t3 分層改用正規化後的災害類型整數代碼（缺代碼 → 名稱的正規化對應；仍缺 →「其他」）；seed 不變。實作時另修：test_t3_60（前 60）原本依層輪流取，改為各時期內依類型比例分配（最大餘數法），ge2019 ≥ 30 不變（2026-12-08） |
| CC-16 | ✅ | align_check10 10/10 同一義務 → concept_min_score 維持 0.5。資料卡寫明抽查只能估計假陽性。實況：concept 連結由版本對齊（相似度 ≥ 0.35，同條號在指派時 +0.15）決定，concept_min_score 鍵沒有程式讀取；a29-5（0.4418）因此仍連結（2026-12-08） |
| CC-17 | ✅ | 引用核對新增 VERSION_TEXT（句子含有只出現在非事故日版本同條同項款的文字，≥ 6 字），取代 SUSPECT_VERSION，與 SUSPECT_NUMBER 分開計數；只比對報告檔案年度次年年底前已公布的版本。taichung-108-002-01 歸 VERSION_TEXT。suspect_v3 只報判定，不報精確度（2026-12-08） |
| CC-18 | ✅ | refers_check10 10/10 正確。跨法規 REFERS_TO 依來源條（項）施行日（CC-9 覆寫）選目標版本，目標版本也須已施行（103 條邊改連）。項款目標文字與列舉沿用的後續項款原已在圖譜中（抽查檔沒帶出，已補）。另：引用偵測接受漏寫「條」（「第25第1.2項」）（2026-12-08） |
| CC-19 | ✅ | data.yaml 刪除 concept_min_score，改寫程式實際使用的版本對齊規則 alignment: {keep_tau: 0.35, same_number_bonus: 0.15, review_below: 0.5}（另列 split_tau: 0.5，原為函式預設）；version_align.align_params 讀取、stages.align_versions 使用。以 HEAD 程式與新程式各跑一次，對齊輸出逐檔相同（2026-12-08） |
| CC-20 | ✅ | 召回定案（事前規則，scripts/decide_retrieval.py 產生 configs/retrieval.yaml，不手改）：RRF(k=60) 融合 B1（BM25 字元二元組）＋代碼共現（α=5）＋B2（Qwen3-Embedding-0.6B，text_with_context）；B0 只作 baseline。K 取 val_tune 上 RRF Recall@{30,50} 較高者（差 < 1 個百分點取 30）→ R@30 0.928、R@50 0.972 → **K=50**；CRC α：RRF R@K（全部 gold 為分母）< 0.9 → 0.2，否則 0.1 → **α=0.1**。val_tune 全為職安署 2017 年（無臺中市、無 ge2019）（2026-12-08） |
| CC-21 | ✅ | 包含對改為「同一括號」層級：只有同一括號中 SPECIFIC 條文與（暨之後的）母法依據的配對才算，一個括號多個 SPECIFIC 各自配對；案件層級跨括號共現不算。以案件數計，≥ 2 保留；basis 取該括號寫到的最細層級（款 > 項 > 條）。案件層級舊檔改名 hier_pairs_caselevel_superseded.jsonl 保留不用（2026-12-08） |
| CC-22 | ✅ | 母法依據節點（項、款）沒有 text_with_context，改用替代文字：「法規名｜章｜條項款：項首句＋本節點與下層文字」，NFKC（kggse.node_text.basis_text；data/interim/hier/basis_nodes.jsonl）（2026-12-08） |
| CC-23 | ✅ | 圖譜快照 kg-v1：M4 讀的 legal_nodes、legal_edges、basis_categories、alignment/*、article_effective_overrides.yaml、law_classes.yaml 的 SHA256 寫進 data/interim/frozen_aux/kg-v1.SHA256SUMS（不寫進 data/processed/v1）。產生程式遇到已登記檔案預設拒絕覆寫（--force）；check_progress --deep 檢查雜湊。v1 與 kg-v1 都使用凍結時的對齊檔；norm_text 之後重跑的版本只在限制中說明（frozen_aux/kg-v1_NOTES.md），不使用（2026-12-08） |
| CC-24 | ✅ | 包含對加入母法內部結構配對：職安法每個版本的 a6/p1/sK ⊑ a6/p1（全部 14 款 × 3 版本＝42 對，不需共現門檻，kind=structural），與 CC-21 括號配對（kind=bracket，129 對）合併寫入 hier_pairs.jsonl。括號配對寫到款（s5、s3）時經款連到 a6/p1。不佔 4-3 超參數額度（2026-12-08） |
| CC-25 | ✅ | train 的候選（candidates_train.jsonl）中，B0 頻率與代碼共現改為 5 折交叉計算：依 dup_group 分折（seed 20261127），每折只用其餘四折的 train 統計，避免 train 自己的 gold 進入自己的特徵（標籤洩漏）。val_tune／calib 照舊用全部 train；不影響 val、calib 候選與 CC-20 的 K、α。train RRF R@50：0.987 → 0.966（共現 0.986 → 0.859）（2026-12-08） |
| CC-26 | ✅ | **依第一輪 val_tune 結果（4-3 停損規則觸發）、在鎖定前、未碰 test 所做的設計變更**（報告照實寫明）：學習模型改為 logit(x,p)＝g(x,p)＋wᵀφ(x,p)＋b，q＝σ(logit)；g＝BOX／A15 的 log_contain、A1 的 (z·e)/T。φ＝B1、B2、共現分數（每案全集內 z 標準化）＋B1、B2、共現、RRF 的 1/(60+名次)（train 用 CC-25 的 5 折）。新 baseline B5＝wᵀφ＋b（無幾何項，同損失 L_app、同負例、同 early stop）。設定：BOX 2 組、A1 2 組、A15 1 組、B5 1 組（第一輪 9 組照實記錄、不重算）。事前規則：BOX 最佳 top-k ex-F1 ≥ B5 → 以 BOX＋φ 為本方法；< B5 → 接受負面結果，仍以 BOX＋φ 為本方法、不再修改模型；兩者 G1 都用 BOX＋φ 的 CRC 集合（平均 > 20 條時 max_k 仍為 8、不裁切）。最多一輪（2026-12-08） |
| CC-27 | ✅ | T1 主要比較（1、2、4）一律用 top-k 集合（k 以 val_tune 的 ex-F1 在 1..10 中選）；CRC 只報實際 FNR 與平均集合大小，並作為 T3 G1 的候選集合。比較 1 的「最佳 baseline」＝val_tune 上 top-k ex-F1 最高的 baseline（B0、B1、B2、RRF、B5），鎖定時寫死名稱（eval.yaml）（2026-12-08） |
| CC-28 | ✅ | 包含損失要有約束力（第一輪包含機率 ≈ 1.000）：a) 括號配對 c ⊑ 第 k 款時，對同版本 a6/p1 的其他款 k′ 加 −log(1−P(B_c⊆B_k′))；b) 結構包含：條 ⊒ 其直接項（HAS_PART 深度 1，候選全集內的條），負例＝同章另一條：−log(1−P(B_項⊆B_另一條))，每 batch 抽 256 對；c) 體積上限 log_vmax＝條文盒子 log 體積中位數＋2（loss.log_vmax_mode／log_vmax_offset），套用於 batch 條文盒子與母法依據盒子。A1 對應：鄰近損失＋margin 負例（‖e_c−e_k′‖² ≥ m，m＝1）、結構鄰近（2026-12-08） |
| CC-29 | ✅ | B12（Claude Sonnet 5.5）不送 temperature（Sonnet 5.5 對非預設值回 400；V-08 原訂 temperature 0 無法執行），用模型預設值；thinking 以 between_tools 關閉；靠 kggse.llm_client 的快取讓重跑結果可重現。拒答（stop_reason＝refusal）計入解析失敗，不換用其他模型（不開 server-side fallbacks）。報告照實寫（2026-12-08） |
| CC-30 | ✅ | **依 val 結果、鎖定前、未碰 test**的 T3 設計修正。第一輪 val（commit 23fbce2）中 G1 的結束選項 20 案都沒被選中，G1 每案都選滿 min(\|S\|, 8) 條，三個 η、B11 的指標完全相同。診斷（`results/t3_diag_cc30.md`；第一輪沒存 trace，用 Qwen3-0.6B 替身重放）：結束選項的 LM log p 中位數 −29.4、最佳候選 −3.2（模型沒看過結束選項）；候選 PMI 範圍是 η·log q 範圍的 8.2 倍（尺度不對等）。修正：(a) 系統提示與 few-shot 答案以 `<cite>〔無其他適用條文〕</cite>` 收尾（G1、B8、B12 共用的模板 v2）；只寫結束選項＝明確答「沒有」，不算解析失敗；(b) 範圍比 8.2 > 5 → `g1.lm_norm: mean`（候選與結束選項的 LM、domain log p 都除以 token 數）；(c) `score_batch` 原本就是 1，OOM 的來源是前綴前向的全序列 logits → 改為 `logits_to_keep=1`；G1 的 trace 存進輸出。val 網格事前固定：G1 η ∈ {0.5, 1, 2, 4}、q_end 0.5；B11、B8 各 1 組；G1-fine 不跑；η 選擇規則不變（引用 F1 最高，同分取較小）。run_id 改為 `t3_r2_*`，第一輪的 run 與表（`*_round1`）保留。**事前備案**：最佳 η 的 G1「結束選項至少被選中一次」的案件 < 25% → 改用 q 門檻停止（`stop_rule: q_threshold`：最佳候選的 Platt q < q_end 就停），只用最佳 η，以 trace 在本機重放驗證（`summarize_t3.py`；重放是原路徑的前綴，與實際執行相同）。之後不再迭代（2026-12-09） |
| CC-31 | ✅ | **G1-fine 不做（V-03 修訂；使用者裁決）**：CC-30 之後 G1 平均每案不到 1 條（val η=4 為 0.85 條，6/20 案為空集合），項款層級的樣本太少，不足以評估。項款比例只在資料卡描述；`configs/final_t3/` 不含 t3_g1_fine。第一輪的 g1_fine_val（模板 v1）只保留紀錄，不報告（2026-12-09） |
| CC-32 | ✅ | **T3 test 的執行機制（5-3）**：(1) test 的 T3 輸入 `data/interim/t3/test_t3_150/` 在 /lock-final t3 **之前**由 T1 test 的輸出產生（不跑任何 T3 方法），**不含 gold**；TEST_LOCK 的 t3 階段登記兩份清單：`t3_inputs.SHA256SUMS`（Colab 讀的檔＝資料包內容，到處驗證）與 `t3_sources.SHA256SUMS`（產生它們的本機來源，只在本機驗證）。(2) guard 只驗證本階段的清單（Colab 上沒有 T1 的輸入）。(3) Colab 只寫預測與 H1／H2 判定；P／R／F1、不在 gold 引用率由 `scripts/score_t3.py` 在本機以 gold 計算（已確認對 val 的結果完全相同）。(4) 每個方法一個 test run_id（t3_g1_test…）；`--stop-after N` → paused，同一 run_id 續跑；例外 → crashed；done 之後拒絕；每案記錄 done_at（V-12）。(5) qual：Colab 沒有 gold，所以對 G1 前 60 案中有選出條文的案件都生成理由，qual_3 的 3 案由本機依 eval.yaml 規則挑選（規則不變）。(6) guard hook 改成分段保護：只鎖了 t1 時 `configs/final_t3/` 仍可寫（2026-12-09） |
| CC-33 | ✅ | **h3_40 的樣本不足規則（看 test 之前訂；鎖定前審查 B-4）**：依 val 推估，G1 的「不在 gold」引用在 150 案約 15 筆、60 案約 6 筆，可能不足 20 筆。不足 20 筆時 G1 這一側**全部取用**，並在資料卡與報告記錄實際筆數；B8 仍以 seed 20261127 抽 20 筆。不另外補抽、不改用其他方法的引用（2026-12-09） |
| CC-34 | ✅ | **T3 鎖定前審查的修正（2026-12-09）**：(B-1) parse_cases 的規則沒抓到「(使)角色詞＋姓氏開頭 3 字＋動作／部位詞」句型的全名 → 新增 `scripts/scan_t3_names.py`；在 test_t3_150 的 T3 輸入找到 2 個，連同 v1 其他切分的 4 個記入 `data/interim/cases/name_decisions_t3.csv`（y；另 3 個誤判記為 n），不放進 name_decisions.csv（v1 已凍結）；**只在 T3 輸入層遮蔽**（make_t3_inputs），v1 不改、不升版本。已送出的 val 20 案（Colab）與 B12 val 5 案（API）掃描結果為 0。(B-2) B12 開始或續跑前先預檢「剩下案件的費用上限 ≤ 剩餘預算」，不足就拒絕、不建立 run；stopped_budget 提高預算後可以續跑。(B-3) test 時拒絕 `--inputs`。(B-5) qual 的前提（G1 依固定順序完成前 60 案）在建立 run 之前檢查；以 0.6B 在 val 冒煙測試通過。(B-6) `scripts/apply_time_rule.py`：完成＝每案 done_at 含時區且 ≤ 截止時刻，且依固定順序連續；沒有時區的不算；判定檔寫入後不得更改。(B-7) `score_t3.py` 前 N 案有缺時拒絕（--allow-partial 只供診斷）；案件順序取自 T3 輸入。 |
| CC-35 | ✅ | **6-3 的三項裁決（2026-12-09，test 結果出來後、只影響描述性分析）**：(1) V-09 同期來源比較只用 train＋val（事故日 2015–2018），`scripts/same_period_sources.py` → 表 7；臺中市 n＝7（< 10，只報點估計）。(2) h3_40：rater1＝法律系同學（主），rater2＝組員（若能在 12/10 前完成）；檔名照 merge_h3.py 預設；只有 rater1 時不算 κ，報告照實寫。(3) 表 6 的災害類型分類改從資料本身的（代碼, 名稱）配對建立（每代碼取最常見名稱；同票取與標準表一致者；範圍外代碼視為無效），標準分類表只作對照，不一致的代碼列在表註（17、19、21、22）；TVD 不變（0.076） |
| CC-36 | ✅ | **h3_40 標註進行中的補充（2026-12-09；不改主要指標）**：評分者（外部法律系學生）指出部分「不在 gold」的條文是本案關鍵條文。三類判定（eval.yaml 鎖定）不變；新增選填欄 `key_omission`（判「可辯護」時，是否為原報告應列而漏列的關鍵條文；已評的列事後補填），只在表 5 與討論中描述性呈現，不進 Holm 或主要統計量。merge_h3.py 增加 `defensible_key_omission` 計數，並修正 G1 抽樣數的讀檔路徑（results/h3_sample_summary.json）。結果：G1 15 筆（誤用 4、可辯護 11〔關鍵漏列 3〕、無法判斷 0）；B8 20 筆（9、10〔0〕、1）；只有 rater1，不算 κ |

## 第二階段（W 系列；2026-12-09 23:30 使用者裁決；理由見 docs/plans/72，定案版 docs/plans/74 §0.1）

| ID | 狀態 | 定案 | 落在哪裡 |
|---|---|---|---|
| W-01 | ✅ | a 完整範圍（70 全部＋71 的 P0、P1；P2 視時間），每一項都有停損點 | 74–76 |
| W-02 | ✅ | a 第二階段評估集＝test_rest_218（test 368 − test_t3_150；T3 從未在這些案件上執行）。揭露：T1 在這 218 案上的總體結果已看過 | 74 §2.3、75 |
| W-03 | ✅ | a G1v2＝`min_k=1`＋$q_\text{end}$ 重新校準；η 維持 4 | 74 §2.2 |
| W-04 | ✅ | a $q_\text{end}$ 主規則 $t^*$（val_tune 上 T1 q「門檻以上全選」ex-F1 最佳的門檻）＋val60 網格確認；12:00 前沒跑完就用 $t^*$ | 74 §2.2、§3 |
| W-05 | ✅ | 必做：B8F、B12F、B12C、B8C、B11v2；選做：G1v2-A1q。第一階段 B11 不在 218 案重跑 | 74 §2.4 |
| W-06 | ✅ | a 第二階段主要比較 P1（G1v2 vs G1，F1）、P2（G1v2 vs B8F，不在 gold 引用率）、P3（B12C vs B12，F1 不劣性），Holm 3 項 | 74 §3.3 |
| W-07 | ✅ | a P3 不劣性邊界 −0.05 | 74 §3.3 |
| W-08 | ✅ | a 方案 A：`CLAUDE_BUDGET_USD=10`（帳本累計制；已花 2.289 → 剩約 7.71）；裁定器 κ 門檻 0.6（主欄）／0.4（附錄下限）。**補記：使用者 12/10 06:10 同意上限 15，正式裁定改為全數（原方案 B）**；eval_p2.yaml 已鎖定不改，裁定仍照登記的「固定順序、預算用完即停」執行，只是預算足夠跑完 | 74 §2.6、75 |
| W-09 | ✅ | a 第二評分者：組員盲評 h3_40；12/10 15:00 前沒交就不計 | 75 §3 |
| W-10 | ✅ | a 公平的盒子 vs 點：滾動驗證（2 fold，不碰 test）、參數量對齊（盒子 d ↔ 點 2d）、3 個種子 | 75 §2.3 |
| W-11 | ✅ | a 條件式：71 的 P0、P1 在 15:00 前完成才做結構化階層盒子；只在滾動驗證上報告 | 75 §2.3 |
| W-12 | ✅ | a 加權 CRC：滾動驗證 F2 上模擬，test 上為事後 | 75 §2.3 |
| W-13 | ✅ | a X_hard 只在滾動驗證上做，不碰 test | 75 §2.3 |
| W-14 | ✅ | a 第一階段為主結果、各節不改數字；第二階段為獨立一節「事前登記的追加研究」 | 76 |
| W-15 | ✅ | a TANET 版面，目標 10–12 頁 | 76 |
| W-16 | ✅ | **b 題目微調**（使用者 12/9 23:30 指示，研究方向不變）：「知識圖譜驅動之約束生成：結合版本化法規圖譜與幾何空間嵌入抑制法規引用幻覺之研究」（74 §0.2） | 76、CLAUDE.md |
| W-17 | ✅ | a 摘要的人工抽查分開寫 G1 與 B8（G1 15 筆中 11 可辯護、4 誤用；B8 20 筆中 9 誤用） | 76 |
| W-18 | ✅ | 第二階段結果出來後，依情境套用主結論的措辭（72 W-18） | 75 §3.5、80 |
| W-19 | ✅ 使用者確認、已執行（12/10） | **Colab 事故與重跑**：p2 鎖定（12/10 04:04）後的第一次 p2test 執行（log `p2test_1209_2023`，UTC＝12/10 04:23 起）沒有跑格 5，runs 寫在 Colab 本機磁碟；9 個 Colab run 都已 done，但執行階段閒置被回收，outputs 遺失，只剩 log（只含非 gold 摘要）。使用者確認：以**相同 run_id、相同鎖定設定（commit eaa7e8b、L4）**重新執行；新舊 log 的非 gold 摘要逐項比對，一致即視為原執行的復原，不一致照實回報、不挑選。重跑（12/10 11:56–16:50）：t3p2_g1v2_rest_p2test 先被誤按的舊 P2-4a 跑了 28 案後中斷（0→10→28），由無人值守格從第 29 案續跑完成；其餘 8 個 run 從 0 開始。結果：9 個 run 的 n_done、h1_rate、h2_rate、parse_failure_rate、avg_cited 與遺失那次**全部一致**（log 的 4 位小數；avg_seconds 只列不比）；verify_runs 0 錯誤。B12、B12C 在本機執行，不受影響。對策：81、notebook 的 P2-4 每一格開頭加 islink assert，並註明格 5 一定要跑 | results/p2/w19_log_compare.md、results/p2/verify_p2test.json、81 B-5、notebooks/colab_t3.md |
| W-20 | ✅ 使用者裁決（12/10，P15-e (a)） | **時間規則與 W-19 重跑**：eval_p2 的 time_rule（12/10 16:00 前未完成標「未執行」）不套用於 test_t3_150 的 3 個事後對照 run（t3p2_g1v2／b11v2／b8c_t150_p2test；重跑最後一案 16:10、16:33、16:50）：原執行於 16:00 前完成、輸出遺失；以相同鎖定設定重跑，非 gold 摘要逐項一致（W-19）；屬事後對照，不進 P1–P3，保留在表 8b 並於表頭註明。rest 的 8 個方法都在 16:00 前完成，不受影響。另：第二評分者（W-09）沒有在截止前交回 → 維持單一評分者（使用者 12/10 確認） | results/tables/t8b_p2_t150.md、scripts/run_p15_1.sh（--time-rule-exempt） |

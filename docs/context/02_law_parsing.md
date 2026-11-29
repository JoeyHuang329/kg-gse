# 02 法規解析與知識圖譜：PDF、表格、公式、附表、版本、對齊、別名（P1–P2）

> 第四輪：完整設計見 `docs/plans/15_第四輪_資料來源重估與法規知識圖譜建構.md` §4。本檔是實作摘要。

為什麼不用政府資料開放平臺的法規資料集：那些檔案中的表格與公式沒有結構（只是純文字），職安法規大量使用
框線表格、附表與公式，因此本研究**自行解析使用者從全國法規資料庫下載的 PDF**。

## 1. 單一版本解析（`kggse.law_pdf`，已測）
- `parse_law_pdf(path) -> LawVersion`：表頭（法規名稱、修正日期…）、章節路徑、條（含「第 12-1 條」）、刪除條文、
  項（行首數字＋2 個以上空白）／款（一、）／目（（一））、框線表格（`box_table`，支援跨列儲存格）。
- `check_version(lv)`：跳號、重複、空條文 → 寫進 `data/interim/laws/_warnings.jsonl`，**不要自動修**，交給使用者看。
- 表頭日期只用來交叉檢查 manifest；**版本日期以 manifest 為準**。兩者不一致 → 警告。
- 已知風險（遇到時加測試）：
  - 歷史版本 PDF 的條號可能是國字（`第 十二 條`）——`ART_RE` 已支援，要用真實檔案確認。
  - 條文中單獨成行的「第 X 章」誤判為章節（目前要求行首縮排且 ≤ 40 字）。
  - 框線表格內含「項」編號樣式的數字（例如表格裡的「1   」）——表格先抽出再切項，已處理。
  - 有些條文的項沒有編號（只有換行）——`segment_article` 退回單項。

## 2. 附表（`kggse.appendix`，已測於真實附表 PDF）
- `parse_appendix_pdf(path)`：PyMuPDF `find_tables()` 抽表；無文字層 → `SCANNED`（不做 OCR，列入限制與人工清單）。
- 附表節點：`<版本 ID>/appendix/<編號>`，以 `HAS_APPENDIX` 邊連到 manifest `appendix_of` 指定的條文；
  條文文字中「如附表」「依附表」的出現（`REFERS_APPENDIX` 旗標）用來檢查 manifest 有沒有漏連。
- 生成端的證據卡：附表以 markdown 表格附在條文後面（超過 1,500 字截斷並標註）。

## 3. 版本登錄與綁定（`kggse.versions`、`kggse.enactment`、`stages/build_registry`，已測）
- `VersionRegistry`：`version_at(law, date)`（行為時）、`interval`、`missing_versions(history)`、`in_scope`、`mark_not_yet_effective(as_of)`、`to_json/load`。
  `stages/build_registry` 讀版本 JSON → `data/interim/versions/registry.json`（每版：effective_from＋來源、旗標、區間、條文層級施行日 `enact`）。
- **effective_from 優先序**（`resolve_effective_from`；parse_laws 與 build_registry 共用）：
  `manifest.effective_from` > `configs/version_overrides.yaml`（人工裁決，以來源檔名為鍵；DECISIONS R4-10；manifest 唯讀且尚空時用）
  > `manifest.amended_on`（旗標 EFFECTIVE_DATE_ASSUMED）> PDF 表頭施行日期 > PDF 表頭修正（發布）日期（EFFECTIVE_DATE_ASSUMED）。
  職安法三版目前由 overrides 決定：102 年版 2013-07-03（旗標 EFFECTIVE_FROM_PROMULGATION）、108 年版 2019-06-15、114 年版 2026-07-01；`promulgated_on` 另存。
  manifest／overrides 改動後要 `parse_laws --force`（版本 ID 會變；build_registry 會比對並警告）。
- **manifest「沿革」註解列**（缺版本檢查的依據；R4-9）：
  ```
  # 沿革,<法規名>,<YYYY-MM-DD 修正>,<YYYY-MM-DD 公布>,<YYYY-MM-DD 施行>[,<備註>]
  ```
  一次修正一列、位置不拘；公布日、施行日可空（空施行日＝以修正日當施行日比對）。舊格式 `# 沿革,<法規名>,<日期;日期;…>` 也接受。
  範本：`data/interim/versions/enactment_history_template.csv`（每部法規已有的版本逐列列出＋空白列給沿革中 2014-07-03 之後的其他修正；
  職安法由 PDF 內建沿革預填；`text_enact_date_hint` 欄＝施行條推得的日期供填寫參考）。填好把 `# 沿革` 列貼進 manifest，重跑 build_registry。
  **沒有沿革的法規只報「沿革未提供」（missing_versions.md），不推論缺不缺版本。**
  範圍：施行日 ≥ 2014-07-03 的修正，加上 2014-07-03 當天仍有效的那一筆。
- 案件綁定：`version_at(law, event_date)`（行為時）。找不到 → `coverage_gaps` 報告，寫進 `PROGRESS.md` 的待辦；**不要用其他版本代替**。
- **NOT_YET_EFFECTIVE（R4-11）**：`as_of`（`configs/data.yaml`，預設 2026-11-29，不寫死在邏輯裡）。版本層級＝施行日 > as_of。
  條文層級＝`kggse.enactment.parse_enactment`：從施行條（最後幾條中含「自…施行」者）抽出個別條文施行日——
  只取「修正日 == 本版本修正日」的子句（帶修正日的子句存在但沒有本版的 → 視為沒有另定；沒有任何帶修正日的子句才用 generic 子句，且只收絕對日期）；
  「第 N 條（之 M）」「第 N 條至第 M 條」「發布後 N 年／月／日」（以子句修正日起算）；條號後接項／款／附表／編號者標 `partial`。
  抽不出或模糊的（另定施行日期、發布後 N 期間但沒有修正日基準、條號不在本版）寫進 `enactment_report.md` 的待確認節，**不猜**。
  每條存 `effective_from`；晚於 as_of 的條在圖譜節點打 NOT_YET_EFFECTIVE（partial 者另打 EFFECTIVE_PARTIAL_SCOPE）。
  施行條推得的基準日與 effective_from 不同（假設日期造成）→ 列在 enactment_report.md 第 4 節，不自動改。
- 研究限制（寫進報告）：行為時 vs 裁處時（行政罰法第 5 條從新從輕）不建模；EFFECTIVE_DATE_ASSUMED 的版本（多數）日期可能與實際施行日差幾天。

## 4. 版本對齊（`kggse.version_align`，已測）
- 相鄰版本兩兩對齊：字元 2–3 gram TF-IDF 餘弦＋同條號加分 → 匈牙利一對一 → SPLIT/MERGE 偵測 → 型別
  SAME / MODIFIED / RENUMBERED / DELETED / ADDED / SPLIT / MERGE。
- 輸出 `data/interim/alignment/<法規>__<舊>__<新>.csv`（欄位：old_key, new_key, kind, score, also, review）。
  **RENUMBERED、SPLIT、MERGE 與 score < 0.5 的列全部要人工確認**（使用者或子代理整理成清單給使用者）。
- `concept_ids(...)`：沿著版本鏈產生 concept_id，寫回 `legal_nodes.concept_id`，並建 `SAME_CONCEPT`、`NEXT_VERSION` 邊。
- 2014 改名（勞工安全衛生法 → 職業安全衛生法；勞工安全衛生設施規則 → 職業安全衛生設施規則；
  勞工安全衛生組織管理及自動檢查辦法 → 職業安全衛生管理辦法；勞工安全衛生教育訓練規則 → 職業安全衛生教育訓練規則…）：
  把「改名前最後一版」與「改名後第一版」當成相鄰版本對齊——**全部條號對照由此產生**（B8：先做全部）。
  改名清單從 manifest 的 `renamed_from` 欄與 PDF 表頭名稱建立，不要寫死。
- 驗收：對每部法規輸出對齊摘要（各型別數量）；人工確認清單長度。
- `stages/align_versions`：範圍＝`VersionRegistry.in_scope`；輸出 `alignment/<法規>__<舊>__<新>.csv`、`concepts.json`（版本→條→concept_id）、`pairs.json`、
  `alignment_summary.md`、`alignment_review.md`（給隊友：中文、新舊條文並排、勾選欄；法規依 `law_classes.yaml` 類別排序，procedure 最後；
  只列 RENUMBERED／SPLIT／MERGE／有配對且 score<0.5；DELETED／ADDED 只計數）。`align_versions` 的 SPLIT／MERGE 列另填 `also`（同一舊／新條的另一端）。
  alignment_review.md 最後一節是母法款別（職安法第 6 條第 1 項）的款層級對齊。**程式不自動修正任何對齊。**

## 5. 別名表（`aliases.json`）
- 來源順序：(1) manifest 的所有 law_name（含舊名）→ 正規名；(2) 案例語料挖掘：「…(法|規則|標準|辦法|細則)第\d+條」
  但不在表中的字串 → 候選清單給使用者判斷（簡稱／錯字／新法規）；(3) 已知簡稱（職安法、設施規則、營造標準…）。
- 旗標：ABBREV、OLD_NAME、TRUNCATED_FILENAME、TYPO_*、RENUMBER_CHECK。
- **實作（已完成）**：`kggse.aliases.build_aliases`（來源：registry 正規名、PDF 表頭名、檔名名、`law_classes.yaml` 的 `aliases`（截斷檔名）與 `old_names`（R4-8 舊名）、citations 內建表）
  → `data/interim/laws/aliases.json`（`{別名: {canonical, flags, sources}}`），由 `stages/build_registry` 產生。
  `citations.use_aliases()` 啟動時優先載入該檔（不存在或壞掉 → `BUILTIN_ALIASES` 內建表，保留作測試 fixture）並重建最長匹配的正規表示式。
- R4-8：船舶清艙解體勞工安全規則（PDF 表頭）＝船舶清艙解體職業安全規則（檔名）：同一部法規；`law_classes.yaml` 的 `old_names`；版本 JSON 的 `law_name_at_version` 保留表頭原名，旗標 OLD_NAME_AT_VERSION。`citations.py` 目前內建的 ALIASES 只是示範，
  P2 要改成從 `data/interim/laws/aliases.json` 載入（保留內建表作為測試 fixture）。
- **最長匹配優先**（避免「職業安全衛生法施行細則」被吃成「職業安全衛生法」）——已在 `_REF_RE` 實作，只要名單完整。

## 6. 法規圖譜（`kggse.kg_builder`、`stages/build_kg`，已測）
- 輸出 `data/interim/kg/legal_nodes.jsonl`（type：Law、LawVersion、Article、Paragraph、Subparagraph、Item、Concept、BasisCategory、Term、NumericConstraint、
  Formula、Variable、Appendix、AppendixRow、Exception、Table）、`legal_edges.jsonl`、`legal_unresolved.jsonl`、`kg_stats.md`。
- 邊：HAS_PART、NEXT_VERSION（版本→版本；條→條，只連 SAME／MODIFIED／RENUMBERED）、SAME_CONCEPT（條→Concept）、DELEGATED_BY、REFERS_TO、CITES_APPENDIX、
  DEFINES、USES_TERM、USES_TERM_CANDIDATE、HAS_THRESHOLD、HAS_FORMULA、VARIABLE_OF、LOOKUP_IN、HAS_EXCEPTION、HAS_TABLE。
  **不建** BASIS_CATEGORY、CO_CITED、BASIS_OF（只能用 train 統計，P5 之後；洩漏測試會檢查）。
- 約定：
  - **BasisCategory**（職安法第 6 條第 1 項各款）與條文切分的「款」是同一個 ID（`<版本 ID>/a6/p1/s<k>`）：只輸出一個節點（type=BasisCategory、level=subparagraph）；
    款次與文字取自 PDF（`kggse.basis_category`；`basis_category_at(event_date)` 回傳當時有效的款別清單；早於最早版本回傳 []）。
  - **REFERS_TO**：src＝條（`src_paragraph` 記項）；dst＝目標條或項（`dst_article`）。internal／relative 解析到同版本；external 解析到目標法規「來源版本 effective_from 當時有效」的版本。
    **邊屬性**：`via`＝建邊機制（direct 明寫條號／carried 承接前綴或承接條號的裸項款／RANGE 範圍展開／relative 前條前項本條）；`prefix`＝字面前綴（本法、本規則、前項…）；
    同一對（src,dst）由多種機制產生時合成一條邊（`via` 記第一個、`vias` 記全部）。
    「本法第 X 條及第 Y 條」的第二個條號沿用前一個的法規（`carried`）。
    **範圍**（複核修正）：「第 X 條至第 Y 條」「第 X 條至前條」依該版本條序展開為範圍內實際存在的所有條（含「之一」條、已刪除條［`target_deleted`］），`via=RANGE`；
    「第 P 項至第 Q 項」「第 K 款至第 L 款」同理；超過 `kg.range_max_articles`（預設 60）→ 只連兩端點並記 RANGE_TOO_LONG。
    **承接的裸項／款**：「第 X 條第 P 項及第 Q 項」「第 P 項第 K 款及第 L 款」的第二個項／款沿用前一個條號（只在以「及、或、與、暨、、」連接、中間沒有別的條號時）；
    結構不存在 → DETAIL_NOT_FOUND（不連）。**細項**：「第 X 條第 P 項第 K 款」「前項第二款」「前條第一項」「本條第二項」解析到最細的存在節點；
    明寫（非承接）的細項不存在時停在存在的最細節點並標 `kuan_missing`／`paragraph_missing`。條只有款沒有項且有多項時不猜是哪一項。解析不到 → `legal_unresolved.jsonl`（原因碼：EXTERNAL_LAW_NOT_IN_CORPUS、NO_TARGET_VERSION_AT_DATE、
    TARGET_ARTICLE_MISSING、NO_PREVIOUS_PARAGRAPH、NO_PREVIOUS_ARTICLE、NO_DELEGATION_SENTENCE），**不連邊**。
  - **DELEGATED_BY**：子法第 1 條含「…訂定」的句子中、指向（母）法的 external 參照 → 母法對應版本的條。
  - **用詞（R4-13）**：Term 屬於定義它的那一版；USES_TERM 只在同版本；跨法規同詞只建 USES_TERM_CANDIDATE（不進 `text_with_context`）；本版沒有定義條、別版有 → 不跨版本，LawVersion 打 DEFINITIONS_IN_OTHER_VERSION_ONLY。
  - **附表**：附表檔無版本 → 綁最新版本（R4-3）；舊版本引用時 CITES_APPENDIX／LOOKUP_IN 邊標 APPENDIX_VERSION_ASSUMED；條文引用但沒有檔 → 建 Appendix 節點標 APPENDIX_FILE_MISSING（R4-12，不補下載）。
    list／threshold 類附表的資料列 → AppendixRow（threshold 以欄名中的單位 ppm、mg/m3 等取數值，best-effort）。
  - **校正（R4-14）**：`configs/text_corrections.yaml`（版本 ID 可用萬用字元、條 key、原字串→校正字串、理由）；節點 `text`＝PDF 原文，`text_norm`＝校正版（含項／款／目與表格），有差異才打 SOURCE_CORRECTED；`kggse.text_corrections`，build_kg 套用、可重建。
  - **NOT_YET_EFFECTIVE（R4-11）**：Article 節點存 `effective_from`（條文層級施行日）與來源；未到者打旗標（見 §3）。
  - **text_with_context**（上限 `configs/data.yaml` 的 `kg.context_max_chars`）：法規名｜章節｜第 N 條：條文（校正版、表格以〔表格〕代替）＋【用詞定義】（同版本）＋【表格】欄名／列數／前幾列；超過上限打 CONTEXT_TRUNCATED。
  - 公式：只對「有偵測到算式行」的條建 Formula；**變數歸屬在「式」層級**（每個 Formula 只收自己算式字串中出現的符號，說明取自它之後最近的「式中…」區塊；同符號說明不同 → 變數節點 `…/var:A#2`；折行說明併入續行）；排版不可信（LAYOUT_NOTICE／框線字元畫的根號分數）打 LAYOUT_UNRELIABLE。
- 驗收：每類邊的數量與 unresolved（kg_stats.md）；抽查清單 `spot_refers_to_20.md`、`spot_defines_20.md`、`spot_formula_5.md`（`stages/spot_checks`，種子 20261129）人工勾選後，正確率寫進資料卡。

## 7. 第四輪：圖譜細節節點（`kggse.law_kg`，已測，並在真實的升降機標準上實測）
| 函式 | 產生 | 邊 |
|---|---|---|
| `extract_numbers` | NumericConstraint（量綱、SI 值、比較詞；國字與阿拉伯數字一致） | HAS_THRESHOLD |
| `extract_definitions` | Term（「用詞定義如下：一、X：指…」） | DEFINES；其他條文出現該詞 → USES_TERM |
| `extract_formulas` | Formula＋Variable；三行分數（分子／─／分母）合併並標 STACKED_FRACTION；「式中…如附表」→ lookups | HAS_FORMULA、VARIABLE_OF、LOOKUP_IN |
| `extract_refs` | internal（第 N 條第 M 項）／external（前面是法規名稱）／relative（前條、前項）／appendix | REFERS_TO、CITES_APPENDIX |
| `extract_exceptions` | 但書條件 | HAS_EXCEPTION |
- `text_with_context` 加入「所用用詞的定義」與表格摘要（用詞展開）；句向量用這個欄位。
- 附表：`appendix.classify_appendix(title, first_text)` → lookup / threshold / list / classification / curriculum / form / figure / other；
  form、curriculum、figure 不進證據卡；list、threshold 抽成列節點（物質名稱、CAS、數值）；標題只有編號者用內文分類。
- 法規分類：`configs/law_classes.yaml`（parent / obligation / structure / management / procedure；⚠ 草稿）。procedure 不進候選全集。
- 母法款別：從事故日有效的職安法版本抽出第 6 條第 1 項各款，建 BasisCategory 節點；**款次與文字以 PDF 為準，不用記憶**。
- 事件期間：只處理 2014-07-03 之後的事故 → 改名前的法規不在範圍；§4 的 2014 改名對齊降為「報告中仍出現舊名時才處理」。
- 公式變數說明（`extract_formulas`）：說明以「：」結尾者（「Ｆ：取下列之任一較小值者：」），後面的 1. 2. 子項與其折行續行併入（遇到下一個變數定義或項號停止）；
  算式行尾端的「，式中…」不算算式；三行分數合併後，原始半行不再重複輸出。
- 參照（`extract_refs`）：每筆帶 `raw`（匹配到的字串）與 `at`（位置）；「…第 X 條及第 Y 條」承接前一個條號參照的法規前綴（`carried`）。
  已知限制：只有項、沒有條的接續（「第十八條第二項及第三項」的第三項）不另建參照。


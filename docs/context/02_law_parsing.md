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

## 3. 版本登錄與綁定（`kggse.versions`，已測）
- 由 manifest 建 `VersionRegistry`；`effective_from` 優先用「施行日」，否則用修正日並打 `EFFECTIVE_DATE_ASSUMED`。
- 案件綁定：`version_at(law, event_date)`（行為時）。找不到 → `coverage_gaps` 報告「缺哪部法規哪段期間的版本」，
  寫進 `PROGRESS.md` 的待辦，請使用者補下載；**不要用其他版本代替**。
- 研究限制（寫進報告）：行為時 vs 裁處時（行政罰法第 5 條從新從輕）不建模；個別條文另定施行日只在 manifest 有填時處理。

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

## 5. 別名表（`aliases.json`）
- 來源順序：(1) manifest 的所有 law_name（含舊名）→ 正規名；(2) 案例語料挖掘：「…(法|規則|標準|辦法|細則)第\d+條」
  但不在表中的字串 → 候選清單給使用者判斷（簡稱／錯字／新法規）；(3) 已知簡稱（職安法、設施規則、營造標準…）。
- 旗標：ABBREV、OLD_NAME、TYPO_*、RENUMBER_CHECK。`citations.py` 目前內建的 ALIASES 只是示範，
  P2 要改成從 `data/interim/laws/aliases.json` 載入（保留內建表作為測試 fixture）。
- **最長匹配優先**（避免「職業安全衛生法施行細則」被吃成「職業安全衛生法」）——已在 `_REF_RE` 實作，只要名單完整。

## 6. 法規圖譜
- 節點：法規版本、條、項、款、目、附表（見 01）。邊：HAS_PART、DELEGATED_BY（子法第 1 條「依…第 X 條…訂定」）、
  REFERS_TO（條文中的「第 X 條」「前項」）、NEXT_VERSION、SAME_CONCEPT、HAS_APPENDIX；
  CO_CITED、BASIS_OF 只能用 train 統計（洩漏測試會檢查）。
- 驗收：每類邊的數量；隨機 20 條 DELEGATED_BY／REFERS_TO 人工抽查正確率寫進資料卡。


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

# PROGRESS（每個工作階段結束前由 Claude 更新；/handoff 會自動整理）

## 現在
- 階段：最低限度衝刺（MVS，TASKS.md M1–M7）。M1 ✅、M2 ✅（R1/R2 產物沿用；check_progress --deep 2026-12-07）；下一個：M3
- 資料版本：無（data/interim/{laws,appendix,versions,alignment,kg} 可重建）
- 最後一次全綠測試：2026-12-07，220 passed（P3 3-1 後）
- API 花費累計：USD 0.00（上限見 .env 的 CLAUDE_BUDGET_USD）
- 2026-12-07：新 zip 曾把 src/tests/configs/PROGRESS 覆蓋成舊版 → 已還原 HEAD；DECISIONS 合併（HEAD 的 R4-* ＋ zip 的 MVS-*）

## 下一步（下一個工作階段第一件事）
0. **P0 批次二之二**：citations（只從對策＋原因分析抽）、labels 四層＋concept_id、引用核對、去重（CC-3）、切分、check_progress M3 項目。3-1 已完成（cases_raw.jsonl 1,402 案）。
   你的人工：`data/interim/cases/sample10.csv`（10 案對照）。
1. `/phase M3`：FORMAT_A 彙編 15 檔（osha/ 103–107 年，inventory 估約 1,287 案；事故日 ≥ 2014-07-03 後會再少一些）。
   注意：FORMAT_A 只到 107 年，時間切分的 test 會落在 106–107 年；108/109 為 FORMAT_B（各約 30 案）、pacs/ 10 檔 115 年單案（格式 UNKNOWN）。
2. （選）臺中市單案報告補近年案件（docs/plans/60 §2.1）。
3. 公開重現用 manifest：12/11 繳交後再整理；自動填草稿在 `data/interim/laws/manifest_laws_autofill.csv`（321 列；職安法 3 版無表頭日期→由 configs/version_overrides.yaml 決定，R4-10）。
4. （MVS 下非必要）spot_refers_to_20 等抽查勾選；M2 驗收「REFERS_TO 抽 10 條」可直接取 spot_refers_to_20 的前 10 條。

## 待使用者確認（MVS 下可延後，不擋 M3）
- **text_with_context 的正規化**：完整 NFKC 會把全形標點（｜：，；）改半形，tests/test_build_kg.py 兩個測試失敗（期望值未改）。
  目前改用 norm_compat（只轉相容字元，現有法規 JSON 中為 0 個 → 輸出不變）。建議：KG 欄位不動，M4 的 BM25／句向量輸入端再一律 norm_text（案件與條文同一正規化）。
- **NO_EVENT_DATE 182 案**（排除，62 §1）：敘述完全沒有日期 137、遮蔽日期（○年○月○日）27（其中 2014-07/08 可知年月 3 案）、只有月日 7、敘述空 6、只有死亡日期 4、其他 1。
  明細 `data/interim/cases/no_event_date.csv`。是否改用「檔案年度」或「年月」近似？（目前：不近似、排除）
- osha-103-002-143：敘述只寫「延至 103年10月25日死亡」，事故日未知（可能在 2014-07-03 前後）→ 目前排除。
- 「本法」歸屬：代行檢查機構管理規則第 1 條同時點名職安法與勞動檢查法（暫取職安法，FIRST_NAMED_AMBIGUOUS）；另 20 部子法以「第 1 條唯一點名之法律＝本法」（ONLY_NAMED）是否認可？
- 68 個版本的施行條日期（多為「自 103/7/3 施行」、2014-12 修正→2015-01-01）與目前假設的 effective_from（表頭修正日）不同：是否改用施行條日期，或等沿革填完？（enactment_report.md §4）
- 條文部分尚未生效（36 條中 17 條只有某項／款／附表列未生效）：目前整條標 NOT_YET_EFFECTIVE＋EFFECTIVE_PARTIAL_SCOPE；要不要細到項／附表列？
- 施行條模糊 4 處（enactment_report.md §3）。
- 母法款別只建職安法第 6 條第 1 項（14 款）；第 2 項 4 款要不要也建？三版款次視為等價（只有第 11 款加「風災」）是否同意？
- 「前條」遇到「之一」條（教育訓練規則 a19「前條第一項第二款至第四款」字面指 a18-1、文義似指 a18）：照字面或前一個整數條？
- 只寫「第八條第二款」而該條有多項時：停在條層級；是否接受「唯一有款的那一項」推定？
- 舊名「勞工安全衛生法」的引用 2 筆未自動連（OLD_NAME_RENUMBER_CHECK）。

## 已知問題／技術債
- check_progress 的 M3「引用解析人工核對（50 筆）」目前誤配到 alignment/alignment_review.md（樣式太寬）；M3 產生 review50.csv 時再收窄樣式。
- 歷史法規「所有條文」版面（COLUMNS，72 檔）內文無項號：項切分用行寬啟發式（旗標 PARA_SPLIT_HEURISTIC），交叉檢查一致率 99.8%（3977 條），項末行剛好滿行時會漏切（約 5%，見 format_notes.md §7）。
- SCANNED 附表 33 個（機械設備器具安全標準 20、異常氣壓 11 等），未 OCR；other 仍 21 個（多為掃描檔）。
- 17 條有 PDF「因條文排版無法完整呈現內容」提示（LAYOUT_NOTICE），公式／表格需人工對照。
- 附表無版本，一律綁最新版：舊事故的附表內容可能不正確（限制）。
- REFERS_TO 範圍上限 kg.range_max_articles=60：管理辦法 a81–a83「第十三條至第七十七條」15 筆只連兩端點（RANGE_TOO_LONG）。
- 公式 28 個 LAYOUT_UNRELIABLE（框線字元畫的根號／分數），不進抽查，需人工對照。
- ML 測試需要 tokenizers、transformers（已裝在 .venv，pyproject 的 dev extra 未含）。

## 要在 Colab 執行的指令
- （空）

## 工作階段紀錄（新的寫在最上面）
### P3 3-1 2026-12-07 深夜｜正規化接線、FORMAT_A 變體、parse_cases
- 接線：cases（pdf_text＝norm_text 後的逐頁文字；detect_format／split_cases 內部也 norm_text）、citations.normalize、citation_verify（ArticleMatcher 索引與查詢）、
  version_align._clean、linking（link 的句子、build_meta 的數值）、parse_laws.load_versions（norm_compat_obj：只轉相容字元、長度不變）、kg_builder text_with_context（norm_compat）。
- textnorm 新增 norm_compat／norm_compat_obj；scripts/count_compat_chars.py → data/interim/compat_chars.json（法規 JSON 0 個；報告 compat_ideo 58 種 473 次；部首補充候選 0）。
- cases.py：FORMAT_A 標題變體（行業分類／種類／別、疊字「行業行業…」、災害發生經過／災害經過／事故發生經過、原因分析、防災／預防對策、相片；、.，與空白）；
  first_event_date 跳過「延至／送醫後／於…死亡」日期（同子句有事故動詞仍算）、「(下同)」、漏「日」接逗號；Case 加 publisher、period、deaths、accident_type、agent；
  單案 PDF 頁首頁尾刪除（≥3 頁、頁緣 2 行；彙編不做：實測會刪掉跨頁重複的括號引用）；案名略過文號行「(104)1040001548」。
- scripts/parse_cases.py → data/interim/cases/{cases_raw.jsonl, cases_excluded.jsonl, files.csv, unknown_formats.md, sample10.csv, parse_report.md}。
- 結果：PDF 185（A 182、B 2、無條號 1、UNKNOWN 0）；切出 1,698 案；收錄 1,402（osha 1,248 全 le2018；taichung le2018 28／ge2019 126）；
  NO_EVENT_DATE 182、BEFORE_WINDOW 114、DATE_MISMATCH 0（收錄中）。舊規則漏掉的「行業種類」案件約 200 件已收回。
- 觀察：taichung 107_鏟土機未設置堅固頂蓬 與 osha 107 非營造業 有同一案（文字相同）→ 跨來源去重在下一步處理。
- 測試：220 passed（新增 36 個 cases 測試）。
### M3-P0 批次一 2026-12-07 深夜｜63 §7
- 完成：`src/kggse/textnorm.py`（norm_text、count_compat、compat_chars、load_fold、use_fold；內建折疊只收 5 個非簡化部首補充字，其餘待 compat_chars.json）；
  `.claude/hooks/guard.py`（test 開頭的 split 一律攔：test_t3_150／test_t3_60／`=`／引號／yaml 寫法；鎖定後保護 configs/final/ 與 configs/final_t3/）；
  `stages/common.py`（is_test_split、require_test_lock 改用 startswith("test")、open_run 寫 n_cases／config_path／config_sha256）；
  `.gitignore`（results/human_eval/、results/**/*_cases_*.md、results/**/examples_*.md）；check_progress 的 test run 判定改 startswith("test")。
- 測試：新增 tests/test_textnorm.py、tests/test_guard.py（55 個）；全部 184 passed。
- check_progress：M1✅ M2✅ M3🟡（其餘 ⬜）；manifest_laws 的 ❌ 為既有狀態（manifest 由使用者維護，非本批次）。
- data.yaml 舊鍵 split_rule.test_t3_n：程式中沒有任何讀取點（只有文件提到），不需改程式。
- 函式名稱與 63 一致（require_test_lock、open_run、norm_text、count_compat）；textnorm 呼叫點（cases.pdf_text、citations.normalize、version_align._clean 等）屬批次二。
### M1 2026-12-07 晚｜MVS 起步
- 完成：還原被 zip 覆蓋的 src/tests/configs/PROGRESS/README/docs/context 01、02 至 HEAD；DECISIONS 合併；刪根目錄舊版 check_progress.py；
  `data/interim/laws/manifest_laws_autofill.csv`（amended_on＝表頭日期、effective_from 空、EFFECTIVE_DATE_ASSUMED）。
- 驗收：129 passed；check_progress --deep：M1 ✅ M2 ✅，身分證格式字串 ✅；133 版本 JSON 存在。5 條人工對照略過（R1 的 10 條對照已於 2026-11-29 認可）。
- 報告：FORMAT_A 15 檔（osha/ 103–107 年，n_cases_guess 合計約 1,287）→ M3 可進行。
### R2 2026-11-29｜P2
- 完成：VersionRegistry（manifest > configs/version_overrides.yaml > 表頭施行日 > 修正日；NOT_YET_EFFECTIVE 條文 36）；71 組相鄰版本對齊（concept 2951；人工確認 197 列）；legal_nodes 44,415／legal_edges 80,692；母法款別 3 版×14 款（逐字對過 PDF）；aliases.json 74 筆（citations.py 改載入）；text_corrections（R4-14）。
- 複核後追加修正：參照範圍展開、承接裸項款、相對參照細到款、公式變數歸屬到式層級。
- 驗收：129 passed；REFERS_TO 解析率 98.8%；抽查初判（Claude，非人工）REFERS_TO 20/20、DEFINES 20/20、公式 5/5 → 待使用者勾選。
- 決定：DECISIONS R4-8～R4-14。
- commit：e1e1622（R2 主體）＋本次修正
### R1 2026-11-29｜P0＋P1
- 完成：環境（補裝 tokenizers/transformers）；inventory（problems 43、frame 2521 筆）；`stages/parse_laws.py`、`stages/law_parse_report.py`；133 版本 JSON（61 部、8,390 條、刪除 225、未解釋跳號 0）、188 附表 JSON＋`appendix_types.csv`（by_content 23、SCANNED 33）。
- 修正：law_pdf 新增 COLUMNS／SINGLE 版面（原只能解析 58/133）；box_table 格網解析（錯位 53→0）；segment 目續行；law_kg 比較詞（大於／小於…）、「本法」參照歸屬（parent_law）；COLUMNS 項切分。
- 驗收：82 passed；10 條人工對照 → 待使用者。
- 產物：data/interim/laws/{parse_report.md, spot_check_10.md, format_notes.md, manifest_fixes.md}。
- commit：無（非 git repo）
<!-- 範本：
### S? 2026-11-?? 下午｜P?
- 完成：
- 驗收：
- 產物：
- 決定（含理由）：
- 卡住：
- commit：
-->

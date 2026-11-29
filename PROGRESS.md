# PROGRESS（每個工作階段結束前由 Claude 更新；/handoff 會自動整理）

## 現在
- 階段：R2（P2）完成，待人工抽查與隊友確認對齊；R1 的 10 條對照已由使用者認可（2026-11-29）
- 資料版本：無（data/interim/{laws,appendix,versions,alignment,kg} 可重建）
- 最後一次全綠測試：2026-11-29，129 passed
- API 花費累計：USD 0.00（上限見 .env 的 CLAUDE_BUDGET_USD）

## 下一步（下一個工作階段第一件事）
1. 使用者勾選 `data/interim/kg/spot_refers_to_20.md`、`spot_defines_20.md`、`spot_formula_5.md`（另 `spot_refers_new_12.md` 選看）→ 正確率寫進資料卡。
2. 隊友確認 `data/interim/alignment/alignment_review.md`（197 列＋款別一節）→ 交回後修正對齊、重跑 build_kg。
3. 使用者／隊友填 `data/interim/versions/enactment_history_template.csv`（沿革）與 manifest → 重跑：parse_laws --force → build_registry → align_versions → build_kg → spot_checks。
4. 進入 R3（P3：案件切分、引用解析）。
- 「本法」歸屬：代行檢查機構管理規則第 1 條同時點名職安法與勞動檢查法（暫取職安法，FIRST_NAMED_AMBIGUOUS）；另 20 部子法以「第 1 條唯一點名之法律＝本法」（ONLY_NAMED）是否認可？
- 68 個版本的施行條日期（多為「自 103/7/3 施行」、2014-12 修正→2015-01-01）與目前假設的 effective_from（表頭修正日）不同：是否改用施行條日期，或等沿革填完？（enactment_report.md §4）
- 條文部分尚未生效（36 條中 17 條只有某項／款／附表列未生效）：目前整條標 NOT_YET_EFFECTIVE＋EFFECTIVE_PARTIAL_SCOPE；要不要細到項／附表列？
- 施行條模糊 4 處（enactment_report.md §3）。
- 母法款別只建職安法第 6 條第 1 項（14 款）；第 2 項 4 款要不要也建？三版款次視為等價（只有第 11 款加「風災」）是否同意？
- 「前條」遇到「之一」條（教育訓練規則 a19「前條第一項第二款至第四款」字面指 a18-1、文義似指 a18）：照字面或前一個整數條？
- 只寫「第八條第二款」而該條有多項時：停在條層級；是否接受「唯一有款的那一項」推定？
- 舊名「勞工安全衛生法」的引用 2 筆未自動連（OLD_NAME_RENUMBER_CHECK）。

## 已知問題／技術債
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

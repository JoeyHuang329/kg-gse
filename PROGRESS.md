# PROGRESS（每個工作階段結束前由 Claude 更新；/handoff 會自動整理）

## 現在
- 階段：R1（P0＋P1）進行中：解析完成，待使用者人工對照 10 條
- 資料版本：無（data/interim/laws、data/interim/appendix 可重建）
- 最後一次全綠測試：2026-11-29，82 passed
- API 花費累計：USD 0.00（上限見 .env 的 CLAUDE_BUDGET_USD）

## 下一步（下一個工作階段第一件事）
1. 使用者對照 `data/interim/laws/spot_check_10.md` 與原 PDF；有錯就修 → `python -m kggse.stages.parse_laws --config configs/data.yaml --force --workers 4`。
2. 使用者補 `data/raw/laws/manifest_laws.csv`（目前沒有資料列；effective_from 暫用 PDF 表頭日期 → 版本 ID 暫定）與 manifest_os_docs（36 檔未登錄），然後 --force 重跑。
3. 進入 R2（P2：版本對齊、別名、法規圖譜）。

## 待使用者確認
- 船舶清艙解體「職業安全規則」（檔名）↔ PDF 表頭「勞工安全規則」：改名？條號是否等價？（暫以檔名為正規名，未做對照）
- 職安法 102 年版表頭無施行日（行政院定）：effective_from 是否填 2014-07-03？108 年版 2019-06-15、114 年版 2026-07-01 取自表頭，請確認。
- 10 個版本表頭註記「部分或全部條文尚未生效」：條文層級施行日未處理，是否納入？
- 「本法」歸屬：代行檢查機構管理規則第 1 條同時點名職安法與勞動檢查法（暫取職安法，FIRST_NAMED_AMBIGUOUS）；另 20 部子法以「第 1 條唯一點名之法律＝本法」（ONLY_NAMED）是否認可？
- 條文引用但缺附表檔（表單類約 48 個，如危險性機械及設備安全檢查規則）：是否補下載？附表一律綁最新版是否接受？
- 機械類產品型式驗證實施及監督管理辦法_103年.pdf 是否為發布版？

## 已知問題／技術債
- 歷史法規「所有條文」版面（COLUMNS，72 檔）內文無項號：項切分用行寬啟發式（旗標 PARA_SPLIT_HEURISTIC），交叉檢查一致率 99.8%（3977 條），項末行剛好滿行時會漏切（約 5%，見 format_notes.md §7）。
- SCANNED 附表 33 個（機械設備器具安全標準 20、異常氣壓 11 等），未 OCR；other 仍 21 個（多為掃描檔）。
- 17 條有 PDF「因條文排版無法完整呈現內容」提示（LAYOUT_NOTICE），公式／表格需人工對照。
- 附表無版本，一律綁最新版：舊事故的附表內容可能不正確（限制）。
- 本資料夾不是 git repo，使用者指示不 git init → 無法依規定 commit。
- ML 測試需要 tokenizers、transformers（已裝在 .venv，pyproject 的 dev extra 未含）。

## 要在 Colab 執行的指令
- （空）

## 工作階段紀錄（新的寫在最上面）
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

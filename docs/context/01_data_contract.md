# 01 資料契約：目錄、命名、manifest、ID、產物格式

## 目錄（第四輪）
```
data/
├─ raw/                         # 使用者手動下載，唯讀（hook 與 permissions 都會擋）
│  ├─ laws/                     # 法規全文各版本＋附表（使用者的命名，見下）
│  │  └─ manifest_laws.csv
│  └─ os_docs/
│     ├─ manifest_os_docs.csv
│     ├─ frame_pacs/            # 重大職業災害公開網 JSON（事故母體；無敘述、無條文）
│     ├─ penalties/<來源>/       # 處分紀錄（違反法規法條＋違反法規內容）
│     └─ reports/<publisher>/   # 勞檢案例報告 PDF（發生經過＋條號；主任務 gold）
├─ interim/                     # 可由程式重建；不進 git
│  ├─ inventory/  laws/  appendix/  alignment/  kg/（law_kg 抽取結果）
│  ├─ frame/（pacs 正規化）  penalties/（正規化）  joins/（frame×penalty×report）
│  ├─ cases/  citations/  links/（ContentLinker 結果）  llm_cache/
└─ processed/v<N>/              # 凍結版本（DATA_CARD.md、SHA256SUMS）
```

## 命名規範（inventory 檢查；以使用者現有命名為準）
- 法規全文：`<法規名稱>_<民國年>年修正.pdf`（例：`職業安全衛生設施規則_113年修正.pdf`）；完整日期在 manifest。
  也接受 `<法規名稱>__YYYY-MM-DD.pdf`。同法同年兩次修正 → 使用者另取名並在 manifest 說明。
- 附表：`<法規名稱>_附表<編號與標題>.PDF`（副檔名大小寫不拘；**沒有版本年份 → 預設屬於最新版本**，旗標 APPENDIX_VERSION_ASSUMED）。
- 檔名中的法規名稱可能被截斷：以 PDF 表頭「法規名稱」與 `configs/law_classes.yaml` 的 aliases 為準。
- 公開網：`A17000000J-030238-<代碼>_重大職業災害公開網<民國年>年.json`（不改名）。
- 報告：`reports/<publisher>/<publisher>__<民國年>__<短標題>.pdf`；處分：`penalties/<來源>/<任意名>.csv|json|xlsx`。

## manifest 欄位（UTF-8 CSV；`#` 開頭的列是註解）
`manifest_laws.csv`
| 欄位 | 說明 |
|---|---|
| file | 檔名（相對 laws/） |
| law_name | 法規正式名稱（該版本當時的名稱；舊名就寫舊名） |
| doc_type | `law_text` 或 `appendix` |
| amended_on | 修正／公布／發布日（YYYY-MM-DD） |
| effective_from | 施行日（與 amended_on 不同時才填；空白＝同 amended_on，程式打 EFFECTIVE_DATE_ASSUMED） |
| appendix_of | 附表所屬條號，如 `a8;a12`（doc_type=appendix 時） |
| renamed_from | 若此版本改了名稱，填舊名（例：職業安全衛生法 2013 修正版填「勞工安全衛生法」） |
| source_url | 下載頁面網址（公開重現用） |
| downloaded_on | 下載日 |
| sha256 | 選填；填了 inventory 會比對 |
| notes | 自由備註 |

`manifest_os_docs.csv`：file（相對 os_docs 的路徑）, publisher, doc_kind（`frame`/`penalty`/`compilation`/`single`）, year_roc, title, source_url, downloaded_on, sha256, notes（處分紀錄寫查詢條件）

`manifest_laws.csv` 另可有註解列 `# 沿革,<法規名>,<YYYY-MM-DD 修正>,<YYYY-MM-DD 公布>,<YYYY-MM-DD 施行>[,<備註>]`（一次修正一列；舊格式 `# 沿革,<法規>,<日期;日期>` 也接受）：build_registry 據此檢查缺版本（見 02 §3）；人工裁決的日期放 `configs/version_overrides.yaml`。附表另有 `appendix_kind` 欄（inventory 自動建議）。

## ID
- 版本 ID：`<正規法規名>@<effective_from>`；正規法規名＝**現行名稱**（舊名經 aliases 對到現行名），例如
  `職業安全衛生法@<2014 年改名前某版的施行日>` 代表「當時名為勞工安全衛生法」的版本（`law_name_at_version` 另存）。
- 條文 ID：`<版本 ID>/a<條>[-<之>]`；細粒度：`…/p<項>/s<款>/i<目>`。
- concept_id：`<正規法規名>#c<n>`（版本對齊後，同一義務跨版本共用；用於訓練與跨年份統計）。
- 案件 ID：`<publisher>-<民國年>-<檔案序>-<案序>`，例如 `osha-107-03-042`。不要用雜湊。

## 主要產物格式
`legal_nodes.jsonl`（一列一節點；level ∈ law_version / article / paragraph / subparagraph / item / appendix_table）
```json
{"node_id": "營造安全衛生設施標準@<施行日>/a19", "level": "article", "law": "營造安全衛生設施標準",
 "version": "營造安全衛生設施標準@<施行日>", "valid_from": "<施行日>", "valid_to": null,
 "article": 19, "article_sub": null, "concept_id": "營造安全衛生設施標準#c23", "chapter": "第二章 …",
 "text": "…", "text_with_context": "營造安全衛生設施標準 第二章… 第19條：…",
 "tables": [{"markdown": "…"}], "flags": ["HAS_BOX_TABLE"], "source_sha256": "…"}
```
`legal_edges.jsonl`：`{"src","dst","rel"}`，rel ∈ HAS_PART, DELEGATED_BY, REFERS_TO, NEXT_VERSION, SAME_CONCEPT, HAS_APPENDIX, CO_CITED(train only), BASIS_OF(train only)

`cases_v<N>.jsonl`（一列一案）
```json
{"case_id": "osha-107-03-042", "publisher": "osha", "fmt": "A", "year_roc": 107, "event_date": "2018-03-12",
 "title": "…", "codes": {"industry": "4100", "accident_type": "01", "medium": "411"},
 "x_main": "…（案名＋代碼文字＋發生經過＋原因分析，已移除括號引用與條號）…", "x_hard": "…（只有發生經過）…",
 "countermeasures_raw": "…（不給模型看）…",
 "labels": {"SPECIFIC": ["營造安全衛生設施標準@<施行日>/a19"], "SPECIFIC_fine": ["…/a19/p1"],
            "BASIS": ["職業安全衛生法@<施行日>/a6/p1"], "MANAGEMENT": ["…"], "OUT_OF_SCOPE": ["…"],
            "SILVER": []},
 "label_quality": {"verify": {"…/a19": "CONSISTENT"}, "unresolved": 0},
 "flags": ["OLD_NAME"], "dup_group": "g0193", "split": "train"}
```
`splits_v<N>.json`：`{"rule": "…", "train": [...], "val_tune": [...], "calib": [...], "test": [...], "test_t3": [...]}`

`candidates_<split>.jsonl`：`{"case_id","alpha","lambda_hat","feasible","cands":[{"pid","cite_str","q","rank","in_set","children":[{"pid","cite_str","q"}]}]}`

`runs/<run_id>/predictions.jsonl` 與 `meta.json`：見 `06_eval.md`。


## 第四輪新增的產物
`frame.jsonl`（`pacs.FrameCase`；可公開版用 `to_public_row`，不含事業單位名稱、統編、業主、地址）
```json
{"frame_id": "pacs-2026-4", "event_date": "2026-07-07", "agency": "臺北市勞動檢查處", "industry_code": "F",
 "industry_major": "營造業", "industry_minor": "其他土木工程業", "accident_type": "墜落、滾落", "n_victims": 1,
 "project": "…外觀整體升級更新工程", "site": "第7層施工架開口", "flags": ["…"]}
```
`penalties.jsonl`（各來源轉換後的統一形狀；一事故多列）
```json
{"pen_id": "oshaq-000123", "source": "osha_violation_query", "county": "高雄市", "announce_date": "2026-11-16",
 "decision_date": "2026-10-28", "doc_no": "…", "org_name": "…(負責人)", "violated": "職業安全衛生法第6條第1項第5款",
 "content": "對於碼頭從事鐵管裝卸作業，未依其作業之危害性質，使勞工戴用安全帽。", "fine": 50000, "place": "…"}
```
`joins.jsonl`：`{"frame_id", "status": "MATCHED|AMBIGUOUS|UNMATCHED|MASKED_NO_NAME", "penalty_ids": [...], "report_case_id": null|"…", "score"}`
`links.jsonl`（ContentLinker）：`{"src": "pen:…|case:…#cm3", "text": "…", "vid_set": [...], "status": "LINKED|AMBIGUOUS|NONE",
 "best": "<條文 ID>", "score", "margin", "name_consistent", "ranked": [...], "llm_adjudication": null|{...}, "human": null|"OK|NO|?"}`
cases 的 `labels` 新增 `BASIS_KUAN`（職安法 §6 I 款別 ID）、`LINKED`（推得的具體條文＋信心）；`input` 新增 `x_meta`。

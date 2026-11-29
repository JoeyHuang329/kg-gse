# 資料來源與重現說明

本研究**不重新散布**任何法規或職災報告的原文；第三方請依下列來源自行下載**相同的 PDF**，
依 `data/raw/README.md` 的命名放到 `data/raw/laws/` 與 `data/raw/os_docs/`，並使用本 repo 的 manifest
（含 SHA-256）核對檔案一致，即可重建全部資料與結果。

## 來源
| 類別 | 發布單位 | 網站 | 取得方式 |
|---|---|---|---|
| 法規全文（現行與歷史版本）、附表／附件 | 法務部 全國法規資料庫 | https://law.moj.gov.tw | 法規頁面的「列印／下載」匯出 PDF；歷史版本由「沿革」或歷史法規頁面取得；附表由「附件」下載 |
| 中央法規歷史版本（輔助查核） | 臺北市法規查詢系統「中央歷史法規條文檢索」 | https://laws.gov.taipei | 以修正日期檢視非現行版本，用於核對 |
| 全國重大職業災害案例彙編 | 勞動部職業安全衛生署 | https://www.osha.gov.tw | 出版品／職災案例專區 |
| 地方勞動檢查機構之職災案例 | 臺中市、高雄市、臺北市等勞動檢查處 | 各機關網站 | 職災案例彙編或單案報告 |
| 重大職業災害公開網（事故母體） | 勞動部職業安全衛生署 | https://data.gov.tw/dataset/126835 ；API https://pacs.osha.gov.tw/api/v1/getdangerocupation ；說明 https://pacs.osha.gov.tw/17238 | 逐年 JSON；資料以來源網頁為準，機關得隨時更新或移除 → 本研究保存帶日期的快照與 SHA-256 |
| 違反職業安全衛生法處分紀錄 | 職安署「違反勞動法令事業單位（雇主）查詢系統」、「職場重大災害檢查訊息」；臺北市、臺中市開放資料 | https://www.osha.gov.tw ；https://data.gov.tw | 匯出或下載；查詢條件記在 manifest notes |

每一個檔案的確切網址、下載日期與 SHA-256 見 `data/raw/laws/manifest_laws.csv`、`data/raw/os_docs/manifest_os_docs.csv`
（`python scripts/make_data_sources.py` 會產生完整清單表 `results/DATA_SOURCES_table.md`）。

## 授權與使用
- 法規條文依著作權法第 9 條不得為著作權之標的。
- 職災案例報告為政府機關出版品；本 repo 只公開衍生的結構化標籤（條文 ID、切分、旗標），不公開報告原文。
  使用時請遵守各發布機關的網站使用規範。
- 報告中的事業單位與人員名稱：本研究的輸入已使用報告本身的去識別化文字（○○）；衍生資料不保存姓名與事業單位名稱。

## 重現步驟
```bash
pip install -e ".[dev,ml]"
python scripts/inventory.py                 # 檢查 PDF 是否與 manifest 一致（SHA-256）
python -m pytest -q
python -m kggse.stages.parse_laws --config configs/data.yaml
# …依 README「重現」章節的順序執行到 make_tables
```

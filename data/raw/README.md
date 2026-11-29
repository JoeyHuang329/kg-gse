# data/raw：原始資料（使用者手動下載；程式唯讀）

完整說明：`docs/plans/41_原始資料下載與放置規範.md`（**第四輪**一節優先）與 `docs/plans/15` §7。

```
data/raw/
├─ laws/                                         # 法規全文各版本＋附表（沿用使用者命名）
│  ├─ manifest_laws.csv                          # 可含「# 沿革,<法規>,<日期;…>」註解列
│  ├─ 職業安全衛生設施規則_113年修正.pdf
│  └─ 勞工作業場所容許暴露標準_附表一空氣中有害物容許濃度.PDF
└─ os_docs/
   ├─ manifest_os_docs.csv
   ├─ frame_pacs/   A17000000J-030238-*_重大職業災害公開網NNN年.json   # 事故母體（無敘述、無條文）
   ├─ penalties/<來源>/*.csv|json|xlsx                                  # 違反法規法條＋違反法規內容
   └─ reports/<publisher>/<publisher>__<民國年>__<短標題>.pdf             # 發生經過＋條號（主任務）
```
放好後執行 `python scripts/inventory.py`。

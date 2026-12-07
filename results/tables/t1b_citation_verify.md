# 表 1b 引用核對：名稱一致 vs 內容一致（全部 gold_specific 引用的改寫句配對）

門檻：tau_ok=0.3、margin=0.12（configs/data.yaml verify；未調參）。配對總數 2925；四類加總 2925。

| source | period | n | CONSISTENT | SUSPECT_NUMBER | SUSPECT_VERSION | UNVERIFIABLE |
|---|---|---|---|---|---|---|
| osha | le2018 | 2541 | 2415 (95.0%) | 51 (2.0%) | 12 (0.5%) | 63 (2.5%) |
| taichung | ge2019 | 347 | 309 (89.0%) | 11 (3.2%) | 12 (3.5%) | 15 (4.3%) |
| taichung | le2018 | 37 | 33 (89.2%) | 4 (10.8%) | 0 (0.0%) | 0 (0.0%) |
| 合計 |  | 2925 | 2757 (94.3%) | 66 (2.3%) | 24 (0.8%) | 78 (2.7%) |

註：SUSPECT_NUMBER＝同法另一條更像改寫句；SUSPECT_VERSION＝同條號在其他版本更像；UNVERIFIABLE＝句子太短或相似度過低。人工判定（SUSPECT 20 筆）見資料卡。

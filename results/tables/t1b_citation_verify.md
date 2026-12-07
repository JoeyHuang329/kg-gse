# 表 1b 引用核對：名稱一致 vs 內容一致（全部 gold_specific 引用的改寫句配對）

門檻：tau_ok=0.3、margin=0.12（configs/data.yaml verify；未調參）。配對總數 3268；四類加總 3268。

| source | period | n | CONSISTENT | SUSPECT_NUMBER | SUSPECT_VERSION | UNVERIFIABLE |
|---|---|---|---|---|---|---|
| osha | le2018 | 2859 | 2676 (93.6%) | 56 (2.0%) | 12 (0.4%) | 115 (4.0%) |
| taichung | ge2019 | 371 | 328 (88.4%) | 11 (3.0%) | 12 (3.2%) | 20 (5.4%) |
| taichung | le2018 | 38 | 33 (86.8%) | 5 (13.2%) | 0 (0.0%) | 0 (0.0%) |
| 合計 |  | 3268 | 3037 (92.9%) | 72 (2.2%) | 24 (0.7%) | 135 (4.1%) |

註：SUSPECT_NUMBER＝同法另一條更像改寫句；SUSPECT_VERSION＝同條號在其他版本更像；UNVERIFIABLE＝句子太短或相似度過低。人工判定（SUSPECT 20 筆）見資料卡。

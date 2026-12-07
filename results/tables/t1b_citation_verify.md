# 表 1b 引用核對：名稱一致 vs 內容一致（全部 gold_specific 引用的改寫句配對）

門檻：tau_ok=0.3、margin=0.12（configs/data.yaml verify；未調參）。配對總數 2929；四類加總 2929。

| source | period | n | CONSISTENT | SUSPECT_NUMBER | SUSPECT_VERSION | UNVERIFIABLE |
|---|---|---|---|---|---|---|
| osha | le2018 | 2545 | 2460 (96.7%) | 14 (0.6%) | 2 (0.1%) | 69 (2.7%) |
| taichung | ge2019 | 347 | 327 (94.2%) | 0 (0.0%) | 4 (1.2%) | 16 (4.6%) |
| taichung | le2018 | 37 | 37 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) |
| 合計 |  | 2929 | 2824 (96.4%) | 14 (0.5%) | 6 (0.2%) | 85 (2.9%) |

註：SUSPECT_NUMBER＝同法另一條更像改寫句；SUSPECT_VERSION＝同條號在其他版本更像；UNVERIFIABLE＝句子太短或相似度過低。比對單位：引用寫到項、款 → 只比那些項款（含項首句）；只寫到條 → 各項取最大值（CC-10）。同一（句, 條）只算一次。人工判定：suspect20_v2（獨立抽樣）；suspect20_dev 為開發樣本，不用來估計精確度。

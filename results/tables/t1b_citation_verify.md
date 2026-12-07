# 表 1b 引用核對：名稱一致 vs 內容一致（全部 gold_specific 引用的改寫句配對）

門檻：tau_ok=0.3、margin=0.12（configs/data.yaml verify；未調參）。配對總數 3023；5 類加總 3023。

| source | period | n | CONSISTENT | SUSPECT_NUMBER | VERSION_TEXT | UNVERIFIABLE | PAIRING_UNCERTAIN |
|---|---|---|---|---|---|---|---|
| osha | le2018 | 2631 | 2623 (99.7%) | 3 (0.1%) | 0 (0.0%) | 5 (0.2%) | 0 (0.0%) |
| taichung | ge2019 | 355 | 353 (99.4%) | 0 (0.0%) | 1 (0.3%) | 1 (0.3%) | 0 (0.0%) |
| taichung | le2018 | 37 | 37 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) |
| 合計 |  | 3023 | 3013 (99.7%) | 3 (0.1%) | 1 (0.0%) | 6 (0.2%) | 0 (0.0%) |

註：SUSPECT_NUMBER＝同法另一條更像改寫句；VERSION_TEXT＝句子含有只出現在非事故日版本（同條同項款）的文字（CC-17，取代 SUSPECT_VERSION；≥ version_text_min_chars 字；只比對報告檔案年度次年年底前已公布的版本）；UNVERIFIABLE＝句子太短或相似度過低；PAIRING_UNCERTAIN＝括號前有多個單句、最像的一句與 cited 項款的分數仍低於 pair_min。比對單位：引用寫到項、款 → 只比那些項款（含項首句）；只寫到條 → 各項取最大值（CC-10）。同一（句, 條）只算一次。句子逐字見於 cited 項款（覆蓋率 ≥ coverage_ok）→ 一致。人工判定：suspect_v3（修正後產生）；suspect20_dev 與 suspect20_v2_superseded 為開發樣本，不用來估計精確度。

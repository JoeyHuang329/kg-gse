# 相同涵蓋率的集合大小（calib 上調門檻使實際 FNR＝0.10）

> **事後**（74 §2.5）：只用已鎖定、已看過的 test 輸出；不做檢定、不進 Holm。不含案件文字。

來源：calib＝各方法 final 設定的 Platt q（BOX＋φ、A1＋φ：訓練 run 的 scores_calib.jsonl；RRF：data/interim/cand/candidates_calib.jsonl）；test＝runs/t1_export_p2/scores_test_*.jsonl（BOX＋φ、A1＋φ；與 t1_test 逐案相同的確定性重推論）、runs/t1_test/cand（RRF）。
門檻：calib 上「案件平均 FNR ≤ 0.10」的最大 q 門檻（樣本內，沒有 conformal 校正）；同一門檻用在 test（事後）。test 欄的 CI：案件 bootstrap 10000 次。最後一欄是第一階段的 CRC 門檻（1−λ̂）在 test 上的結果，供對照。

| 方法 | 門檻 q | calib FNR | calib 平均集合大小 | test FNR [95% CI] | test 平均集合大小 [95% CI] | CRC 門檻的 test 集合大小 |
|---|---|---|---|---|---|---|
| **BOX＋φ（本方法）** | 0.0338 | 0.098 | 10.75 | 0.130 [0.104, 0.157] | 9.83 [9.090, 10.595] | 10.68（FNR 0.119） |
| A1 點向量＋φ | 0.0214 | 0.099 | 14.02 | 0.114 [0.093, 0.137] | 12.97 [11.997, 13.943] | 16.39（FNR 0.096） |
| RRF | 0.0249 | 0.098 | 12.98 | 0.127 [0.104, 0.151] | 13.13 [12.685, 13.582] | 14.54（FNR 0.111） |

- calib 欄是樣本內調出的（FNR 依構造約 0.10）；test 欄才是相同門檻在新資料上的表現。calib 全部是職安署 2017 年案件，test 有三分之一是臺中市 2019 年以後的案件，所以 test FNR 可能高於 0.10（同第一階段 CRC 的觀察）。

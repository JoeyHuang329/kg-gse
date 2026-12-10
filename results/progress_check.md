# 進度檢查（2026-12-09）

- 實驗完成（含 12/10）：2026-12-10（剩 1 天）
- 學生組成果報告繳交：2026-12-11（剩 2 天）

**現在的階段**：全部完成
**下一步**：全部階段完成：進入寫作（docs/plans/60 §4 的 12/11 時程）。

## 環境

| | 項目 | 說明 |
|---|---|---|
| ✅ | Python ≥ 3.10 | 3.14.4 |
| ✅ | kggse 模組（第四輪版本） | 36 個模組 |
| ✅ | stages/ 已實作的 CLI（建議） | align_versions、build_kg、build_registry、law_parse_report、parse_laws、spot_checks、test_run |
| ➖ | pytest（加 --tests 才執行）（建議） | 略過 |
| ✅ | .env 存在（金鑰）（建議） | 存在（內容不檢查） |

## repo

| | 項目 | 說明 |
|---|---|---|
| ✅ | 工作目錄乾淨（無未 commit 變更）（建議） | 乾淨 |
| ✅ | 沒有把 .env 或原始資料 commit 進 git | OK |
| ➖ | 最後一次 commit（建議） | 2026-12-09 P13: handoff（起床後：T3 test 步驟、COMMIT_TEST 61b3eaf、B12 指令；M7 工具與待確認事項） |
| ✅ | docs/plans 沒有亂碼檔名（建議） | OK |
| ✅ | docs/plans 有第四輪文件（建議） | OK |

## 原始資料（data/raw）

| | 項目 | 說明 |
|---|---|---|
| ✅ | 法規版本 PDF | 133 個版本、188 個附表 |
| ❌ | manifest_laws：每個檔都有登錄 | 0 列 / 321 個 PDF（用 data/interim/inventory/manifest_suggestions_laws.csv 補） |
| ❌ | manifest_laws：版本有完整修正日期 | 0/0（R2 版本綁定需要） |
| ❌ | manifest_laws：來源網址（公開重現用）（建議） | 0/0 |
| ❌ | manifest_laws：「# 沿革」缺版本檢查列（建議） | 0 部法規有沿革列 |
| ✅ | 公開網 JSON（D-frame） | 9 個檔 |
| ✅ | **勞檢報告 PDF（D-rep，主任務必要）** | reports/ 下 195 個 |
| ❌ | 處分紀錄（D-pen，T1-meta 必要）（建議） | 沒有（最低限度版不使用；完整版的 T1-meta 才需要） |

## 階段

| 階段 | 內容 | 狀態 | 未通過的必要項 |
|---|---|---|---|
| M1 | 法規解析（12/7 晚） | ✅ | — |
| M2 | 法規圖譜（12/8 上午） | ✅ | — |
| M3 | 案例、標籤、切分、凍結 v1（12/8 下午–晚上） | ✅ | — |
| M4 | T1：召回＋盒子＋圖聚合消融＋CRC（12/9 白天） | ✅ | — |
| M5 | T3 val：G1 vs B11 vs B8（12/9 晚上，Colab） | ✅ | — |
| M6 | 鎖定＋test（12/10 上午） | ✅ | — |
| M7 | 表格、圖、草稿（12/10 下午–晚上） | ✅ | — |

## 預算

| | 項目 | 說明 |
|---|---|---|
| ✅ | API 花費在預算內（建議） | USD 0.07 / 上限 25.0 |

## runs

| run | 任務 | split | 狀態 |
|---|---|---|---|
| t1_b5_linear_val | T1 | val_tune | done |
| t1_box2_phi_a_b_c_val | T1 | val_tune | done |
| t1_box2_phi_a_c_val | T1 | val_tune | done |
| t1_box_d64_T0.1_dep1_val | T1 | val_tune | done |
| t1_box_d64_T0.1_depall_val | T1 | val_tune | done |
| t1_box_d64_T0.2_dep1_val | T1 | val_tune | done |
| t1_test | T1 | test | done |
| t3_b11_val | T3 | val_tune | done |
| t3_b8_val | T3 | val_tune | done |
| t3_g1_eta0.5_val | T3 | val_tune | done |
| t3_g1_eta1_val | T3 | val_tune | done |
| t3_g1_eta2_val | T3 | val_tune | done |
| t3_g1_fine_val | T3 | val_tune | done |
| t3_r2_b11_val | T3 | val_tune | done |
| t3_r2_b12_val | T3 | val_tune | done |
| t3_r2_b8_val | T3 | val_tune | done |
| t3_r2_g1_eta0.5_val | T3 | val_tune | done |
| t3_r2_g1_eta1_val | T3 | val_tune | done |
| t3_r2_g1_eta2_val | T3 | val_tune | done |
| t3_r2_g1_eta4_val | T3 | val_tune | done |


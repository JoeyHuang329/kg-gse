# 進度檢查（2026-12-08）

- 實驗完成（含 12/10）：2026-12-10（剩 2 天）
- 學生組成果報告繳交：2026-12-11（剩 3 天）

**現在的階段**：M4 T1：召回＋盒子＋圖聚合消融＋CRC（12/9 白天）
**下一步**：/phase M4（句向量在終端機跑）

## 環境

| | 項目 | 說明 |
|---|---|---|
| ✅ | Python ≥ 3.10 | 3.14.4 |
| ✅ | kggse 模組（第四輪版本） | 34 個模組 |
| ✅ | stages/ 已實作的 CLI（建議） | align_versions、build_kg、build_registry、law_parse_report、parse_laws、spot_checks |
| ➖ | pytest（加 --tests 才執行）（建議） | 略過 |
| ✅ | .env 存在（金鑰）（建議） | 存在（內容不檢查） |

## repo

| | 項目 | 說明 |
|---|---|---|
| ❌ | 工作目錄乾淨（無未 commit 變更）（建議） | 14 個變更（先 commit 或請 Claude /handoff） |
| ✅ | 沒有把 .env 或原始資料 commit 進 git | OK |
| ➖ | 最後一次 commit（建議） | 2026-12-08 P6: 4-2b 準備（分層召回、B2-plain 選項、K／α 定案規則程式） |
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
| M4 | T1：召回＋盒子＋圖聚合消融＋CRC（12/9 白天） | 🟡 | T1 val 結果（runs 中 split=val_tune 的 T1） |
| M5 | T3 val：G1 vs B11 vs B8（12/9 晚上，Colab） | ⬜ | T3 val 結果（runs 中 T3）、configs/final/*.yaml |
| M6 | 鎖定＋test（12/10 上午） | ⬜ | results/TEST_LOCK.json、test runs 完成 |
| M7 | 表格、圖、草稿（12/10 下午–晚上） | 🟡 | 結果草稿 |

## M4 細項

| | 項目 | 說明 |
|---|---|---|
| ✅ | 圖聚合 graph_agg＋測試（V-05） | 2 個檔（例：src/kggse/graph_agg.py） |
| ✅ | 包含對 hier_pairs（V-01，只用 train） | 1 個檔、171 列 |
| ✅ | 句向量 docs_ctx＋cases_{train,val_tune,calib} | 4 個檔 |
| ✅ | 召回定案 configs/retrieval.yaml（CC-20） | 1 個檔（例：configs/retrieval.yaml） |
| ✅ | 句向量快取 | 35 個檔 |
| ❌ | T1 val 結果（runs 中 split=val_tune 的 T1） | 0 個完成的 T1 val run |
| ✅ | 候選檔定稿 candidates_{train,val_tune,calib}（含 B2） | 3 個檔、877 列 |

## M5 細項

| | 項目 | 說明 |
|---|---|---|
| ❌ | T3 val 結果（runs 中 T3） | 0 個完成的 T3 val run |
| ❌ | configs/final/*.yaml | 找不到：configs/final/*.yaml |

## M6 細項

| | 項目 | 說明 |
|---|---|---|
| ❌ | results/TEST_LOCK.json | 找不到：results/TEST_LOCK.json |
| ❌ | test runs 完成 | 完成 0、執行中 0、crashed 0 |

## M7 細項

| | 項目 | 說明 |
|---|---|---|
| ✅ | results/tables | 2 個檔（例：results/tables/t1_recall_val_tune.md） |
| ❌ | results/figures（建議） | 找不到：results/figures/* |
| ❌ | 結果草稿 | 找不到：results/draft_*.md |

## 預算

| | 項目 | 說明 |
|---|---|---|
| ➖ | API 花費（建議） | 尚無帳本 |


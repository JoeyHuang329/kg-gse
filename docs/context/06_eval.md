# 06 評估：任務、指標、執行矩陣、test 只跑一次、統計（P11–P13）

> ## MVS v2（2026-12-07；本區塊優先於下文，規格細節見 docs/plans/62 §6–§9）
> - **鎖定（§1）**：分段鎖定（CC-4）。`/lock-final t1` 鎖 `configs/final/`（t1_*.yaml＋eval.yaml）；`/lock-final t3` 鎖 `configs/final_t3/`。順序：t1 → T1 test → t3 → T3 test，都在 M6。
> - **任務（§2）**：只有 T1 與 T3。T1 細粒度（項款）只在 G1-fine 有做時報告。T2、H4、裸條號率、棄權率、人工盲評不做。
> - **T3 樣本**：時間規則（V-12）——12/10 12:00 前 G1、B11、B8、B12 都完成 test_t3_150 才用 150，否則用 test_t3_60。
> - **主要比較（§3），取代原四項**，Holm 校正：
>   1. BOX vs val 上最佳的 baseline（B0／B1／B2／RRF，鎖定時寫死）— T1 example-F1
>   2. BOX vs A15（無聚合）— T1 example-F1
>   3. G1 vs B8 — T3「不在 gold 的引用率」（越低越好；比例型成對 bootstrap `paired_bootstrap_ratio`）
>   4. BOX vs A1（點向量）— T1 tail-F1（train 頻率後 50%，含 0 次）
> - **執行矩陣（§4）**：T1：B0、B1、B2、RRF、BOX、A1、A15、BOX-topk（＋選做 B2-plain）；T3：G1、B11、B8、B12、qual_3（＋選做 G1-fine）。各 1 種子。
> - **分析**：所有指標做「source × period」2×2（V-09）；同期（104–107）來源比較只用 train＋val；敏感度＝gold_specific_consistent。
> - **人工評估（§7），取代原設計**：h3_40（G1、B8 不在 gold 的引用各 20 筆，系統盲化）；三類判定（真的誤用／可辯護的合理引用／無法判斷）；評分者＝外部法律系學生（主）、隊友（若有，Cohen's κ）；Wilson 95% CI（V-06）。
> - **代表性（§9）**：只做表 6（tvd、coverage_gaps），不加權主結果（V-10）。T1-meta、連結器評估不做。
> - **錯誤分析（§8）**：3 個案例（只寫摘要），不做三段錯誤分解與 η 曲線。


## 1. 原則
1. **test 只跑一次**：P11 結束時把所有最終設定寫進 `configs/final/*.yaml`，執行 `/lock-final` 產生
   `results/TEST_LOCK.json`（含每個 final config 的 SHA-256 與 git commit）。之後 hook 會擋住對 `configs/final/` 的修改；
   沒有 LOCK 時任何 `--split test` 會被擋。每個 test run 的 `runs/<run_id>/` 已存在就拒絕重跑（除非 meta 標記 `crashed`）。
2. **每個數字可追溯**：meta.json 記 run_id、git commit、資料版本與 SHA256SUMS、config 全文、硬體、耗時、Colab 單元、API 花費。
3. **表格由程式產生**：`python -m kggse.stages.make_tables` 讀 `runs/*/metrics.json` → `results/tables/*.md`，不手抄。

## 2. 任務
- **T1 條文辨識**：主指標 example-F1（條，CRC 集合）、macro-F1；次要 Recall@{20,50}、filtered MRR、tail-F1
  （train 頻率後 50% 的條）、集合大小、實際 FNR、ECE、階層一致性違反率；細粒度：`labels.hierarchical_scores`。
  敏感度：只用 CONSISTENT gold 再算一次。另報「母法直接義務」子集（⚠ B5）。
- **T2 要件判斷**：30 組（案件, gold 條文）人工標註；status 三類 macro-F1、證據 ID P/R；數值 vs 語意要件分開。系統用 gold 條文作輸入。
- **T3 帶引用生成**（test_t3 150 案）：H1 捏造率、H2 版本錯誤率、引用 P/R/F1（條與條＋項款）、H3 候選率
  （＋人工抽 100 個判定真 H3）、H4 率（＋人工抽 50 個）、H5、裸條號率、棄權率、人工盲評。
- （T0 前期方法重評已取消；D4、D5：前期只在動機段簡述。）

## 3. 事前指定的主要比較（⚠ D1 使用者未實質裁決；Holm 校正，其餘都標探索性）
1. T1 example-F1：本方法 vs B3（cross-encoder 重排序＋同樣 CRC）
2. T1 tail-F1：本方法（盒子）vs A1（點向量）
3. T1 macro-F1：本方法 vs A15（拿掉 RGAT）——回答「法規圖有沒有價值」（C5）
4. T3 H3＋H4 合計率：本方法 vs B8（同骨幹文字 RAG）

## 4. 執行矩陣
| 群組 | 內容 | split | 地點 |
|---|---|---|---|
| T1-main | B0–B4、A1、本方法（主設定、A1、A15、B4 各 3 種子） | test | 本機 |
| T1-abl | A2、A3、A6、A15、A15b、X_hard | test | 本機 |
| T3-tune | G1 citation-only：η{0,.5,1,2,4} × q_end{.3,.5,.7} × PMI{on,off} | val_tune | 本機／Colab |
| T3-main | 本方法、B7、B8、B11、G3、B12 | test_t3 | Colab（B12 用 API） |
| T3-abl | 無 PMI、無事實約束、無驗證器、顯示 q、無項款第 2 階段 | test_t3 | Colab |
| T3-eta | η 曲線（citation-only） | test_t3 | Colab |
| T2 | 要件判斷（gold 條文） | 30 組 | 本機／Colab |

## 5. 結果檔
`runs/<run_id>/predictions.jsonl` 每案一行：`case_id, ranked, pred_set, cited, cited_fine, basis, elements[{cite,id,status,evidence,verifier}],
bare_citations, abstain, trace[{slot, options:{cite:[lm, prior]}}], timing_s, tokens`；`metrics.json`；`meta.json`。

## 6. 統計
- 每個指標：點估計＋案件層級 bootstrap 95% CI（10,000 次）；比較：`metrics.paired_bootstrap` → `metrics.holm`。
- 多種子：先對每案取種子平均，再 bootstrap。百分比保留一位小數，CI 用方括號。

## 7. 人工評估（D2：團隊 2 人＋外部法律系學生 1 人）
- 30 案 × 3 系統（本方法、B8、B12），系統代號隨機、盲評；面向（1–5）：條文正確性、要件論證完整性、事實忠實性、實務可用性；
  每個錯誤標 H1–H5。三位評分者都評全部 90 筆 → Krippendorff's α（序位）與錯誤類別 α。
- P13 產生評分試算表（`results/human_eval/sheet.xlsx` 或 CSV）與評分說明；評分在 12/4 之後進行，結果回填後重跑表格。

## 8. 錯誤分析
三段錯誤分解（召回／集合選擇／生成）、錯誤引用與 gold 的關係（同章兄弟／同危害不同法規／上下位／無關）、
η 曲線（附 CI）、5–10 個個案（挑選規則見 docs/plans/30）。

## 9. 第四輪：新增評估設定（探索性，除非在 LOCK 前加入主要比較）
- **T1-meta**：X_meta → 條文。兩層標籤：(a) 款別（D-pen 精確；全部可連結案件）；(b) 具體條文（ContentLinker 推得、👥 人工確認者才進 test）。
  報告：款別 macro-F1、條層級 example-F1、可連結比例。
- **連結器評估**：D-rep 中 CONSISTENT 改寫句遮條號 → top-1/top-3（val）；D-pen 人工抽 100 筆的準確率。
- **加權評估**：以 D-frame 為母體，依（年 × 災害類型 × 行業大類）事後分層加權，主表同時報未加權與加權（docs/plans/53）。

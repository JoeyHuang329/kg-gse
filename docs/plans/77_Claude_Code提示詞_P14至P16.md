# 77｜Claude Code 提示詞（P14–P16）與使用者自行執行的指令（U-1～U-3）

> **用法**：依時間順序貼上。`< >` 之間的內容請替換。每段都假設 70–80 已放在 `docs/plans/`。
> - effort：P14-0、P15-1、P16-1 用 **high**；其他用 medium 即可。
> - U 開頭的是**您自己在終端機執行**的付費指令（專案慣例：`--allow-paid` 由使用者執行）。實際的指令以 Claude Code 回報的為準，這裡是預期的形式。

---

## P14-0（12/9 夜；長任務，可以睡覺時跑）
```
我們進入第二階段（P14）。請先讀：
- docs/plans/74（本階段的執行計畫，以它為準）
- docs/plans/70、71（設計理由，需要時才讀）
- docs/plans/72（W 系列裁決；定案版在 74 §0.1，W-16 改為 b，題目見 74 §0.2）
- docs/plans/77 的本段

硬規則照舊（CLAUDE.md）：
- data/raw 唯讀；不讀、不印 .env；不 git push；
- 付費 API 只經 kggse.llm_client，而且**你不要自己加 --allow-paid 執行**，付費指令列給我跑；
- test_rest_218 在 /lock-final p2 之前**不得跑任何模型推論**。產生輸入與匯出 T1 候選依 74 §2.3 的規定，其中 t1_export_p2 必須斷言與 t1_test 逐案相同；
- repo 是公開的：追蹤檔案不得含案件文字或個資；含案件文字的輸出放 data/ 下；
- commit 前 pytest 全綠。

請依 74 §2 的順序完成 2.1–2.8（2.9 時間允許才做），每完成一小項就 commit（前綴 P14:）。
需要修改 .claude/hooks/guard.py 時（74 §0.3 #4），先告訴我要改哪一行，我會同意。
遇到 74 沒寫到、需要判斷的事：選最保守、不碰 test 的做法，寫進 PROGRESS「待使用者確認」，然後繼續。

完成後回報（依 74 §2.10）：
1. 改了哪些檔、pytest 最後一行；
2. 表 4F（B8F、B12F，事後）的主要數字、錯誤分解摘要、相同涵蓋率的集合大小；
3. 74 §2.3(b) 走的是哪一條路（直接匯出或 t1_export_p2），斷言結果；
4. 218 案人名掃描的計數，以及你建議的遮蔽方式；
5. $t^*$ 的值與 val60 網格的 7 個設定；
6. 明早我要上傳的檔名、SHA256、notebook 要跑的格子；
7. 我要執行的付費指令（U-1）與預估花費；
8. 卡住或待我確認的事項。
```

## U-1（12/10 早上；裁定器驗證，約 USD 0.3）
```bash
python scripts/judge_citations.py --validate h3_40 --dry-run      # 先看 1 案的提示與預估
python scripts/judge_citations.py --validate h3_40 --allow-paid
python scripts/status.py --brief                                   # 看帳本累計
```

## P14-1（12/10 約 09:00；val60 結果下載後）
```
val60 的 Colab 輸出已下載到 data/interim/colab_in/p2val/<檔名>。
U-1（裁定器驗證）<已跑完／失敗：錯誤訊息>。

請依 74 §3：
1. 驗證資料包（sha256、RUNS 檢查、7 個 run 都完整）；
2. 寫 results/p2/t3_val60.md（每個設定的 P／R／F1、依 empty_reason 分開的空集合數、平均引用數）；
3. 依 74 §3.2 的規則選定設定，填入 configs/final_p2/ 的 TBD；
4. 完成 eval_p2.yaml（74 §3.3），開頭寫已知限制（74 §3.4 第 6 點）；
5. 若有 judge_validation.md，報告一致率與 κ，並依門檻說明表 9 會是主欄、附錄或不做；
6. 列出 74 §3.4 的鎖定前審查清單，等我回覆「鎖定」。

我回覆「鎖定」後才：
- 執行 lock_final.py --stage p2；
- 產生 bundle_p2test.tar.gz，回報 SHA256 與 notebook 要跑的格子（依 75 §2.1 的順序）；
- 列出 U-2 的指令；
- commit。
```

## U-2（12/10 鎖定後；B12、B12C，各約 USD 3）
```bash
python scripts/run_t3.py --config configs/final_p2/t3p2_b12_rest.yaml --dry-run
python scripts/run_t3.py --config configs/final_p2/t3p2_b12_rest.yaml --allow-paid
python scripts/status.py --brief
python scripts/run_t3.py --config configs/final_p2/t3p2_b12c_rest.yaml --allow-paid
python scripts/status.py --brief
```

## P15-0（12/10 鎖定後，與 Colab 平行）
```
p2 已鎖定，Colab 正在跑 test。請在等待期間做 docs/plans/75 §2.3 的 T1 穩健性：
- 先做 P0（滾動驗證、公平的盒子 vs 點、3 個種子）與 P1（種子變異、加權 CRC）；
- 15:00 前 P0、P1 都完成才做 P2（W-11 結構化階層盒子、X_hard）。

全部不碰 test。只有加權 CRC 的 test 事後部分會讀 test 特徵與 T1 已鎖定的輸出，並標「事後」。
結果寫 results/p2/rolling/ 與表 10（make_tables --stage p2 可以之後再一起產生）。
每完成一項就 commit（P15:）。
不要動 configs/final*、data/interim/t3/、runs/t3p2_*。
```

## P15-1（12/10 約 14:45；Colab test 結果下載後）
```
Colab 的 p2test 輸出已下載到 data/interim/colab_in/p2test/<檔名>。
U-2 已完成（B12_rest、B12C_rest）；帳本累計 USD <數字>。
組員的 h3_40 評分 <已放在 data/human_eval/h3_40_rater2.csv／沒有交>。

請依 docs/plans/75 §3：
1. 驗證；
2. 計分（含 B8F、B12F，以及 B8C、B12C 的過濾前）；
3. 依 eval_p2.yaml 做 P1–P3 與 Holm、探索性比較；
4. 若裁定器 κ ≥ 0.4，列出 U-3 的指令給我；
5. 有 rater2 就合併，算人類之間的 κ 與裁定器對兩人的 κ，更新表 5；
6. 產生表 8、8b、10 與圖 3、4（表 9 等裁定完成後再產生）。

16:00 時未完成的方法標「未執行」。
先回報 P1–P3 的結論與表 8 的主要列，再等 U-3。
```

## U-3（12/10 約 15:15；正式裁定，用剩下的預算）
```bash
python scripts/judge_citations.py --eval configs/final_p2/eval_p2.yaml --dry-run
python scripts/judge_citations.py --eval configs/final_p2/eval_p2.yaml --allow-paid   # 依固定順序，預算用完即停
python scripts/status.py --brief
```

## P15-1 續（裁定完成後）
```
U-3 完成（或預算停止於第 <n> 案）。請：
1. 產生表 9（75 §3.2，包括子樣本代表性的檢查）；
2. 依 75 §3.5 選定情境（S1／S2／S3＋P3），寫 results/draft_phase2.md，段落可參考 docs/plans/80 §3；
3. pytest、PROGRESS、commit（P15:）。
回報選定的情境與理由。
```

## P16-0（12/10 白天；**另開一個 Claude Code 工作階段**，與實驗平行）
```
請只做報告的前半，依 docs/plans/76（以它為準）：
- 在 report/report_tanet.md 寫第 1–5 章與第 9 章；
- 用語依 76 §1.1；題目用 74 §0.2 的新題；三層分工依 76 §2.2；
- 方法章的公式依 76 §2.3，但每一條都要對照 src/kggse/geo.py、graph_agg.py、gen_select.py、scripts/train_t1.py 確認符號與實作一致（案件是點、條文是盒子）；
- 資料章依 76 §2 壓縮；
- 參考文獻依 76 §2.4，每一筆都上網核對，查不到的不要放，並列給我。

限制：
- 只讀 results/ 與 src/，只寫 report/ 與 scripts/check_report_numbers.py；
- 另一個工作階段正在跑實驗，不要動 configs、data、runs、results；
- commit 只加 report/ 與那支新腳本（P16:）。

回報：完成的章節、估計頁數、核對不到的文獻、需要我填的欄位。
```

## P16-1（12/10 約 16:30；第二階段結果出來後）
```
請完成 report/report_tanet.md：
1. 第 6–8 章：第一階段數字不改；第二階段依 results/draft_phase2.md 與表 8–10；
2. 摘要與 Abstract：依 76 §2.1，關鍵詞 5 個；
3. 跑 scripts/check_report_numbers.py，修到沒有找不到來源的數字；
4. 依 docs/plans/80 §1，檢查每一個預期的審查質疑都有回答，沒回答的列給我；
5. 估算頁數，超過 12 頁就依 76 §2 的順序移到附錄。
commit（P16:）。回報字數、頁數估計、未回答的質疑。
```

## P16-2（12/11 上午；轉 docx）
```
TANET 範本已放在 docs/tanet/TANET_定稿格式.docx。請依 docs/plans/76 §4.1：
1. 畫圖 1（graphviz）與圖 3、4（若還沒有）；
2. pandoc 加上 scripts/tanet_postprocess.py，產生 report/KG-GSE_TANET.docx；
3. 轉成 PDF 與逐頁 PNG，自己先檢查：雙欄、寬表跨欄、公式編號、字型、圖表置中；
4. 列出版面問題與修正結果。
commit docx、腳本與圖（P16:），不要 commit 暫存檔。
```

## P16-3（12/11；校稿意見回來後）
```
這是我的校稿意見：
<貼上>
請修正 report_tanet.md 後重新產生 docx 與 PDF，再跑一次 check_report_numbers 與 76 §4.2 的搜尋檢查（內部代號、個資）。
然後執行 /handoff：PROGRESS 記錄繳交版本的 SHA256、commit「P16: 繳交版」，並提醒我 push 的指令與 tag。
```

# PROGRESS（每個工作階段結束前由 Claude 更新；/handoff 會自動整理）

## 現在
- 階段：**P15-1 計分與統計完成**（12/10 下午；W-19 重跑的 9 個 Colab run＋本機 B12、B12C）。**等 U-3（正式裁定，使用者執行）→ 表 9、draft_phase2**。
  第二階段結果（test_rest_218，事前登記，Holm 3 項全部拒絕 H0）：P1 G1v2 vs G1 引用 F1 0.594 vs 0.456（+0.138 [+0.101, +0.180]）；
  P2 G1v2 vs B8F 不在 gold 引用率 0.327 vs 0.477（−0.150 [−0.193, −0.107]）；P3 B12C vs B12 引用 F1 0.748 vs 0.698（+0.050 [+0.020, +0.082]，
  不劣性邊界 −0.05，單尾 95% 下界 +0.025）；p 皆 < 0.0001。表 8／8b（results/tables/t8_p2_main.md、t8b_p2_t150.md）、圖 3／4（results/figures/*.svg）。
  P15-0（T1 穩健性）與 P16-0（報告第 1–5、9 章）已完成（12/10 夜）。
  val60 選定設定 5（min_k 1、q_end 0.20、max_k 8、η 4；results/p2/t3_val60.md）。
  第一階段（M1–M7）✅，報告初稿 results/report_draft.md。
- 資料版本：v1（不變）；第二階段切分 data/processed/v1_p2（test_rest_218、splits_p2.json、p2.SHA256SUMS；v1 不改）；圖譜 kg-v1（不變）。
- T1 候選匯出：runs/t1_export_p2（只匯出；11 方法×top-k/CRC×368 案與 t1_test 逐案相同，t150 匯出逐位元相同；之後 --verify-rerun 補寫分數檔，匯出再次逐位元相同）。
- t*＝0.30（val_tune ex-F1 0.640；results/p2/qend_calibration.json）。val60 網格：q_end 0.30／0.20／0.10 × min_k 0／1（max_k 8）＋設定 7（min_k 1、q_end 0.30、max_k 2）。
- 最後一次全綠測試：699 passed, 9 skipped, 1 warning in 185.81s（報告用語與數字一致性，2026-12-11）
- API 花費累計：USD 8.57（帳本 625 筆；含 U-1、U-2）。上限 **15**（使用者 12/10 06:10 同意；W-08 補記；正式裁定改為全數，仍照登記的固定順序、預算用完即停）。U-3 等 P15-1 驗證完再列指令。
- 表 10（results/tables/t10_t1_robust.md；make_tables --stage p2）：10a 公平盒子 vs 點、10b 種子變異、10c 加權 CRC、10d 結構盒子、10e X_hard。
- 報告：report/report_tanet.md **全文完成（P16-1）**：摘要（425 字，含 W-17 的人工抽查兩句）、Abstract、第 1–9 章、附錄（表 A1 裁定、結構盒子與 X_hard）；估計約 10–11 頁（文字量估計；pandoc 本機沒有，docx 轉檔與實際頁數在 P16-2）；check_report_numbers：338 個數字全部有來源（1 個低精度＝節號 7.4）。API 總花費 USD 9.93（results/api_cost.json）。圖 2＝report/fig/fig2_error_decomp.png（Chrome headless 3×）；**圖 1 PNG 仍缺**（graphviz，P16-2）。
- 裁定器驗證（U-1，h3_40 35 筆）：三類一致率 0.800、三類 κ 0.585、二元 κ 0.679 → 0.4 ≤ κ < 0.6，表 9 只放附錄（results/p2/judge_validation.md）。
- 2026-12-07：新 zip 曾把 src/tests/configs/PROGRESS 覆蓋成舊版 → 已還原 HEAD；DECISIONS 合併（HEAD 的 R4-* ＋ zip 的 MVS-*）

## 下一步（下一個工作階段第一件事）
1. **使用者執行 U-3**（正式裁定；dry-run：192 案、548 條待判，估 USD 1.36，上限估 3.74；累計 8.57、上限 15）：
   ```
   python scripts/judge_citations.py --eval configs/final_p2/eval_p2.yaml --dry-run
   python scripts/judge_citations.py --eval configs/final_p2/eval_p2.yaml --allow-paid
   python scripts/status.py --brief
   ```
   κ 0.585（0.4–0.6）→ 表 9 只放附錄。完成後貼 77 的「P15-1 續」：表 9（含子樣本代表性）、依 75 §3.5 選情境、draft_phase2.md。
   ✅ P15-1 第 1–3、6 步已完成（驗證、計分、P1–P3＋Holm、探索性、表 8、8b、圖 3、4）；第 5 步 rater2：沒有交，維持單一評分者（使用者確認；W-20）。
2. ✅ 上限已改 15（使用者 12/10 06:10 同意；DECISIONS W-08 補記；正式裁定改為全數，照登記的固定順序）。U-3 等 P15-1 驗證完再列指令。
3. ✅ 81 已依 notebook 同步 A-3／B-3（P2-0、格 5 必跑、P2-3／P2-4 開頭的 assert）；83 的交付物已搬：scripts/tanet_build.py、report/report_tanet_sample.md、
   report/fig/fig1_arch.dot；sample_TANET.* 已刪；範本複製到 docs/tanet/TANET_定稿格式.docx。**還缺 report/fig/fig1_arch.png**（本機沒有 graphviz；P16-2 產生）。
4. ✅ 文獻：[4] Ovcharov（全名確認、修訂版標題）、[15] Luo（PMLR 6 位作者）、[17]、[22] 改 ✓；只剩 [37] Landis1977 △（照放）。
5. P16-1（第 6–8 章、摘要）必寫（使用者 12/10 裁決）：
   - 盒子 vs 點的措辭**照抄**：「盒子在長尾條文上的優勢依賴維度設定與資料切分：在參數量對齊的滾動驗證上為正，在事前登記的測試集比較上為負且不顯著。本研究不宣稱盒子在長尾上穩定優於點向量。」
   - 討論：種子標準差（0.04–0.07）與比較 ① 的差值同量級，① 的 CI 只反映案件抽樣。
   - 10c 寫成「校準集缺少目標來源時，加權 CRC 無法修正」；以交叉驗證選 C 的版本標為**事後探索**。10d、10e 進附錄。
   - 第 8 章限制：揭露鎖定前三處對測試集 gold 的描述性讀取（資料卡覆蓋率、版本對齊抽查、表 1b），以及 t1_export_p2 的確定性重推論（逐案相同、未產生新評估數字）。
   - 報告用語：「測試集的模型輸出只計算一次」（不寫「測試只執行一次」）。
   第 9 章的 API 總花費 `{{API 總花費}}` 等 U-3 後填；作者、單位等欄位由使用者填。

## 待使用者確認（MVS 下可延後，不擋 M3）
- ✅ 【P15-e】已裁決 (a)（DECISIONS W-20）：t150 的 3 個 run 視為 W-19 原執行的復原，保留在表 8b（表頭已註明）。rater2 沒有交 → 單一評分者。
- 【P15-f】（實作說明，已照做）B8C、B12C 的逐案檔 `<run_id>.jsonl` 取**集合過濾後**（＝run_t3 在 Colab 記錄的方法輸出，逐案 pred 相同；裁定器也讀這個檔），
  過濾前另存 `<run_id>_pre`。score_t3 為此加 `--suffix ""`（未指定時行為不變）。B8C 過濾掉 16 條（H1 14、OUT_OF_SCOPE 2），B12C 0 條。
- 【P15-g】圖 3、4 為 SVG（本機沒有 matplotlib；與 fig_tail_recall 相同做法，75 寫 png）。轉 png 可用 Chrome headless（P16-2 一併處理）。
- ✅ 【P15-a】已裁決（12/10，見「下一步」5 的措辭）。原記錄：表 10a 的解讀：滾動驗證（不碰 test、3 種子、描述性）中，參數量對齊後盒子的 tail-F1 **高於**點向量
  （D64 vs D128：+0.174 [+0.135, +0.214]；D128 vs D256：+0.051 [+0.015, +0.086]；ex-F1 差 +0.001、+0.028）。這與第一階段比較 ④（測試集、單一種子，
  不拒絕 H0）方向相反。報告建議寫法：「④ 的負面結果在測試集上成立，但在滾動驗證上不穩定、且種子變異大（10b）；
  盒子的長尾優勢不能排除，也不能宣稱」。第一階段的數字與結論不改。請確認措辭方向。
- 【P15-b】10a 的實作判斷（75 沒寫到，取保守做法）：① 各 fold 的 CRC 用 fold 自己的**調參部分**校準（也用於早停與選 k）；
  fold 1 的調參只有 57 案，學習模型的 CRC 多在 λ̂＝1 才可行（集合≈50），CRC 欄在 fold 1 幾乎沒有資訊（表註已寫）。
  ② 盒子與點向量各自沿用第一階段的最佳訓練設定（box2_phi_a_b_c、a1_2_phi_neg），只改 D 與種子；所以點向量沒有「條⊒項」的結構配對損失（第一階段 A1 的選擇）。
  ③ 合併兩個 fold 的成對 bootstrap：每案的 ex-F1 取 3 種子平均、tail 的 TP/FP/FN 取 3 種子加總，案件層級重抽 10,000 次；不做多重比較校正。
- 【P15-c】10c 加權 CRC：校準集（原 calib）沒有臺中市案件，F2 模擬只能用「2017 下半年」當轉移子群（分類器 AUC 0.49，沒有可偵測的轉移）。
  事前規格（邏輯迴歸 C＝1）在模擬中權重退化（有效樣本數≈1）→ 我**另加**以內層交叉驗證 log-loss 選 C 的正則化版本並列（只用特徵；
  是看過事前版結果後才加，表中已標示）。測試集事後：事前版把臺中市近年案件的 FNR 從 0.147 降到 0.039，但集合從 11.5 擴大到 44.9（≈全部候選）；
  正則化版與未加權相同。結論：沒有臺中市的校準資料就無法修正（未來規劃：校準集納入近年臺中市案件）。
- 【P15-d】P2 依 75 只跑 1 個種子（71 寫 3 個；以 75 為準）；結構盒子沒有跑點向量的對應版本（75 沒列）。
- 【P14-1a】Colab 誤跑 P2-4（12/09，p2 尚未鎖定）：本機已確認 runs/ 沒有任何 `*p2test*` 目錄；程式上 run_t3 對 test split 先呼叫 guard_split，
  被拒絕時還沒讀輸入、沒載模型、沒呼叫 open_run（不會建目錄）；且 bundle_p2val 不含 test_rest_218 的任何檔案（Colab 上根本沒有 test 輸入）。
  **Drive 端我看不到**，請依「下一步」第 2 點的指令確認後回報；下載的 colab_p2val_1209_1945 打包只有 7 個 p2val run＋1 個 log，沒有 p2test。
- 【P14-1b】`docs/plans/81` 不在 repo（12/10 鎖定時再查一次：docs/plans 只到 80，整台機器與 Downloads 都找不到；使用者說已放入，可能尚未存檔或放在別的資料夾）。我改為同步更新 68 附錄 C（P2-0、格 5 必跑、P2-4 誤跑紀錄）。
  若 81 在別處，請放進 docs/plans/，我再同步。另外 notebook 沒有 `P2-3b`（你在 Colab 上自行加的複製步驟），我沒有把它正式加入；有 P2-0 之後應該不再需要。
- 【P14-1c】選定的設定 5（F1 0.6091）比最高的設定 3（F1 0.6164）低 0.0073：依 74 §3.2「差距 ≤ 0.01 同分 → 偏好 min_k＝1、較大 q_end」選出，不是 F1 最高者。
  設定 5 的空集合 0、平均引用 1.73、不在 gold 率 0.288（設定 3 為 2、2.55、0.412）。
- 【P14-1d】G1v2a1q（選做）沿用以盒子 q 選出的 q_end／min_k／max_k，沒有對點向量 q 另外校準（已寫進 eval_p2.yaml 開頭的已知限制）。
- ✅ 已裁決（2026-12-10，P14-0 的回覆）：P14-1 guard.py 加 configs/final_p2/（已改）；P14-2 B8C／B12C 以實際給模型看的前 15 張證據卡過濾、meta 記 cards_truncated；P14-3 裁定器門檻用三類 κ；P14-4 judge_prompt 刪除「任一項（款）成立就判可辯護」，只保留評分說明檔有的規則；P14-5 P2 照舊，另加描述性 strict_precision（eval_p2.yaml descriptive；表 4F 已加，**P15 產生表 8 時要加一欄**）；P14-6、P14-7 同意。
- 【P14-8】錯誤分解抽樣核對（G1；只列 ID 與數值，不含案件文字）：
  | # | case_id | gold 條文 ID | RRF 名次 | q（BOX＋φ） | 在 CRC 集合（q ≥ 0.03） | G1 選了 | 分段 |
  |---|---|---|---|---|---|---|---|
  | 1 | osha-107-002-103 | 營造安全衛生設施標準@2014-06-26/a6 | 4 | 0.2452 | 是 | 否 | ③ 在 CRC、沒被選 |
  | 2 | taichung-110-020-01 | 職業安全衛生設施規則@2020-03-02/a126 | 5 | 0.5662 | 是 | 否 | ③ 在 CRC、沒被選 |
  | 3 | osha-107-002-99 | 職業安全衛生法@2013-07-03/a5 | 1 | 0.6496 | 是 | 否 | ③ 在 CRC、沒被選 |
  | 4 | osha-107-003-127 | 職業安全衛生設施規則@2014-07-01/a224 | 2 | 0.7280 | 是 | 是 | 命中 |
  | 5 | taichung-110-001-01 | 職業安全衛生設施規則@2020-03-02/a225 | 2 | 0.1262 | 是 | 否 | ③ 在 CRC、沒被選 |
  
  母體：G1（t3_g1_test）在 test_t3_150 的 398 條 gold；依 (case_id, 條文 ID) 排序後以 random.Random(20261127).sample 抽 5 條。
  依據：RRF 名次取自 runs/t1_test/cand/candidates_test.jsonl 的 ranked；q＝BOX＋φ 的 Platt q（runs/t1_export_p2/scores_test_t1_box_phi.jsonl）；
  CRC 集合＝runs/t1_test/g1_candidates_test_t3_150.jsonl（q ≥ 1−λ̂＝0.03）；是否被選＝data/interim/t3_scores/test/t3_g1_test.jsonl 的 pred。
  分段規則：被選＝命中；否則 RRF 名次 > 50 → ①；在前 50 但不在 CRC → ②；在 CRC 但沒被選 → ③。
- ✅ 已裁決（CC-26～28，4-3b）——原 4-3 停損紀錄：BOX 最佳 top-k ex-F1 0.332（box_d64_T0.1_dep1）vs A1 0.384、RRF 0.442、B1 0.504；CRC ex-F1 0.169 vs A1 0.227、RRF 0.226。包含機率 ≈ 1.000（L_sub 幾乎無約束力）。表：results/tables/t1_val_tune.md；曲線：runs/t1_*_val/history.json。
- 「本法」歸屬：代行檢查機構管理規則第 1 條同時點名職安法與勞動檢查法（暫取職安法，FIRST_NAMED_AMBIGUOUS）；另 20 部子法以「第 1 條唯一點名之法律＝本法」（ONLY_NAMED）是否認可？
- 68 個版本的施行條日期（多為「自 103/7/3 施行」、2014-12 修正→2015-01-01）與目前假設的 effective_from（表頭修正日）不同：是否改用施行條日期，或等沿革填完？（enactment_report.md §4）
- 條文部分尚未生效（36 條中 17 條只有某項／款／附表列未生效）：目前整條標 NOT_YET_EFFECTIVE＋EFFECTIVE_PARTIAL_SCOPE；要不要細到項／附表列？
- 施行條模糊 4 處（enactment_report.md §3）。
- 母法款別只建職安法第 6 條第 1 項（14 款）；第 2 項 4 款要不要也建？三版款次視為等價（只有第 11 款加「風災」）是否同意？
- 「前條」遇到「之一」條（教育訓練規則 a19「前條第一項第二款至第四款」字面指 a18-1、文義似指 a18）：照字面或前一個整數條？
- 只寫「第八條第二款」而該條有多項時：停在條層級；是否接受「唯一有款的那一項」推定？
- 舊名「勞工安全衛生法」的引用 2 筆未自動連（OLD_NAME_RENUMBER_CHECK）。

## 報告用：限制（寫報告時併入；4-4 鎖定前審查）
- （P15）T1 的種子變異（fold 2，3 種子）：ex-F1 標準差 0.04–0.07，與第一階段比較 ① 的差值 0.051 同量級；第一階段只用單一種子。
- （P15）X_hard：去掉「原因分析」後 BM25 的 ex-F1 下降 0.37–0.38，學習模型下降 0.22–0.27；X_main 含改寫自條文的句子，BM25 因此偏強（第一階段限制的量化）。
- （P14-1）val60 網格在 Colab 上因格 5 沒執行，7 個 run 寫在 Colab 本機磁碟，事後手動複製到 Drive 才打包；打包內容與本機重算的指標逐項一致（outputs 與 meta 逐位元相同）。
  同一晚曾在 p2 鎖定前誤執行 P2-4，9 個 test 設定都被 run_t3 以「不在 TEST_LOCK 中」拒絕，沒有任何 test 推論。之後 notebook 加了 P2-0 檢查。
- t1_export_p2（74 §2.3(b)）為了補寫分數檔重推論了兩次（第二次 --verify-rerun）；兩次的匯出檔逐位元相同，且都只匯出候選與分數，沒有產生新的評估數字。
- 「test 只跑一次」的用語改為「**test 的模型輸出只計算一次**」。鎖定前有三處讀過 test 的 gold 標籤，都只做描述性統計、沒有用於調參或選模型：
  (1) 資料卡 §6 的 concept 覆蓋率（scripts/make_datacard.py）；(2) V-07 版本對齊抽查的抽樣來源（scripts/sample_align_check.py；CC-16 沒有改任何參數）；
  (3) 表 1b 引用核對（results/tables/t1b_citation_verify.md，全部案件，門檻沒有調參）。
- X_main 依 62 §3 含「原因分析」，其中有改寫自條文的句子（例：「告知承攬人…應採取之措施」；calib 的 osha-106-002-31 有逐字的條文內容，
  因為不是「第N條」形式而沒有遮蔽），四個切分都有。這可能是 B1（BM25）表現強的原因之一。X_hard（只用發生經過）列為未來規劃。
- T3 的 η＝4 在網格 {0.5, 1, 2, 4} 的邊界（引用 F1 隨 η 單調上升）；依 CC-30「之後不再迭代」不擴大網格。
- CC-30 之後 G1 偏保守：val η=4 的引用 R 0.405、平均每案 0.85 條、6/20 案為空集合（gold 平均 1.85 條）。比較 ③（不在 gold 引用率，G1 vs B8）
  有一部分來自「選得少」，報告必須與引用 P／R／F1 一起呈現；空集合案件在比例型 bootstrap 中分母為 0，依 eval.yaml 略過並計數。
- G1-fine 不做（CC-31）：項款層級只在資料卡描述比例。
- 人名殘留（CC-34 B-1）：parse_cases 的遮蔽規則沒涵蓋「(使)角色詞＋姓氏開頭 3 字＋動作／部位詞」句型。新句型掃描：
  已送出的 val_tune 20 案（Colab）與 B12 val 5 案（API）**0 筆**；test_t3_150 的 T3 輸入 2 筆（已在 T3 輸入層遮蔽後才產生資料包）；
  v1 其他切分的同類殘留（只計數、不升版本）：train 2 案、test（不在 test_t3_150）2 案、val_tune 0、calib 0。
  這些只存在本機的 v1 與 T1 計算中（T1 不送出任何文字）。掃描規則只涵蓋上述句型，殘留風險仍在（CC-7）。
- 其他已寫在 configs/final/eval.yaml 開頭的限制：維度不同（BOX d64、A15 d32、A1 d256）、val 上比較 ④ 方向不符、第二輪設計看過 val、
  val 全部是 2017 年職安署案件、1 個種子；以及 data/interim/frozen_aux/kg-v1_NOTES.md 的對齊檔說明。

## 已知問題／技術債
- osha-106-002-18（設施規則 a23 → 應為 a24）：已在 suspect20_dev 第 21 列判為「不一致」，不需要再判；gold 依規則不修改（2026-12-08 使用者確認）。
- ✅ 已處理（CC-23）：v1 對齊中間檔早於 norm_text 接線；v1 與 kg-v1 都使用凍結時的對齊檔，重跑版本不使用；限制寫在 data/interim/frozen_aux/kg-v1_NOTES.md（DATA_CARD 已凍結，報告時併入）。
- case_id 是檔內序號：3-1c 收回漏切的案件後，osha 有 229 個 case_id 位移（對照表 data/interim/cases/case_id_map_3-1c.csv；你核對過的 osha-104-003-131 → osha-104-003-132）。凍結 v1 後不再變動。
- NO_EVENT_DATE 由 182 → 186（新收回的案件中 4 案無日期；CC-6 照常排除）。
- 案件文字已知雜訊（寫進資料卡）：跨頁時插在句中的照片說明內容（例：「斷掉之桃花心木樹幹」）無法可靠判斷，保留；TYPE_TAB_MISMATCH 59 案（側欄是彙編分章，例：「其他11」下的溺斃），只標旗標。
- 類型名稱表 type_names.json（47 個）取自資料，含少數非類型值（例：「其他專門營造業」，來自欄位錯置），只用於整行比對側欄標籤，無害。
- check_progress 的 M3「引用解析人工核對（50 筆）」目前誤配到 alignment/alignment_review.md（樣式太寬）；M3 產生 review50.csv 時再收窄樣式。
- 歷史法規「所有條文」版面（COLUMNS，72 檔）內文無項號：項切分用行寬啟發式（旗標 PARA_SPLIT_HEURISTIC），交叉檢查一致率 99.8%（3977 條），項末行剛好滿行時會漏切（約 5%，見 format_notes.md §7）。
- SCANNED 附表 33 個（機械設備器具安全標準 20、異常氣壓 11 等），未 OCR；other 仍 21 個（多為掃描檔）。
- 17 條有 PDF「因條文排版無法完整呈現內容」提示（LAYOUT_NOTICE），公式／表格需人工對照。
- 附表無版本，一律綁最新版：舊事故的附表內容可能不正確（限制）。
- REFERS_TO 範圍上限 kg.range_max_articles=60：管理辦法 a81–a83「第十三條至第七十七條」15 筆只連兩端點（RANGE_TOO_LONG）。
- 公式 28 個 LAYOUT_UNRELIABLE（框線字元畫的根號／分數），不進抽查，需人工對照。
- ML 測試需要 tokenizers、transformers（已裝在 .venv，pyproject 的 dev extra 未含）。

## 待使用者執行（本機終端機／Colab）
- **U-1（12/10 早上；裁定器驗證；估 USD 0.16，上限 0.55）**：
  `python scripts/judge_citations.py --validate h3_40 --dry-run`
  `python scripts/judge_citations.py --validate h3_40 --allow-paid`
  `python scripts/status.py --brief`
- **U-2（p2 鎖定之後；各約 USD 3.2）**：`python scripts/run_t3.py --config configs/final_p2/t3p2_b12_rest.yaml --dry-run`
  → `--allow-paid` → `status.py --brief` → `python scripts/run_t3.py --config configs/final_p2/t3p2_b12c_rest.yaml --allow-paid` → `status.py --brief`
  （鎖定前 test 設定的 --dry-run 會被 guard 拒絕，是預期行為；B12C 的 val60 dry-run：60 案上限 USD 0.90，約 0.015／案）。
- ✅ 已完成（2026-12-08 Colab；2026-12-09 B12 本機，USD 0.072）：5-2 T3 val 第二輪（CC-30；runs/t3_r2_*_val；results/tables/t3_val.md）。
- **6-2 T3 test（已鎖定，可以執行；docs/plans/68 階段 3.3–4）**：
  1. 本機：`git push && git push --tags`（GitHub 上要看得到 61b3eaf 與 tag test-lock-t3）。
  2. **COMMIT_TEST＝61b3eaf**（61b3eaf83b41e5112cee8c6d705349bfecf19ef8，「P11: lock t3 configs」）→ Colab 格 2 的 `COMMIT`。
     之後的 commit（例：本則 PROGRESS 更新）也可以，但一律以 61b3eaf 為準，避免混淆。
  3. 上傳 `data/interim/colab/bundle_test.tar.gz`（2.07 MB）與 `bundle_test.tar.gz.sha256` 到帳號 B 的 `kg-gse-colab/bundles/`。
     sha256＝83ddaf1e4b10d4ba7baf438ab49986d6c66301f6855f414e12e6d033b21f903c；解壓後清單 `bundle_manifest/bundle_test.SHA256SUMS`（144 檔，含 t3_inputs.SHA256SUMS）。
  4. Colab：「中斷連線並刪除執行階段」→ L4 → 格 0–5（格 2 COMMIT_TEST、格 4 `BUNDLE = 'bundle_test.tar.gz'`，最後一行預期 150）
     → 格 T0 → T1（前 60 案：G1→B8→B11，約 30 分鐘）→ T2（qual）→ T3（續跑到 150，約 35–40 分鐘）→ T6（打包）→ 格 7。
  5. 本機 B12（與 Colab 同時）：
     `python scripts/run_t3.py --config configs/final_t3/t3_b12.yaml --split test_t3_150 --dry-run`
     `python scripts/run_t3.py --config configs/final_t3/t3_b12.yaml --split test_t3_150 --allow-paid --stop-after 60`（約 USD 0.87；開始前會預檢預算）
     `python scripts/run_t3.py --config configs/final_t3/t3_b12.yaml --split test_t3_150 --allow-paid`（續跑到 150；共約 USD 2.2）
  6. 12/10 11:30–12:00：附錄 A／B 取回 → 回覆 6-3。判定只看每案 done_at（含時區）≤ 2026-12-10T12:00:00+08:00。
- ✅ 已完成（2026-12-08，359 s，沒有 crashed）。**T1 test（鎖定後，只跑一次）**：`bash scripts/run_t1_test.sh test`（run_id 固定 t1_test；失敗會標 crashed，只能重跑同一指令從斷點續跑，不得改設定）。
  輸出 runs/t1_test/metrics.json、per_case_*.jsonl、g1_candidates_test_t3_150.jsonl。預估約 4 分鐘（calib 預演 201 s；test 368 案）。
- ✅ 已完成（2026-12-08 使用者執行；docs 57 s、峰值 3.28 GB）。**4-2a 句向量**（本機 RTX 5070 Laptop 8 GB；模型讀 models/Qwen3-Embedding-0.6B，fp16、max_length 1024）：
  ```
  python scripts/embed.py --what docs --batch-size 16                 # docs_ctx、docs_plain 各 6,240 筆（條 6,195＋basis 45）
  python scripts/embed.py --what cases --split train --batch-size 16  # 627 案
  python scripts/embed.py --what cases --split val_tune --batch-size 16
  python scripts/embed.py --what cases --split calib --batch-size 16
  python scripts/retrieve.py --split val_tune                         # 加入 B2 後重算 RRF 與 Recall
  ```
  - 工作量約 230 萬 tokens（文件端 180 萬，案件中位數約 500 tokens）。預估 GPU 共 5–10 分鐘（冒煙測試 batch 16：顯存峰值 2.8 GB）。
  - 截斷（> 1024 tokens）：docs_ctx 12、docs_plain 9、案件 train 20／val_tune 7／calib 9（約 4%）。
  - 中斷後重跑同一指令會從 data/interim/emb/<name>.parts/ 的 checkpoint 續算（每 500 筆一個檔）。
  - 顯存不足（CUDA out of memory）：改 `--batch-size 8` 或 `4` 重跑同一指令（已完成的 checkpoint 會保留；batch 大小不影響結果的順序）。
  - test 案件：/lock-final t1 之後才算（embed.py 會拒絕 test 開頭的 split）。

## 工作階段紀錄（新的寫在最上面）
- **2026-12-10 下午　W-19（Colab p2test 遺失與重跑）、P15-1 第 1 步（驗證）**：
  - 經過（log 檔名與 meta 時間是 Colab 的 UTC；括號內為臺灣時間）：1209_1938／1944（12/10 03:38／03:44）在 p2 鎖定（04:04）前執行，9 個設定全部被拒；
    1209_2023（04:23 起）＝遺失的那次（格 5 沒跑，runs 在 Colab 本機，9 個 run 都 done，執行階段閒置回收後 outputs 遺失）。
  - 重跑（使用者確認 W-19 後執行，同 run_id、commit eaa7e8b、L4）：1210_0356（11:56）誤按舊的 P2-4a，g1v2_rest 寫到 10 案；1210_0404（12:04）續跑到 28 案中斷，
    g1_rest 被開啟但 0 案寫入；1210_0408 空；1210_0409（12:09）無人值守格從第 29 案續跑 g1v2_rest，其餘 8 個 run 從 0 開始（第 1 案 done_at 都晚於 04:08 UTC）。
    最後一個 run 結束於 08:50 UTC（16:50）。part1 打包（fb3cc912…）是中途備份，不使用。
  - 驗證：colab_p2test_all_1210_0850.tar.gz 的 SHA256 32d9f164…32c1 與 .sha256 相符；解壓到 data/interim/colab_in/p2test/extract_all/，9 個 run 複製到 runs/
    （本機原本只有 B12、B12C）。`verify_runs.py` 0 錯誤（results/p2/verify_p2test.json）；p2test 目錄＝TEST_LOCK 的 11 個 p2 run_id；
    每個 run 的案件集合＝test_rest_218（218）或 test_t3_150（150），無重複；meta 的 git_commit＝eaa7e8b；GPU：Colab 9 個 NVIDIA L4、B12／B12C 本機（API）。
  - W-19 一致性（scripts/compare_p2test_logs.py → results/p2/w19_log_compare.md）：9 個 Colab run 的 n_done、h1、h2、parse_failure、avg_cited 新舊全部一致；
    新 log＝重跑 run 的 meta.metrics。log 只有非 gold 摘要（腳本遇到 gold 欄位會停止；沒有遇到）。
  - 81 B-5 與 notebook 的 P2-4 第 6、7–9 格開頭補 islink assert（第 1–5 格原本就有），並註明格 5 一定要跑。
- **2026-12-11　README 重現性**：README 改寫為四個重現層級（0 無資料：pytest、tools/verify_lock.py、check_report_numbers、check_refs；1 原始資料→資料集與圖譜；2 T1；3 T3＋付費 API；4 統計與報告）、repo 內容對照、鎖定機制、已知限制。在全新 clone（無 data/、runs/）上驗證：原本 5 個測試失敗、7 個報告數字找不到來源 → 修正：citations 內建別名補「職業安全衛生法施行細則」（與 aliases.json 相同，本機行為不變）、test_final_t1 在沒有 SHA256SUMS 時略過該斷言、新增 scripts/export_data_summary.py → results/data_summary_v1.json（只有計數）；修正後 clone：682 passed、26 skipped，394 個數字全部有來源。新增 tools/verify_lock.py（29 個鎖定設定檔的 SHA-256、鎖定 commit、本機凍結清單）。
- **2026-12-11　報告用語與數字一致性（docx 原地修改，不從 md 重建）**：使用者列的 8 項全部屬實並照改：表 3 P3 界限加負號（−0.05）；職安署資料一律稱「實例摘要」（§4.3、§4.5、§11），§4.3 改為「本研究使用的職安署實例摘要只到 107 年度」；§7.5 P2 末句；§8.5 冒號；§5.3 適用度分數（與 scripts/retrieve.py 的 φ 7 維、1/(60+r) 相符）；§4.1「無法取得事故日」；§9 RQ3「召回只有 0.286」；表 2「自由生成（Claude Sonnet 5.5）」。另依使用者同意加改 4 項：§4.2 補「去重前有具體義務引用的 1,275 案中」（2,956 ÷ 1,275＝2.32）；表 7 P3 列「vs 商用模型自由生成」；§8.2「原檢查報告」；§8.5 說明候選集合的零捏造來自對輸出的限制（開源模型過濾前 14 筆捏造，表 6）。只有這 13 段改變；PDF 18 頁；check_report_numbers 365 個數字，只有章節參照「7.7」無來源。
- **2026-12-11　P16-8 最終文字修正**：**docx 改以研究者手改版為準**（措辭、作者序上標、參考文獻擷取日期只在 docx；之後不要再以 tanet_build 重建，否則會蓋掉手改）。本輪直接在 docx 改兩句（§8.1「可能是事故後修正的內容（此比較也計入純文字的修正）」、附錄 B 第一句），其餘段落與表格逐字不變；附錄 B (4) 新文字已在 docx（與 W-19、CC-32 相符：Colab 輸入不含 gold，gold 比對只在本機）。report_tanet.md 同步這三處。Word PDF 18 頁。
- **2026-12-10 深夜　P16-7 最後修訂**：版本化反事實改寫（§8.1、附錄 A）：條號相同、概念相同、但事故日版本之後內容已修正 378 條次（40.7%；scripts/error_analysis_p2.py 的 norm_text：去行首項次編號、NFKC、刪空白與標點；55 組條文配對逐一檢視，皆為實際修正，項次編號差異已排除）；§8.1 加職安法召回句；第 1 頁：標題區與摘要區段前段後縮小（tanet_build）＋英文摘要依使用者給的短句，英文 Keywords 回到第 1 頁；check_report_numbers 跳過「（7.7）」這類節號交叉引用（394 個數字全部有來源）。Word PDF **18 頁**。
- **2026-12-10 深夜　P16-6 報告修訂三（docs/plans/86）**：新圖 1（候選空間巢狀集合；fig1_concept.png，原始檔 report/fig/src/fig0.*）、原架構圖移到第 5 章開頭為圖 3、錯誤分解改圖 4；中英文摘要、RQ2、貢獻 (2) 依 86 §2 替換；結論加設計原則段；8.1 去重、7.5 P2 主詞；「評估程序」原文移到附錄 B（附錄改 A／B 兩節；repo 網址核對 git remote）；新 §7.7 與表 9（scripts/error_analysis_p2.py → results/p2/error_analysis_p2.json、results/tables/t9_error_by_type.md；只讀既有逐案輸出、KG 與標籤，災害類型用 representativeness.canon）；版本化反事實：測試集 929 gold 條次，只用最新版本時 (b) 4＋(c) 2＝0.6%。tanet_build：單欄表先保留儲存格邊界再分欄寬、附錄不再強制換頁（分節段落 keep_with_next）。check_report_numbers 393 個數字全部有來源；check_refs 44 筆一一對應。Word PDF **18 頁**。
- **2026-12-10 深夜　P16-5 報告修訂二（docs/plans/85）**：作者區以研究者手改的 YAML 為準（雙主修為陳玟佑、陳柏宇；聯絡信箱公開，研究者決定；測試改為只允許第 1 個隸屬單位那一行有 email）；新增第 3 章「預備知識」（85 §4 原文）、第 9 章「結論」（RQ1–RQ3）；§4.1 改寫資料來源並加範圍聲明、§10 第一段「適用範圍」；章節 3→4…8→10、9→11 與交叉引用；Query2box 與 5 筆網路來源；參考文獻依首次引用重排（tools/check_refs.py，44 筆一一對應）；三個評估樣本名稱在 §4.3 定義並統一；圖 2 移到 §4.1 末；tanet_build：表名 keep_together、附錄另起一頁；check_report_numbers 修正多行 aligned 公式之後整段漏檢的錯誤（P16-4 起），現在 360 個數字全部有來源。6.3 核對：103 年度彙編有使用（訓練集 77 案，事故日 2014-07-07～2014-12-23）；110 年彙編為無條號格式（07_glossary、11 §8.3），未放入 data/raw；臺中市檔名年度 104–115。重大職業災害公開網網址取自 DATA_SOURCES.md（data.gov.tw/dataset/126835）。Word PDF **16 頁**。
- **2026-12-10 晚上　P16-4 版面修繕（docs/plans/84）**：新圖 1（系統架構）、圖 2（知識圖譜示意），原錯誤分解改為圖 3；84 的圖 3（盒子／CRC 示意）依 84 §1.5 因超過 15 頁而拿掉（檔案留在 report/fig/）；表 1b 改為一句文字（同時修正單欄跑版）；9 條公式改 aligned 單欄、無 {.wide}（式 (5) 第三行另以 $u_d$ 斷行）；括號改寫 84 §3.2 第 1–19 項＋自行判斷 3 處；標題區 tight()（tanet_build.py）；作者、單位、新關鍵詞。Word PDF **15 頁**。**待使用者**：email 是否進公開 repo（目前維持 {{聯絡信箱}}；84 文件內含 email，未 commit）；通訊作者 * 與信箱不一致（84 §4.2）。
- **2026-12-10 晚上　P16-2 轉檔**：圖 1 PNG（graphviz 300 dpi）；tanet_build → report/KG-GSE_TANET.docx（公式 10 條：式 (5) 拆成兩條、z_x 與 c 的範圍移到正文；多欄表格 2、3、4、5、7 改跨欄）；Word（scripts/docx_to_pdf.ps1）→ report/KG-GSE_TANET.pdf：**14 頁**（正文到第 9 章約 12 頁、參考文獻第 13 頁、附錄第 14 頁）；Word 開啟無錯誤；PDF 無內部代號；作者、單位、email、第 9 章背景保留佔位字。本機沒有 LibreOffice，PDF 由 Word 產生；逐頁 PNG 在 data/interim/tanet_pages/（不進 git）。**超過 W-15 的 10–12 頁 → 待使用者決定刪減方式**。
- **2026-12-10 晚上　P16-1 修正（使用者裁決）**：P2 改寫為「差異同時來自候選來源與解碼方式；相同幾何候選下（事後，G1v2 vs B8C）約束解碼的非標註引用率仍低 0.071 [0.033, 0.110]」（報告 6.5、7.1、7.5；draft_phase2 §2、主結論）；表 6 刪嚴格精確率欄、6.5 補過濾前嚴格 P 0.517；[38] Wilson1927（△）；A1 表註「不作方法間比較的依據」；+0.065 標探索性；Q9 補「調參集上幾何項與召回特徵對同案排序的貢獻約各半（0.48）」——來源 results/t1_val_tune.json 的 results.BOX.contrib.share_std_g（scripts/summarize_t1.py）；Q14 補「平均每案不到 1 條」；Abstract 加 B12C 句。使用者的摘要替換文字沒有貼上（訊息中只有佔位字）→ 中文摘要維持現行版本，待使用者提供。revert 0c552c6。
- **2026-12-10 晚上　P15 收尾與 P16-1**：draft_phase2.md（S1＋P3 ✓；使用者指定的 4 點）；表 8 加事後比較 G1v2 vs B8C（未登記）；報告第 6–8 章、摘要、Abstract、附錄；80 §1 的 17 個質疑逐條對照（Q7 補「第一階段結果不改」）；圖 2 報告版（用語依 76 §1.1、無內部代號）。
- **2026-12-10 傍晚　U-3 與表 9**：使用者執行 U-3（192 案、548 條全部裁定，USD 1.36；帳本累計 9.93–9.94）。judge_eval_p2.py → results/p2/judge_eval.json；表 9（t9_judge.md，κ 0.585 → 附錄）：裁定後精確率 G1v2 0.897、B8 0.845、B8C 0.856、B12 0.991、B12C 0.980；誤用率 G1v2 0.095、B8 0.120。W-20（P15-e (a)、單一評分者）寫入 DECISIONS；表 8b 表頭照使用者措辭。
- **2026-12-10 下午　P15-1 計分與統計**（scripts/run_p15_1.sh 一次重現）：score_t3 --stage p2（rest 8 方法＋B8F、B12F＋B8C、B12C 過濾前；t150 3 方法）；
  本機重算的 pred 與 Colab run 記錄的 pred 逐案相同（G1v2、B8、B8C、B12C、B8C t150 抽查）。evaluate_p2.py（P1–P3＋Holm、探索性 3 組、source × period、
  t150 事後成對差）→ results/p2/eval_p2.json；make_tables --stage p2 → 表 8、8b（表 10 重產生後不變）；fig3_error_decomp_p2.py（錯誤分解＋圖 3）；
  plot_tail_recall --out（圖 4）。裁定 dry-run（不呼叫 API）：192 案、548 條，估 USD 1.36。沒有任何付費呼叫、沒有推論。
- **2026-12-10 夜　P15-0、P16-0（使用者睡覺期間）**：
  - P16（97801f0）：report/report_tanet.md 第 1–5、9 章；方法公式逐條對照程式（修正 76 §2.3：c、w、z 是兩層前饋網路而非線性；φ 共 7 維；
    包含損失含「款⊑a6/p1」「項⊑條」與兩種負例；G1 的證據卡是整個 CRC 集合、B8C／B12C 才限 15 張）；文獻依 82 編號；check_report_numbers.py。
  - P15 P0（2d58fd4）：train_t1 抽出 fit()；t1_rolling.py（24 次訓練）；F2 重現第一階段 BOX、A1 的逐 epoch 歷程（逐位元相同）。
  - P15 P1（91beca1）：種子變異（+6 次訓練）、加權 CRC（conformal.crc_lambda_weighted；test 事後只讀特徵與鎖定輸出，未加權 λ̂ 重現 0.97／0.985）、表 10a–10c。
  - P15 P2（00fc644）：結構化階層盒子、X_hard（新句向量只算 train／val_tune／calib）；表 10d、10e。
  - 沒有任何付費呼叫；沒有 test 推論；沒有動 configs/final*、data/interim/t3*、runs/t3p2_*。
- **2026-12-10 上午　p2 鎖定**：使用者回覆「鎖定」→ `lock_final.py --stage p2`（TEST_LOCK 的 t1、t3 stage、configs、run_ids、頂層 locked_at／git_commit 逐項不變）；
  `make_colab_bundle.py --stage p2test` → bundle_p2test.tar.gz（SHA256 9b58eb53…2815；sha256sum -c OK；不含 gold）。
- **2026-12-10 上午　P14-1（74 §3）**：colab_p2val_1209_1945.tar.gz（SHA256 f2c9a2fd…4361，與 .sha256 相符）放到 data/interim/colab_in/p2val/；
  內容＝7 個 p2val run（meta＋outputs）＋logs/p2val_1209_1824.log，沒有 p2test。7 個 run：status done、60／60 案、split val_tune、
  config_sha256＝目前 configs/t3p2、q_end／min_k／max_k／η 與設定檔一致、案件集合＝val60、git_commit ccf8764、L4。
  本機 score_t3（新增 val60 的 gold 來源＝v1/val_tune）重算的指標與 Colab 印出的一致。scripts/summarize_p2val.py → results/p2/t3_val60.md／.json。
  選定設定 5 → final_p2 的 G1v2、B11v2、G1v2a1q（rest／t150）填入；eval_p2.yaml 開頭加選定理由、κ、兩條已知限制。
  notebook 加 P2-0（`assert os.path.islink('/content/kg-gse/runs')`），P2-3、P2-4 的程式格開頭也加同一檢查；68 附錄 C 同步。
  事件：12/09 晚 Colab 誤跑 P2-4（p2 未鎖定）→ 全部被拒絕；val 的 7 個 run 因格 5 未執行而寫在 Colab 本機，使用者用自行加的 P2-3b 複製到 Drive 後打包。
- **2026-12-09 23:30 → 12-10 01:45　P14（74 §2.1–2.9）**：W 系列與新題目（W-16）；G1v2（min_k、empty_reason、t*＝0.30）；
  test_rest_218／val60 切分；t1_export_p2（只匯出、逐案斷言通過）；p2 的 T3 輸入與清單（t3p2_inputs 152 檔、t3p2_sources 9 檔）；
  人名掃描 0 新命中；B8C／B12C／事後過濾（none 與第一階段逐位元相同）；零成本事後結果（表 4F、錯誤分解、相同涵蓋率、長尾、版本轉換）；
  裁定器（假 provider 測試）；p2 鎖定機制與 final_p2 草稿（TBD）；Colab P2 段落、bundle_p2val、68 附錄 C；滾動驗證 F1／F2 準備。
  commits 76e83f9 … c6201cb；沒有任何付費呼叫、沒有在 test_rest_218 上跑任何 T3 推論。
- 2026-12-09 7-2／7-3：表 4 加入 G1 vs B11（P／R／F1 成對 bootstrap，探索性）與 T3 的 source × period；表 2m、3 定稿（數字不變）。錯誤案例 3 例（scripts/make_error_cases.py → data/interim/error_cases.md，不進 git；摘要為 Claude 依條文內容所寫，待人工確認）。草稿：draft_results、draft_discussion 新增；draft_method／data／limitations 的 placeholder 已填（只剩 draft_results 的 h3_40 11 個）。68 開頭加註「附錄 A 由 notebook 格 T6 取代」。
- 2026-12-09 6-3：驗證 5 個 T3 test run（G1／B8／B11 150、qual 37，commit 61b3eaf；B12 150，本機；設定雜湊都符合 TEST_LOCK；每案 done_at 含時區且早於截止）→ `bash scripts/run_m7.sh test`（判定 test_t3_150，results/t3_sample_decision.json）。主要比較 ①②③ Holm 拒絕 H0，④ 不拒絕（方向不符，與 val 一致）。h3_40：G1 15 筆（CC-33 全取）＋B8 20 筆＝35 筆（data/interim/human_eval/h3_40.csv；key.csv 不給評分者）。qual3：taichung-112-029-01、osha-107-002-100、taichung-109-004-01。V-09 同期來源比較（表 7，train＋val）完成。表 6 分類改由資料本身建立（CC-35）。notebook 格 T6 加 RUNS 變數＋打包前後檢查。作廢的打包檔 colab_test_1209_0347 未使用。
### P12–P13 2026-12-09 夜（使用者睡覺期間）｜M7 工具、預演、草稿骨架
- 完成（每項都跑全套 pytest 後 commit）：
  - c4ce672：scripts/run_m7.sh（test｜rehearsal）、verify_runs.py、evaluate.py（4 項主要比較＋Holm、探索性 a–d、source×period 2×2〔n<10 不報 CI〕、T3 點估計）、
    make_tables.py（表 1、2、2m、3、4、5、6；H1／H2「比率（筆數）」；比較 ③ 與 P／R／F1 並列）、score_t3.py（--decision、--per-case-dir）。
    預演：`bash scripts/run_m7.sh rehearsal`（T1 用 runs/rehearsal_calib；T3 用有 done_at 的 smoke_tr_* val run；輸出 data/interim/rehearsal_m7/，不寫 results/）。
  - a5010f6：sample_h3.py（CC-33）、merge_h3.py（Wilson CI、兩位評分者 κ）、docs/human_eval/README_評分說明.md（三類定義＋虛構例子）、make_qual3.py；val 預演通過。
  - 9d40ea4：representativeness.py（表 6：test vs 公開網 107–115，TVD 0.076，無占比 ≥1% 的缺類型）、export_fig2.py（圖 2：升降機標準第 8 條，8 節點 11 邊）、
    results/figures/fig1_architecture.md（Mermaid）。
  - 0ab470e：results/draft_method.md、draft_data.md、draft_limitations.md（test 數字全部 {{placeholder}}；主張限定條文引用層面；不含原文、人名、事業單位名稱）。
- 沒有碰任何 test 輸出、沒有執行任何 test 開頭的 split、沒有呼叫付費 API（smoke_tr_b12 全部命中快取，0 元）。
- 程序：0ab470e 是在全套 pytest 通過後又改了 draft_data.md 兩行文字才 commit；之後重跑全套仍為全綠（514 passed）。
### P9 5-1c 2026-12-08｜requirements-colab 固定版本
- 固定 transformers==5.24.1、tokenizers==0.23.3、huggingface-hub==2.6.0（本機冒煙測試的版本）；accelerate 本機沒有安裝、無版本可固定，不固定；
  其餘間接相依不列、不固定。notebook 格 3 改為一般 pip install（不加 --no-deps）。乾淨 venv `pip install --dry-run` 解析成功（64 個套件、無衝突）。
- docs/plans/63–67 納入 git。
### P9 5-1b 2026-12-08｜Colab 雙帳號（67）、requirements-colab、CC-29
- CC-29（B12 不送 temperature、拒答計入解析失敗、不換模型）寫進 DECISIONS。
- notebooks/colab_t3.md 依 67 第 4 節（方案甲）／第 5 節（方案乙）改寫，寫入實際參數：`--split val_tune`、`configs/t3/<方法>_val.yaml`。
  與 67 的差異（以 notebook 為準）：格 5 用 `snapshot_download('Qwen/Qwen3-8B')` 下載到 HF_HOME=/content/hf（67 用 local_dir，會讓 run_t3 重複下載）；
  格 4 另驗證 tar 檔本身的 .sha256。
- bundle 雜湊清單改放 `bundle_manifest/bundle_val.SHA256SUMS`（改程式，與 67 格 4 一致）；重建後 tar 檔 sha256 78cdff62…。
- requirements-colab.txt（不列 torch）：乾淨 venv `pip install --no-deps -r` 驗證可 import transformers（5.27.0）、AutoTokenizer、
  apply_chat_template(enable_thinking=False)、snapshot_download、kggse.t3／labels／llm_client；accelerate 需 torch，只確認已安裝。
- run_t3：runs 為 Drive 符號連結時寫入目標（目標不存在＝Drive 沒掛載 → 停止）；append_jsonl 每次寫入後 flush＋fsync；
  依 transformers 版本選 dtype／torch_dtype 並檢查實際 dtype；meta 記錄 transformers、torch、GPU 版本。
### P9 5-1 2026-12-08｜run_t3、B12、Colab 資料包與 notebook（不碰 test）
- src/kggse/t3.py（選項字串「法規名第N條」、證據卡＝條文全文含項款編號＋附表摘要、不顯示 q、提示、解析、H1／H2 判定）；
  scripts/run_t3.py（g1｜b11｜b8｜b12｜qual｜g1_fine；每 10 案 append、可續跑；test 需 /lock-final t3、run_id 鎖定、不得 --limit／換模型）。
- gen_select：continuation_logprobs_cached（前綴 KV cache 共用；預設逐一續寫＋cache 裁回前綴，不複製 cache）。fp32 下與不共用版本差 3e-5（< 1e-3）；
  bf16 下差約 0.15（精度誤差），最高分選項相同。本機 0.6B：每案 24.6 s → 10.9 s。transformers 5.24 的 cache 參數改名與 crop 負數語意都已相容。
- scripts/make_t3_inputs.py → data/interim/t3/val_tune/（20 案 seed 20261127；few-shot osha-103-003-149、osha-104-003-25；卡片 79 張）。
  G1 候選＝final t1_box_phi 的 Platt＋λ̂ 套在 val_tune 分數上（平均 9.25、最多 32 條）；B8＝RRF 前 10。
- scripts/make_colab_bundle.py → bundle_val.tar.gz（1.93 MB；143 檔；檢查：test 0、人名 0〔13 個確認姓名＋規則〕、身分證 0）。
  乾淨環境模擬（只有 git 檔＋資料包）跑 B8 1 案成功。notebooks/colab_t3.md 8 格。
- B12：llm_client 加 omit_temperature 與 stop_reason；Sonnet 5.5 定價已在官方頁確認（$2／$10 per MTok）。dry-run：5 案上限約 USD 0.08。
- 冒煙測試（Qwen3-0.6B、3 案）：G1、B11、B8 流程與輸出格式正常（run smoke_*，不計入正式結果）。
### P11 6-1 2026-12-08｜/lock-final t1 → T1 test（只跑一次）
- 鎖定：results/TEST_LOCK.json（12 個設定、run_ids t1→t1_test、aux_manifests t1_inputs）；審查報告 results/audit_lock_t1.md；commit db0c1ea、tag test-lock-t1。
- 備份：backups/t1_lock_2026-12-08/（30 檔、47.18 MiB；checkpoint 7、訓練設定 7、final 12、TEST_LOCK、雜湊清單 3＋SHA256SUMS）；.gitignore 加 backups/。
- T1 test：bash scripts/run_t1_test.sh test → run t1_test done（begin 45、embed 141、universe 17、retrieve 42、infer 114，共 359 s；續跑 0 次）。
  test 全集天花板 929/929；29 個版本組合。點估計 results/t1_test_point_estimates.json。
- G1 候選（test_t3_150 的 BOX＋φ CRC 集合）：150 案，平均 10.76、中位數 9、1–44；> 20 條 16 案（依 CC-26 不裁切，max_k 8）。
- check_progress --deep：TEST_LOCK 一致、輸入清單一致、只有指定的 test run、沒有在鎖定前跑 test、test runs 使用已鎖定設定，全部 ✅。
### P7 4-4b 2026-12-08｜鎖定前審查（leakage-auditor）與第 1–3 點修正（仍未鎖定）
- 審查：沒有阻擋鎖定的問題；5 點注意事項。使用者選 A：鎖定前修第 1–3 點。
- 1 唯一 test run：TEST_LOCK 新增 run_ids（t1 → t1_test）；common.guard_split 檢查唯一 run_id、該 stage 沒有完成的 test run、
  mode＝begin 時 meta 不存在或 crashed、mode＝step 時必須 running。新增 kggse.stages.test_run（begin／crash）；run_t1_test.sh 先 begin、
  失敗時 trap 標 crashed（寫明步驟與 exit code）；每一步帶 --run-id。
- 2 infer_t1 對每個 configs/final/t1_*.yaml 呼叫 require_test_lock（比對 TEST_LOCK 中的雜湊）。
- 3 data/interim/frozen_aux/t1_inputs.SHA256SUMS（154 檔：registry、法規 JSON 133、hier_pairs、node_texts、node_ids、nodes_ctx、
  docs_ctx(_ids)、doc_ids、geo.yaml、retrieval.yaml、本機句向量模型 11 檔）；scripts/lock_final.py 把它的雜湊寫進 TEST_LOCK 的
  aux_manifests；guard_split 與 check_progress --deep 都驗證。
- 4、5 點寫進「報告用：限制」。calib 預演重跑通過（201 s；CRC FNR 不變）。
### P7 4-4 2026-12-08｜T1 final 設定、eval.yaml、test 管線預演（未鎖定）
- scripts/make_final_t1.py → configs/final/t1_*.yaml 11 檔（主要 8＋探索 3）；數值取自 results/t1_val_tune.json（k、Platt、λ̂），
  記錄 checkpoint／訓練設定／data-v1／kg-v1／句向量／retrieval.yaml 的 SHA256。configs/final/eval.yaml 由草稿定稿（草稿刪除）。
- 管線：scripts/run_t1_test.sh（embed → universe → retrieve → infer_t1）；每步 split 為 test 開頭時呼叫 common.guard_split
  （TEST_LOCK＋eval.yaml 雜湊、不得 --limit）。infer_t1 逐檔核對 SHA256，輸出 metrics.json、per_case_*.jsonl、g1_candidates_<subset>.jsonl。
- calib 預演（runs/rehearsal_calib/）：embed 101 s、universe 2 s、retrieve 8 s、infer 65 s，共 176 s；句向量與既有檔完全相同、
  前 50 候選 125/125 相同、各方法 CRC FNR 與 val 階段的 calib 值相同。紀錄：results/t1_rehearsal_calib.json（只有耗時與核對）。
- checkpoint 在 runs/（gitignore）：鎖定後不可刪除或覆寫，infer_t1 會以 SHA256 檢查。
### P7 4-3b 2026-12-08｜第二輪（召回特徵 φ、B5、有約束的包含損失；CC-26～28）
- retrieve.py 重構成 Scorer（逐案計分）＋phi_features；重跑三個 split 的候選檔與原檔逐位元組相同。train_t1 建 φ 時核對前 50 名與候選檔一致。
- 第二輪 6 組（每組 62–83 s）：B5 0.481；BOX ① 0.571、② 0.584（選 ②）；A1 ① 0.634（選）、② 0.591；A15 0.498。
- 事前規則：BOX 0.584 ≥ B5 0.481 → 以 BOX＋φ 為本方法進 4-4。最佳 baseline（CC-27，top-k）＝B1 0.504。
- 比較方向（top-k，描述）：1 BOX vs B1 +0.080、2 BOX vs A15 +0.086 符合；4 BOX vs A1 tail-F1 0.582 vs 0.705 不符合（A1 的 ex-F1 也較高：0.634）。
- 包含機率（BOX）：bracket 正 0.953、括號款負 0.019（CC-28 a 有約束力）；條⊒項 正 0.482、負 0.461（CC-28 b 幾乎沒有區分力）。
- G1 候選＝BOX＋φ 的 CRC 集合：平均 9.90 條（calib FNR 0.089、val FNR 0.120）。eval 草稿：configs/eval.draft.yaml。
### P7 4-3 2026-12-08｜全節點句向量、5 折候選、T1 訓練（停損規則觸發）
- 前置 A：embed.py --what nodes → nodes_ctx.npy 37,876×1024（沿用 docs_ctx 6,240、新算 31,636、截斷 3、119 s、峰值 2.48 GB）。
  graph_agg 7 個關係鍵在真實圖上都有鄰居（depth=1 平均鄰居：HAS_PART 2.45、HAS_PART^-1 1.00、REFERS_TO 2.65／^-1 1.66、DELEGATED_BY 1.32／^-1 3.86、SAME_CONCEPT 2.98）。
- 前置 B（CC-25）：train 的 B0／共現改 5 折（dup_group，seed 20261127）；train RRF R@50 0.987 → 0.966（共現 0.986 → 0.859）。
- T1：scripts/train_t1.py（可續跑；鄰居平均預先計算，graph_agg.forward_precomputed）、src/kggse/t1.py（負例、Platt、top-k、CRC）、
  scripts/summarize_t1.py → results/tables/t1_val_tune.md。configs/t1/*.yaml 共 10 組（BOX 3、A1 3、A15 3；BOX T=0.1 勝 → depth=all 第 3 組）。
  每組 41–59 秒（RTX 5070 Laptop）。CRC α=0.1 全部可行（λ̂ 0.97–0.985）。
- 停損：BOX 最佳 0.332 比 A1 0.384、RRF 0.442 都低 > 5 個百分點 → 停下回報。
### P6 4-2b 2026-12-08｜召回定案（CC-20）
- 句向量核對：docs_ctx／docs_plain 6,240×1024、cases train 627／val_tune 125／calib 125；ids 與 doc_ids.json、v1 split 順序完全一致；全部單位長度、無 NaN；
  截斷 docs_ctx 12、docs_plain 9、train 20、val_tune 7、calib 9（與 4-2a 預估相同）。
- retrieve.py（含 B2）跑 train／val_tune／calib → candidates_{split}.jsonl 定稿（前 100）；B2-plain 跑 val_tune、train（_plain 檔，只作消融）。
- val_tune R@50（全部 gold）：B0 0.762、B1 0.879、B2 0.789、共現 0.866、RRF 0.972（無 B2 時 0.963）；尾部 RRF 0.941（無 B2 0.901）。B2-plain R@50 0.786、RRF 0.978。
- 決定（decide_retrieval.py）：R@30 0.928、R@50 0.972 → K=50；R@K ≥ 0.9 → α=0.1 → configs/retrieval.yaml、DECISIONS CC-20。表：results/tables/t1_recall_val_tune.md（scripts/make_recall_table.py）。
- check_progress M4：候選檔項目收窄為三個定稿檔。
### P6 4-2b 準備 2026-12-08｜句向量尚未產生，召回未定案
- 收到 4-2b 時 data/interim/emb 沒有任何 .npy（embed 尚未執行）→ 不定案。先完成：retrieve.py 分層召回（全部／頭／尾 × 全集內 gold／全部 gold、依 source）、
  Recall@{20,30,50,100}、--doc-text plain（B2-plain）；scripts/decide_retrieval.py（K、α 事前規則；沒有 B2 時拒絕）；check_progress M4 加句向量與 retrieval.yaml。
- val_tune（無 B2）R@50：RRF 全部 0.963、頭 0.984、尾 0.901；tail＝91 個 gold 條文中 46 個（50.5%，切點頻率 3，含 train 未出現 16 個）。

### P6 4-2a 2026-12-08｜候選全集、句向量 CLI、召回
- kggse/candidates.py＋scripts/build_candidates_universe.py：U(事故日)＝obligation／structure／parent 法規、各條依 CC-9 綁版本、扣除職安法 BASIS（6、51）／MANAGEMENT（20、21、23、25、32、34）／PENALTY（40–49）。
  train／val_tune／calib 的事故日共 7 個版本組合，全集 2,054–2,252 條。上限：三個 split 的 gold_specific 100% 在全集內（gold 與全集用同一套角色與類別規則）。
  文件端 doc_ids：2014-07-03 至 as_of 任何事故日可能出現的條文 6,195＋basis 45（不讀案件）。
- scripts/embed.py：可續跑（每 500 筆 checkpoint）、拒絕 test*；冒煙測試（--limit 20，真模型）通過：L2＝1、1024 維、顯存峰值 2.8 GB。正式執行交給使用者。
- kggse/retrieval.py＋scripts/retrieve.py：BM25 自行以稀疏矩陣實作（bm25s、rank_bm25 都未安裝；公式同 BM25Okapi）；共現 π(p) 加 0.5 平滑。
  val_tune（無句向量）：B0 R@20/50/100＝0.683/0.762/0.872；B1 0.825/0.879/0.911；共現 0.782/0.866/0.923；RRF(B1＋共現) 0.912/0.963/0.971。

### P6 CC-24 2026-12-08｜母法內部結構配對
- hier_pairs.jsonl：bracket 129＋structural 42（職安法 3 版本 × 14 款 ⊑ a6/p1）。括號配對的款 a6/p1/s5、s3（2013-07-03 版）都有對應的結構配對。node_texts 重產（3 個版本的 a6/p1 改用 CC-22 文字）。

### P6 4-1b 2026-12-08｜括號層級包含對、kg-v1 快照、CC-21～23
- CC-21：count_hier_pairs 改為同一括號層級（cases_labeled 的 citations 區塊；只用 v1 train）。新舊：配對 374 → 129（全部 814 → 260）；
  涵蓋 specific concept 126 → 117；basis 節點 9 → 3（a6/p1 116 對、a6/p1/s5 10、a6/p1/s3 3）；train gold 有包含對 90.6% → 71.3%。
  a20／a23／a32 不再出現；非 a6 的配對只有 5 個（a10/p1、a10/p3、a16，各 1 案），都未達 ≥ 2（hier_nonA6_blocks.jsonl）。舊檔改名 *_caselevel_superseded。
- CC-22：kggse/node_text.py（basis_text、part_text、plain_text，全部 NFKC）；basis_nodes.jsonl 改用它。
- CC-23：kggse/frozen_aux.py＋scripts/freeze_kg_snapshot.py → kg-v1.SHA256SUMS（80 檔）；build_kg、align_versions、make_article_effective_overrides 預設拒絕覆寫（--force）；
  check_progress --deep 加「kg-v1 雜湊一致」。補充限制 frozen_aux/kg-v1_NOTES.md。
- 4-2a 文件端：scripts/make_node_texts.py → data/interim/emb/node_texts.jsonl（條 8,390、項 12,019〔其中 1 個母法依據〕、款 15,650、目 1,775、母法款別 42，共 37,876）、docs_plain.jsonl（8,390）。
- graph_agg：has_part_depth（1＝直接子節點，預設；"all"＝遞移閉包）。v1 圖上閉包時，8,165 個有子節點的條中 2,988 個的「項」權重 < 0.5（被款、目稀釋）；depth=1 時項權重＝1。4-3 只在 val_tune 比較兩者，計入 3 組額度。

### P6 4-1 2026-12-08｜graph_agg、點模型、指標、包含對、CC-19
- CC-19：data.yaml 的 concept_min_score 刪除，改 alignment.{keep_tau 0.35, same_number_bonus 0.15, review_below 0.5, split_tau 0.5}；version_align.align_params 讀取。
  HEAD 程式與新程式輸出逐檔相同。另發現 v1 的對齊中間檔早於 norm_text 接線（見待確認）；interim 已還原成凍結時內容。make_datacard 在 v1 已凍結時拒絕覆寫。
- src/kggse/graph_agg.py：RelMeanAgg（1 層、關係平均、無注意力）＋build_adjacency（torch.sparse COO；HAS_PART 遞移閉包；SAME_CONCEPT 經 Concept 節點收縮成條↔條，對稱所以不另給反向 W；端點不在 index 時沿 HAS_PART 上升）。
  真實 v1 圖（條＋項＋款＋目＋母法款別 37,876 節點）：7 個關係矩陣，建構 0.3 秒，d=1024 前向 1.9 秒（CPU）。
- geo.py：PointApplicability（A1）、hierarchy_loss_point；configs/geo.yaml 存預設值（log_vmax 0.0、λ1 0.1、λ2 0.01 等），volume_loss 未給 log_vmax 時讀它。
- metrics.py：tail_labels（以 concept 計頻，同頻一起歸入，回報實際比例）、tail_f1、paired_bootstrap_ratio（兩邊分母 0／一邊分母 0 分開計數並略過）、paired_bootstrap(lower_is_better)、wilson_ci、cohen_kappa、parse_failure_rate。
- scripts/count_hier_pairs.py（只用 train）：配對 374（共現 ≥ 2；全部 814）、涵蓋 specific concept 126／222、basis 節點 9 個（a6/p1 123 對、a23/p1 101、a32/p1 84、a20/p1 46、a6/p1/s5 14…），
  train gold 出現 1,381 次中有包含對的 1,251（90.6%）。9 個 basis 節點都在 legal_nodes，但都沒有 text_with_context（→ derived_text，待確認）。
- check_progress M4：加 graph_agg＋測試、hier_pairs。

### P5 3-4 2026-12-08｜CC-15～CC-18、資料卡定稿、凍結 v1
- CC-15：test_t3 分層＝（period × 災害類型整數代碼）；缺代碼 → 名稱對應（2 案）。另修 test_t3_60：原本依層輪流取（各類型平均，
  墜落只 6/60），改為各時期內比例分配（墜落 28/60）；ge2019 30。test_t3_150 與前版重疊 71、test_t3_60 重疊 20。
- CC-16：concept_min_score 這個鍵沒有程式讀取；實際規則＝版本對齊相似度 ≥ 0.35（同條號指派時 +0.15）；0.35–0.5 只標 NEEDS_REVIEW。
  a29-5（0.4418）因此連結。test gold 的跨版本 concept 連結 104 組中，鏈上最低分 < 0.5 的 1 組。行為未改，只寫進資料卡與 data.yaml 註解。
- CC-17：VERSION_TEXT 取代 SUSPECT_VERSION（≥ 6 字只見於非事故日版本；4 字片段、不要求順序；只比對報告檔案年度次年年底前的版本）。
  t1b：CONSISTENT 3013／3023（99.7%）、SUSPECT_NUMBER 3、VERSION_TEXT 1（taichung-108-002-01）、UNVERIFIABLE 6。
  新出現的 SUSPECT_NUMBER osha-106-002-18（a23 vs a24）不在 suspect_v3（未人工判定）。
- CC-18：(c) 跨法規 REFERS_TO 依來源條（項）施行日（CC-9 覆寫）選目標版本，目標也須已施行：103 條邊改連（多為 2026-06 子法 → 職安法@2026-07-01）。
  (a)(b) 圖譜原本就有項款節點文字與列舉沿用的邊；是 sample_align_check 沒帶出（只查到項層文字、依參照字串分組），已修，refers_check10 補 target_text／continuation_ids。
- 漏寫「條」（「第25第1.2項」）：32 處；gold_specific +2（osha-104-002-125 設施規則 a292、taichung-108-001-01 營造標準 a18）、gold_basis +6 案。
- check_progress --deep 的切分互斥原本讀不到 splits_v1.json（巢狀 "splits"）→ 修正並加 t3 前綴檢查。test_leakage 加凍結檢查（雜湊、cases_v1、圖譜禁邊）。
- 凍結：inventory → pytest → scripts/freeze_data.py v1（12 檔）→ check_progress --deep 4 項全 ✅ → tag data-v1。leakage-auditor 未跑（使用者裁決：M3 以 test_leakage＋--deep 為準，M6 /lock-final 再審）。
### P5 3-3 裁決 2026-12-08｜CC-12～CC-14、核對器三項修正、人工檔
- CC-12：article_effective_overrides.yaml status: final（產生器 --status；預設沿用現有 status）。條目不變（173／144）。
- CC-13：data.yaml dedup.manual_same（3 組）＋ same_title_min_jaccard 0.5（同事故日＋正規化案名相同）。合併 26 → 31 組（跨來源 19 → 23）；
  自動規則新抓到 2 組（osha-104-003-65＝taichung-104-001-01、osha-107-003-20＝taichung-107-001-01；兩者災害類型欄寫法不同，所以不同區塊）。
  dedup_review 0 對。切分：train 629 → 627、test 370 → 368（val 不變）；test 29.56%、val 20.08%；test_t3_60 ge2019 30。
- CC-14：split_rule.val_accepted → 診斷改記 accepted: CC-14，不再標 VAL_FRAC_OUTSIDE_RANGE。
- 欄位殘字（3-3 發現）：cases._name 去掉重複的段落標題、「(含分類號碼)」、黏在後面的下一段標題；改了 7 案的 accident_type／agent。
- 核對器修正 1：「暨第N條」沒寫法規名 → 職安法（LAW_JI_IMPLICIT_PARENT）：3 筆引用（osha-106-003-76 ×2、osha-105-002-57）；
  gold_specific 2955 → 2954（移除錯的「設施規則 a6」）。
- 修正 2：每個括號只配「上一個括號之後」的文字（原本同一列舉項的文字全配給最後一個括號、前面的括號沒被核對；
  而且條文原文的「一、二、」各款被當成報告列舉切掉，只剩最後一款）；再依空行與多個「雇主…」句切單句，取最像的一句；
  最像的仍 < pair_min（0.15）→ PAIRING_UNCERTAIN（本次 0 筆）。
- 修正 3：句子在 cited 項款的逐字覆蓋率 ≥ 0.9 → CONSISTENT；SUSPECT_VERSION 另需句子在其他版本覆蓋率 ≥ 0.9。
- t1b：配對 2,929 → 3,021；CONSISTENT 96.4% → 99.6%；SUSPECT_NUMBER 14 → 4；SUSPECT_VERSION 6 → 1；UNVERIFIABLE 85 → 6。
  主要來自修正 2（UNVERIFIABLE 78 筆原本是「...。」之類的殘句）；逐字覆蓋率只救回 3 筆。
- suspect20_v2 → suspect20_v2_superseded.csv（判定保留；12 筆「一致」中 11 筆現在 CONSISTENT；4 筆「不一致」中 2 筆是 106-003-76 的解析錯誤、已修正，
  另 2 筆（taichung-108-002-01 版本、osha-104-003-15 漏「之1」）仍 SUSPECT）。
- 人工檔：suspect_v3.csv（4 筆，3 筆也在 v2）；scripts/sample_align_check.py → align_check10.csv（從 69 個 concept 中「內容有變」的 24 個抽 10）、
  refers_check10.csv（internal 4、relative 3、external 3）。
- 3-4 骨架：scripts/make_datacard.py（草稿 DATA_CARD.md，人工欄寫「待填」）；check_progress M3 加入 suspect_v3、align_check10、refers_check10、DATA_CARD。未 freeze。
### P5 3-3 2026-12-08｜去重、切分、洩漏測試
- scripts/make_splits.py → data/processed/v1/{train,val_tune,calib,test,test_t3_150,test_t3_60}.jsonl、splits_v1.json；
  data/interim/cases/{dup_groups.csv,dedup_review.csv,splits_report.json}。
- 去重文字先去掉去識別化寫法（罹災者／○○、民國、標點與列舉）：原本 osha-106-003-64 × taichung-106-003-01 只有 0.63（落在檢視帶），處理後合併為 dg0939。
- 結果：合併 26 組（跨來源 19 組；保留 osha 14、taichung 5）；檢視帶 3 對；收錄 1,249 案（不含 SPECIFIC＝0 的 135 案）。
  train 629、val_tune 125、calib 125、test 370（2018 以後 29.6%；ge2019 122）；test_t3_150 中 ge2019 49、test_t3_60 中 30。
  test 對 train 最大 5-gram Jaccard 0.41（p95 0.23）。test gold 931 條中 concept 在 train 出現過 877（94.2%）。
- review50（資料卡用）：修正前正確率 44/50（88%）；6 列 N 在重跑後（*_rerun）都符合核對者的更正（未重新人工確認）。
- tests/test_leakage.py（切分互斥、t3 子集與前綴、X_main 無條號、Jaccard、period、身分證、統計只用 train、姓名改讀 name_decisions）、tests/test_make_splits.py。
### P4 3-2 裁決二 2026-12-08｜CC-9 施行日、CC-10 逐項核對、CC-11 名稱
- CC-9：覆寫表＋LawIndex.bind_ref（條／項層級施行日）；影響 500 個 MANAGEMENT 引用（管理辦法 428、教育訓練規則 47＋2、健康保護規則 a10 25 → UNRESOLVED_NO_VERSION），gold_specific 0。
- CC-10：citation_verify.article_units／verify_units；suspect20 → suspect20_dev.csv，新抽 suspect20_v2.csv。
- 順帶修正：「第1項第3款、第2項」款之後的項被丟掉（dev 樣本 7 筆假 SUSPECT 的根因）。
- 表 1b：2,929 配對，CONSISTENT 96.4%、SUSPECT_NUMBER 0.5%、SUSPECT_VERSION 0.2%、UNVERIFIABLE 2.9%。review50：修正前 44/50，6 列 N 的 *_rerun 都已符合核對者的更正。
### P4 3-2 裁決 2026-12-08｜B5-ext、CC-8、人工核對檔保存
- citations：職安法 16、24＝SPECIFIC（labels.parent_direct 子集）、25＝MANAGEMENT、51＝BASIS；施行細則跟「暨」後母法條文角色（ROLE_FROM_JI_PARENT）；
  勞工保險條例／就業服務法／勞工職業災害保險及保護法 → OUT_OF_SCOPE；「第1項及第2項」「第1款至第3款」「第1至3款」展開（review50 的 3 列 MISSING）。
- CC-8：configs/law_classes.yaml typo_aliases → aliases.json（TYPO_ALIAS）。
- kggse.annotation：review50／suspect20 已判定 → 整列凍結，重跑只寫 *_rerun 與 changed_since_review；舊欄名對應到 65 的欄名；annotation_exceptions.csv 已存在就不動。
  使用者填好的原檔備份在 data/interim/citations/filled_2026-12-08/。
- verify_case：同一（句, 條）只算一列（原本 3,268 配對中有 343 個重複）。
- 結果：included 1,275；gold_specific 2,951；細粒度 2,473；role_undecided 68 → 7；OUT_OF_SCOPE_LAW 332（勞基法 156、勞保條例 150、就服法 18、職災保險法 8）；LAW_UNKNOWN_NAME 232 → 31。
  表 1b：2,925 配對，CONSISTENT 94.3%、SUSPECT_NUMBER 2.3%、SUSPECT_VERSION 0.8%、UNVERIFIABLE 2.7%。
### P4 3-2 2026-12-08｜四層標籤、引用核對
- citations：find_blocks_in_sections（只原因＋對策）；「第11之1條」「第17-1條」→ a11-1；不認得的法規名不再承接上一部法規（LAW_UNKNOWN_NAME；原本會把「勞工保險條例第14條」標成上一部的 a14）。
- labels：LawIndex（registry＋條文鍵／刪除＋concepts）、resolve_ref、role_undecided（B5 沒涵蓋 → 不進 gold）、build_gold（四層＋concepts＋other_roles）。
- citation_verify：verify_thresholds（data.yaml）、verify_case、summarize。scripts/build_labels.py、scripts/verify_citations.py。
- 結果：1,410 案中 1,274 案有 SPECIFIC（osha 1,124／1,256；taichung ge2019 124／126、le2018 26／28）；gold_specific 2,925 條次、每案平均 2.30；
  寫到項款的條 1,916（65.5%）、細粒度 ID 2,389；gold_basis 覆蓋 94.0%；concept 缺 0。表 1b：3,268 配對，CONSISTENT 92.9%、SUSPECT_NUMBER 2.2%、SUSPECT_VERSION 0.7%、UNVERIFIABLE 4.1%。
- check_progress：M3 review50 樣式收窄；加入 cases_labeled、t1b、suspect20。
### P3 3-1d 2026-12-08｜人名遮蔽定案、commit 規則
- CLAUDE.md「工作方式」：commit 前 pytest exit code 必須為 0，不得事後 amend 補救；回報附 pytest 最後一行。
- 人名規則（CC-7）：(0) 角色詞＋2–4 字＋陳述動詞、姓名(下稱X員)；(a) 角色詞＋姓氏開頭 3 字＋[、及與和於在之等,。(]／稱；(a2) 目擊者／證人＋3 字不限結尾；
  (b) 列舉相鄰項；(c) 停用詞（綜合、血、鉀、金屬、施以、器材字、傷害字…）；(d) 單姓＋員／罹災者／君保留。整案文字一起判定、所有欄位同名遮蔽。
  人工決定持久檔 data/interim/cases/name_decisions.csv（y 13、n 4；舊 name_scan 的 confirmed? 自動併入）。
- 結果：遮蔽 23 個姓名（17 案；收錄案件中 14 案）；使用者指出的 16 個姓名全部不在 cases_raw；name_scan 剩 2 筆（石採取）；name_mask_sample20.csv。
- 抽查自己發現的誤判並修正：陳梯面、高體溫、陳致死。323 passed, 2 skipped。
### P3 3-1c 2026-12-08｜對策段落變體、人名遮蔽、欄位抽取率（臺中市 sample10 核對結果）
- 段落標題：編號可省略（省略時須行首＋冒號）、編號一律不限一～十（原文常誤編：「五、行業種類」「八、災害防止對策」「九、媒介物」）、標題後容許「（分類號碼）」；
  變體取自全部 PDF 的實際寫法：行業行類、職災類型、災害媒介物、罹災情況、災害災害／災敗防止對策、對筞、防治對策、依勞工法令應辦理事項、災害示意圖、現場示意或照片。
  同一標題重複出現時接回目前段落（不再丟棄）。段落解析改用具名群組（finditer）。
- 代碼：accident_code／agent_code 整數（「(1)」＝「(01)」；「(415,採光浪板)」「物體飛落4.」）；TYPE_CODE_MISMATCH（名稱的代碼≠資料中該名稱的眾數，眾數 ≥3）14 案。
- 人名遮蔽（mask_names）：角色詞＋2–4 字（常見姓氏開頭、無遮蔽符號、非停用詞）＋稱／稱述／表示／說／指出／(下稱；以及「姓名(下稱X員)」X＝姓。套用所有文字欄位；name_scan.csv。
- CAUSE_CONTAINS_MEASURES（原因中 ≥2 個法規括號引用且 ≥2 句「雇主應／對於／不得」；引用含子法）：7 → 0。MISSING_COUNTERMEASURES：9 → 0（不再需要排除）。
- 同案同名全部遮蔽（mask_known_names）；寬鬆掃描 SUSPECT_NOT_MASKED（角色詞／及／與＋3 字姓氏開頭）只列不遮；使用者勾選 confirmed?＝y 的姓名在重跑時全面遮蔽（已實測）。
- 收錄 1,402 → 1,410（漏切案件收回）；docno／頁尾殘留 0；tests/test_leakage.py 新增（人名）。307 passed、1 skipped。
### P3 3-1b 2026-12-07 深夜｜頁碼、側欄標籤、案名修正（sample10 人工核對結果）
- cases.clean_pages：逐頁只看第一與最後一個內容行的頁碼（「18」「- 18 -」「第3頁、共3頁」「3/5」）；側欄災害類型標籤（整行＝資料中出現過的類型名稱＋1–2 位數）→ type_tab 欄位並自文字移除；
  照片說明標題行（說明照片／說明一…／說 明）刪除。彙編不做跨頁重複行刪除。案名：跳過（核備文號）行與側欄標籤；兩行案名只合併緊鄰行（第二行 ≤8 字也合併）；
  單案 PDF 取檔頭全部案名行（header_title）。下一案案名起點切斷上一案（不再用 endswith）。照片段容許「七、」（缺對策段時）。
- 結果（1,402 案不變、case_id 不變）：欄位有改變的案件 1,275（案名 946、對策 1,091、原因 286、發生經過 4、照片 1,232）；
  「條\s*\d{2,4}\s*第」或「)\d{1,4}$」：對策 725 → 0、原因 1 → 0；頁碼刪除 4,146 行、側欄標籤 1,462、照片說明標題 1,974。
- 決定：DECISIONS CC-5（KG 欄位不動，M4 輸入端 NFKC）、CC-6（NO_EVENT_DATE 182 案排除、列限制）。
- 測試：247 passed。
### P3 3-1 2026-12-07 深夜｜正規化接線、FORMAT_A 變體、parse_cases
- 接線：cases（pdf_text＝norm_text 後的逐頁文字；detect_format／split_cases 內部也 norm_text）、citations.normalize、citation_verify（ArticleMatcher 索引與查詢）、
  version_align._clean、linking（link 的句子、build_meta 的數值）、parse_laws.load_versions（norm_compat_obj：只轉相容字元、長度不變）、kg_builder text_with_context（norm_compat）。
- textnorm 新增 norm_compat／norm_compat_obj；scripts/count_compat_chars.py → data/interim/compat_chars.json（法規 JSON 0 個；報告 compat_ideo 58 種 473 次；部首補充候選 0）。
- cases.py：FORMAT_A 標題變體（行業分類／種類／別、疊字「行業行業…」、災害發生經過／災害經過／事故發生經過、原因分析、防災／預防對策、相片；、.，與空白）；
  first_event_date 跳過「延至／送醫後／於…死亡」日期（同子句有事故動詞仍算）、「(下同)」、漏「日」接逗號；Case 加 publisher、period、deaths、accident_type、agent；
  單案 PDF 頁首頁尾刪除（≥3 頁、頁緣 2 行；彙編不做：實測會刪掉跨頁重複的括號引用）；案名略過文號行「(104)1040001548」。
- scripts/parse_cases.py → data/interim/cases/{cases_raw.jsonl, cases_excluded.jsonl, files.csv, unknown_formats.md, sample10.csv, parse_report.md}。
- 結果：PDF 185（A 182、B 2、無條號 1、UNKNOWN 0）；切出 1,698 案；收錄 1,402（osha 1,248 全 le2018；taichung le2018 28／ge2019 126）；
  NO_EVENT_DATE 182、BEFORE_WINDOW 114、DATE_MISMATCH 0（收錄中）。舊規則漏掉的「行業種類」案件約 200 件已收回。
- 觀察：taichung 107_鏟土機未設置堅固頂蓬 與 osha 107 非營造業 有同一案（文字相同）→ 跨來源去重在下一步處理。
- 測試：220 passed（新增 36 個 cases 測試）。
### M3-P0 批次一 2026-12-07 深夜｜63 §7
- 完成：`src/kggse/textnorm.py`（norm_text、count_compat、compat_chars、load_fold、use_fold；內建折疊只收 5 個非簡化部首補充字，其餘待 compat_chars.json）；
  `.claude/hooks/guard.py`（test 開頭的 split 一律攔：test_t3_150／test_t3_60／`=`／引號／yaml 寫法；鎖定後保護 configs/final/ 與 configs/final_t3/）；
  `stages/common.py`（is_test_split、require_test_lock 改用 startswith("test")、open_run 寫 n_cases／config_path／config_sha256）；
  `.gitignore`（results/human_eval/、results/**/*_cases_*.md、results/**/examples_*.md）；check_progress 的 test run 判定改 startswith("test")。
- 測試：新增 tests/test_textnorm.py、tests/test_guard.py（55 個）；全部 184 passed。
- check_progress：M1✅ M2✅ M3🟡（其餘 ⬜）；manifest_laws 的 ❌ 為既有狀態（manifest 由使用者維護，非本批次）。
- data.yaml 舊鍵 split_rule.test_t3_n：程式中沒有任何讀取點（只有文件提到），不需改程式。
- 函式名稱與 63 一致（require_test_lock、open_run、norm_text、count_compat）；textnorm 呼叫點（cases.pdf_text、citations.normalize、version_align._clean 等）屬批次二。
### M1 2026-12-07 晚｜MVS 起步
- 完成：還原被 zip 覆蓋的 src/tests/configs/PROGRESS/README/docs/context 01、02 至 HEAD；DECISIONS 合併；刪根目錄舊版 check_progress.py；
  `data/interim/laws/manifest_laws_autofill.csv`（amended_on＝表頭日期、effective_from 空、EFFECTIVE_DATE_ASSUMED）。
- 驗收：129 passed；check_progress --deep：M1 ✅ M2 ✅，身分證格式字串 ✅；133 版本 JSON 存在。5 條人工對照略過（R1 的 10 條對照已於 2026-11-29 認可）。
- 報告：FORMAT_A 15 檔（osha/ 103–107 年，n_cases_guess 合計約 1,287）→ M3 可進行。
### R2 2026-11-29｜P2
- 完成：VersionRegistry（manifest > configs/version_overrides.yaml > 表頭施行日 > 修正日；NOT_YET_EFFECTIVE 條文 36）；71 組相鄰版本對齊（concept 2951；人工確認 197 列）；legal_nodes 44,415／legal_edges 80,692；母法款別 3 版×14 款（逐字對過 PDF）；aliases.json 74 筆（citations.py 改載入）；text_corrections（R4-14）。
- 複核後追加修正：參照範圍展開、承接裸項款、相對參照細到款、公式變數歸屬到式層級。
- 驗收：129 passed；REFERS_TO 解析率 98.8%；抽查初判（Claude，非人工）REFERS_TO 20/20、DEFINES 20/20、公式 5/5 → 待使用者勾選。
- 決定：DECISIONS R4-8～R4-14。
- commit：e1e1622（R2 主體）＋本次修正
### R1 2026-11-29｜P0＋P1
- 完成：環境（補裝 tokenizers/transformers）；inventory（problems 43、frame 2521 筆）；`stages/parse_laws.py`、`stages/law_parse_report.py`；133 版本 JSON（61 部、8,390 條、刪除 225、未解釋跳號 0）、188 附表 JSON＋`appendix_types.csv`（by_content 23、SCANNED 33）。
- 修正：law_pdf 新增 COLUMNS／SINGLE 版面（原只能解析 58/133）；box_table 格網解析（錯位 53→0）；segment 目續行；law_kg 比較詞（大於／小於…）、「本法」參照歸屬（parent_law）；COLUMNS 項切分。
- 驗收：82 passed；10 條人工對照 → 待使用者。
- 產物：data/interim/laws/{parse_report.md, spot_check_10.md, format_notes.md, manifest_fixes.md}。
- commit：無（非 git repo）
<!-- 範本：
### S? 2026-11-?? 下午｜P?
- 完成：
- 驗收：
- 產物：
- 決定（含理由）：
- 卡住：
- commit：
-->

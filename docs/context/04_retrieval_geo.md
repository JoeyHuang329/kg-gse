# 04 召回、法規圖 RGAT、盒子適用度、校準、Conformal（P6–P8）

> ## MVS v2（2026-12-07；本區塊優先於下文，規格細節見 docs/plans/62 §4）
> - **編碼器（§1）**：只用 Qwen3-Embedding-0.6B，不比 bge-m3。test 案件向量在 `/lock-final t1` 之後才算（CC-1）。
> - **召回（§2）**：RRF K ∈ {30, 50}；共現特徵以 concept 計數，再映射到事故日版本條文。
> - **圖結構（§3）**：**不用 RGAT／PyG**。改 `kggse.graph_agg.RelMeanAgg`：1 層關係平均聚合，關係＝HAS_PART、REFERS_TO、DELEGATED_BY、SAME_CONCEPT（不含 CO_CITED、HAS_APPENDIX）；報告稱「簡化的 R-GCN 式關係聚合」（V-05）。不算 Dirichlet energy。
> - **盒子（§4）**：只有條層級盒子，**不做子盒子**。包含對只有一種：train 中「SPECIFIC 條文 ⊑ 同案母法依據款」（共現 ≥2）；母法依據款節點與條文共用編碼器，不進候選（V-01）。λ1=0.1、λ2=0.01；負例＝召回非 gold＋同章兄弟，每正例 8 個。不用 silver。超參數每法 ≤3 組、1 種子。
> - **A1**：`geo.PointApplicability`，同特徵、同聚合，用鄰近損失取代包含損失。**A15**：BOX 去掉聚合。
> - **CRC（§5）**：主設定 α=0.1（不可行 → 0.2）；另報 BOX-topk 對照。α∈{0.05,0.1,0.2} 的曲線為選做。
> - **Baselines（§6）**：只做 B0、B1、B2、RRF、A1、A15、BOX-topk；不做 B3、B4、A2、A3、A15b、X_hard、多種子。
> - **輸出（§7）**：candidates 不需要 `children`（G1 項款第 2 階段若做，直接讀圖譜的子節點）。
> - **§8**：T1-meta、款別 q 不做。


## 0. 標籤空間
- 預測單位：SPECIFIC 角色的**條**（版本內條文 ID）。候選全集 U(x)＝事故日有效版本中、範圍內法規的全部條文，
  扣掉 MANAGEMENT 法規與職安法的 BASIS／MANAGEMENT／PENALTY 條文。
- 訓練時以 concept_id 共享跨版本的統計與表示（同一義務不同版本視為同一個學習目標）；評估時用版本內條文 ID。

## 1. 編碼器（⚠ C8 未實質裁決）
- `Qwen/Qwen3-Embedding-0.6B`（sentence-transformers；本機 8GB 可跑；1024 維）。查詢端加指令前綴：
  `Instruct: 根據職業災害案情，找出可能被違反的職業安全衛生法規條文\nQuery: `；文件端不加。
- 對照：`BAAI/bge-m3`。兩者在 val_tune 比 Recall@50，選高者；另一個寫成補充結果（P6 驗收的一部分）。
- 向量快取成 `.npy`（`data/interim/emb/`），下游只讀檔。

## 2. 三路召回＋RRF
- BM25：字元二元組（`bm25s`；不行就 `rank_bm25`）。稠密：餘弦前 200。
- 代碼共現（只用 train）：$\log\frac{n(p,\text{type})+\alpha\pi(p)}{n(\text{type})+\alpha}+\log\frac{n(p,\text{medium})+\alpha\pi(p)}{n(\text{medium})+\alpha}$，α=5。
- RRF：$\sum_i 1/(60+\text{rank}_i)$，K=50（val_tune 比 30/50/100）。
- 驗收：val_tune 的 Recall@{20,50,100}（頭／尾分層）。**Recall@50 < 0.9 時 CRC 在 α=0.1 不可行**——先改善召回。

## 3. 法規圖 RGAT（C5：主設定，必做消融）
- PyG `RGATConv`，2 層，d_h=256，heads=4；關係：HAS_PART、DELEGATED_BY、REFERS_TO、SAME_CONCEPT、HAS_APPENDIX、
  CO_CITED(train) 及反向邊。條文表示 $h_p=[\text{文字向量}\ \|\ \text{RGAT}]$。
- 消融 A15（拿掉 RGAT，只用文字向量）是**事前指定的主要比較之一**（見 06）；另報 Dirichlet energy（over-smoothing）。

## 4. 盒子適用度（`kggse.geo`，已測）
- 條文＝盒子（中心、半寬 MLP；softplus），案件＝點（C6）；`log_contain` = log P(z_x ∈ B_p)，溫度 T=0.1。
- 損失：$\mathcal L=\mathcal L_{\text{app}}+0.1\mathcal L_{\text{sub}}+0.01\mathcal L_{\text{vol}}$；
  $\mathcal L_{\text{sub}}$ 的包含對：款 ⊑ 條、項 ⊑ 條、具體條文 ⊑ 其 BASIS_OF 母法條文（train 統計）。
- **子盒子**（項／款層級）：與條共用編碼器，另外訓練子節點盒子；包含損失要求子盒子 ⊑ 父盒子。
  只在 train 中有細粒度 gold 的子節點上監督；用於 05 的「項／款子選擇」先驗。若細粒度 gold 太少（< 300 筆），
  子選擇改用均勻先驗並在報告中說明。
- 訓練資料：每個 train 案件的 K=50 候選（gold 未召回時訓練時強制加入）＋5 個同章節兄弟條文作 hard negative；
  選用 silver（權重 0.3）。超參數掃描只在 val_tune：T∈{0.05,0.1,0.2}、d_box∈{32,64,128}、λ1∈{0,0.1,0.5}、κ∈{0.5,1,2}。
- 對照 A1：點向量雙塔（同特徵、同損失、同候選）——檢驗「盒子」本身。

## 5. 校準與 CRC（`kggse.conformal`，已測；⚠ C7 未實質裁決）
- Platt：在 calib 上擬合 $q=\sigma(a s+b)$。
- `crc_lambda(cal_q, cal_gold, alpha=0.1)` → (λ̂, feasible)。不可行 → 主設定改 α=0.2，並報告 α=0.1 不可行（誠實結果）。
- 報告 α∈{0.05,0.1,0.2} 在 test 上的實際 FNR 與平均集合大小。

## 6. Baselines 與消融（T1）
B0 train 頻率；B1 BM25；B2 稠密；B3 RRF→`Qwen3-Reranker-0.6B` 重排序（同樣 Platt＋CRC）；B4 MLP 多標籤；
A1 點向量；本方法＝盒子＋RGAT＋L_sub。消融：A2（λ1=0）、A3（前期海報的硬交集公式，畫訓練曲線即可）、
A6（CRC→固定 top-k）、A15（無 RGAT）、A15b（無層級嵌入／殘差）、X_hard。
每個方法都報告兩種集合：固定 top-k 與 CRC。主設定與 A1、A15、B4 跑 3 個種子。

## 7. 輸出
`candidates_<split>.jsonl`（見 01），每個候選附 `children`（項／款子節點與子盒子 q）。
在盒子模型完成前，先輸出以 RRF 名次換算的暫代 q（`q = 1/(1+rank/10)`），讓生成端可以先開工。

## 8. 第四輪修訂
- 候選全集排除 `configs/law_classes.yaml` 的 procedure 類；structure 類在 B0 頻率先驗中自然較低，不另外懲罰。
- 條文文字＝`text_with_context`（含用詞定義展開與表格摘要），編碼器不變。
- 盒子階層加一層：具體條文 ⊑ 母法款別（BasisCategory）⊑ 職安法第 6 條第 1 項；包含對來源＝train 的雙層引用與 D-pen 款別。
  款別盒子也輸出 q，供 T1-meta 的款別層級評估。
- T1-meta：同一套召回＋盒子，只是輸入換成 X_meta（較短）；先驗用代碼共現（行業細類、災害類型）。

# 05 生成：骨幹、G1、項款子選擇、要件與事實、驗證器、外部 API（P9–P11）

> ## MVS v2（2026-12-07；本區塊優先於下文，規格細節見 docs/plans/62 §5）
> - **骨幹（§1）**：Qwen3-8B（bf16、Colab L4、`enable_thinking=False`），**不做試點**（V-13）。
> - **證據卡（§2）**：條文全文（含項款編號）＋表格摘要；**沒有要件清單**；不顯示 q；2 個 train few-shot（固定 ID）。
> - **G1（§3）**：只做 citation-only 第 1 階段；η ∈ {0.5, 1, 2}（val_tune 20 案）、q_end=0.5、PMI on。
>   第 2 階段（項款）為**選做**（V-03）：`gen_select.select_children`，子節點 q 均勻（等於只用 PMI）。要件、事實、理由不做；
>   唯一例外是 qual_3：3 個 test_t3_60 案件在 G1 之後生成 3–5 句理由，只供質性分析（V-04）。
> - **§4 抽取、§5 驗證器**：不做。
> - **Baselines（§6）**：只做 B8、B11、B12。B12＝`claude-sonnet-5-5`，提示同 B8，temperature 0，`CLAUDE_BUDGET_USD=5`，先跑 5 案 val 確認花費；test 跑 test_t3_60（時間允許才到 150）（V-08）。不做 B7、G3、B13、G2。
> - **Colab（§7）**：前 60 案依序 G1 → B8 → B11，有餘裕再續跑 61–150；每 10 案寫檔，可續跑。T3 設定放 `configs/final_t3/`（CC-4）。


## 1. 骨幹模型（C1 重新評估：不因前期研究而選；前期實際用的是 Qwen2.5-7B）
G1 需要逐 token log-prob → **只能用本地／Colab 的 HF 模型**（API 模型只能當自由生成 baseline）。
P9 先做 1 小時以內的試點（pilot），在 val_tune 的 40 案、以「oracle 候選」（gold ∪ 召回前 10）跑 G1 citation-only：
| 候選 | 特性 | 在哪跑 |
|---|---|---|
| `Qwen/Qwen3.5-9B` | 2026 年小模型系列；混合注意力（Gated DeltaNet:全注意力 3:1）；原生多模態；bf16 約 19GB | Colab L4（24GB）bf16 |
| `Qwen/Qwen3-8B` | 標準注意力，工具鏈最成熟，可用「共用前綴 KV cache」加速 G1；chat template 要 `enable_thinking=False` | 本機 4-bit／Colab bf16 |
| `Qwen/Qwen3.5-4B` | 本機可跑的退路 | 本機 |
決策規則（事前固定）：example-F1 最高者；若 Qwen3.5-9B 只高 < 2 點但每案耗時 > 1.7 倍，選 Qwen3-8B。
把試點結果寫進 `results/pilot_backbone.md` 並更新 `DECISIONS.md` 的 C1 列（標「依試點決定」）。
不使用：近期宣稱勝過前沿模型的台灣在地化約 20B 模型（使用者排除）；Qwen3.8 系列（最小 27B，放不進本研究的算力）。

## 2. 證據卡與提示
- 每條候選一張卡：條文 ID 字串（如「營造安全衛生設施標準第19條」）、條文全文（含項款編號）、附表 markdown（截斷）、要件清單。
- 主設定**不顯示** q 給 LLM（⚠ C9 未實質裁決）；顯示 q 是消融。
- 系統提示要點：只能依【案情事實】與【候選條文】；條號只能出現在 `<cite>` 內；要件判斷必須引用事實編號。
- few-shot：2 個 train 案例（手寫或從 train 自動挑後人工修），不得來自 val/test。

## 3. G1（`kggse.gen_select.select_citations`，已測）
- 第 1 階段（條）：選項＝S(x) 的條＋「〔無其他適用條文〕」；分數＝PMI_DC（domain_prefix=「適用條文：<cite>」）＋η·log q；
  結束選項先驗 η·log q_end。max_k=min(|S|,8)。
- 第 2 階段（項／款，新增）：對每個已選的條，選項＝其子節點（項或款，依條文結構）＋「〔整條〕」；
  分數＝LM ＋ η_c·log q_child（子盒子 q，沒有時 η_c=0）；可多選（逐槽，結束選項＝「〔無其他項款〕」）。
  只有當條文有 ≥ 2 個子節點時才進第 2 階段。
- 要件狀態：列舉計分（成立／不成立／資訊不足）；事實編號：逐槽選擇（η=0，最多 2 個）；理由：`generate(max_new_tokens=120)`；
  結論（違反／不違反／資訊不足）→ 只有「違反」進最終引用。理由中的裸條號用正規式移除並計數。
- 效能：citation-only 模式（跳過要件與理由）用於 η／q_end 掃描與消融；Qwen3 可共用前綴 KV cache（先以小模型驗證分數差 < 1e-3）。
- G2（`trie_poe`，已測）：補充；用於「不用 CRC、全集都可引用」的消融。

## 4. 事實與要件抽取（外部 API，經 `kggse.llm_client`）
- 事實（案件 → 原子事實，必須是 X_main 的連續子字串；rapidfuzz partial_ratio ≥ 92 修正；不通過就丟棄並計比例）；
  數值事實用規則正規化（公尺、公分、伏特、ppm…）。只做 val_tune＋calib＋test＋few-shot 案件。
- 要件（條文 → 主體、條件、數值門檻、義務、例外）：只做候選聯集與 gold 條文；數值門檻用正規式交叉檢查；
  人工抽查 30 條（使用者或團隊成員）。
- 供應商順序（`configs/llm.yaml`）：Groq 免費（開發、小批次、核對初判）→ Claude Haiku 5.5（`allow_paid=True` 的批量任務）。
  Groq 免費額度以「每模型每日 token」計（約 20 萬／日等級），批量抽取（> 50 萬 token）會不夠 → 先用 `projected_cost`
  估算，寫進 `PROGRESS.md` 請使用者同意後才開 `allow_paid`。

## 5. 驗證器
- 數值要件：規則比較（SI 單位）；失敗 → 改為「不成立」或「資訊不足」。
- 語意要件：同骨幹做蘊含判斷（支持／不支持／無法判斷）；「不支持」→「資訊不足」。
- 效度：與 T2 人工標註比一致率；κ < 0.6 → 驗證器只標記、不改寫。

## 6. Baselines（T3）
| 代號 | 做法 |
|---|---|
| B7 | 零樣本自由生成（同骨幹） |
| B8 | 文字 RAG：RRF 前 10 條全文＋自由生成（同骨幹） |
| B11 | G1 且 η=0（只有存在性約束） |
| G3 | 對 S(x) 逐條問是否違反（是的機率 > 0.5） |
| B12 | **Claude Sonnet 5.5**＋與 B8 相同提示（API；test_t3 150 案；預估 < USD 6） |
| B13（選用） | Groq 上的開放大模型（如 gpt-oss-120b）＋B8 提示；免費額度只夠約 40 案 |
自由生成的輸出一律用 `citations.py` 解析，再算 H1–H5。

## 7. Colab
- `notebooks/colab_bootstrap.md` 的 cell：clone 指定 commit → `pip install -e .` → 掛載 Drive（data/ 與 runs/ 放 Drive）
  → `python -m kggse.stages.run_t3 --config configs/<run>.yaml`。每 10 案 append 一次，斷線可續跑。
- 單元消耗（第三方 2026-03 實測，會浮動）：L4 約 1.71／小時、A100 40GB 約 5.40／小時；開始與結束時記錄餘額寫進 meta.json。

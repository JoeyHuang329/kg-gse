# 13｜實作計畫 C：LLM 約束生成、要件判斷與驗證（P9–P11；S10–S12；子代理 gen-engineer）

> **第四輪修訂（優先）**：(1) 骨幹預設 Qwen3-8B，試點改為選做（R4-7）；(2) 證據卡加入公式（含三行分數已合併的算式與變數說明）與附表的「相關列」（不放整張大表）；
> (3) 外部 LLM 新增一個用途：內容一致連結的 AMBIGUOUS 初判（Groq 免費、task=verify_adjud；只能從前 3 條選或回答都不是）；(4) 時程改為 R7–R9。

> 產出：`runs/<run_id>/predictions.jsonl`（每案：引用、要件判斷、說明、分數明細）。
> 已提供並測過的程式：`kggse_starter/kggse/gen_select.py`（G1）、`trie_poe.py`（G2）。測試以本地訓練的小分詞器＋隨機初始化小模型驗證：G1 只會選出候選字串且會在「結束」勝出時停止；G2 只會生成合法字串，且**每步加權的總和等於 $\log\pi(p)-\log\sum\pi$**（望遠鏡相消）。

---

## 0. 建議方案與替代方案一覽

| 代號 | 做法 | 本週定位 |
|---|---|---|
| **G1（建議）** | 控制器驅動的逐槽**精確** PoE：每個引用槽把所有候選字串＋「結束」逐一計分（PMI_DC 校正＋η·log q），選最高者 | **主方法** |
| G2 | token 層級前綴樹＋望遠鏡相消加權（03 命題 2） | 補充；候選很多時用（如「不用 conformal、全集都可引用」的消融） |
| G3 | 讓 LLM 對 S(x) 每一條逐條回答「是否適用」 | **baseline**（過濾器式） |
| G4 | 文法約束（JSON schema／EBNF，列舉所有合法條號） | 補充；只能做硬約束，無法加幾何先驗 |

**為什麼 G1 是主方法**：本研究的可引用集合 $S(x)$ 只有十條左右。在這種規模下，把每個候選完整計分是**精確**的乘積專家選擇；G2 的 token 層級貪婪解碼只是它的近似，而且需要處理「進入引用區段」的 token 邊界問題。G1 只需要「前向計分」，不需要改寫 `generate()`，對任何架構（包括 Qwen3.5 的混合注意力）都適用，也最容易除錯。

---

## 1. 骨幹模型（第三輪：重新評估，P9 試點決定）

**先澄清**：前期研究實際使用的是 `Qwen2.5-7B`（隱藏層 3584），不是 Qwen3-8B。上一輪推薦 Qwen3-8B 的理由是工程成熟度（標準注意力、可共用前綴 KV cache、工具鏈完整），與前期無關。依 C1，新版不考慮與前期的連續性，改為**試點決定**。

**硬限制**：G1 需要對候選字串逐 token 計分（log-prob）→ 只能用本地／Colab 的 HF 權重模型；API 模型（Claude、Groq）只能當自由生成的 baseline 或抽取工具。

| 候選 | 為什麼列入 | 風險 | 在哪跑 |
|---|---|---|---|
| `Qwen/Qwen3.5-9B` | 2026 年的小模型系列中最大者，中文能力預期較好；Apache 2.0 | 混合注意力（Gated DeltaNet:全注意力 3:1）、原生多模態，需較新 transformers；bf16 約 19GB；不做 KV cache 共用 | Colab L4 bf16 |
| `Qwen/Qwen3-8B` | 標準注意力，可做前綴 KV cache 共用（G1 加速）；工具鏈最成熟；`enable_thinking=False` | 較舊（2025） | 本機 4-bit／Colab bf16 |
| `Qwen/Qwen3.5-4B` | 本機 8GB 可跑的退路 | 能力較弱 | 本機 |

**不列入**：Qwen3.8 系列（目前最小的開放權重是 27B，bf16 需要 A100 80GB，G1 的大量前向計分在 300 單元內不划算）；近期宣稱勝過前沿模型的台灣在地化約 20B 模型（您排除）。若要強調繁中，可在未來規劃中寫「以經過獨立評測的在地化模型重做 T3」。

**試點（P9，約 1 小時 GPU）**：val_tune 40 案，候選＝gold ∪ 召回前 10（oracle 候選，排除召回誤差），G1 citation-only，η=1、PMI 開。
**事前決策規則**：選 example-F1 最高者；但若 Qwen3.5-9B 只高不到 2 個百分點、且每案耗時超過 Qwen3-8B 的 1.7 倍，選 Qwen3-8B。結果寫 `results/pilot_backbone.md`，DECISIONS 的 C1 改為「依試點決定」。
**冒煙測試**（每個候選）：載入、生成一句話、顯存；50 個真實引用字串的 token 數與切法；3 案輸出可被 `citations.py` 解析；分詞器把「第19條」切成幾個 token（影響 G2 的 trie 深度）。

## 2. 輸入：證據卡與提示模板（P9）

### 2.1 證據卡（每條候選一張，依 q 由高到低）
```
【候選 P3】營造安全衛生設施標準第19條
條文：雇主對於高度二公尺以上之…開口部分…，勞工有遭受墜落危險之虞者，應於該處設置護欄、護蓋或安全網等防護設備。…
要件：E1 主體＝雇主｜E2 高度二公尺以上之場所（數值：height ≥ 2 m）｜E3 勞工有遭受墜落危險之虞｜E4 未設置護欄、護蓋或安全網
系統適用度：0.93
```
（「系統適用度」是否顯示給 LLM 是一個消融：主設定**不顯示**，讓幾何資訊只透過 PoE 進入，避免 LLM 單純照抄分數。）

### 2.2 系統提示（摘要）
```
你是職業安全衛生法規分析助理。只能依【案情事實】與【候選條文】作答。
1. 從候選中選出本案違反的條文；若沒有適用者，選「〔無其他適用條文〕」。
2. 對每條選出的條文，逐一判斷要件：成立／不成立／資訊不足，並引用事實編號（F1、F2…）。
3. 理由中不得自行寫出任何條號；條號只能出現在 <cite> 標籤內。
```
### 2.3 範例（few-shot）
- 由團隊手寫 2 個完整範例（從 train 中挑：一個墜落、一個感電或被夾），**不得來自 val／test**。
- 範例包含：事實清單、2–3 張證據卡、完整的輸出（含一個「資訊不足」的要件）。

### 2.4 案情事實
```
【案情事實】
F1 罹災者於工區進行模板物料整理作業
F2 開口上方以模板設置的護蓋未固定或已掀起
F3 墜落 7 公尺深調節池   〔數值：depth/height = 7 m〕
…
```
（來自 11 §10 的事實抽取；只用通過子字串驗證的事實。）

---

## 3. 控制器管線（G1，P9）

### 3.1 流程
```python
def run_case(case, cands, model, tok, cfg):
    ctx = render_prompt(case.facts, cands, fewshot=cfg.fewshot)                 # §2
    S = [c for c in cands if c["in_set"]]
    q = {c["cite_str"]: c["q"] for c in S}
    chosen, trace = select_citations(model, tok, ctx, list(q), q, eta=cfg.eta,   # gen_select.py（已測）
                                     q_end=cfg.q_end, max_k=cfg.max_k, use_pmi=cfg.pmi)
    out = []
    for cite in chosen:
        card = card_of(cite)
        elems = []
        for e in card.elements:
            status = choose(model, tok, ctx_for(cite, e), ["成立", "不成立", "資訊不足"])
            ev = choose_facts(model, tok, ctx_for(cite, e, status), case.fact_ids, max_n=2) if status != "資訊不足" else []
            elems.append({"id": e.id, "status": status, "evidence": ev})
        reason = generate_reason(model, tok, ctx_for(cite, elems), max_new_tokens=120, stop="</reasoning>")
        concl = choose(model, tok, ctx_for(cite, elems, reason), ["違反", "不違反", "資訊不足"])
        out.append({"cite": cite, "elements": elems, "reasoning": reason, "conclusion": concl})
    return finalize(out, basis_map)                                              # 母法確定性展開、裸條號檢查
```
- `choose(...)`：對少量列舉選項用 `continuation_logprobs` 計分選最高（不需 PMI，因為選項是封閉的類別標籤；但建議做一次 PMI 開／關的小檢查）。
- `choose_facts(...)`：以「事實編號＋結束」為選項的逐槽選擇（與引用選擇同一套程式，η=0），最多 2 個。
- `generate_reason(...)`：`model.generate(..., max_new_tokens=120, stop_strings=["</reasoning>"], tokenizer=tok, do_sample=False)`。
- `finalize`：只有 `conclusion == "違反"` 的條文進入最終引用集合；以 `BASIS_OF` 展開母法依據；用正規式掃描理由中的裸條號（`第\s*\d+\s*條`），計數並以「〔條號已移除〕」取代。

### 3.2 PMI_DC 的領域前綴
- 預設 `domain_prefix = "適用條文：<cite>"`。理由：不同條文字串的先天機率差異很大（短的、常見的法規名稱機率高），不校正會偏好熱門與短字串——這正是「通用建議偏差」在解碼層的版本。
- 消融：`use_pmi=False`。

### 3.3 停止機制
- 「結束」選項的先驗為 η·log $q_{\text{end}}$。$q_{\text{end}}$ 在 val_tune 上掃 {0.3, 0.5, 0.7}。
- `max_k` = min(|S|, 8)。

### 3.3b 第 2 階段：項／款子選擇（新增，B4）
- 對每個第 1 階段選出的條 $p$，若條文有 ≥ 2 個子節點（項或款），進入第 2 階段：
  選項＝子節點的引用字串（如「營造安全衛生設施標準第19條第1項」）＋「〔整條〕」；逐槽選擇，結束選項「〔無其他項款〕」。
- 分數：$\text{PMI}_{\text{DC}}(c)+\eta_c\log q(x,c)$，$q(x,c)$ 來自子盒子（12 第三輪修訂）；沒有子盒子時 $\eta_c=0$（均勻先驗）。
- 只選「整條」→ 輸出條層級 ID；選了項款 → 輸出細粒度 ID（同時隱含條層級）。評估：`labels.hierarchical_scores`。
- 消融：拿掉第 2 階段（只輸出條）；$\eta_c=0$（子盒子無作用）。

### 3.4 效能
- G1 每個引用槽要對 |S|+1 個選項各做一次前向（共用同一前綴）。上下文約 1.5–2.5k tokens 時，每案約數十萬 token 的前向計算。
- **優化 1（建議，僅 Qwen3）**：每槽只計算一次前綴、把 KV cache 複製給所有選項（以 `DynamicCache` 為準，先用小模型比對有無 cache 的分數差 < 1e-3）。Qwen3.5 的混合架構（線性注意力的遞迴狀態）先不要做這個優化。
- **優化 2**：消融中只影響引用的設定（η 掃描、PMI 開關）用「citation-only 模式」，跳過要件與理由生成。
- P9 量測：單案耗時、token 數、顯存，回填 14 的執行矩陣與 §3.5 的預算表。

---

## 3.5 外部 API：免費優先、付費備援、預算（新增，C4、D3）

`kggse.llm_client`（已測）：依 `configs/llm.yaml` 的順序嘗試供應商；**快取**（同一請求只付一次費）、**帳本**（`runs/_ledger/llm_ledger.jsonl`）、**預算上限**（送出前估算，累計＋估算 > `CLAUDE_BUDGET_USD` 就拒絕）、Groq 每日額度用完自動換下一個免費供應商。付費供應商只有在任務設定 `allow_paid: true` 時才會被使用，而這個設定由您在看過估算後打開。

**Groq 免費方案的實際容量**：限制以「組織 × 模型」計；文件中的範例是 gpt-oss-120b 每分鐘 30 次、每日 1,000 次、每分鐘 8,000 token、每日 20 萬 token（實際值以您帳號的 limits 頁為準；模型 ID 常淘汰，P9 前用 `python -m kggse.llm_check` 確認）。
→ 適合：提示設計（10–20 案）、核對初判（數百筆短請求）、B13 小樣本。不適合：數十萬 token 以上的批量抽取。

**估算（Claude API 定價頁，2026-11 讀取；USD／百萬 token）**：Haiku 5.5 輸入 0.10、輸出 0.50（提示 ≤ 10 萬 token）；Sonnet 5.5 輸入 2、輸出 10；Batch API 五折。

| 工作 | 量的假設 | 供應商 | 估計花費 |
|---|---|---|---|
| 要件抽取 | 約 700 條 × (1.2k 入＋0.4k 出) | Groq → Haiku 5.5 | ≈ USD 0.2 |
| 事實抽取 | val＋calib＋test 約 600 案 × (2k＋0.6k) | Groq → Haiku 5.5 | ≈ USD 0.3 |
| 核對初判 | 約 300 筆 × 1.5k | Groq | USD 0 |
| B12（主） | test_t3 150 案 × (4.5k＋0.6k) | Sonnet 5.5 | ≈ USD 2.3（Batch ≈ 1.2） |
| B12 提示檢查 | val_tune 20 案 | Sonnet 5.5 | ≈ USD 0.3 |
| 重跑與除錯餘裕 | ×2 | — | ≈ USD 3 |
| **合計** | | | **≈ USD 6（約新台幣 200 元）**；上限設 USD 25 |
（換算匯率以付款時為準；以上假設在 P9 用實測 token 數更新，寫進 PROGRESS。）

## 4. Baselines 與比較設定（P10）

| 代號 | 做法 | 引用如何取得 |
|---|---|---|
| B7 | 零樣本：只有案情（X_main）與指示，自由生成 | 用 `citations.py` 從輸出中解析 |
| B8 | 文字 RAG：案情＋RRF 前 10 條條文全文，自由生成 | 同上 |
| B11 | G1，η = 0（純存在性約束，GCR 式） | G1 |
| G3 | 對 S(x) 每條問「本案是否違反此條？是／否」，以「是」的機率 > 0.5 保留 | 列舉計分 |
| 本方法 | G1，η = 驗證集最佳值，PMI 開 | G1 |
| B12 | **Claude Sonnet 5.5**（API）＋與 B8 相同的提示與候選條文 | 解析 |
| B13（選用） | Groq 上的開放大模型（gpt-oss-120b）＋B8 提示；免費額度只夠約 40 案 | 解析 |

**公平性**：B8、B11、G3、本方法使用**同一個骨幹、同一批候選與條文文字**；B7／B8 用同樣的 few-shot 範例（但範例中的引用是自由文字）。B12、B13 用與 B8 完全相同的提示與條文，差別只在模型——它回答「強大的閉源模型＋RAG 是否就夠了」。

---

## 5. 事後驗證器（P10）

1. **數值要件**：要件有 `numeric:{attr, op, value, unit}`，而 evidence 事實有數值 → 規則比較（單位先換成 SI）。屬性對應用關鍵詞表（height：高度、墜落、高差；voltage：伏特、V；depth：深…）。比較失敗 → 該要件改為「不成立」或「資訊不足」（依關鍵詞是否明確）。
2. **語意要件**：以同一骨幹做蘊含判斷：
```
事實：「F2 開口上方以模板設置的護蓋未固定或已掀起」
要件：「未設置護欄、護蓋或安全網等防護設備」
這則事實是否支持此要件成立？只回答：支持／不支持／無法判斷
```
以列舉計分取最高者；「不支持」→ 改為「資訊不足」並記錄。
3. **驗證器本身的效度**：用 T2 人工標註的 30 組（約 110 個要件判斷）估計驗證器與人工的一致率；若 κ < 0.6，驗證器只作為「標記」，不自動改寫結果，並在論文中說明。
4. 修復最多一輪；記錄修復率（作為指標）。

---

## 6. 驗證集調參（P10；只用 val_tune）
| 參數 | 範圍 |
|---|---|
| η | 0, 0.5, 1, 2, 4 |
| $q_{\text{end}}$ | 0.3, 0.5, 0.7 |
| PMI | 開／關 |
| few-shot 數 | 1, 2 |
| η_c（項款子選擇） | 0, 1 |
選擇準則：引用 example-F1 最高者；平手看 H3 候選率較低者。**全部決定寫進 `configs/final.yaml` 後才跑 test。**

---

## 7. 補充：其他做法的實作要點

### 7.1 G2：token 層級前綴樹（`trie_poe.py`）
- 控制器先讓模型自由生成，以 `stop_strings=["<cite>"]` 停在引用開頭；再以 `build_trie(tok, strings, priors)` 建樹，呼叫 `generate(..., logits_processor=[TriePoEProcessor(trie, prompt_len, eta)])` 直到產生 `</cite>`；然後恢復自由生成。
- 優點：候選數量很大時（例如消融「不用 conformal」時把全集數千條都放進 trie）仍可用。
- 缺點：貪婪或 beam 是近似；`<cite>` 邊界若被分詞器併進前後字元，要改用控制器插入標籤的方式（本實作即採此法）。

### 7.2 G4：文法約束函式庫
- 以 JSON schema 或 EBNF 把 `cite` 欄位列舉成所有合法條號、`evidence` 列舉成事實編號，交給文法約束引擎在解碼時強制。
- 優點：一行設定就能保證格式與存在性；缺點：**無法對每個字串加不同的先驗**，所以只能做到 B11（η=0）的等級。適合作為 B11 的另一種實作，或在需要高吞吐的部署情境使用。

### 7.3 監督式微調（本週不做）
- 若未來要做：以 API 教師模型依 gold 條文＋證據卡產生 EA-CoT，以程式過濾（cite ∈ gold、evidence 存在、數值要件與規則一致），對 8B 級模型做 QLoRA（Colab A100，每次約 1–3 小時）。
- 為什麼本週不做：一週內同時做 SFT 與嚴謹評估風險太高；而本研究的核心主張（幾何先驗在解碼時的作用）在不微調的情況下就能被檢驗。

### 7.4 Soft-token 投影器
本輪不做。若要做，需要訓練投影器（圖向量 → 骨幹的 hidden size，例如 Qwen3-8B 為 4096），等同一個小型 SFT；列入未來規劃。

---

## 8. 常見問題與除錯清單
- [ ] chat template 是否關閉思考模式（Qwen3）；輸出中是否混入思考標籤
- [ ] `pad_token` 是否設定；計分時是否用右側 padding（`continuation_logprobs` 假設右側 padding）
- [ ] 前綴與續寫分開切詞時，所有候選是否共用**同一前綴 token 序列**（G1 的正確性前提）
- [ ] 4-bit 與 bf16 的分數差：抽 20 個槽比較，選擇是否一致
- [ ] 長上下文：卡片太多時截斷條文全文（保留要件清單）
- [ ] 裸條號：理由中出現「第 X 條」的比例
- [ ] 每個 run 的 `predictions.jsonl` 都存了 trace（每槽每選項的 LM 分數與先驗），方便事後分析 η 的作用

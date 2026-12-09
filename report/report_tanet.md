---
title: 知識圖譜驅動之約束生成：結合版本化法規圖譜與幾何空間嵌入抑制法規引用幻覺之研究
title_en: "Knowledge-Graph-Driven Constrained Generation: Suppressing Statutory Citation Hallucination with a Versioned Regulation Graph and Geometric Embeddings"
authors: "{{黃旭寬}} 1，{{陳玟佑}} 2，{{陳柏宇}} 3，{{卞中佩}} 4*"
affiliations:
  - "1 {{國立清華大學資訊工程學系}}（{{聯絡信箱}}）"
  - "2 {{國立政治大學創新國際學院}}"
  - "3 {{國立政治大學應用數學系}}"
  - "4 {{國立政治大學創新國際學院}}"
  - "* 通訊作者"
abstract: |
  {{摘要：P16-1 依 76 §2.1 填入（約 350 字）}}
keywords: 法律幻覺、法規知識圖譜、盒子嵌入、約束解碼、符合風險控制
abstract_en: |
  {{English abstract: P16-1}}
keywords_en: legal hallucination, regulation knowledge graph, box embeddings, constrained decoding, conformal risk control
---

# 1. 緒論

## 1.1 研究動機

臺灣的職業安全衛生法規以《職業安全衛生法》為母法，授權數十部規則與標準。這些規範含有大量數值門檻、附表與公式，而且會修正、改號：2014 年《勞工安全衛生法》更名為《職業安全衛生法》並大幅改號，多部子法也隨之改名。因此，「引用哪一個版本的哪一條」本身就是法律推論的一部分。

大型語言模型（large language model，LLM）在法律問題上的幻覺已有系統性的記錄：通用模型回答可驗證的法律問題時普遍出現幻覺 [1]，宣稱以檢索增強消除幻覺的商用法律工具仍有可觀的幻覺比例 [2]。對職安實務而言，檢查人員需要的是條號正確、版本正確、可以查核的輔助，而不是流暢但無法驗證的文字。

本團隊前期曾以圖神經網路與盒子嵌入建立職災與法規的圖譜，回報很高的命中率。重新檢視後發現，該評估的候選池只含正確答案與等量的隨機負例，隨機排序的期望命中率就有 50%；不當的評估協定會高估模型 [3]。本研究因此不沿用前期的程式與資料，改在完整的法規全集上、以時間切分重新評估，並在看測試集之前登記全部主要比較。

## 1.2 三層分工

法規引用的錯誤可分為三類：引用不存在的條文（捏造條文，H1）、引用事故日尚未施行或已失效的版本（版本錯置，H2）、引用存在且有效但不適用於本案的條文（不適用引用，H3）。本研究以三個元件分別處理（圖 1）：

- **版本化法規知識圖譜**定義每一案的候選全集 $U(t)$：只包含事故日 $t$ 有效的條文。任何只從 $U(t)$ 中選擇的方法都不會產生 H1、H2。
- **幾何適用度模型**處理 H3：為 $U(t)$ 中的條文排序，並以符合風險控制（conformal risk control，CRC）剪枝成小而高涵蓋的集合 $C(x)$。
- **約束解碼**讓 LLM 只能在 $C(x)$ 內逐條選擇，並以幾何適用度作為先驗。

前兩類錯誤由結構保證，第三類由學習模型降低。

![圖 1 三層分工：知識圖譜負責有效性（H1、H2），幾何模型負責相關性（H3），約束解碼把兩者綁在一起](fig/fig1_arch.png){width=15cm .wide}

## 1.3 研究問題與貢獻

- **RQ1（資料與圖譜）**：能否只用公開政府文件，建立版本化的職安法規知識圖譜，以及依事故日綁定版本的條層級案件標籤？
- **RQ2（幾何適用度）**：在時間切分下，以盒子表示條文的適用範圍並結合法規圖聚合，能否優於 BM25 與無聚合的盒子？在長尾條文上能否優於點向量？
- **RQ3（約束生成）**：讓 LLM 只能在候選集合內選擇、並以幾何適用度加權，能否降低條文引用的幻覺？代價是什麼？

本研究的主張限定在**條文引用層面**：輸出以「條」為主要評估單位；要件判斷與事實引用的幻覺不在本期範圍。系統是輔助工具，輸出需人工覆核，不構成法律意見。貢獻如下：

1. **資料與圖譜**：從公開 PDF 解析出 61 部法規、133 個版本的條、項、款、目、附表與公式，建立含跨版本對齊的版本化法規圖譜；報告引用的內容一致性為 99.7%。
2. **方法**：圖聚合加盒子適用度模型，以 CRC 形成候選集合；約束生成只在集合內選擇，依構造排除 H1、H2。
3. **評估**：在完整候選全集上做時間切分；兩個階段的主要比較都在看測試集之前寫入設定檔並鎖定，測試集的模型輸出只計算一次；負面結果與代價一併報告。
4. **改善與穩健性**：第二階段修正約束生成的停止準則，在從未用於生成評估的 218 案上重新檢定，並以時間滾動驗證檢查幾何模型的結論。

# 2. 相關研究

**法律領域的幻覺。** 大型語言模型在法律問題上的幻覺普遍，且模型難以察覺自己何時在幻覺 [1]；以事前登記方式評估商用法律研究工具，也發現檢索增強雖然降低幻覺，但並未如廠商宣稱般消除 [2]。以引用圖譜自動驗證引用時，回報的幻覺率很大程度取決於圖譜本身的涵蓋程度 [4]，這與本研究觀察到的「非標註引用不等於錯誤引用」相呼應。引用生成的評估可參考 ALCE 的引用品質指標 [5]。本研究聚焦於條文引用，並把錯誤分成捏造、版本錯置與不適用三類分別處理。

**法條預測與法規知識。** 法條預測多在判決預測的框架下研究：TopJudge 以子任務間的拓撲依賴建模 [6]，LADAN 以圖網路區分容易混淆的法條 [7]，LeSICiN 把案件與法條的引用網路建成異質圖 [8]。LawShift 指出現有模型難以適應法規修正 [9]，這正是本研究以事故日綁定法規版本的動機。在營建與職安領域，BifrostRAG 以雙知識圖譜支援安全法規的多跳問答 [10]，也有研究以 LLM 從事故報告建構知識圖譜 [11]。相對地，本研究以檢查報告為輸入，輸出事故日有效的違反條文集合。

**圖譜增強生成與約束解碼。** 檢索增強生成 [12] 已延伸到圖結構：G-Retriever 從文字圖中檢索子圖 [13]，GNN-RAG 以輕量圖神經網路檢索推理路徑 [14]。更接近本研究的是以結構約束解碼：GCR 以知識圖譜前綴樹限制解碼，使推理路徑必然存在於圖中 [15]；詞彙約束解碼 [16]、前綴樹約束的實體生成 [17] 與以有限狀態機保證格式的引導生成 [18]，都以約束取得構造性保證。這些方法保證「生成的東西存在」，但不處理「存在但不適用」。本研究把約束放在候選條文集合，並以領域條件點互資訊（PMI）[19] 加上幾何適用度先驗逐條選擇。

**幾何嵌入。** 盒子嵌入以超矩形表示概念，交集與體積具有機率語意 [20]；Gumbel 盒子改善訓練時的局部不可辨識問題 [21]，平滑化也有相同目的 [22]。盒子已用於知識庫補全 [23]，以及以包含關係表示標籤分類樹的多標籤分類 [24]。本研究把條文表示為盒子、案件表示為點，並以法規階層與母法括號關係作為包含約束；圖聚合採用關係圖卷積的簡化形式 [25]，負例加權參考 [26]。

**校準與 conformal。** 本研究以 Platt 校準 [27] 把分數轉成機率，再以 CRC [28] 在校準集上決定門檻，控制候選集合的期望偽陰性率。conformal 的保證依賴可交換性；在共變量轉移下，可以用似然比加權的 conformal 修正 [29]；本研究第二階段發現，校準集缺少目標來源時，加權無法修正涵蓋率。

# 3. 資料與版本化法規知識圖譜

## 3.1 資料來源與案件處理

- **法規**：《職業安全衛生法》及其子法、相關標準與規則的歷次修正版本 PDF（含附表），共 61 部、133 個版本，取自全國法規資料庫。
- **職災檢查報告**：職業安全衛生署的重大職災案例彙編（民國 103–107 年），以及臺中市勞動檢查處的單案報告（民國 104–115 年）。108、109 年彙編沒有條號，不使用。
- **母體**：重大職業災害公開網 107–115 年資料（2,521 案），只用於代表性評估，不作模型輸入或標籤。

收錄事故日在《職業安全衛生法》施行日（2014-07-03）以後的案件；抓不到事故日的案件直接排除，不以檔案年度近似，收錄 1,410 案。人名以規則、停用詞與人工抽查遮蔽。同一事故跨來源重複者每組只保留一案，去重後 1,245 案進入切分。

## 3.2 標籤

從報告「原因分析」與「對策」中的括號引用，解析法規名稱、條、項、款，依明文的角色規則區分具體義務、母法依據、管理與範圍外法規；只有具體義務條文作為標準答案（以下稱 gold）。每條引用依事故日綁定當時有效的版本。gold 共 2,956 條次，每案平均 2.32 條，其中 65.2% 寫到項或款；主評估單位為「條」。

報告常在括號引用前改寫條文內容。把 3,023 個改寫句與所引條文（對應項款）比對，3,013 個（99.7%）內容一致，疑似條號錯 3 個、只見於非事故日版本的文字 1 個、無法核對 6 個。這表示報告中「名稱一致」的引用也大多「內容一致」，gold 不做修改。

## 3.3 事前切分規則

以去重組為單位、依事故年份切分：訓練集為 2014 下半年至 2016 年（627 案），2017 年的 250 案對半分為調參集與校準集（各 125 案），測試集為 2018 年起（368 案）。測試集中 2019 年以後的 122 案全部來自臺中市，因為職安署彙編只到 107 年。生成實驗另依時期與災害類型分層，從測試集抽出生成評估樣本（150 案）；第二階段的評估樣本是測試集中其餘的 218 案，第一階段的生成實驗從未在其上執行。測試集對訓練集的文字 5-gram Jaccard 最大為 0.41，沒有近似重複。測試集 929 個 gold 條次中，94.2% 的概念在訓練集出現過；其中 279 條次的版本與訓練集不同、概念相同，必須靠跨版本對齊才能連起來。

## 3.4 法規知識圖譜

每部法規的各修正版本各自成圖：條 8,390、項 12,019、款 15,650、目 1,775，另有概念 2,951、但書 1,150、數值門檻 641、附表 274、用詞 263、公式 141、變數 186。施行日取版本表頭日期與施行條款所定日期的較晚者。跨版本對齊以相鄰版本的字元 n-gram TF-IDF 相似度做一對一指派，形成「同一義務」的 SAME_CONCEPT 邊（8,130 條）；抽查 10 組內容有修改的配對，10 組都是同一義務。其他邊包括 HAS_PART（38,815）、REFERS_TO（8,304）、NEXT_VERSION（5,251）與 DELEGATED_BY（170）。

## 3.5 代表性

測試集與公開網 107–115 年的災害類型分布，總變異距離 TVD＝0.076，公開網占比 ≥ 1% 的類型在測試集中都有出現（表 1a）。由於測試集中時期與來源重疊（2019 年以後只有臺中市），另以訓練集與調參、校準集中事故日 104–107 年的同期案件比較兩個來源；臺中市同期只有 7 案，只能作為方向參考（表 1b）。

Table: 表 1a 代表性：測試集與公開網的災害類型分布
| 項目 | 測試集 | 公開網 107–115 年 |
|---|---|---|
| 案數 | 368 | 2,521 |
| 墜落、滾落 | 0.486 | 0.491 |
| 物體倒塌、崩塌 | 0.076 | 0.089 |
| 被撞 | 0.079 | 0.051 |
| 災害類型 TVD | 0.076 | — |

Table: 表 1b 同期來源比較（訓練集、調參集與校準集中事故日 104–107 年的案件）
| 同期來源（104–107 年） | 案數 | 混合召回 R@50 | 平均 gold 條數 |
|---|---|---|---|
| 職安署彙編 | 792 | 0.963 | 2.27 |
| 臺中市 | 7 | 1.000 | 1.43 |

# 4. 方法

## 4.1 任務

輸入是一則職災案情 $x$（案名、災害類型與媒介物、發生經過、原因分析；條號遮蔽、括號引用移除）與事故日 $t$。輸出是違反的條文集合，每一條都必須屬於 $U(t)$。本研究分兩個任務：**條文推論**從 $U(t)$ 排序並輸出條文集合；**約束生成**讓 LLM 在條文推論的候選集合內逐條選擇引用，並與自由生成比較引用品質。

## 4.2 候選全集與召回

$U(t)$ 是事故日有效版本中、屬於義務類法規的條文，所有方法共用，gold 全部落在其中。召回以 BM25（字元二元組）[30]、句向量（Qwen3-Embedding-0.6B）[31] 與災害代碼共現三路分數，經 RRF（$k=60$）[32] 融合，取前 50 名作為所有學習方法共用的候選。

## 4.3 盒子適用度模型

**圖聚合。** 條文節點 $p$ 的句向量 $h_p$ 先經一層、關係平均的聚合 [25]：

$$h'_p=\left[h_p\;\Vert\;\frac{1}{|R_p|}\sum_{r\in R_p}W_r\,\frac{1}{|N_r(p)|}\sum_{u\in N_r(p)}h_u\right]$$

其中關係 $r$ 為 HAS_PART、REFERS_TO、DELEGATED_BY 及其反向，以及 SAME_CONCEPT（同一概念的各版本條文彼此相連）；$R_p$ 只計 $p$ 有鄰居的關係，$W_r$ 不含偏差。

**案件是點，條文是盒子。** 條文映射為盒子，案件映射為點：

$$B_p=[c_p-w_p,\ c_p+w_p],\quad c_p=f_c(h'_p),\quad w_p=\mathrm{softplus}(f_w(h'_p))+\epsilon,\quad z_x=f_z(e_x)$$ {.wide}

$f_c$、$f_w$、$f_z$ 為兩層前饋網路，$e_x$ 為案情的句向量，$\epsilon=10^{-4}$。幾何適用度是點落在盒子內的軟隸屬度（溫度 $\tau$）：

$$g(x,p)=\sum_{d=1}^{D}\left[\log\sigma\left(\frac{z_{x,d}-c_{p,d}+w_{p,d}}{\tau}\right)+\log\sigma\left(\frac{c_{p,d}+w_{p,d}-z_{x,d}}{\tau}\right)\right]$$ {.wide}

**適用度分數。** 加上召回特徵 $\phi$（三路分數在該案全集內的標準化值，以及三路與 RRF 的 $1/(60+\text{名次})$，共 7 維）：

$$s(x,p)=g(x,p)+\mathbf w^\top\phi(x,p)+b,\qquad \hat p(x,p)=\sigma\left(s(x,p)\right)$$

**條文之間的包含。** 以 Gumbel 盒子（溫度 $\beta$）[20], [21] 計算條件機率，交集的上下界以 $\beta\,\mathrm{logsumexp}$ 平滑：

$$\log P(B_g\mid B_s)=\log\mathbb E\,\mathrm{Vol}(B_s\cap B_g)-\log\mathbb E\,\mathrm{Vol}(B_s),\qquad \mathbb E\,\mathrm{Vol}(B)=\prod_{d}\beta\,\mathrm{softplus}\left(\frac{hi_d-lo_d}{\beta}-2\gamma\right)$$ {.wide}

$\gamma$ 為 Euler 常數。

**訓練目標。**

$$\mathcal L=-\overline{\log\hat p^{+}}-\sum_j v_j\log(1-\hat p^{-}_j)+\lambda_\text{sub}\left(\mathcal L_\text{sub}+\mathcal L^{-}_\text{sub}\right)+\lambda_\text{vol}\mathcal L_\text{vol}$$ {.wide}

- 適用度項：正例取平均；負例（候選前 50 名中的非 gold 與同章兄弟條文，每個正例 8 個）以自對抗權重 $v=\mathrm{softmax}(\kappa\log\hat p^-)$ 加權 [26]。
- $\mathcal L_\text{sub}=-\log P(B_g\mid B_s)$：同一括號中「具體條文 ⊑ 母法款」、母法的款 ⊑ 項，以及項 ⊑ 其所屬的條。
- $\mathcal L^{-}_\text{sub}=-\log\left(1-P(B_{g'}\mid B_s)\right)$：具體條文不應落入同一項的其他款；項不應落入同章的另一條。
- $\mathcal L_\text{vol}$：盒子對數期望體積超過「全部條文盒子的中位數＋2」的部分。
- 本研究取 $D=64$、$\tau=\beta=0.1$、$\kappa=1$、$\lambda_\text{sub}=0.1$、$\lambda_\text{vol}=0.01$；以調參集的 example-F1 早停。

**對照模型。** 點向量模型把條文也映射為點 $e_p$，以 $g=(z_x\cdot e_p)/\tau$ 取代式中的盒子項，階層約束改為距離（$D=256$）；無圖聚合盒子模型去掉圖聚合；召回特徵線性融合只有 $\mathbf w^\top\phi+b$。所有學習方法只用訓練集訓練，超參數只在調參集上選定。

## 4.4 校準與 CRC

以校準集擬合 Platt 校準 [27]，$q(x,p)=\sigma\left(a\,s(x,p)+b'\right)$。CRC [28] 以校準集上的平均偽陰性率 $\hat R_n(\lambda)$ 決定門檻：

$$\hat\lambda=\inf\left\{\lambda:\frac{n}{n+1}\hat R_n(\lambda)+\frac{1}{n+1}\le\alpha\right\},\qquad C(x)=\{p:q(x,p)\ge1-\hat\lambda\}$$ {.wide}

偽陰性率以全部 gold 為分母，前 50 名以外的 gold 一律算漏掉。$\alpha=0.1$ 時 $\hat\lambda=0.97$，即門檻 $q\ge0.03$。條文推論的主要比較使用 top-$k$ 集合（$k$ 在調參集上選定，本方法 $k=2$）；CRC 集合交給約束生成。

## 4.5 約束生成與修正停止準則

骨幹為 Qwen3-8B [33]（關閉思考模式）。提示包含 2 個訓練集範例、案情，以及 $C(x)$ 中全部條文的證據卡（條文全文含項款編號）。第 $t$ 個引用槽對剩餘候選與結束選項「〔無其他適用條文〕」計分：

$$S_t(c)=\overline{\log p_\theta(c\mid x,y_{<t})}-\overline{\log p_\theta(c\mid\text{domain})}+\eta\log q(x,c),\qquad c\in\left(C(x)\setminus y_{<t}\right)\cup\{\text{END}\}$$ {.wide}

前兩項是逐 token 平均的領域條件 PMI [19]，domain 為固定前綴「適用條文：」；結束選項的先驗為 $\eta\log q_\text{end}$。取分數最高者，選到結束選項就停止，最多 8 條。第一階段 $q_\text{end}=0.5$，$\eta=4$ 在調參集上依引用 F1 選定。模型只能輸出候選中的完整字串「法規名稱＋條號」，候選又只來自 $U(t)$，因此 H1、H2 依構造為 0。

第一階段的約束生成偏向保守（第 6 章）。第二階段的**修正停止準則**有兩處改動：

$$|y_{<t}|<\text{min}_k\ \Rightarrow\ \text{END}\notin\arg\max,\qquad t^*=\arg\max_{t}\ \text{exF1}_{\text{調參集}}\left(\{c:q(x,c)\ge t\}\right)$$ {.wide}

已選條數少於 $\text{min}_k$ 時結束選項不參與選擇；$q_\text{end}$ 改由調參集上「門檻集合」的 example-F1 校準，得 $t^*=0.30$。在調參集的 60 案上，以 $q_\text{end}\in\{0.30,0.20,0.10\}$ 與 $\text{min}_k\in\{0,1\}$ 共 6 個設定（另加最多 2 條的參考設定）比較引用 F1，依事前規則選定 $\text{min}_k=1$、$q_\text{end}=0.20$、最多 8 條；$\eta$ 維持 4。

Table: 表 2 方法一覽
| 方法 | 候選 | 選擇方式 | 幾何先驗 |
|---|---|---|---|
| 約束生成 | CRC 集合 | 逐槽 PMI＋$\eta\log q$ | 有（$\eta=4$） |
| 約束生成（修正停止準則） | CRC 集合 | 同上＋$\text{min}_k$、$q_\text{end}$ 校準 | 有 |
| 無幾何先驗之約束生成 | CRC 集合 | 逐槽 PMI | 無（$\eta=0$） |
| 開源模型自由生成 | RRF 前 10 的證據卡 | 自由生成 | — |
| 商用模型自由生成 | 同上 | Claude Sonnet 5.5 自由生成 | — |
| ＋事後過濾 | — | 刪除不在 $U(t)$ 的引用 | — |
| ＋幾何候選集合 | CRC 集合中 $q$ 最高的 15 張證據卡 | 自由生成，只保留這 15 條內的引用 | — |

# 5. 實驗設計

## 5.1 兩階段的事前登記

兩個階段都在看測試集之前，把設定檔、主要比較、檢定方向與樣本規則寫入檔案並計算雜湊鎖定；測試集的模型輸出只計算一次。條文推論與第一階段生成分段鎖定。第二階段鎖定前，修正停止準則的參數只在調參集上選定，評估樣本是第一階段生成實驗從未執行過的 218 案。所有主要比較都以 Holm 校正 [34]（$\alpha=0.05$、單尾），差值的信賴區間以案件層級成對 bootstrap（10,000 次）估計。

Table: 表 3 主要比較
| 編號 | 比較 | 指標 | 方向 |
|---|---|---|---|
| ① | 本方法 vs BM25 | example-F1 | 較高 |
| ② | 本方法 vs 無圖聚合盒子模型 | example-F1 | 較高 |
| ③ | 約束生成 vs 開源模型自由生成 | 非標註引用率 | 較低 |
| ④ | 本方法 vs 點向量模型 | tail-F1 | 較高 |
| P1 | 修正停止準則 vs 第一階段約束生成 | 引用 F1 | 較高 |
| P2 | 修正停止準則 vs 開源模型自由生成＋事後過濾 | 非標註引用率 | 較低 |
| P3 | 商用模型＋幾何候選集合 vs 商用模型自由生成 | 引用 F1 | 不劣於（界限 0.05） |

①–④ 為第一階段（測試集 368 案；③ 用生成評估樣本 150 案），P1–P3 為第二階段（218 案）。P2 的對照組加上事後過濾，是為了區分「零捏造」與「選對條文」：事後過濾也能讓 H1 歸零，P2 檢驗的是約束生成在相關性上是否仍有優勢。

## 5.2 指標

- **條文推論**：example-F1、macro-F1、tail-F1（tail 為訓練集概念頻率後 50% 的條文）、R@K，以及 CRC 集合的實際偽陰性率與平均大小。
- **約束生成**：H1、H2 的比率；引用精確率、召回率與 F1（逐案加總 TP、FP、FN 後計算）；非標註引用率（有效引用中不在 gold 的比例）；空集合案數。第二階段另以描述性的嚴格精確率把無效引用也算作錯誤。

## 5.3 人工抽查與 LLM 裁定

非標註引用不一定是錯誤。第一階段從約束生成與開源模型自由生成的非標註引用中各取至多 20 筆（約束生成只有 15 筆，全取），共 35 筆，盲化後由一位法律系學生判定「誤用／可辯護／無法判斷」，三類事前固定。第二階段以同一判定準則設計 LLM 裁定器（Claude Sonnet 5.5，盲化、跨方法去重）[35]，先在這 35 筆上與人工判定比較：三類 Cohen's κ [36] ≥ 0.6 才把裁定結果放進主表，0.4–0.6 只放附錄 [37]，低於 0.4 不做正式裁定。

## 5.4 幾何模型的穩健性

第一階段只用單一種子，且點向量模型的維度（256）大於盒子模型（64）。第二階段在不使用測試集的時間滾動驗證上檢查：fold 1 以 2014 下半年至 2015 年訓練、2016 年評估；fold 2 以原訓練集訓練、以原校準集評估；早停、$k$ 與 CRC 都只用各 fold 自己的調參部分。比較參數量對齊的盒子與點向量（盒子 $D=64$ 對點 $D=128$、盒子 $D=128$ 對點 $D=256$），每個設定 3 個種子；另在 fold 2 上報告主要模型的種子變異，並檢查加權 CRC 在分布轉移下的涵蓋率。

# 9. 跨域合作與分工

- **法律專業參與**：外部法律系學生在盲化條件下完成人工抽查與 3 則質性理由案例的檢查，並指出部分非標註條文其實是本案的關鍵條文；據此新增選填的「關鍵漏列」欄位，三類判定與主要統計量不變。引用角色、施行日、版本對齊等涉及法律解讀的事項以明文規則處理，不確定者由研究者判斷、不由程式推定。{{團隊成員的法律或職安背景與分工}}
- **資料取得**：法規取自全國法規資料庫；職災報告取自職業安全衛生署公開彙編與臺中市勞動檢查處公開報告；母體取自政府資料開放平臺。全部為公開政府文件，不重新散布原文，只公開來源清單與雜湊；含案情的檔案只在本機保存。
- **AI 工具使用揭露**：程式開發與本報告草稿的撰寫使用 Claude Code（Anthropic）作為助手，專案規則限制其行為：原始資料唯讀、測試集鎖定前不得執行、付費 API 只能經由有預算上限的用戶端、所有數字由程式產生。研究設計、法律判斷與人工評估由研究者與評分者執行。實驗中的 LLM 為 Qwen3-8B 與 Qwen3-Embedding-0.6B（開放權重，以 Colab GPU 執行），以及 Claude Sonnet 5.5（商用模型對照與第二階段裁定器）；全部 API 花費為 USD {{API 總花費}}。評分者手上的含案情資料未上傳至任何雲端服務。

# 參考文獻

[1] M. Dahl, V. Magesh, M. Suzgun, and D. E. Ho, “Large legal fictions: Profiling legal hallucinations in large language models,” *Journal of Legal Analysis*, vol. 16, no. 1, pp. 64–93, 2024, doi: 10.1093/jla/laae003.

[2] V. Magesh, F. Surani, M. Dahl, M. Suzgun, C. D. Manning, and D. E. Ho, “Hallucination-free? Assessing the reliability of leading AI legal research tools,” *Journal of Empirical Legal Studies*, vol. 22, no. 2, pp. 216–242, 2025, doi: 10.1111/jels.12413.

[3] Z. Sun, S. Vashishth, S. Sanyal, P. Talukdar, and Y. Yang, “A re-evaluation of knowledge graph completion methods,” in *Proc. ACL 2020*, 2020, pp. 5516–5522.

[4] V. Ovcharov, “Citation grounding measures the oracle: Graph coverage determines reported LLM hallucination rates in law,” arXiv:2606.00898 (revised version; v1 titled “Citation grounding: Detecting and reducing LLM citation hallucinations via legal citation graphs”), 2026.

[5] T. Gao, H. Yen, J. Yu, and D. Chen, “Enabling large language models to generate text with citations,” in *Proc. EMNLP 2023*, Singapore, 2023, pp. 6465–6488.

[6] H. Zhong, Z. Guo, C. Tu, C. Xiao, Z. Liu, and M. Sun, “Legal judgment prediction via topological learning,” in *Proc. EMNLP 2018*, Brussels, Belgium, 2018, pp. 3540–3549.

[7] N. Xu, P. Wang, L. Chen, L. Pan, X. Wang, and J. Zhao, “Distinguish confusing law articles for legal judgment prediction,” in *Proc. ACL 2020*, 2020, pp. 3086–3095.

[8] S. Paul, P. Goyal, and S. Ghosh, “LeSICiN: A heterogeneous graph-based approach for automatic legal statute identification from Indian legal documents,” in *Proc. AAAI*, vol. 36, no. 10, 2022, pp. 11139–11146.

[9] Z. Han, Y. Yang, Y. Feng, W. Huang, X. Ding, C. Li, J. Ge, and V. Ng, “LawShift: Benchmarking legal judgment prediction under statute shifts,” in *Advances in Neural Information Processing Systems 38 (NeurIPS 2025), Datasets and Benchmarks Track*, 2025.

[10] Y. Zhang *et al.*, “BifrostRAG: Bridging dual knowledge graphs for multi-hop question answering in construction safety,” arXiv:2507.13625, 2025.

[11] Q. Liu and X. Luo, “Large language model-based knowledge graph construction of unstructured accident reports to improve construction safety,” in *Proc. EG-ICE 2025*, Univ. of Strathclyde Publishing, 2025, pp. 536–546.

[12] P. Lewis *et al.*, “Retrieval-augmented generation for knowledge-intensive NLP tasks,” in *Advances in Neural Information Processing Systems 33 (NeurIPS 2020)*, 2020.

[13] X. He, Y. Tian, Y. Sun, N. V. Chawla, T. Laurent, Y. LeCun, X. Bresson, and B. Hooi, “G-Retriever: Retrieval-augmented generation for textual graph understanding and question answering,” in *Advances in Neural Information Processing Systems 37 (NeurIPS 2024)*, 2024.

[14] C. Mavromatis and G. Karypis, “GNN-RAG: Graph neural retrieval for efficient large language model reasoning on knowledge graphs,” in *Findings of ACL 2025*, Vienna, Austria, 2025, pp. 16682–16699.

[15] L. Luo, Z. Zhao, G. Haffari, Y.-F. Li, C. Gong, and S. Pan, “Graph-constrained reasoning: Faithful reasoning on knowledge graphs with large language models,” in *Proc. ICML 2025*, PMLR 267, 2025, pp. 41540–41565.

[16] C. Hokamp and Q. Liu, “Lexically constrained decoding for sequence generation using grid beam search,” in *Proc. ACL 2017*, Vancouver, Canada, 2017, pp. 1535–1546.

[17] N. De Cao, G. Izacard, S. Riedel, and F. Petroni, “Autoregressive entity retrieval,” in *Proc. ICLR 2021*, 2021.

[18] B. T. Willard and R. Louf, “Efficient guided generation for large language models,” arXiv:2307.09702, 2023.

[19] A. Holtzman, P. West, V. Shwartz, Y. Choi, and L. Zettlemoyer, “Surface form competition: Why the highest probability answer isn’t always right,” in *Proc. EMNLP 2021*, 2021, pp. 7038–7051.

[20] L. Vilnis, X. Li, S. Murty, and A. McCallum, “Probabilistic embedding of knowledge graphs with box lattice measures,” in *Proc. ACL 2018*, Melbourne, Australia, 2018, pp. 263–272.

[21] S. S. Dasgupta, M. Boratko, D. Zhang, L. Vilnis, X. L. Li, and A. McCallum, “Improving local identifiability in probabilistic box embeddings,” in *Advances in Neural Information Processing Systems 33 (NeurIPS 2020)*, 2020.

[22] X. Li, L. Vilnis, D. Zhang, M. Boratko, and A. McCallum, “Smoothing the geometry of probabilistic box embeddings,” in *Proc. ICLR 2019*, 2019.

[23] R. Abboud, İ. İ. Ceylan, T. Lukasiewicz, and T. Salvatori, “BoxE: A box embedding model for knowledge base completion,” in *Advances in Neural Information Processing Systems 33 (NeurIPS 2020)*, 2020.

[24] D. Patel, P. Dangati, J.-Y. Lee, M. Boratko, and A. McCallum, “Modeling label space interactions in multi-label classification using box embeddings,” in *Proc. ICLR 2022*, 2022.

[25] M. Schlichtkrull, T. N. Kipf, P. Bloem, R. van den Berg, I. Titov, and M. Welling, “Modeling relational data with graph convolutional networks,” in *Proc. ESWC 2018*, LNCS 10843, 2018, pp. 593–607.

[26] Z. Sun, Z.-H. Deng, J.-Y. Nie, and J. Tang, “RotatE: Knowledge graph embedding by relational rotation in complex space,” in *Proc. ICLR 2019*, 2019.

[27] J. C. Platt, “Probabilistic outputs for support vector machines and comparisons to regularized likelihood methods,” in *Advances in Large Margin Classifiers*, A. Smola *et al.*, Eds. Cambridge, MA: MIT Press, 1999, pp. 61–74.

[28] A. N. Angelopoulos, S. Bates, A. Fisch, L. Lei, and T. Schuster, “Conformal risk control,” in *Proc. ICLR 2024*, 2024.

[29] R. J. Tibshirani, R. F. Barber, E. J. Candès, and A. Ramdas, “Conformal prediction under covariate shift,” in *Advances in Neural Information Processing Systems 32 (NeurIPS 2019)*, 2019, pp. 2530–2540.

[30] S. Robertson and H. Zaragoza, “The probabilistic relevance framework: BM25 and beyond,” *Foundations and Trends in Information Retrieval*, vol. 3, no. 4, pp. 333–389, 2009.

[31] Y. Zhang, M. Li, D. Long, X. Zhang, H. Lin, B. Yang, P. Xie, A. Yang *et al.*, “Qwen3 Embedding: Advancing text embedding and reranking through foundation models,” arXiv:2506.05176, 2025.

[32] G. V. Cormack, C. L. A. Clarke, and S. Büttcher, “Reciprocal rank fusion outperforms Condorcet and individual rank learning methods,” in *Proc. SIGIR 2009*, 2009, pp. 758–759.

[33] A. Yang *et al.*, “Qwen3 technical report,” arXiv:2505.09388, 2025.

[34] S. Holm, “A simple sequentially rejective multiple test procedure,” *Scandinavian Journal of Statistics*, vol. 6, no. 2, pp. 65–70, 1979.

[35] L. Zheng *et al.*, “Judging LLM-as-a-judge with MT-Bench and Chatbot Arena,” in *Advances in Neural Information Processing Systems 36 (NeurIPS 2023), Datasets and Benchmarks Track*, 2023.

[36] J. Cohen, “A coefficient of agreement for nominal scales,” *Educational and Psychological Measurement*, vol. 20, no. 1, pp. 37–46, 1960.

[37] J. R. Landis and G. G. Koch, “The measurement of observer agreement for categorical data,” *Biometrics*, vol. 33, no. 1, pp. 159–174, 1977.

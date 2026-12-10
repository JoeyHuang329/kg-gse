---
title: 知識圖譜驅動之約束生成：結合版本化法規圖譜與幾何空間嵌入抑制法規引用幻覺之研究
title_en: "Knowledge-Graph-Driven Constrained Generation: Suppressing Statutory Citation Hallucination with a Versioned Regulation Graph and Geometric Embeddings"
authors: "黃旭寬 1，陳玟佑 2 4，陳柏宇 3 4，卞中佩 2*"
affiliations:
  - "1 國立清華大學資訊工程學系（joeyhuangcsie@gmail.com）"
  - "2 國立政治大學創新國際學院"
  - "3 國立政治大學應用數學系"
  - "4 國立政治大學人工智慧應用學士學位學程"
  - "* 通訊作者"
abstract: |
  大型語言模型在法規推論中常引用不存在、版本錯誤或不適用的條文。本研究從公開文件建立 61 部職安法規、133 個版本的版本化知識圖譜，以 1,245 則職災檢查報告建立依事故日綁定版本的條層級標籤。知識圖譜定義事故日有效的候選全集；圖聚合加盒子適用度模型排序候選，並以符合風險控制剪枝成集合；8B 開源模型只能在集合內逐條選擇，以幾何適用度為先驗。第一階段，條文推論的 example-F1 為 0.561，優於 BM25 的 0.511；約束生成的捏造與版本錯置依構造為 0，非標註引用率 0.116（自由生成 0.491），但召回只有 0.286；人工抽查中，約束生成的 15 筆非標註引用有 11 筆可辯護，自由生成的 20 筆有 9 筆誤用。第二階段在 218 案新樣本上，三項事前登記的比較都顯著：修正停止準則使引用 F1 由 0.456 提高到 0.594；非標註引用率低於自由生成加事後過濾（0.327 對 0.477）；商用模型加上幾何候選集合的 F1 不劣於自由生成。盒子相對點向量沒有穩定的長尾優勢。
keywords: 大型語言模型、幻覺、知識圖譜、盒子嵌入、約束解碼、符合預測
abstract_en: |
  Large language models often cite statutes that do not exist, are not in force, or do not apply. For Taiwan's occupational safety and health regulations, we build a versioned regulation knowledge graph (61 regulations, 133 versions) from public documents, and label 1,245 accident inspection reports at the article level, binding each citation to the version in force on the accident date. The system has three layers: the graph defines the candidate universe valid on the accident date; a graph-aggregated box applicability model ranks candidates and conformal risk control prunes them into a small, high-coverage set; an open-weight 8B model then selects citations only from this set, with geometric applicability as a prior. In phase 1, the applicability model reaches an example-F1 of 0.561 versus 0.511 for BM25; constrained generation has zero fabricated and wrong-version citations by construction and a non-gold citation rate of 0.116 versus 0.491 for free generation, at the cost of low recall (0.286). In phase 2, on 218 unseen test cases, all three pre-registered comparisons are significant: the revised stopping rule raises citation F1 from 0.456 to 0.594; constrained generation has a lower non-gold citation rate than free generation with post-hoc filtering (0.327 vs 0.477); and restricting a commercial model to the geometric candidate set is non-inferior in citation F1 (0.748 vs 0.698) while ruling out fabricated and wrong-version citations by construction. Box embeddings show no stable long-tail advantage over point embeddings.
keywords_en: large language models, hallucination, knowledge graphs, box embeddings, constrained decoding, conformal prediction
---

# 1. 緒論

## 1.1 研究動機

臺灣的職業安全衛生法規以《職業安全衛生法》為母法，授權數十部規則與標準。這些規範含有大量數值門檻、附表與公式，而且會修正、改號：2014 年《勞工安全衛生法》更名為《職業安全衛生法》並大幅改號，多部子法也隨之改名。因此，「引用哪一個版本的哪一條」本身就是法律推論的一部分。

大型語言模型（large language model，LLM）在法律問題上的幻覺已有系統性的記錄：通用模型回答可驗證的法律問題時普遍出現幻覺 [1]，宣稱以檢索增強消除幻覺的商用法律工具仍有可觀的幻覺比例 [2]。對職安實務而言，檢查人員需要的是條號正確、版本正確、可以查核的輔助，而不是流暢但無法驗證的文字。

本團隊前期曾以圖神經網路與盒子嵌入建立職災與法規的圖譜，回報很高的命中率。重新檢視後發現，該評估的候選池只含正確答案與等量的隨機負例，隨機排序的期望命中率就有 50%；不當的評估協定會高估模型 [3]。本研究因此不沿用前期的程式與資料，改在完整的法規全集上、以時間切分重新評估，並在看測試集之前登記全部主要比較。

## 1.2 三層分工

法規引用的錯誤可分為三類。第一類是捏造條文（H1），即引用不存在的條文；第二類是版本錯置（H2），即引用事故日尚未施行或已失效的版本；第三類是不適用引用（H3），即條文存在且有效，但不適用於本案。本研究以三個元件分別處理（圖 1）：

- **版本化法規知識圖譜**定義每一案的候選全集 $U(t)$：只包含事故日 $t$ 有效的條文。任何只從 $U(t)$ 中選擇的方法都不會產生 H1、H2。
- **幾何適用度模型**處理 H3：為 $U(t)$ 中的條文排序，並以符合風險控制（conformal risk control，CRC）剪枝成小而高涵蓋的集合 $C(x)$。
- **約束解碼**讓 LLM 只能在 $C(x)$ 內逐條選擇，並以幾何適用度作為先驗。

前兩類錯誤由結構保證，第三類由學習模型降低。

![圖 1 系統架構。① 知識圖譜與資料：法規解析為版本化圖譜，案件引用依事故日綁定版本並事前切分；② 幾何適用度模型：在事故日有效的候選全集 U(t) 中召回、排序並以 CRC 剪枝成集合 C(x)；③ 引用生成：約束解碼或任意 LLM 只能輸出 C(x) 內的條文。H1、H2 由構造排除，H3 由學習模型降低](fig/fig1_system.png){width=15cm .wide}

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

**幾何嵌入。** 盒子嵌入 [20] 及其訓練上的改良 [21], [22] 已用於知識庫補全 [23]，以及以包含關係表示標籤分類樹的多標籤分類 [24]。本研究把條文表示為盒子、案件表示為點，並以法規階層與母法括號關係作為包含約束；圖聚合採用關係圖卷積的簡化形式 [25]，負例加權參考 [26]。

**校準與 conformal。** 本研究以 Platt 校準 [27] 與 CRC [28] 控制候選集合的期望偽陰性率。共變量轉移下可以用似然比加權的 conformal 修正 [29]；本研究第二階段發現，校準集缺少目標來源時，加權無法修正涵蓋率。

# 3. 預備知識

本章說明後文用到的四項工具，只交代直覺與本研究需要的性質；完整的定義見各篇引文。

**版本與有效期間。** 法規會修正與改號，同一個條號在不同版本可能是不同的義務。本研究把每個版本視為一個帶有施行期間的子圖；給定事故日 $t$，只取施行期間包含 $t$ 的版本。這個時間切片決定了一個案件可以合法引用的條文範圍 $U(t)$，也是捏造與版本錯置能夠依構造排除的原因。

**盒子嵌入。** 常見的嵌入把每個物件表示成向量空間中的一個點，以內積或距離衡量相似度；但點無法表示「範圍」，也無法表示「A 涵蓋 B」。盒子嵌入把物件表示成 $D$ 維的超矩形 $B=\prod_d[lo_d,hi_d]$ [20]。盒子越大，涵蓋的情境越廣；$B_s\subseteq B_g$ 表示 $s$ 是 $g$ 的特例；體積可以解讀為機率，因此 $P(B_g\mid B_s)=\mathrm{Vol}(B_s\cap B_g)/\mathrm{Vol}(B_s)$ 代表「$s$ 成立時 $g$ 也成立」的程度。本研究借用這兩個性質：條文的適用範圍是盒子，案件是點，點落在盒內表示條文適用；母法的款涵蓋它所授權的具體條文，對應到盒子之間的包含。

邊界固定的盒子有一個訓練上的困難：兩個盒子不相交時，交集體積為 0，梯度也為 0，模型無從得知盒子該往哪裡移動。Gumbel 盒子 [21] 把每條邊界視為 Gumbel 隨機變數，以期望體積取代體積，交集的邊界以 logsumexp 平滑，因此不相交的盒子仍然有梯度。式 (5) 中的 $\beta$ 是 Gumbel 分布的尺度，$\gamma$ 是 Euler 常數。BoxE [23] 等知識圖譜補全模型也以盒子表示關係；本研究則用盒子表示條文的適用範圍與法規的上下位階層。

**校準與符合風險控制。** 模型輸出的分數不是機率。Platt 校準 [27] 在留出的校準集上擬合一個單變數的 logistic 迴歸，把分數轉成機率，使 $q=0.3$ 大致代表三成這樣的條文確實適用。符合預測（conformal prediction）是一類集合預測方法：它不要求模型本身正確，只要校準資料與新資料可交換（例如彼此獨立且同分布），就能以有限樣本保證集合的涵蓋率。符合風險控制（CRC）[28] 把「涵蓋率」推廣為任何有界、且隨門檻單調變化的損失；本研究的損失是一個案件中被集合漏掉的 gold 比例，也就是偽陰性率。式 (7) 取校準集上平均損失經 $n/(n+1)$ 修正後仍不超過 $\alpha$ 的最小集合；修正項讓保證在有限樣本下成立，即新案件的期望偽陰性率不超過 $\alpha$。這個保證有兩個前提需要留意：它是對案件取平均，並非每一案都成立；它也依賴可交換性，時間切分下的分布轉移會讓它失準。這是測試集偽陰性率略高於 $\alpha$ 的背景，也是加權 CRC [29] 的動機。

**召回融合與約束選擇。** 倒數名次融合（RRF）[30] 只用名次合併多個排序：候選的分數是各排序中 $1/(k+r)$ 的總和，$r$ 為名次，$k=60$ 用來壓低單一排序的極端名次，因此不需要先把不同尺度的分數正規化。約束解碼 [16]–[18] 在每一步只允許合法的輸出；本研究的合法輸出是 $C(x)$ 中尚未選過的完整條文字串，以及「結束」。在這種多選一的情境中，直接比較 LLM 給各選項的機率，會偏向常見或較短的字串，稱為表面形式競爭 [19]。領域條件 PMI 減去同一選項在只給領域前綴時的對數機率，以抵消這種先天偏好；式 (8) 再加上 $\eta\log q$，把幾何模型的適用度當作先驗。

**術語。** gold 指檢查報告列出、並經角色規則判定為具體義務的條文。非標註引用指存在且版本正確、但不在 gold 中的引用；它不一定是錯誤，第 7 章的人工抽查與附錄的 LLM 裁定即在檢查這一點。

# 4. 資料與版本化法規知識圖譜

## 4.1 資料來源與案件處理

- **法規**：以臺南市職安健康處整理的職安法規清單 [31] 為起點，與檢查報告實際引用的法規交叉比對，再從全國法規資料庫 [32] 補足清單未收錄者。各法規歷次修正版本的 PDF（含附表）都取自全國法規資料庫，共 61 部、133 個版本。
- **職災檢查報告**：主要來源是職業安全衛生署公開的重大職災實例摘要 [33]，目前公開到民國 110 年度。108 年度以後的摘要未列條號，因此只使用 103–107 年度中、事故日在《職業安全衛生法》施行日以後的案件。為涵蓋 108 年度以後的案件，另收錄臺中市勞動檢查處公開的重大職業災害案例 [34]（民國 104–115 年）。
- **母體**：重大職業災害公開網 [35] 107–115 年資料（2,521 案），只用於代表性評估，不作模型輸入或標籤。

收錄事故日在《職業安全衛生法》施行日（2014-07-03）以後的案件；抓不到事故日的案件直接排除，不以檔案年度近似，收錄 1,410 案。人名以規則、停用詞與人工抽查遮蔽。同一事故跨來源重複者每組只保留一案，去重後 1,245 案進入切分。

本研究以重大職災檢查報告作為評估資料，原因在於這些報告的「原因分析」與「對策」由勞動檢查人員依調查結果寫成，並在括號中列出違反的具體條文。這使它成為公開資料中少數由專業人員逐案標示適用條文的來源。本研究的標準答案取自這些引用，而不是另行由研究團隊標註。

![圖 2 版本化法規知識圖譜示意（以兩個版本為例）。每個版本各自成圖，條、項、款以 HAS_PART 相連；同一義務在不同版本間以 SAME_CONCEPT 對齊，版本之間以 NEXT_VERSION 相連，子法以 DELEGATED_BY 連到母法的授權條文。案件的 gold 依事故日綁定當時有效的版本。右側為全圖規模](fig/fig2_kg.png){width=15cm .wide}

## 4.2 標籤

從報告「原因分析」與「對策」中的括號引用，解析法規名稱、條、項、款，依明文的角色規則區分具體義務、母法依據、管理與範圍外法規；只有具體義務條文作為標準答案（以下稱 gold）。每條引用依事故日綁定當時有效的版本。gold 共 2,956 條次，每案平均 2.32 條，其中 65.2% 寫到項或款；主評估單位為「條」。

報告常在括號引用前改寫條文內容。把 3,023 個改寫句與所引條文（對應項款）比對，3,013 個（99.7%）內容一致，疑似條號錯 3 個、只見於非事故日版本的文字 1 個、無法核對 6 個。這表示報告中「名稱一致」的引用也大多「內容一致」，gold 不做修改。

## 4.3 事前切分規則

以去重組為單位、依事故年份切分：訓練集為 2014 下半年至 2016 年（627 案），2017 年的 250 案對半分為調參集與校準集（各 125 案），測試集為 2018 年起（368 案）。測試集中 2019 年以後的 122 案全部來自臺中市，因為職安署彙編只到 107 年。生成實驗另依時期與災害類型分層，從測試集抽出生成評估樣本（150 案）；第二階段評估樣本是測試集中其餘的 218 案，第一階段的生成實驗從未在其上執行。測試集對訓練集的文字 5-gram Jaccard 最大為 0.41，沒有近似重複。測試集 929 個 gold 條次中，94.2% 的概念在訓練集出現過；其中 279 條次的版本與訓練集不同、概念相同，必須靠跨版本對齊才能連起來。下文一律以「測試集」稱全部 368 案、「生成評估樣本」稱第一階段生成實驗的 150 案、「第二階段評估樣本」稱其餘的 218 案。

## 4.4 法規知識圖譜

每部法規的各修正版本各自成圖（圖 2）：條 8,390、項 12,019、款 15,650、目 1,775，另有概念 2,951、但書 1,150、數值門檻 641、附表 274、用詞 263、公式 141、變數 186。施行日取版本表頭日期與施行條款所定日期的較晚者。跨版本對齊以相鄰版本的字元 n-gram TF-IDF 相似度做一對一指派，形成「同一義務」的 SAME_CONCEPT 邊（8,130 條）；抽查 10 組內容有修改的配對，10 組都是同一義務。其他邊包括 HAS_PART（38,815）、REFERS_TO（8,304）、NEXT_VERSION（5,251）與 DELEGATED_BY（170）。

## 4.5 代表性

測試集與公開網 107–115 年的災害類型分布，總變異距離 TVD＝0.076，公開網占比 ≥ 1% 的類型在測試集中都有出現（表 1）。測試集中 2019 年以後的案件全部來自臺中市，時期與來源因此重疊；為了分開兩者，另以訓練集與調參、校準集中事故日 104–107 年的同期案件比較兩個來源；同期案件中，職安署彙編 792 案的混合召回 R@50 為 0.963、平均 gold 2.27 條；臺中市只有 7 案，分別為 1.000 與 1.43 條，只能作為方向參考。

Table: 表 1 代表性：測試集與公開網的災害類型分布
| 項目 | 測試集 | 公開網 107–115 年 |
|---|---|---|
| 案數 | 368 | 2,521 |
| 墜落、滾落 | 0.486 | 0.491 |
| 物體倒塌、崩塌 | 0.076 | 0.089 |
| 被撞 | 0.079 | 0.051 |
| 災害類型 TVD | 0.076 | — |

# 5. 方法

## 5.1 任務

輸入是一則職災案情 $x$ 與事故日 $t$。案情包含案名、災害類型與媒介物、發生經過與原因分析；文中的條號已經遮蔽，括號內的法規引用也已移除，以免洩漏答案。輸出是違反的條文集合，每一條都必須屬於 $U(t)$。本研究分兩個任務：**條文推論**從 $U(t)$ 排序並輸出條文集合；**約束生成**讓 LLM 在條文推論的候選集合內逐條選擇引用，並與自由生成比較引用品質。

## 5.2 候選全集與召回

$U(t)$ 是事故日有效版本中、屬於義務類法規的條文，所有方法共用，gold 全部落在其中。召回以 BM25（字元二元組）[36]、句向量（Qwen3-Embedding-0.6B）[37] 與災害代碼共現三路分數，經 RRF（$k=60$）[30] 融合，取前 50 名作為所有學習方法共用的候選。

## 5.3 盒子適用度模型

**圖聚合。** 條文節點 $p$ 的句向量 $h_p$ 先經一層、關係平均的聚合 [25]：

$$\begin{aligned}
h'_p &= \left[\,h_p\;\Vert\;\frac{1}{|R_p|}\sum_{r\in R_p}W_r\,\bar h_r(p)\right],\\
\bar h_r(p) &= \frac{1}{|N_r(p)|}\sum_{u\in N_r(p)}h_u
\end{aligned}$$

其中關係 $r$ 為 HAS_PART、REFERS_TO、DELEGATED_BY 及其反向，以及連接同一概念各版本條文的 SAME_CONCEPT；$R_p$ 只計 $p$ 有鄰居的關係，$W_r$ 不含偏差。

**案件是點，條文是盒子。** 條文映射為以中心與寬度參數化的盒子 [38]，案件映射為點：

$$\begin{aligned}
B_p &= [\,c_p-w_p,\ c_p+w_p\,],\\
c_p &= f_c(h'_p),\quad z_x=f_z(e_x),\\
w_p &= \mathrm{softplus}\left(f_w(h'_p)\right)+\epsilon
\end{aligned}$$

$f_c$、$f_w$、$f_z$ 為兩層前饋網路，$e_x$ 為案情的句向量，$\epsilon=10^{-4}$。幾何適用度是點落在盒子內的軟隸屬度（溫度 $\tau$）；此設計延續盒子嵌入以區域表示概念的想法 [20], [38]：

$$\begin{aligned}
g(x,p) &= \sum_{d=1}^{D}\log\sigma\left(\frac{z_{x,d}-c_{p,d}+w_{p,d}}{\tau}\right)\\
&\quad+\sum_{d=1}^{D}\log\sigma\left(\frac{c_{p,d}+w_{p,d}-z_{x,d}}{\tau}\right)
\end{aligned}$$

**適用度分數。** 本研究把盒子項與召回特徵線性組合：盒子項之外，再加上 7 維的召回特徵 $\phi$，即三路召回分數在該案全集內的標準化值，以及三路與 RRF 各自的倒數名次 $1/(60+r)$。

$$\begin{aligned}
s(x,p) &= g(x,p)+\mathbf w^\top\phi(x,p)+b,\\
\hat p(x,p) &= \sigma\left(s(x,p)\right)
\end{aligned}$$

**條文之間的包含。** 以 Gumbel 盒子（溫度 $\beta$）[20], [21] 計算條件機率，交集的上下界以 $\beta\,\mathrm{logsumexp}$ 平滑：

$$\begin{aligned}
\log P(B_g\mid B_s) &= \log\mathbb E\,\mathrm{Vol}(B_s\cap B_g)\\
&\quad-\log\mathbb E\,\mathrm{Vol}(B_s),\\
\mathbb E\,\mathrm{Vol}(B) &= \prod_{d}\beta\,\mathrm{softplus}(u_d),\\
u_d &= \frac{hi_d-lo_d}{\beta}-2\gamma
\end{aligned}$$

**訓練目標。**

$$\begin{aligned}
\mathcal L &= -\overline{\log\hat p^{+}}-\sum_j v_j\log\left(1-\hat p^{-}_j\right)\\
&\quad+\lambda_\text{sub}\left(\mathcal L_\text{sub}+\mathcal L^{-}_\text{sub}\right)\\
&\quad+\lambda_\text{vol}\,\mathcal L_\text{vol}
\end{aligned}$$

- 適用度項：正例取平均。負例取自候選前 50 名中的非 gold 條文與同章的兄弟條文，每個正例配 8 個，並以自對抗權重 $v=\mathrm{softmax}(\kappa\log\hat p^-)$ 加權 [26]。
- $\mathcal L_\text{sub}=-\log P(B_g\mid B_s)$，條件機率的形式依 [21]：同一括號中「具體條文 ⊑ 母法款」、母法的款 ⊑ 項，以及項 ⊑ 其所屬的條。
- $\mathcal L^{-}_\text{sub}=-\log\left(1-P(B_{g'}\mid B_s)\right)$：具體條文不應落入同一項的其他款；項不應落入同章的另一條。
- $\mathcal L_\text{vol}$：本研究加入的體積正則項，取盒子對數期望體積超過「全部條文盒子的中位數＋2」的部分。
- 本研究取 $D=64$、$\tau=\beta=0.1$、$\kappa=1$、$\lambda_\text{sub}=0.1$、$\lambda_\text{vol}=0.01$；以調參集的 example-F1 早停。

**對照模型。** 點向量模型把條文也映射為點 $e_p$，以 $g=(z_x\cdot e_p)/\tau$ 取代式中的盒子項，階層約束改為距離（$D=256$）；無圖聚合盒子模型去掉圖聚合；召回特徵線性融合只有 $\mathbf w^\top\phi+b$。所有學習方法只用訓練集訓練，超參數只在調參集上選定。

## 5.4 校準與 CRC

以校準集擬合 Platt 校準 [27]，$q(x,p)=\sigma\left(a\,s(x,p)+b'\right)$。CRC [28] 以校準集上的平均偽陰性率 $\hat R_n(\lambda)$ 決定門檻：

$$\begin{aligned}
\hat\lambda &= \inf\left\{\lambda:\frac{n}{n+1}\hat R_n(\lambda)+\frac{1}{n+1}\le\alpha\right\},\\
C(x) &= \{\,p:q(x,p)\ge1-\hat\lambda\,\}
\end{aligned}$$

偽陰性率以全部 gold 為分母，前 50 名以外的 gold 一律算漏掉。$\alpha=0.1$ 時 $\hat\lambda=0.97$，即門檻 $q\ge0.03$。條文推論的主要比較使用 top-$k$ 集合，$k$ 在調參集上選定，本方法為 $k=2$；CRC 集合則交給約束生成。

## 5.5 約束生成與修正停止準則

骨幹為 Qwen3-8B [39]，並關閉思考模式。提示包含 2 個訓練集範例、案情，以及 $C(x)$ 中全部條文的證據卡；每張證據卡是含項款編號的條文全文。第 $t$ 個引用槽對剩餘候選與結束選項「〔無其他適用條文〕」計分：

$$\begin{aligned}
S_t(c) &= \overline{\log p_\theta(c\mid x,y_{<t})}\\
&\quad-\overline{\log p_\theta(c\mid\text{domain})}\\
&\quad+\eta\log q(x,c),\\
c &\in \left(C(x)\setminus y_{<t}\right)\cup\{\text{END}\}
\end{aligned}$$

前兩項是逐 token 平均的領域條件 PMI [19]，domain 為固定前綴「適用條文：」；第三項 $\eta\log q$ 是本研究加入的幾何先驗，結束選項的先驗為 $\eta\log q_\text{end}$。取分數最高者，選到結束選項就停止，最多 8 條。第一階段 $q_\text{end}=0.5$，$\eta=4$ 在調參集上依引用 F1 選定。模型只能輸出候選中的完整字串「法規名稱＋條號」，候選又只來自 $U(t)$，因此 H1、H2 依構造為 0。

第一階段的約束生成偏向保守（第 7 章）。第二階段的**修正停止準則**有兩處改動：

$$\begin{aligned}
&|y_{<t}|<\text{min}_k\ \Rightarrow\ \text{END}\notin\arg\max,\\
&t^*=\arg\max_{t}\ \text{exF1}_{\text{調參集}}\left(\{c:q(x,c)\ge t\}\right)
\end{aligned}$$

已選條數少於 $\text{min}_k$ 時結束選項不參與選擇；$q_\text{end}$ 改由調參集上「門檻集合」的 example-F1 校準，得 $t^*=0.30$。在調參集的 60 案上，以 $q_\text{end}\in\{0.30,0.20,0.10\}$ 與 $\text{min}_k\in\{0,1\}$ 共 6 個設定比較引用 F1，另加一個最多選 2 條的參考設定；依事前規則選定 $\text{min}_k=1$、$q_\text{end}=0.20$、最多 8 條；$\eta$ 維持 4。

Table: 表 2 方法一覽 {.wide}
| 方法 | 候選 | 選擇方式 | 幾何先驗 |
|---|---|---|---|
| 約束生成 | CRC 集合 | 逐槽 PMI＋$\eta\log q$ | 有（$\eta=4$） |
| 約束生成（修正停止準則） | CRC 集合 | 同上＋$\text{min}_k$、$q_\text{end}$ 校準 | 有 |
| 無幾何先驗之約束生成 | CRC 集合 | 逐槽 PMI | 無（$\eta=0$） |
| 開源模型自由生成 | RRF 前 10 的證據卡 | 自由生成 | — |
| 商用模型自由生成 | 同上 | Claude Sonnet 5.5 自由生成 | — |
| ＋事後過濾 | — | 刪除不在 $U(t)$ 的引用 | — |
| ＋幾何候選集合 | CRC 集合中 $q$ 最高的 15 張證據卡 | 自由生成，只保留這 15 條內的引用 | — |

# 6. 實驗設計

## 6.1 兩階段的事前登記

兩個階段都在看測試集之前，把設定檔、主要比較、檢定方向與樣本規則寫入檔案並計算雜湊鎖定；測試集的模型輸出只計算一次。條文推論與第一階段生成分段鎖定。第二階段鎖定前，修正停止準則的參數只在調參集上選定，第二階段評估樣本（218 案）從未執行過第一階段的生成實驗。所有主要比較都以 Holm 校正 [40]（$\alpha=0.05$、單尾），差值的信賴區間以案件層級成對 bootstrap（10,000 次）估計。

Table: 表 3 主要比較 {.wide}
| 編號 | 比較 | 指標 | 方向 |
|---|---|---|---|
| ① | 本方法 vs BM25 | example-F1 | 較高 |
| ② | 本方法 vs 無圖聚合盒子模型 | example-F1 | 較高 |
| ③ | 約束生成 vs 開源模型自由生成 | 非標註引用率 | 較低 |
| ④ | 本方法 vs 點向量模型 | tail-F1 | 較高 |
| P1 | 修正停止準則 vs 第一階段約束生成 | 引用 F1 | 較高 |
| P2 | 修正停止準則 vs 開源模型自由生成＋事後過濾 | 非標註引用率 | 較低 |
| P3 | 商用模型＋幾何候選集合 vs 商用模型自由生成 | 引用 F1 | 不劣於（界限 0.05） |

①–④ 為第一階段的比較，在測試集 368 案上評估，其中 ③ 使用生成評估樣本（150 案）；P1–P3 為第二階段的比較，在第二階段評估樣本（218 案）上評估。P2 的對照組加上事後過濾，是為了區分「零捏造」與「選對條文」：事後過濾也能讓 H1 歸零，P2 檢驗的是約束生成在相關性上是否仍有優勢。

## 6.2 指標

- **條文推論**：example-F1、macro-F1、tail-F1、R@K，以及 CRC 集合的實際偽陰性率與平均大小；tail 指訓練集中概念頻率位於後 50% 的條文。
- **約束生成**：H1、H2 的比率；引用精確率、召回率與 F1，三者都先跨案加總 TP、FP、FN 再計算；非標註引用率，即有效引用中不在 gold 的比例；空集合案數。第二階段另以描述性的嚴格精確率把無效引用也算作錯誤。

## 6.3 人工抽查與 LLM 裁定

非標註引用不一定是錯誤。第一階段從約束生成與開源模型自由生成的非標註引用中各取至多 20 筆；約束生成只有 15 筆，因此全部納入，共 35 筆，盲化後由一位法律系學生判定「誤用／可辯護／無法判斷」，三類事前固定。第二階段以同一判定準則設計 LLM 裁定器 [41]：由 Claude Sonnet 5.5 在盲化條件下裁定，不同方法輸出的相同條文只裁定一次。先在這 35 筆上與人工判定比較：三類 Cohen's κ [42] ≥ 0.6 才把裁定結果放進主表，0.4–0.6 只放附錄 [43]，低於 0.4 不做正式裁定。

## 6.4 幾何模型的穩健性

第一階段只用單一種子，且點向量模型的維度（256）大於盒子模型（64）。第二階段在不使用測試集的時間滾動驗證上檢查：fold 1 以 2014 下半年至 2015 年訓練、2016 年評估；fold 2 以原訓練集訓練、以原校準集評估；早停、$k$ 與 CRC 都只用各 fold 自己的調參部分。比較參數量對齊的盒子與點向量（盒子 $D=64$ 對點 $D=128$、盒子 $D=128$ 對點 $D=256$），每個設定 3 個種子；另在 fold 2 上報告主要模型的種子變異，並檢查加權 CRC 在分布轉移下的涵蓋率。

# 7. 結果

## 7.1 條文推論

表 4 為測試集 368 案的條文推論結果。混合召回的前 50 名涵蓋 97.8% 的 gold（R@50＝0.978），所有學習方法在這 50 個候選內重新排序。本方法的 example-F1 為 0.561，高於 BM25 的 0.511 與召回特徵線性融合的 0.462；點向量模型的 example-F1 最高（0.591）。CRC 集合（$\alpha=0.1$）以本方法最小（平均 10.68 條），但實際偽陰性率 0.119 高於 $\alpha$；點向量模型與混合召回為 16.39 條（0.096）與 14.54 條（0.111）。為了在相同涵蓋率下比較，我們事後在校準集上把各方法的門檻都調到偽陰性率 0.10，再套用到測試集。此時本方法在測試集上的平均集合為 9.83 條（偽陰性率 0.130），點向量模型 12.97 條（0.114），混合召回 13.13 條（0.127）。

Table: 表 4 條文推論（測試集，n＝368；top-$k$ 集合與 CRC 集合） {.wide}
| 方法 | example-F1 [95% CI] | tail-F1 | CRC 平均大小 | CRC 偽陰性率 |
|---|---|---|---|---|
| BM25 | 0.511 [0.481, 0.539] | 0.571 | 29.03 | 0.105 |
| 混合召回（RRF） | 0.442 [0.413, 0.472] | 0.293 | 14.54 | 0.111 |
| 召回特徵線性融合 | 0.462 [0.430, 0.493] | 0.479 | 16.18 | 0.098 |
| **本方法** | 0.561 [0.532, 0.589] | 0.526 | 10.68 | 0.119 |
| 點向量模型 | 0.591 [0.563, 0.618] | 0.583 | 16.39 | 0.096 |
| 無圖聚合盒子模型 | 0.450 [0.420, 0.480] | 0.280 | 18.12 | 0.123 |

## 7.2 第一階段主要比較

比較 ① 本方法優於 BM25（example-F1 差 0.051，95% CI [0.022, 0.080]，單尾 $p=0.0002$）；② 有圖聚合的盒子優於無聚合的盒子（差 0.111 [0.082, 0.139]，$p<0.0001$）；③ 約束生成的非標註引用率低於開源模型自由生成（0.116 對 0.491，差 −0.375 [−0.444, −0.304]，$p<0.0001$）。①–③ 在 Holm 校正後都顯著。④ 方向與假設相反：本方法的 tail-F1 為 0.526，點向量模型為 0.583（差 −0.058 [−0.117, 0.000]，$p=0.9755$），不拒絕 $H_0$。

召回特徵的貢獻很大：去掉 $\phi$ 後，盒子、點向量與無聚合盒子模型的 example-F1 分別下降 0.275、0.261、0.189，且都低於 BM25。但只有召回特徵的線性融合（0.462）仍低於本方法（0.561），表示圖聚合與幾何項有額外貢獻。調參集上，幾何項與召回特徵對同案排序的貢獻約各半（幾何項占同案分數標準差的 0.48）。

## 7.3 約束生成（第一階段）

表 5 為生成評估樣本（150 案）的結果。約束生成與無幾何先驗之約束生成只能輸出候選集合中的完整字串，捏造條文與版本錯置依構造為 0；同一提示下的開源模型自由生成有 9 筆捏造（2.0%），全部是法規名稱與條號錯配。約束生成的精確率最高（0.884），但其中有 54 案輸出空集合，召回只有 0.286，引用 F1（0.433）低於開源模型自由生成（0.538）。只差幾何先驗的比較（探索性）：加入先驗後精確率由 0.510 提高到 0.884（差 0.374 [0.264, 0.485]），召回由 0.193 提高到 0.286。商用模型自由生成的引用 F1 最高（0.697），在生成評估樣本上沒有捏造。

Table: 表 5 約束生成第一階段（生成評估樣本，n＝150） {.wide}
| 方法 | 捏造（筆） | 精確率 | 召回率 | 引用 F1 | 非標註引用率 | 空集合 |
|---|---|---|---|---|---|---|
| **約束生成** | 0 | 0.884 | 0.286 | 0.433 | 0.116 | 54 |
| 無幾何先驗之約束生成 | 0 | 0.510 | 0.193 | 0.281 | 0.490 | 40 |
| 開源模型自由生成 | 9 | 0.509 | 0.570 | 0.538 | 0.491 | 0 |
| 商用模型自由生成 | 0 | 0.784 | 0.628 | 0.697 | 0.216 | 0 |

## 7.4 人工抽查

非標註引用的人工抽查（35 筆，盲化）中，約束生成的 15 筆中有 11 筆可辯護、4 筆誤用，誤用比例為 0.267，Wilson 95% 信賴區間 [44] 為 [0.109, 0.520]；開源模型自由生成的 20 筆中有 9 筆誤用，誤用比例 0.450 [0.258, 0.658]，另有 10 筆可辯護、1 筆無法判斷。約束生成的 11 筆可辯護中，有 3 筆被評分者標為原報告應列而漏列的關鍵條文。兩者的信賴區間重疊，樣本小，不做檢定。

## 7.5 第二階段：修正停止準則與幾何候選集合

第二階段在第二階段評估樣本（218 案）上執行，三項主要比較都在 Holm 校正後顯著（表 6、表 7）。

- **P1**：修正停止準則後，引用 F1 由 0.456 提高到 0.594（差 +0.138 [+0.101, +0.180]），空集合由 85 案降為 0 案；提高主要來自召回（0.315 → 0.531），精確率由 0.827 降為 0.673。錯誤分解（圖 3）顯示，「在 CRC 集合內卻沒被選」的 gold 條次由 56.5% 降為 34.8%；不在召回前 50 名（2.6%）與不在 CRC 集合（9.4%）的部分不受停止準則影響。
- **P2**：與開源模型自由生成加事後過濾相比，非標註引用率為 0.327 對 0.477（差 −0.150 [−0.193, −0.107]）。P2 的差異同時來自候選來源（幾何候選集合 vs 混合召回前 10）與解碼方式。在相同的幾何候選集合下，約束解碼的非標註引用率仍比自由生成低 0.071 [0.033, 0.110]，表示解碼層級的約束在候選集合之外仍有獨立的效果。這項比較是事後比較，未事前登記；其中自由生成的證據卡取集合中 $q$ 最高的 15 條。事後過濾也能讓捏造歸零（過濾前 7 筆），事後過濾前的自由生成，嚴格精確率為 0.517；代價是召回（0.531 對 0.616）。
- **P3**（不劣性，界限 −0.05）：商用模型加上幾何候選集合的引用 F1 為 0.748，自由生成為 0.698，差 +0.050 [+0.020, +0.082]，單尾 95% 下界 +0.025。結論是**不劣，且差值的信賴區間不含 0**；「優於」不是事前登記的假設，只作為探索性觀察。

Table: 表 6 第二階段（第二階段評估樣本，n＝218） {.wide}
| 方法 | 捏造（過濾前） | 精確率 | 召回率 | 引用 F1 | 非標註引用率 [95% CI] | 空集合 |
|---|---|---|---|---|---|---|
| 約束生成（第一階段設定） | 0 | 0.827 | 0.315 | 0.456 | 0.173 [0.120, 0.226] | 85 |
| **約束生成（修正停止準則）** | 0 | 0.673 | 0.531 | 0.594 | 0.327 [0.283, 0.370] | 0 |
| 無幾何先驗之約束生成（修正停止準則） | 0 | 0.686 | 0.365 | 0.477 | 0.314 [0.260, 0.370] | 0 |
| 開源模型自由生成＋事後過濾 | 0（7） | 0.523 | 0.616 | 0.566 | 0.477 [0.439, 0.513] | 0 |
| 開源模型＋幾何候選集合 | 0（14） | 0.602 | 0.663 | 0.631 | 0.398 [0.360, 0.435] | 1 |
| 商用模型自由生成 | 0 | 0.759 | 0.646 | 0.698 | 0.241 [0.202, 0.280] | 0 |
| 商用模型＋幾何候選集合 | 0 | 0.767 | 0.731 | 0.748 | 0.233 [0.196, 0.269] | 6 |

Table: 表 7 第二階段的主要比較與探索性比較（案件層級成對 bootstrap 10,000 次） {.wide}
| 比較 | 指標 | 差 [95% CI] | 檢定 |
|---|---|---|---|
| P1 修正停止準則 vs 第一階段設定 | 引用 F1 | +0.138 [+0.101, +0.180] | $p<0.0001$，Holm 顯著 |
| P2 修正停止準則 vs 自由生成＋事後過濾 | 非標註引用率 | −0.150 [−0.193, −0.107] | $p<0.0001$，Holm 顯著 |
| P3 商用模型＋幾何候選集合 vs 商用模型 | 引用 F1 | +0.050 [+0.020, +0.082] | 不劣，Holm 顯著 |
| 有 vs 無幾何先驗（修正停止準則） | 引用 F1 | +0.117 [+0.078, +0.157] | 探索性 |
| 開源模型＋幾何候選集合 vs ＋事後過濾 | 引用 F1 | +0.065 [+0.034, +0.096] | 探索性 |
| 盒子 $q$ vs 點向量 $q$ 作為先驗 | 引用 F1 | −0.023 [−0.051, +0.004] | 探索性 |

![圖 3 每一條 gold 條次的去向（第二階段評估樣本）：命中、不在召回前 50 名、不在 CRC 集合、在集合內但沒被選](fig/fig2_error_decomp.png){width=14cm .wide}

**非標註引用的裁定（附錄表 A1）。** LLM 裁定器與人工判定的三類 κ＝0.585（二元 κ 0.679），依事前門檻屬中度一致，結果只放附錄。含非標註引用的 192 案、548 條全部裁定；修正停止準則後的約束生成，裁定後精確率為 0.897（gold 精確率 0.673），開源模型自由生成為 0.845（0.523）。

## 7.6 幾何模型的穩健性

時間滾動驗證不使用測試集，每個設定跑 3 個種子。在這個驗證上，參數量對齊後盒子的 tail-F1 高於點向量：盒子 $D=64$ 對點 $D=128$ 差 +0.174 [+0.135, +0.214]，盒子 $D=128$ 對點 $D=256$ 差 +0.051 [+0.015, +0.086]；example-F1 的差為 +0.001 與 +0.028（表 8）。同一設定的種子標準差為 0.04–0.07（example-F1，fold 2）。分布轉移下的加權 CRC 是在測試集上的事後分析：事前規格的分類器把臺中市近年案件的偽陰性率由 0.147 降到 0.039，但集合由 11.49 條擴大到 44.89 條，幾乎收下全部候選；以交叉驗證選正則化強度的版本屬事後探索，其權重近乎常數，結果與未加權相同。

Table: 表 8 參數量對齊的盒子與點向量（時間滾動驗證，兩個 fold 合併，n＝393）
| 比較 | example-F1 差 [95% CI] | tail-F1 差 [95% CI] |
|---|---|---|
| 盒子 $D=64$ vs 點 $D=128$ | +0.001 [−0.020, +0.021] | +0.174 [+0.135, +0.214] |
| 盒子 $D=128$ vs 點 $D=256$ | +0.028 [+0.012, +0.045] | +0.051 [+0.015, +0.086] |

# 8. 討論

## 8.1 保證與召回的取捨

捏造與版本錯置為 0 是**依構造的保證**，不是實驗發現：模型只能從事故日有效的候選中選擇。本研究的貢獻在於讓這個保證可以做到而且有用：候選全集需要版本化圖譜與以施行條款為準的施行日；集合要小而高涵蓋，保證才有意義（平均 10.68 條）；而自由生成確實會出錯，錯誤型態是法規名稱與條號錯配。事後過濾同樣能取得零捏造，因此第二階段以 P2 正面檢定。P2 的差異同時來自候選來源（幾何候選集合 vs 混合召回前 10）與解碼方式。在相同的幾何候選集合下，約束解碼的非標註引用率仍比自由生成低 0.071 [0.033, 0.110]，表示解碼層級的約束在候選集合之外仍有獨立的效果。這項比較是事後比較，未事前登記；其中自由生成的證據卡取集合中 $q$ 最高的 15 條。

第一階段的保守（54 案空集合）來自停止準則：結束選項的先驗沒有重新校準，且第一槽允許結束。第二階段修正後召回提高、空集合歸零（P1），但仍有 34.8% 的 gold 條次在集合內卻沒被選，是下一步的主要改善空間。

## 8.2 非標註不等於錯誤

gold 是原報告列出的條文，本身並不完整；以引用圖譜驗證幻覺時，量到的很大程度是真值資料的涵蓋率 [4]。人工抽查中約束生成的非標註引用多數可辯護；第二階段的裁定也顯示，各方法的 gold 精確率都被低估，且低估程度不同（附錄表 A1）。因此本研究並列報告 gold 精確率與裁定結果，不以裁定取代 gold。裁定器與商用模型屬於同一模型家族，可能偏袒商用模型；讀者可以只看不含裁定的數字。

## 8.3 幾何的作用

「幾何適用度模型整體有用」有三個證據：比較 ① 優於 BM25；比較 ② 有圖聚合的盒子優於無聚合的盒子；只有召回特徵的線性融合低於本方法。作為生成的先驗，幾何適用度在兩個階段的作用不同，必須分開陳述：第一階段允許第一個引用槽就結束，此時先驗主要提升**精確率**（0.510 → 0.884）；第二階段要求至少選一條，此時先驗主要提升**召回**：與無幾何先驗相比，引用 F1 提高 0.117、召回提高 0.166，精確率相近。先驗在保守的停止準則下幫助模型「不選錯」，在強制選擇後幫助模型「選到對的」。另一方面，以盒子模型或點向量模型的 $q$ 作為先驗，引用 F1 的差 −0.023 的信賴區間含 0：兩者作為先驗沒有可辨識的差別，本研究不宣稱盒子 $q$ 較好。

## 8.4 盒子與點向量

盒子在長尾條文上的優勢依賴維度設定與資料切分：在參數量對齊的滾動驗證上為正，在事前登記的測試集比較上為負且不顯著。本研究不宣稱盒子在長尾上穩定優於點向量。第一階段只訓練一個種子，而同一設定的種子標準差（0.04–0.07）與比較 ① 的差值（0.051）同量級；① 的信賴區間只反映案件抽樣的不確定性，不含訓練的隨機性。包含約束多集中在少數上位條文，對長尾條文的約束很少，是可能的原因；以章與法規版本盒子建立的結構化階層盒子在滾動驗證上沒有改善（附錄）。

## 8.5 幾何候選集合：與模型無關的保證層

商用模型的引用 F1 最高；約束生成提供的是不依賴模型的可驗證保證，而不是更高的 F1。第二階段顯示，**幾何候選集合是與模型無關的關鍵元件**：開源模型與商用模型加上它都提升引用 F1：開源模型相對於事後過濾提高 0.065（探索性），商用模型提高 0.050（P3），並取得零捏造、零版本錯置的構造性保證。開源模型加上幾何候選集合的引用 F1（0.631）高於修正後的約束生成（0.594），但非標註引用率也較高（0.398 對 0.327）；約束解碼在幾何候選集合之上，以較低的召回換取更低的非標註引用率（7.5 的事後比較：相同候選下低 0.071）。開放權重的 8B 模型可以在單張 GPU 上逐 token 計分，這是約束選擇的必要條件；它也能在機關內部部署，不必把案情送到外部；需要較高召回時，可以直接把幾何候選集合交給其他模型使用。

# 9. 結論

- **RQ1**：只用公開政府文件，可以建立 61 部法規、133 個版本的版本化職安法規知識圖譜，以及 1,245 案依事故日綁定版本的條層級標籤；報告引用的內容一致性為 99.7%。
- **RQ2**：圖聚合加盒子適用度模型優於 BM25（example-F1 0.561 對 0.511）與無圖聚合的盒子（差 0.111）；但盒子在長尾條文上沒有穩定優於點向量：事前登記的比較方向相反（tail-F1 0.526 對 0.583），參數量對齊的滾動驗證上則為正。
- **RQ3**：只在幾何候選集合內選擇，依構造排除捏造與版本錯置，並降低非標註引用率（0.116 對 0.491）；代價是召回（0.286）。修正停止準則後引用 F1 由 0.456 提高到 0.594，非標註引用率仍低於自由生成加事後過濾（0.327 對 0.477）；商用模型加上幾何候選集合的引用 F1 不劣於自由生成（0.748 對 0.698）。

本研究可以宣稱的是：在重大職災案情的條文引用上，版本化圖譜與幾何候選集合提供與模型無關的構造性保證，並在事前登記的比較中降低非標註引用；要件判斷、事實引用，以及一般檢查、行政裁罰與判決中的條文引用，都不在本研究的結論範圍內。

# 10. 研究限制與未來規劃

**適用範圍。** 職業災害只是職業安全衛生法規適用情境的一部分：多數違規在發生災害之前，就由例行檢查發現並處分；有爭議的處分與災害責任，則進入行政訴訟或刑事審判。本研究的資料只來自重大職災，因此結論只能延伸到「重大職災案情的條文引用」，在一般檢查、行政裁罰或判決上是否成立，仍待驗證。下一步可以從職安相關的行政訴訟與刑事判決建立標籤；判決書同樣明列適用的法條，而且經過司法審查。之後再擴展到職安以外、同樣有版本變動與授權子法結構的法規領域，例如環境保護或食品安全法規。在多個領域驗證之後，才能對一般的法規引用推論提出主張。

**主張範圍。** 本研究只在條文引用層面評估；要件是否成立、事實是否出自案情的推論幻覺沒有評估。質性檢查的 3 案中，有 2 案的理由在「排除其他條文」時與案情矛盾，這是下一步把要件判斷與事實引用納入約束的動機。主評估只到「條」；第一階段約束生成平均每案不到 1 條，細分到項款的意義有限，項款列為未來規劃。

**資料。** 測試集中 2019 年以後的案件全部來自臺中市，時期與來源部分混淆，只能做描述性的分期分來源分析；同期來源比較中臺中市只有 7 案。施行日以施行條款為準，沒有施行條款的版本假設修正日即施行日；跨版本對齊只抽查 10 組，無法估計漏連。輸入含「原因分析」，其中有改寫自條文的句子；只用發生經過時（附錄），所有方法都大幅下降，BM25 下降最多。

**方法與統計。** 所有學習方法在第一階段都只訓練一個種子，種子變異與部分差值同量級（8.4）。CRC 的保證要求校準集與測試集可交換；校準集全部是職安署 2017 年的案件，測試集的實際偽陰性率為 0.119，校準集缺少目標來源時，加權 CRC 無法修正。$\eta=4$ 位於網格邊界。召回特徵、結束選項與停止準則的修正都是看過調參集結果後決定的；都在鎖定前、未使用測試集，並記錄在決策檔。

**評估程序。** 兩個階段的主要比較都在看測試集之前登記並鎖定，測試集的模型輸出只計算一次。第一階段的結果不因第二階段修改，仍是主結果；第二階段是在從未執行過生成實驗的第二階段評估樣本上、事前登記的追加研究，與第一階段樣本重疊的對照一律標為事後。需要揭露的事項如下：(1) 鎖定前有三處讀過測試集的 gold，都只是描述性統計，沒有用來調參或選模型：資料卡的概念覆蓋率、版本對齊抽查的抽樣來源、引用內容一致性的核對；(2) 第二階段為了匯出候選，以鎖定的模型對測試集做了確定性的重推論，輸出與第一階段逐案相同，沒有產生新的評估數字；(3) 條文推論在第二階段評估樣本上的總體結果在第一階段已看過；(4) 第二階段第一次在雲端執行時沒有把輸出連到雲端硬碟，9 個已完成的執行在執行環境回收時遺失，只留下不含 gold 的摘要紀錄；經研究者同意，以相同的鎖定設定重新執行，新舊摘要的引用數、捏造率與解析失敗率逐項一致，視為原執行的復原；其中 3 個事後對照在原定截止時間後才完成，不進主要比較。

**人工評估。** 人工抽查只有一位評分者，第二位評分者未在截止前交回，因此沒有評分者間一致性；35 筆樣本小。LLM 裁定器與人工判定的三類 κ＝0.585，屬中度一致，因此裁定結果只放附錄，且裁定器與商用模型屬於同一模型家族。

**未來規劃。** 要件判斷與事實引用的約束與驗證器；項款層級的兩階段選擇；以近年臺中市案件納入校準集；多種子與相同維度下的幾何比較；多層關係注意力的圖聚合。

# 11. 跨域合作與分工

- **法律專業參與**：外部法律系學生在盲化條件下完成人工抽查與 3 則質性理由案例的檢查，並指出部分非標註條文其實是本案的關鍵條文；據此新增選填的「關鍵漏列」欄位，三類判定與主要統計量不變。引用角色、施行日、版本對齊等涉及法律解讀的事項以明文規則處理，不確定者由研究者判斷、不由程式推定。
- **資料取得**：法規取自全國法規資料庫；職災報告取自職業安全衛生署公開彙編與臺中市勞動檢查處公開報告；母體取自政府資料開放平臺。全部為公開政府文件，不重新散布原文，只公開來源清單與雜湊；含案情的檔案只在本機保存。
- **AI 工具使用揭露**：程式開發與本報告草稿的撰寫使用 Claude Code（Anthropic）作為助手，專案規則限制其行為：原始資料唯讀、測試集鎖定前不得執行、付費 API 只能經由有預算上限的用戶端、所有數字由程式產生。研究設計、法律判斷與人工評估由研究者與評分者執行。實驗中的 LLM 包括 Qwen3-8B 與 Qwen3-Embedding-0.6B，兩者為開放權重模型，以 Colab 上的 L4 GPU 執行；另以 Claude Sonnet 5.5 作為商用模型對照與第二階段裁定器；全部 API 花費為 USD 9.93。評分者手上的含案情資料未上傳至任何雲端服務。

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

[30] G. V. Cormack, C. L. A. Clarke, and S. Büttcher, “Reciprocal rank fusion outperforms Condorcet and individual rank learning methods,” in *Proc. SIGIR 2009*, 2009, pp. 758–759.

[31] 臺南市職安健康處，「職業安全衛生法相關法令規定及連結」，[線上]. Available: https://lsic.tainan.gov.tw/data-69946 ，擷取日期：2026-12-10。

[32] 法務部，「全國法規資料庫」，[線上]. Available: https://law.moj.gov.tw/ ，擷取日期：2026-12-10。

[33] 勞動部職業安全衛生署，「職災案例下載」（重大職災實例摘要），[線上]. Available: https://www.osha.gov.tw/48110/48461/48517/48553/lpsimplelist ，擷取日期：2026-12-10。

[34] 臺中市政府勞動檢查處，「重大職業災害案例分享」，[線上]. Available: https://www.doli.taichung.gov.tw/1516279/Lpsimplelist ，擷取日期：2026-12-10。

[35] 勞動部職業安全衛生署，「重大職業災害公開網」資料集，政府資料開放平臺，[線上]. Available: https://data.gov.tw/dataset/126835 ，擷取日期：2026-12-10。

[36] S. Robertson and H. Zaragoza, “The probabilistic relevance framework: BM25 and beyond,” *Foundations and Trends in Information Retrieval*, vol. 3, no. 4, pp. 333–389, 2009.

[37] Y. Zhang, M. Li, D. Long, X. Zhang, H. Lin, B. Yang, P. Xie, A. Yang *et al.*, “Qwen3 Embedding: Advancing text embedding and reranking through foundation models,” arXiv:2506.05176, 2025.

[38] H. Ren, W. Hu, and J. Leskovec, “Query2box: Reasoning over knowledge graphs in vector space using box embeddings,” in *Proc. ICLR 2020*, 2020.

[39] A. Yang *et al.*, “Qwen3 technical report,” arXiv:2505.09388, 2025.

[40] S. Holm, “A simple sequentially rejective multiple test procedure,” *Scandinavian Journal of Statistics*, vol. 6, no. 2, pp. 65–70, 1979.

[41] L. Zheng *et al.*, “Judging LLM-as-a-judge with MT-Bench and Chatbot Arena,” in *Advances in Neural Information Processing Systems 36 (NeurIPS 2023), Datasets and Benchmarks Track*, 2023.

[42] J. Cohen, “A coefficient of agreement for nominal scales,” *Educational and Psychological Measurement*, vol. 20, no. 1, pp. 37–46, 1960.

[43] J. R. Landis and G. G. Koch, “The measurement of observer agreement for categorical data,” *Biometrics*, vol. 33, no. 1, pp. 159–174, 1977.

[44] E. B. Wilson, “Probable inference, the law of succession, and statistical inference,” *Journal of the American Statistical Association*, vol. 22, no. 158, pp. 209–212, 1927.

# 附錄

Table: 表 A1 非標註引用的 LLM 裁定（第二階段評估樣本；κ＝0.585，依事前門檻只放附錄） {.wide}
| 方法 | 有效引用 | 非標註 | 可辯護 | 誤用 | gold 精確率 | 裁定後精確率 [95% CI] | 誤用率 [95% CI] |
|---|---|---|---|---|---|---|---|
| 約束生成（第一階段設定） | 202 | 35 | 28 | 7 | 0.827 | 0.965 [0.939, 0.989] | 0.035 [0.011, 0.061] |
| **約束生成（修正停止準則）** | 419 | 137 | 94 | 40 | 0.673 | 0.897 [0.865, 0.927] | 0.095 [0.068, 0.126] |
| 無幾何先驗之約束生成（修正停止準則） | 283 | 89 | 38 | 44 | 0.686 | 0.820 [0.768, 0.867] | 0.155 [0.113, 0.201] |
| 開源模型自由生成（＋事後過濾） | 625 | 298 | 201 | 75 | 0.523 | 0.845 [0.815, 0.875] | 0.120 [0.093, 0.147] |
| 開源模型＋幾何候選集合 | 585 | 233 | 149 | 65 | 0.602 | 0.856 [0.827, 0.884] | 0.111 [0.087, 0.137] |
| 商用模型自由生成 | 452 | 109 | 105 | 2 | 0.759 | 0.991 [0.982, 0.998] | 0.004 [0.000, 0.011] |
| 商用模型＋幾何候選集合 | 506 | 118 | 108 | 5 | 0.767 | 0.980 [0.965, 0.993] | 0.010 [0.002, 0.021] |

表 A1 為第二階段的 LLM 裁定。裁定器依事前的隨機順序逐案裁定，跨方法去重、盲化；含非標註引用的 192 案、548 條全部完成（可辯護 332、誤用 172、無法判斷 44）。裁定後精確率＝（gold 內＋可辯護）÷ 有效引用，無法判斷不算可辯護。已裁定的 192 案是至少一個方法有非標註引用的案件，其 gold 精確率比整個第二階段評估樣本低約 0.02–0.04；因為所有非標註引用都已裁定，裁定後精確率在整個第二階段評估樣本上也有定義。裁定器與商用模型屬於同一模型家族，商用模型的裁定結果可能偏高。表 A1 不作方法間比較的依據。

**結構化階層盒子與只用發生經過的輸入（時間滾動驗證，1 個種子）。** 以章名與法規名建立章盒子與法規版本盒子、加入「條⊆章⊆法規」的包含損失後，tail-F1 在兩個 fold 都下降（fold 1：0.305 → 0.242；fold 2：0.458 → 0.391）。只用案名、災害類型與發生經過、去掉原因分析時，所有方法的 example-F1 都大幅下降：BM25 下降 0.383 與 0.365，盒子下降 0.220 與 0.229，點向量下降 0.273 與 0.271。

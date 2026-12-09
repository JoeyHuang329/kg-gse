---
title: 知識圖譜驅動之約束生成：結合版本化法規圖譜與幾何空間嵌入抑制法規引用幻覺之研究
title_en: "Knowledge-Graph-Driven Constrained Generation: Suppressing Statutory Citation Hallucination with a Versioned Regulation Graph and Geometric Embeddings"
authors: 作者一 1*，作者二 2
affiliations:
  - 1 國立政治大學 ○○學系（聯絡信箱）
  - 2 國立政治大學 ○○學系
  - "* 通訊作者"
abstract: |
  大型語言模型在法規推論中常引用不存在、版本錯誤或不適用的條文。本研究以 61 部職業安全衛生法規、133 個版本建立版本化法規知識圖譜，並以 1,245 則職災檢查報告建立依事故日綁定版本的條層級標籤。方法以圖聚合與盒子適用度模型推論候選條文，再以符合風險控制（CRC）形成小而高涵蓋的集合；8B 開源模型只能在集合內逐條選擇，並以幾何適用度為先驗。測試集上，條文推論 ex-F1 為 0.561，優於 BM25 的 0.511；約束生成的捏造與版本錯置皆為 0，非標註引用率 0.116，自由生成為 0.491，但召回偏低（0.286）。（第二階段結果待填。）
keywords: 法律幻覺、法規知識圖譜、盒子嵌入、約束解碼、符合風險控制
abstract_en: |
  Large language models frequently cite statutes that do not exist, are not in force, or do not apply. We build a versioned regulation graph covering 61 occupational safety and health regulations (133 versions) and 1,245 inspection reports labeled at the article level against the version in force on the accident date. (English abstract to be completed.)
keywords_en: legal hallucination, regulation knowledge graph, box embeddings, constrained decoding, conformal risk control
---

# 1. 緒論

法規引用的錯誤可分三類：引用不存在的條文（H1）、引用事故日尚未施行或已失效的版本（H2）、引用存在且有效但不適用於本案的條文（H3）。前兩類可以由結構保證，第三類只能由學習模型降低。本研究據此提出三層分工的架構（圖 1）。

![圖 1 三層分工：知識圖譜負責有效性，幾何模型負責相關性，約束解碼把兩者綁在一起](fig/fig1_arch.png){width=15cm .wide}

本研究的貢獻如下：

- 建立 61 部法規、133 個版本、以事故日綁定版本的法規知識圖譜與條層級標籤。
- 提出圖聚合加盒子適用度模型，並以 CRC 形成候選集合 $C(x)$。
- 提出只在 $C(x)$ 內選擇、以幾何適用度 $q(x,p)$ 為先驗的約束生成，依構造排除 H1、H2。

# 4. 方法

## 4.3 盒子適用度模型

每一條文節點先以 1 層關係平均聚合鄰居資訊 [1]：

$$h'_p=\left[\,h_p\;\Vert\;\frac{1}{|R_p|}\sum_{r\in R_p}W_r\cdot\frac{1}{|N_r(p)|}\sum_{u\in N_r(p)}h_u\right]$$

條文表示為盒子 $B_p=[c_p-w_p,\ c_p+w_p]$，案件表示為點 $z_x$。適用度是點落在盒子內的軟隸屬度：

$$g(x,p)=\sum_{d=1}^{D}\left[\log\sigma\left(\frac{z_{x,d}-c_{p,d}+w_{p,d}}{\tau}\right)+\log\sigma\left(\frac{c_{p,d}+w_{p,d}-z_{x,d}}{\tau}\right)\right]$$ {.wide}

條文之間的包含以 Gumbel 盒子計算 [2]：

$$\log P(B_g\mid B_s)=\log\mathbb{E}\,\mathrm{Vol}(B_s\cap B_g)-\log\mathbb{E}\,\mathrm{Vol}(B_s)$$ {.wide}

## 4.4 校準與 CRC

以校準集求 CRC 門檻 [3]，其中 $\hat R_n$ 為平均偽陰性率、$\alpha=0.1$：

$$\hat\lambda=\inf\Big\{\lambda:\frac{n}{n+1}\hat R_n(\lambda)+\frac{1}{n+1}\le\alpha\Big\}$$

Table: 表 1 方法與對照一覽
| 簡稱 | 說明 |
|---|---|
| BM25 | 字元二元組檢索 |
| 本方法 | 圖聚合＋盒子＋召回特徵 |
| 點向量 | 同上，條文改為點 |

# 6. 結果

## 6.1 條文推論

表 2 為測試集（n＝368）的條文推論結果。本方法的 ex-F1 為 **0.561**，優於 BM25；點向量模型為 0.591，在長尾條文上也較高。

Table: 表 2 條文推論主表（測試集，n＝368，top-k） {.wide}
| 方法 | ex-F1 [95% CI] | macro-F1 | tail-F1 | CRC 集合大小 | CRC 實際 FNR |
|---|---|---|---|---|---|
| BM25 | 0.511 [0.481, 0.539] | 0.495 | 0.571 | 29.03 | 0.105 |
| 混合召回（RRF） | 0.442 [0.413, 0.472] | 0.287 | 0.293 | 14.54 | 0.111 |
| 本方法（盒子適用度模型） | 0.561 [0.532, 0.589] | 0.442 | 0.526 | 10.68 | 0.119 |
| 點向量模型 | 0.591 [0.563, 0.618] | 0.490 | 0.583 | 16.39 | 0.096 |

點向量模型的優勢說明，盒子形狀本身在本資料上沒有帶來長尾增益；本方法的集合最小，但實際 FNR 超過目標 $\alpha$，需在相同涵蓋率下比較。

# 參考文獻

[1] M. Schlichtkrull, T. N. Kipf, P. Bloem, R. van den Berg, I. Titov, and M. Welling, “Modeling relational data with graph convolutional networks,” in *Proc. ESWC 2018*, LNCS 10843, pp. 593–607, 2018.

[2] S. S. Dasgupta, M. Boratko, D. Zhang, L. Vilnis, X. L. Li, and A. McCallum, “Improving local identifiability in probabilistic box embeddings,” in *Advances in Neural Information Processing Systems 33 (NeurIPS 2020)*, 2020.

[3] A. N. Angelopoulos, S. Bates, A. Fisch, L. Lei, and T. Schuster, “Conformal risk control,” in *Proc. ICLR 2024*, 2024.

# 83｜TANET 轉檔腳本 `tanet_build.py`：使用說明、已驗證的部分，以及取代 77 P16-2 的提示詞

> **背景**：76 §4.1 原本規劃「pandoc＋python-docx 後處理」。我在 12/10 凌晨直接用您給的 `TANET_定稿格式.docx` 寫好並實測了一支轉檔腳本，12/11 早上不用從零開始。
>
> **交付的檔案**（都是**新檔**，不會覆蓋 repo 既有內容）：
> | 檔案 | 放到 repo 的位置 |
> |---|---|
> | `tanet_build.py` | `scripts/tanet_build.py` |
> | `report_tanet_sample.md` | `report/report_tanet_sample.md`（語法範例；R-1 照這個格式寫） |
> | `fig1_arch.dot`、`fig1_arch.png` | `report/fig/`（圖 1 三層分工架構的初稿） |
> | `sample_TANET.docx`、`sample_TANET.pdf` | 不進 repo，只是給您看版面 |
> | TANET 範本 | `docs/tanet/TANET_定稿格式.docx`（您手上那份） |

---

## 1. 腳本做什麼
1. **以 TANET 範本為底**：清空範本內文，保留頁面設定（A4、邊界 2.5 cm）、頁首頁尾與樣式（內文1、標號1、references）。
2. **標題區單欄**：題目 16pt 粗體置中、英文題目、作者、單位、摘要、關鍵詞、Abstract、Keywords。之後連續分節，**正文兩欄**（欄寬 7.75 cm、欄距 0.5 cm）。
3. **字型**：每個字元都明確設定為中文標楷體、英數 Times New Roman。
4. **字級**：
   - 第一層標題 12pt 粗體、第二層 11pt 粗體；
   - 內文 10pt、左右對齊、首行縮排 0.75 cm；
   - 參考文獻 8pt、懸掛縮排；
   - 表格 8pt，採三線表。
5. **公式**：LaTeX 經 pandoc 轉成 **Word 原生公式（OMML）**，可以在 Word 中直接點開編輯。
   - 一般公式放在無框線的 1×2 表格，右側自動編號 (1)(2)…；
   - 跨欄公式用定位點排版，編號同樣自動接續。
6. **表格與圖**：
   - 表名在上、圖名在下，置中，使用「標號1」樣式；
   - 加 `{.wide}` 就跨兩欄，前後自動插入連續分節；
   - 表格設定為不跨欄拆開。
7. **編號一律寫成文字**：標題與參考文獻都不使用 Word 自動編號，所以 [n] 與正文的引用一定一致。

## 2. markdown 語法（腳本開頭的說明有完整版）
```markdown
---
title: 中文題目
title_en: "English Title"
authors: 作者一 1*，作者二 2
affiliations:
  - 1 國立政治大學 ○○學系（聯絡信箱）
abstract: |
  中文摘要……
keywords: 法律幻覺、法規知識圖譜、盒子嵌入、約束解碼、符合風險控制
abstract_en: |
  English abstract ...
keywords_en: legal hallucination, ...
---

# 1. 緒論
段落文字，可含 $q(x,p)$ 行內公式、**粗體**、引用 [3]。

## 1.1 研究問題
- 條列一
1. 編號條列

$$\hat\lambda=\inf\left\{\lambda:\frac{n}{n+1}\hat R_n(\lambda)+\frac{1}{n+1}\le\alpha\right\}$$

$$很長的公式……$$ {.wide}

Table: 表 2 條文推論主表 {.wide}
| 方法 | ex-F1 | … |
|---|---|---|
| BM25 | 0.511 | … |

![圖 1 三層分工](fig/fig1_arch.png){width=15cm .wide}

# 參考文獻
[1] M. Schlichtkrull, ...

[2] ...
```

## 3. 已驗證與未驗證
| 項目 | 狀態 |
|---|---|
| 以 LibreOffice 轉成 PDF 檢查版面（`sample_TANET.pdf`，3 頁） | ✓ 標題區單欄、正文雙欄、寬表與寬圖跨欄、公式與編號、參考文獻懸掛縮排都正確 |
| python-docx 重新開啟（結構完整） | ✓ |
| **在 Microsoft Word 中開啟** | **未驗證**（這裡沒有 Word）。請 Claude Code 或您在 Word 開一次；若出現「無法讀取的內容」，把訊息貼回來 |
| 標楷體的實際外觀 | 這裡沒有標楷體，預覽 PDF 用替代字型，行高與換行位置可能和 Word 不同。最終頁數以 Word 為準 |

### 已知的使用注意
1. **公式寬度**：欄寬只有 7.75 cm。超過約 40 個字元寬的公式請加 ` {.wide}`，或拆成兩條。
   - 定界符用 `\left( … \right)`，**不要用 `\Big(`**：pandoc 會把它轉成奇怪的括號配對；
   - `aligned` 多行公式在 LibreOffice 預覽會出現亂碼，Word 應正常，但保險起見避免使用。
2. **跨欄元素會讓它前面的文字先平均分成兩欄**（連續分節的正常行為）。跨欄表、圖、式盡量少用；最好放在節的開頭或結尾，例如緊接在 `##` 標題之後。
3. **圖檔**：PNG 300 dpi。graphviz 的中文字型在 Windows／WSL 上可能叫「Microsoft JhengHei」或「Noto Sans CJK TC」，`.dot` 檔裡的 `fontname` 請依本機調整。
4. **表格內容**：表頭粗體；第一欄靠左、其餘置中；欄寬依各欄最長文字的比例自動分配。

## 4. 取代 77 的 P16-2（12/11 上午）
```
TANET 範本：docs/tanet/TANET_定稿格式.docx。轉檔腳本：scripts/tanet_build.py（我剛放進去，是新檔），
語法範例：report/report_tanet_sample.md，圖 1 初稿：report/fig/fig1_arch.dot。請：
1. 先用範例檔試跑：python scripts/tanet_build.py report/report_tanet_sample.md --template docs/tanet/TANET_定稿格式.docx --out /tmp/sample.docx，確認可以執行（需要 pandoc）。
2. 確認 report/report_tanet.md 符合腳本的語法（見腳本開頭說明），特別是：
   - YAML 標題區；
   - 公式用 \left \right，長式加 {.wide}；
   - 表名用「Table: 表 n …」寫在表格前一行；
   - 參考文獻每條以 [n] 開頭、條與條之間空一行。
3. 圖 1 以 fig1_arch.dot 為底，依報告最終用語修改後用 graphviz 輸出 300 dpi PNG；圖 3、圖 4 用 matplotlib（字型設定為標楷體＋Times New Roman，沒有標楷體就用 Noto Sans CJK TC）。
4. 產生 report/KG-GSE_TANET.docx，再用 LibreOffice 轉成 PDF 與逐頁 PNG，自己檢查：
   - 跨欄位置、公式編號連續、表格沒有被拆到兩欄、圖表置中、沒有內部代號；
   - 若在 Windows 上可以用 Word 開啟，也請開一次確認沒有「無法讀取的內容」。
5. 腳本若需要修改，修改 scripts/tanet_build.py 並加一個最小的測試（tests/test_tanet_build.py：範例檔能轉檔、公式數量正確）。
commit docx、PDF、腳本、圖與測試（P16:），不要 commit 暫存檔。回報頁數與版面問題清單。
```

## 5. 給 P16-0／P16-1 的補充（貼在原提示詞最後）
```
補充：
- 報告請直接用 scripts/tanet_build.py 支援的 markdown 語法撰寫（範例：report/report_tanet_sample.md），之後轉檔才不用再改格式。
- 參考文獻與「2. 相關研究」請以 docs/plans/82 為底：82 的書目已經上網核對過（✓），△ 的條目請再核對一次；正文沒有引用到的條目要刪除，編號依第一次引用的順序。
```

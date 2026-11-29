---
description: 檢視一份原始 PDF 的格式（前幾頁文字、表格、段落標記、引用數），用於新格式的規則設計。
argument-hint: <data/raw/... 中的 PDF 路徑> [頁碼範圍，如 1-3]
disable-model-invocation: true
---
檢視 `$0`（頁：$1，預設 1-2）：
1. 寫一段 Python（PyMuPDF）只讀取指定頁，把文字存到 `data/interim/inventory/samples/<檔名>_p<頁>.txt`（不要把全文印進對話）。
2. 回報：每頁前 25 行、找到的段落標記（一、行業分類／壹、案情摘要…）、括號引用數、`find_tables()` 找到的表格數、是否像掃描檔。
3. 判斷屬於 FORMAT_A／B 或新格式；若是新格式，提出 `kggse.cases.FORMATS` 的新規則與一個合成測試案例（先不要改程式）。

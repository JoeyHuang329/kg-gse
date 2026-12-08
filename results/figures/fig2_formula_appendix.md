# 圖 2 公式 → 附表子圖（升降機安全檢查構造標準@2014-06-27/a8；kg-v1；由 scripts/export_fig2.py 產生）

```mermaid
flowchart LR
  n0["升降機安全檢查構造標準 第8條 (p.4)"]
  n1["公式：λ 20  時,σk =σca"]
  n2["公式：20≦λ≦200 時,σk =(1)/(ω)σca"]
  n3["變數 λ：有效細長比"]
  n4["變數 σca：容許抗壓應力"]
  n5["變數 σk：容許挫曲應力"]
  n6["變數 ω：挫曲係數如附表規定"]
  n7["附表：附表挫曲係數（4 頁）｜λ 0 1 2 3 4 5 6 7 8 9；20 1.00 1.00 1.00 1.00 1.01 1.01 1.01 1.…"]
  n0 -->|CITES_APPENDIX| n7
  n0 -->|HAS_FORMULA| n1
  n0 -->|HAS_FORMULA| n2
  n6 -->|LOOKUP_IN| n7
  n3 -->|VARIABLE_OF| n1
  n3 -->|VARIABLE_OF| n2
  n4 -->|VARIABLE_OF| n1
  n4 -->|VARIABLE_OF| n2
  n5 -->|VARIABLE_OF| n1
  n5 -->|VARIABLE_OF| n2
  n6 -->|VARIABLE_OF| n2
```

- 節點 8、邊 11；附表列共 0 列，圖中只列前 0 列。
- 報告時再美化版面；節點的頁碼（p.）用來對回原 PDF（61 §1.2 驗收）。

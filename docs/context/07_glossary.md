# 07 用語對照

| 中文 | 程式／英文 | 說明 |
|---|---|---|
| 法律／命令 | law_kind = 法律 / 命令 | 職安法是法律；設施規則、營造標準等是命令（子法） |
| 母法 | parent law | 本研究指職業安全衛生法（PARENT_LAWS） |
| 條／項／款／目 | article / paragraph / subparagraph / item | ID：a19 / p1 / s3 / i2 |
| 第 12 條之 1 | a12-1 | 法規 PDF 寫「第 12-1 條」 |
| 修正日期／施行日期 | amended_on / effective_from | 版本有效區間以施行日為準 |
| 沿革 | history | 法規修正歷程 |
| 附表／附件 | appendix | 獨立檔案；以 HAS_APPENDIX 連到條文 |
| 暨 | "and (basis)" | 「X 暨 職安法 Y」：X 是具體規定，Y 是母法依據（BASIS） |
| 具體條文 | SPECIFIC | 主任務的預測對象 |
| 母法依據 | BASIS | 不進主任務；以 BASIS_OF 確定性展開 |
| 管理類 | MANAGEMENT | 組織、教育訓練、健康檢查等；子任務 |
| 罰則 | PENALTY | 職安法第 40–49 條 |
| 行為時法 | version at event date | 事故日當時有效的版本 |
| 發生經過／原因分析／災害防止對策 | narrative / causes / countermeasures | 對策含答案，永遠不給模型 |
| 案情摘要／肇災原因／防災對策 | FORMAT_B 對應欄位 | 職安署 110 年彙編等，無條號 |
| 行業分類／災害類型／媒介物 | industry / accident_type / medium codes | 括號中的數字代碼 |
| 要件 | element | 條文的構成要件；狀態：成立／不成立／資訊不足 |
| 事實 | fact (F1, F2, …) | 案情原文的連續子字串 |
| 適用度 | applicability q | 校準後的「點在盒子內」機率 |
| 可引用集合 | S(x) | CRC 產生的集合 |
| 幻覺 H1–H5 | hallucination profile | 見 00_brief |
| silver 標籤 | SILVER | 由改寫句推得或公布名單；只進 train |

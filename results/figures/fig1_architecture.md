# 圖 1 系統架構（Mermaid 草稿；報告時再美化）

```mermaid
flowchart TB
  subgraph D["資料層（data-v1、kg-v1 凍結）"]
    L["法規 PDF（61 部、133 個版本）"] --> P["法規解析：條／項／款／目、附表、公式與變數、施行日覆寫（CC-9）"]
    P --> KG["版本化法規知識圖譜：HAS_PART、REFERS_TO、DELEGATED_BY、SAME_CONCEPT（跨版本對齊）、LOOKUP_IN"]
    R["職災檢查報告（職安署彙編＋臺中市單案）"] --> C["案件切分、日期、去重、姓名遮蔽"]
    C --> CI["引用解析＋角色（B5）＋依事故日綁定版本 → gold_specific（條）"]
    KG --> CI
  end
  subgraph T1["T1 條文推論（本機）"]
    U["候選全集：事故日有效版本的條文"] --> RET["召回：BM25＋句向量＋代碼共現 → RRF 前 50"]
    RET --> BOX["簡化的 R-GCN 式關係聚合（1 層、關係平均）→ 盒子適用度＋召回特徵 φ"]
    KG --> BOX
    BOX --> Q["Platt 校準 q"] --> SET["top-k 集合／CRC 集合（α=0.1）"]
  end
  subgraph T3["T3 約束生成（Colab：Qwen3-8B）"]
    SET --> G1["G1：逐槽選擇候選條文（PMI＋η·log q；結束選項）"]
    G1 --> OUT["引用輸出：只可能是事故日有效版本的條文"]
  end
  CI --> T1
  OUT --> EV["評估：引用 P／R／F1、不在 gold 引用率、H1／H2、人工抽查 h3_40"]
  SET --> EV
```

- 主張限定在「條文引用層面」（V-04）：輸出是條（主評估），要件判斷與事實引用列為未來規劃。
- 聚合的稱呼依 V-05：「簡化的 R-GCN 式關係聚合」，不是完整的 RGAT。

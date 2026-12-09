# 表 1 資料與法規圖譜統計（v1；data-v1、kg-v1）

## 案件（source × period × 切分）

| 切分 | osha·le2018 | taichung·le2018 | taichung·ge2019 | 合計 |
|---|---|---|---|---|
| train | 619 | 8 | 0 | 627 |
| val_tune | 125 | 0 | 0 | 125 |
| calib | 125 | 0 | 0 | 125 |
| test | 242 | 4 | 122 | 368 |
| test_t3_150 | 98 | 3 | 49 | 150 |
| test_t3_60 | 28 | 2 | 30 | 60 |

## 法規圖譜（節點、邊的類型）

| 節點類型 | 數量 |
|---|---|
| Subparagraph | 15,650 |
| Paragraph | 12,019 |
| Article | 8,390 |
| Concept | 2,951 |
| Item | 1,775 |
| Exception | 1,150 |
| NumericConstraint | 641 |
| AppendixRow | 618 |
| Appendix | 274 |
| Term | 263 |
| Variable | 186 |
| Formula | 141 |
| LawVersion | 133 |
| Table | 121 |
| Law | 61 |
| BasisCategory | 42 |

| 邊類型 | 數量 |
|---|---|
| HAS_PART | 38,815 |
| USES_TERM_CANDIDATE | 11,029 |
| REFERS_TO | 8,304 |
| SAME_CONCEPT | 8,130 |
| NEXT_VERSION | 5,251 |
| HAS_THRESHOLD | 4,273 |
| USES_TERM | 1,688 |
| HAS_EXCEPTION | 1,150 |
| CITES_APPENDIX | 1,105 |
| DEFINES | 263 |
| VARIABLE_OF | 247 |
| DELEGATED_BY | 170 |
| HAS_FORMULA | 141 |
| HAS_TABLE | 121 |
| LOOKUP_IN | 9 |

- 表 1b（引用核對）見 `t1b_citation_verify.md`（資料階段產生，鎖定前；V-02）。

<!-- 由 scripts/make_tables.py 產生（test）；不要手改 -->

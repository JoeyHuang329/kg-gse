# 裁定器驗證（h3_40；74 §2.6）

來源：data/interim/p2/judge/validate_h3_40.jsonl（裁定器原始輸出，本機）、data/interim/human_eval/h3_40_rater1.csv（法律系同學）。只有統計，不含案件文字。
模型：claude_sonnet（claude-sonnet-5-5）；提示：configs/final_p2/judge_prompt.txt；一案一次呼叫、待判條文盲化。

| 項目 | 數值 |
|---|---|
| 比較筆數（rater1 有判定且裁定器有輸出） | 35／35 |
| 裁定器缺輸出（解析失敗） | 0 |
| 三類一致率 | 0.800 |
| Cohen's κ（三類） | 0.585 |
| Cohen's κ（二元：誤用 vs 非誤用） | 0.679 |

- 門檻（74 §2.6，以三類 κ 判斷）：0.4 ≤ κ < 0.6 → 表 9 只放附錄。
- 分布：裁定器 {'defensible': 24, 'misuse': 10, 'undecidable': 1}；rater1 {'defensible': 21, 'misuse': 13, 'undecidable': 1}。
- 混淆（裁定器|rater1）：{'defensible|defensible': 19, 'defensible|misuse': 4, 'defensible|undecidable': 1, 'misuse|defensible': 1, 'misuse|misuse': 9, 'undecidable|defensible': 1}。
- 沒有 rater2：不算人類之間的 κ。

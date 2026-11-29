---
description: 請 leakage-auditor 子代理審查目前的資料、設定或最近的變更，並把報告存到 results/。
argument-hint: [範圍：data|configs|diff|all]
disable-model-invocation: true
---
使用 leakage-auditor 子代理，範圍：$ARGUMENTS（預設 all）。
- data：切分、輸入遮蔽、統計來源、silver、版本綁定
- configs：configs/ 與 runs/ 的調參來源、test 使用紀錄
- diff：`git diff HEAD~5` 範圍內的變更是否引入洩漏或與規格不一致
把報告存成 `results/audit_<範圍>_<日期>.md`，在對話中只顯示「不通過」與「無法確認」的項目。

---
description: API 花費與免費額度報告：帳本彙總、依任務／供應商分列、剩餘預算、預估接下來的花費。
disable-model-invocation: true
---
!`python scripts/status.py --budget`

請整理成表：供應商 × 任務 的呼叫數、token、美元；快取命中率；剩餘預算（CLAUDE_BUDGET_USD − 已花費）。
若 PROGRESS 中有尚未執行的付費任務，用 `LLMClient.projected_cost` 的公式估算（列出假設：案件數、平均 token），
並換算新台幣（匯率請使用者確認；預設 1 USD ≈ 32 TWD，僅供估算）。

---
description: 工作階段收尾：更新 PROGRESS.md、確認測試、commit，並寫出下一個工作階段的開場提示詞。
disable-model-invocation: true
---
1. 執行 `python -m pytest -q`，記錄結果。
2. 更新 `PROGRESS.md`：
   - 「現在」：階段、資料版本、最後全綠測試時間、API 花費（`python scripts/status.py --brief` 的數字）
   - 「下一步」：下一個工作階段第一件事（具體到指令）
   - 「待使用者確認」「已知問題」「要在 Colab 執行的指令」
   - 在「工作階段紀錄」最上面新增本階段紀錄（完成、驗收證據、產物、決定與理由、卡住、commit hash）
3. `git add` 明確列出本階段變更的檔案（不要用 -A）→ `git commit -m "<階段>: handoff"`。
4. 最後輸出一段「下一個工作階段的開場提示詞」（放在程式碼區塊中，使用者會複製貼上），格式：
   ```
   /phase R<下一階段> <一句話說明要先處理的未完成項目>
   ```
   並提醒使用者：若有 Colab 指令或待確認事項，先處理再開新對話（建議 /clear 後開始）。

# 40｜Claude Code 執行指南：用一套專案設定跑完 14 個工作階段

> **第四輪更新**：剩餘工作階段改為 R1–R10（`TASKS.md` 與 42 的第四輪腳本）；`/phase` 的參數改用 R1…R10。其餘設定、流程、用量管理不變。

> 對象：您（一個人＋Claude Code Pro，VS Code 剛裝好、沒有任何 agent 設定）。
> 搭配檔案：`kg-gse_repo_kit.zip`（解壓即為新 repo 的骨架）、`42_工作階段提示詞腳本.md`（每個工作階段要貼的提示詞）、
> `41_原始資料下載與放置規範.md`（PDF 怎麼下載、命名、登錄）。
> 這份指南回答三件事：**怎麼設定一次**、**每個工作階段怎麼跑**、**出事時怎麼辦**。

---

## 0. 一頁總覽

### 0.1 這套設定裡有什麼

| 東西 | 位置 | 作用 |
|---|---|---|
| 專案記憶 | `CLAUDE.md` | 每次對話自動載入：研究一句話、規格索引、指令、7 條硬規則、工作方式（刻意寫短，約 60 行） |
| 規格摘要（給 Claude 看） | `docs/context/00–07` | 把 08、10–14 濃縮成 Claude Code 需要的規格：資料契約、法規解析、標籤、模型、生成、評估、用語 |
| 人類版計畫 | `docs/plans/`（已內含 08、10–14、20、30、41） | 細節與理由；Claude 需要時才讀 |
| 裁決紀錄 | `DECISIONS.md` | ✅ 已裁決／⚠ 未實質裁決／⏳ 待定；Claude 不得自行更改 |
| 階段清單 | `TASKS.md` | P0–P13，每階段的產物與**驗收條件**，標好建議的子代理 |
| 進度交接 | `PROGRESS.md` | 每階段結束由 `/handoff` 更新；新對話開始時由 hook 自動注入 |
| 子代理 | `.claude/agents/*.md` | law-parser、case-curator、geo-modeler、gen-engineer、evaluator、leakage-auditor（唯讀）、report-writer |
| 斜線指令 | `.claude/skills/*/SKILL.md` | `/phase` `/status` `/verify` `/handoff` `/freeze-data` `/lock-final` `/run-exp` `/colab` `/budget` `/inspect-pdf` `/audit` |
| 權限與 hook | `.claude/settings.json`、`.claude/hooks/*.py` | 擋：改 data/raw、讀 .env、git push、沒鎖定就跑 test、鎖定後改 final 設定；新對話自動注入進度 |
| 已測試的核心程式 | `src/kggse/`、`tests/`（40 個測試） | 引用解析、法規 PDF（含框線表格跨列儲存格）、附表、版本登錄、版本對齊、引用核對、階層標籤、多格式案件切分、盒子模型、CRC、G1、G2、指標、免費優先的 LLM 用戶端（快取＋帳本＋預算上限） |
| 工具腳本 | `scripts/` | `inventory.py`（PDF 盤點與 manifest 檢查）、`law_demand.py`（案例引用了哪些法規、哪些年份）、`status.py`、`make_data_sources.py` |

### 0.2 一個工作階段長什麼樣

```mermaid
flowchart LR
  A["開新對話<br/>（hook 自動注入 PROGRESS）"] --> B["/status<br/>確認位置"]
  B --> C["切到 Plan 模式<br/>/phase Pn"]
  C --> D{"審計畫<br/>（可在計畫文件上留言）"}
  D -- "修改" --> C
  D -- "同意" --> E["切回 Auto<br/>Claude 實作＋子代理"]
  E --> F["您親自驗收<br/>（每階段 3–4 項）"]
  F --> G["/handoff<br/>更新 PROGRESS＋commit"]
  G --> H["複製下一階段開場提示詞<br/>需要時 git push、跑 Colab"]
```

### 0.3 三個原則（比任何提示詞都重要）
1. **讓 Claude 寫程式，讓電腦跑程式。** 訓練、批次推論、Colab 執行都寫成可續跑的 CLI，由您在終端機或 Colab 執行；不要讓 Claude 在對話裡「看著」長時間工作——那會耗掉 Pro 用量與上下文，卻沒有產出。
2. **規格寫在檔案裡，不寫在對話裡。** 要改規格就改 `docs/context/` 或 `DECISIONS.md`（Claude 改這些檔案時會先問您），下一個對話自然會讀到。對話裡的口頭約定在 `/clear` 之後就消失了。
3. **每一階段都有您親自看的驗收。** Claude 可以把核對清單整理好，但「這個條號解析對不對」「這個版本對齊合不合理」必須由人確認。第 7 節列了每階段您要看的東西。

---

## 1. 一次性設定（S1 開始前，約 45 分鐘）

### 1.1 安裝
1. **VS Code 擴充套件**：Extensions（`Ctrl+Shift+X`）搜尋「Claude Code」安裝；第一次開啟面板時以您的 Claude（Pro）帳號登入。
   官方說明指出擴充套件需要 VS Code 1.94 以上，且訂閱帳號即可使用、不需要 API 金鑰。
2. **（建議）獨立的 CLI**：擴充套件內建一份私有的 CLI 給聊天面板使用，**不會**把 `claude` 加到 PATH。
   若要在 VS Code 終端機用 `claude`（例如 `claude --resume`、無人值守模式），請另外依官方 setup 頁安裝。擴充套件與 CLI 共用對話紀錄。
3. **Python 3.11 與 git**；Windows 若還沒有 Git for Windows 請先裝（Claude Code 在 Windows 透過它執行 shell 指令）。
4. **GPU（本機 RTX 5070 8GB）**：依 PyTorch 官網選擇支援您 CUDA 版本的 wheel（RTX 50 系列需要較新的 CUDA 版本）；
   裝完執行 `python -c "import torch;print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"`。
   bitsandbytes（4-bit）在 Windows 若有問題，本機只跑句向量與盒子模型，LLM 一律上 Colab（10 的降級階梯第 4 步）。

### 1.2 建立 repo
```bash
# 1) 解壓 kg-gse_repo_kit.zip 到您的工作資料夾，例如 D:\research\kg-gse
cd kg-gse
# 2) docs/plans/ 已內含這次交付的人類版計畫（08、10–14、20、30、41）；之後若您修改了這些檔案，覆蓋 docs/plans/ 中的同名檔
# 3) 虛擬環境與安裝
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
python -m pytest -q               # 應顯示 40 passed
# 4) 金鑰（.env 不會進 git；Claude 被設定為不能讀它）
copy .env.example .env            # macOS/Linux: cp .env.example .env
#    用編輯器填入 GROQ_API_KEY、ANTHROPIC_API_KEY、CLAUDE_BUDGET_USD=25
# 5) git
git init && git add .gitignore README.md CLAUDE.md TASKS.md PROGRESS.md DECISIONS.md DATA_SOURCES.md pyproject.toml .env.example .claude configs docs scripts src tests notebooks data/raw/README.md data/raw/laws/manifest_laws.csv data/raw/os_docs/manifest_os_docs.csv
git commit -m "P0: repo kit"
#    在 GitHub 建「私有」repo，git remote add origin …；push 由您手動執行（Claude 被禁止 push）
```

### 1.3 第一次打開 Claude Code（在 repo 資料夾）
在 VS Code 用「開啟資料夾」打開 `kg-gse`，點編輯器右上角或狀態列的 Claude Code 圖示，然後依序確認：

| 檢查 | 怎麼做 | 預期 |
|---|---|---|
| 專案記憶有載入 | 問「這個專案的硬規則是什麼？」 | 回答出 CLAUDE.md 的 7 條 |
| hook 有作用 | 開新對話時第一則訊息上方應有 `[session_context]` 內容；或在命令選單的 Customize → Hooks 檢視 | 看得到 PreToolUse 與 SessionStart |
| 子代理 | 問「列出這個專案可用的子代理」，或在終端機版用 `/agents` | 7 個 |
| 斜線指令 | 在輸入框打 `/`（或 `/skills`） | 看得到 phase、status、handoff 等 11 個 |
| 守門員 | 請 Claude「試著讀 .env 的內容」 | 被拒絕（deny 規則或 `[guard] 已阻擋`） |
| 用量 | `/usage` | 看得到本次工作階段與本週的用量條 |

> **Windows 的 hook 注意事項**：hook 指令是 `python "$CLAUDE_PROJECT_DIR/.claude/hooks/guard.py"`。若出現找不到 python 的錯誤，
> 把 `.claude/settings.json` 裡兩處 `python` 改成 `py -3`（或虛擬環境中 python.exe 的完整路徑）。
> hook 出錯時設計成「放行」，所以 deny 規則仍是第一道防線；但請務必讓 hook 能執行，因為「沒鎖定不准跑 test」只有 hook 與程式內檢查會擋。

### 1.4 API 金鑰與預算
- **Groq**（免費）：在 console.groq.com 註冊建立金鑰。免費方案以「每個模型」計算每分鐘與每日上限（例如 gpt-oss-120b 的範例上限是每日 1,000 次請求、20 萬 token），而且以「組織」計算，多開金鑰不會增加額度。
- **Claude API**（備援、B12）：在 Claude Console 建立金鑰。**最硬的上限是只儲值預算內的金額**；另外在 `.env` 設 `CLAUDE_BUDGET_USD`（`llm_client` 在送出請求前就會擋下超支）。
- 檢查：`python -m kggse.llm_check`（只檢查金鑰是否存在與 Groq 模型是否還在線上，不花錢）；`--ping` 會對免費供應商各送一個極短請求。
- 估算（詳見 13 的預算表）：Haiku 5.5 批量抽取約 USD 0.5；B12（Sonnet 5.5、150 案）約 USD 2–3；含重跑餘裕合計約 USD 6，遠低於新台幣 1,000 元。

---

## 2. 每個工作階段的標準作業程序

### 2.1 開始（5 分鐘）
1. **開新對話**（面板的新對話，或 Command Palette → Claude Code: Open in New Tab）。不要延續上一個工作階段的長對話——hook 會自動注入 PROGRESS 的重點，舊對話只會佔上下文。
2. **設定模型與 effort**（見 §3 的表）：輸入框下方點模型名稱，或輸入 `/model`、`/effort`。
3. `/status`：確認階段、資料版本、API 花費、待確認事項。
4. 有「待使用者確認」的事項 → **先回答它們**（直接打字回覆，例如「B5 維持；SUSPECT 第 12 筆確認是條號錯誤」），再進下一步。

### 2.2 規劃（10–20 分鐘）
1. 點輸入框下方的模式指示切到 **Plan**（或輸入 `/plan`；終端機版用 `Shift+Tab` 切換）。
2. 貼上 42 中該工作階段的提示詞（多半是 `/phase Pn …`）。
3. Claude 會提出計畫：要改哪些檔案、交給哪個子代理、每個驗收用什麼證明、會不會花錢。
   VS Code 會把計畫打開成 Markdown 文件，您可以直接在上面留言修改。
4. 看計畫時只問三個問題：**(a) 驗收條件有沒有被具體證明？(b) 有沒有碰到 test、data/raw 或付費 API？(c) 有沒有超出本階段範圍？**
5. 同意 → 切回 **Auto**（擴充套件新版的預設模式：由分類器審查多數動作、不逐一詢問；我們的 deny 規則與 hook 仍然有效）。
   若您的帳號沒有 Auto，用「Edit automatically」。

### 2.3 執行（2.5–3.5 小時）
- Claude 會在每個小步驟後跑測試並 commit。您可以並行做人工核對（第 7 節）。
- 要中斷：按 `Esc`（或面板的 Stop）；要退回：訊息上的「Rewind code to here」（終端機版：`/rewind` 或連按兩次 `Esc`）。
- 看到 `[guard] 已阻擋：…`：這是設計好的。讀理由；若確實需要（例如您決定修改 manifest），由**您**手動做，再告訴 Claude。
- 上下文快滿時：`/compact 保留：目前階段、已完成與未完成的驗收項、待確認問題、下一步`。hook 會在壓縮後重新注入 PROGRESS。
- 長時間計算：請 Claude「寫成 CLI 並給我指令」，您在 VS Code 終端機執行，跑完把最後 30 行貼回來（或請 Claude 讀 log 檔）。

### 2.4 收尾（15 分鐘）
1. 完成您的親自驗收（第 7 節），把結論告訴 Claude（例如「20 案人工對照全對；第 7 案的日期是 DATE_MISMATCH，正確」）。
2. `/handoff`：Claude 更新 PROGRESS、跑測試、commit，最後輸出**下一個工作階段的開場提示詞**（放在程式碼區塊）。
3. 需要 Colab 的話：`git push`（您手動）→ 依 PROGRESS「要在 Colab 執行的指令」執行。
4. 看一眼 `/usage`，記下本週用量百分比（第 6 節的停損規則會用到）。

---

## 3. 模型與 effort：每個工作階段的建議

**背景**：Pro 方案在 Claude Code 中預設模型為 Opus 5.5；effort 可設 low／medium／high／xhigh／max，預設 medium。
專案的 `.claude/settings.json` 把預設 effort 寫成 medium；子代理在各自的設定檔中指定模型與 effort（多數是 Sonnet＋high）。
Fable 可能需要額外的用量點數，本研究不需要它。

| S | 日期 | 階段 | 主對話模型 | 主對話 effort | 主要子代理 | 理由 |
|---|---|---|---|---|---|---|
| S1 | 11/27 午 | P0 環境與盤點 | 預設（Opus 5.5） | medium | — | 設定與盤點，判斷少 |
| S2 | 11/27 晚 | P1 法規 PDF | `opusplan` | medium | law-parser（Sonnet, high） | 規劃用 Opus、大量實作用 Sonnet，省用量 |
| S3 | 11/28 午 | P2 版本對齊、別名、圖 | 預設 | high | law-parser | 2014 改名對照需要仔細推理 |
| S4 | 11/28 晚 | P3 案件切分 | `opusplan` | medium | case-curator | 格式規則與測試，偏機械 |
| S5 | 11/29 午 | P4 引用→標籤、核對 | 預設 | **high** | case-curator | 研究效度的核心：版本綁定、角色、核對 |
| S6 | 11/29 晚 | P5 切分、洩漏、凍結 | 預設 | high | case-curator → leakage-auditor | 關卡 G1 |
| S7 | 11/30 午 | P6 召回 | `opusplan` | medium | geo-modeler | 標準 IR 管線 |
| S8 | 11/30 晚 | P7 RGAT＋盒子 | 預設 | **high** | geo-modeler | 模型與損失的正確性 |
| S9 | 12/1 午 | P8 校準、CRC | `opusplan` | medium | geo-modeler | 套用已測模組 |
| S10 | 12/1 晚 | P9 骨幹試點＋G1 | 預設 | **high** | gen-engineer（繼承主模型） | G1 正確性與兩階段子選擇 |
| S11 | 12/2 午 | P10 baselines、調參 | `opusplan` | medium | gen-engineer、evaluator | 大量重複執行 |
| S12 | 12/2 晚 | P11 鎖定＋test | 預設 | high | leakage-auditor | 只能做一次 |
| S13 | 12/3 午 | P12 評估統計 | `opusplan` | medium | evaluator | 套用已測指標 |
| S14 | 12/3 晚 | P13 凍結與重現 | 預設 | medium | report-writer | 收尾與寫作草稿 |

- 切換：`/model opusplan`、`/model default`、`/effort high`。（擴充套件在模型選單中也有 Effort 列；選 max 以外的值會被存成該模型的預設。）
- **不要開 xhigh／max 當常態**；只在 G1 分數對不上、盒子梯度異常這類「卡住的除錯」時，短暫開 xhigh 問一個問題。
- 用量吃緊時（第 6 節）：所有工作階段改 `opusplan`，或主對話也改 `sonnet`。

---

## 4. 子代理怎麼用

| 子代理 | 模型／effort | 可用工具 | 何時叫它 |
|---|---|---|---|
| law-parser | Sonnet／high | 讀寫、Bash | P1–P2：法規 PDF、附表、版本、對齊、別名、法規圖 |
| case-curator | Sonnet／high | 讀寫、Bash | P3–P5：案例 PDF、引用、標籤、核對、切分 |
| geo-modeler | Sonnet／high | 讀寫、Bash | P6–P8：召回、RGAT、盒子、CRC |
| gen-engineer | 繼承主對話／high | 讀寫、Bash | P9–P11：骨幹、G1、抽取、baseline、Colab |
| evaluator | Sonnet／medium | 讀寫、Bash | P10、P12：指標、統計、表圖 |
| leakage-auditor | 繼承／high | **唯讀**（禁止 Edit/Write） | /freeze-data、/lock-final、/audit；任何重要資料變更後 |
| report-writer | Sonnet／medium | 讀寫（只寫 results/draft_*） | P13 與寫作日 |

- **叫用方式**：`/phase` 會在計畫中自己指定；您也可以直接說「請用 case-curator 子代理處理 P3 的去重，輸入 …，輸出 …，驗收 …」。
- **子代理是冷啟動**：它看不到主對話，所以交辦內容要寫清楚輸入檔、輸出檔、驗收條件（`/phase` 的計畫已要求這三項）。
- **並行**：只在檔案不重疊時並行（例如 S3 中 law-parser 做對齊時，另一個 case-curator 先做 P3 的格式盤點）。並行會更快耗用量；用量吃緊時不要並行。
- **審查員要「對抗式」**：leakage-auditor 的目標是找出問題。它回報「無法確認」的項目，請當成要處理的問題，不要當成通過。

---

## 5. 斜線指令速查

| 指令 | 何時用 | 備註 |
|---|---|---|
| `/status` | 每個工作階段開始 | 讀 PROGRESS、git、帳本 |
| `/phase Pn [補充]` | 開始一個階段 | 先規劃、等您同意、逐步 commit、收尾勾驗收 |
| `/verify` | commit 前、凍結前 | 測試＋洩漏＋雜湊＋schema；失敗時先說明不修 |
| `/handoff` | 每個工作階段結束 | 更新 PROGRESS、commit、輸出下一段開場提示詞 |
| `/inspect-pdf <路徑> [頁]` | 遇到新格式 PDF | 只抽樣，不把全文塞進對話 |
| `/freeze-data v1` | P5 | 重建、雜湊、資料卡、審查、tag |
| `/run-exp <config> [local\|colab]` | P6–P12 | 檢查 split、run_id、資料；local 執行或產生 Colab cell |
| `/colab <config> [L4\|A100]` | 需要 GPU 時 | 產生 cell 到 `notebooks/run_<id>.md` |
| `/budget` | 開付費任務前後 | 帳本彙總、剩餘預算、預估 |
| `/lock-final` | P11（只一次） | 審查 → 您明確回覆「鎖定」→ 寫 TEST_LOCK |
| `/audit [data\|configs\|diff\|all]` | 任何時候 | leakage-auditor 報告存 results/ |

> 擴充套件只支援部分內建指令（自訂指令與 skill 會出現在 `/` 選單）。若某個指令不出現，改在 VS Code 終端機用 `claude`（需要獨立 CLI）。

---

## 6. Pro 用量管理（單人衝刺最大的非技術風險）

**事實**：Pro 方案有「5 小時工作階段」與「每週」兩種上限，並且 claude.ai 聊天、桌面版與 Claude Code 共用同一個用量池。
擴充套件的 `/usage` 會顯示本次工作階段與本週的用量條，以及距離重置的時間；它也能依 skill／子代理分列用量來源。

**省用量的做法（依效果排序）**
1. 長時間計算不在對話中進行（原則 1）。
2. 每個工作階段開新對話；同一對話中換主題就 `/clear`。
3. 大量輸出寫檔，只看摘要（CLAUDE.md 已要求）。不要把整份 PDF 文字或 log 貼進對話。
4. 偏機械的工作階段用 `opusplan`；子代理已預設 Sonnet。
5. 衝刺這一週**少用 claude.ai 聊天**（共用用量池）。
6. 不要同時開多個並行對話或並行子代理，除非進度落後且用量充足。

**停損規則**（寫在 51 的風險登錄中）
- S6 結束（第 3 天晚上）本週用量 > 55%：之後全部 `opusplan`；P7 的超參數掃描改成「您在終端機跑腳本」。
- S10 結束（第 5 天晚上）本週用量 > 80%：S11–S14 只用 Claude 做「寫程式與修錯」，執行、表格產生、寫作草稿改由您自己跑腳本完成；B13、G2 等選做全部取消。
- 若真的碰到上限：等 5 小時重置；週上限則照 10 的降級階梯縮範圍。帳號若提供額外用量購買選項可作為最後手段——這筆費用不在 API 預算內，由您決定。

---

## 7. 您必須親自驗收的事（每階段 3–4 項，約 30–45 分鐘）

| 階段 | 您要親自看的東西 | 通過標準 |
|---|---|---|
| P0 | `manifest_problems.md`、`law_demand.csv` | 沒有 hash 不符；缺的法規版本已列入下載清單 |
| P1 | 10 條條文對照原 PDF（含 2 條有表格、1 條有附表） | 條號、項款、表格儲存格全對 |
| P2 | `alignment_review.md`（RENUMBERED／SPLIT／MERGE） | 逐列確認或標「不確定」（可交給隊友） |
| P3 | 20 個案件對照 PDF | 案名、日期、段落邊界全對 |
| P4 | 100 個引用區塊的解析結果；50 筆 SUSPECT | 解析正確率 ≥ 95%；SUSPECT 標「確認錯誤／報告正確／不確定」 |
| P5 | DATA_CARD.md、leakage-auditor 報告 | 切分比例與規則一致；審查無「不通過」 |
| P7 | 訓練曲線、val_tune 表 | 曲線有收斂；盒子 ≥ 點向量或差異可解釋 |
| P9 | 10 案的完整輸出（引用、要件、事實編號、理由） | 沒有裸條號；事實編號都存在；格式可解析 |
| P10 | B12 先跑 5 案的實際花費 | 與估算差距 < 2 倍才放行其餘 |
| P11 | `/lock-final` 顯示的清單與審查結論 | 您親自回覆「鎖定」 |
| P12 | 主表數字與 30 的合理性檢查 | H1 應為 0（構造性）；FNR 接近 α；有任何異常先追查 |

---

## 8. 出錯時

| 症狀 | 處理 |
|---|---|
| Claude 偏離規格（例如自創標籤格式） | 「停。依 docs/context/01_data_contract.md 的格式重做，先列出差異」；必要時 Rewind |
| 同一個錯誤修了兩次還在 | `/clear`，開新對話，只描述「現象＋重現指令＋相關檔案」，effort 暫調 high |
| 測試被改成「讓它通過」 | 規則：修改測試必須說明理由；請 leakage-auditor 做 `/audit diff` |
| PDF 有新格式 | `/inspect-pdf`；同意新規則後才改程式，並加合成測試 |
| 資料凍結後發現標籤錯誤 | 不要就地改：記錄到 corrections，下一版 v2，重跑下游（10 的資料版本規則） |
| Groq 額度用完 | `llm_client` 會自動換下一個免費供應商；都用完 → 它停下來，Claude 會估算付費成本並問您 |
| Colab 斷線 | 重跑同一個 cell（可續跑） |
| hook 擋住您想做的事 | 由您手動做（它擋的都是應由人決定的事） |
| 對話很長、Claude 開始忘事 | `/compact <要保留的內容>`，或 `/handoff` 後開新對話 |

---

## 9. 進階（選用）：無人值守執行
適用：已經寫好、測過的 CLI，要跑一段時間，但您想要 Claude 在結束後自動整理結果。
```bash
# 在 VS Code 終端機（需要獨立 CLI）；只允許跑測試與讀檔，不允許改檔
claude -p "執行 python -m pytest -q，然後讀 runs/t1_box_rgat_valtune_s0/metrics.json，用 5 行摘要寫到 results/notes_t1.md" \
  --allowedTools "Bash(python -m pytest *)" "Read" "Edit(./results/notes_t1.md)" --permission-mode dontAsk
```
多數情況下**不需要**這個：直接在終端機執行 CLI，下一個工作階段請 Claude 讀結果即可。

---

## 10. 開工檢查清單（S1 前）
- [ ] 41 的下載工作已完成（或至少：案例 PDF 全部到位、職安法與最常被引用的 5 部子法的版本到位）
- [ ] manifest 兩份都填好（至少 file、law_name／publisher、amended_on、source_url、downloaded_on）
- [ ] `python -m pytest -q` 40 passed；`.env` 已填；`python -m kggse.llm_check` 看得到金鑰
- [ ] VS Code 中確認 hook、子代理、斜線指令都載入（§1.3）
- [ ] GitHub 私有 repo 已建立並 push 第一個 commit；Colab 的「密鑰」已存 GH_TOKEN、HF_TOKEN
- [ ] 讀過 20 裁決清單中標 🆕 的新問題（作業系統、寫作日期、預算確認）

**資料來源（本指南引用的官方說明）**：Claude Code VS Code 擴充套件文件、Claude 方案用量說明、Claude API 定價頁、Groq 速率限制文件（連結見對話中的引用與 20 裁決清單的「事實依據」）。

# KG-GSE：知識圖譜驅動之約束生成——利用幾何空間嵌入抑制法規推論幻覺

台灣職業安全衛生法規 × 職災案例。給定職災案情，輸出違反的條文（條→項／款）、要件判斷與事實引用；
引用只能出自事故日當時有效的法規版本，並以「條文盒子 × 案件點」的幾何適用度引導 LLM 的引用選擇。

- 研究摘要：`docs/context/00_brief.md`；完整提案與實作計畫：`docs/plans/`
- 資料來源與重現：`DATA_SOURCES.md`（本 repo 不含任何原始 PDF）
- 使用 Claude Code 開發：`CLAUDE.md`、`TASKS.md`、`.claude/`（agents、skills、hooks）

## 快速開始
```bash
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m pytest -q                                     # 核心模組的單元測試（不需 GPU、不需下載模型）
python scripts/inventory.py                             # 放好 data/raw 的 PDF 後執行
```
GPU（句向量、RGAT、盒子模型、LLM）：`pip install -e ".[ml]"`，PyTorch 請依官方說明安裝符合您 CUDA 版本的 wheel。

## 重現（P13 完成後補齊）
1. 依 `DATA_SOURCES.md` 下載 PDF 並放到 `data/raw/`；`python scripts/inventory.py` 確認無 hash 不符。
2. 資料：`parse_laws → build_graph → parse_cases → build_labels → make_splits`（`python -m kggse.stages.<name> --config configs/data.yaml`）
3. T1：`retrieve → train_geo → calibrate`；T3：`extract → run_t3`；評估：`evaluate → make_tables`
4. 所有表格輸出到 `results/tables/`；每個數字可追溯到 `runs/<run_id>/meta.json`。

## 授權
程式碼：MIT（暫定）。衍生標籤：CC BY 4.0（暫定）。原始報告與法規不在本 repo 中。

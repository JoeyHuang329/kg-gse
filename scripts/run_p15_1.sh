#!/usr/bin/env bash
# P15-1（75 §3.1）：第二階段 test 的本機計分。只讀已鎖定的 run 輸出與本機 gold；不做任何推論、不呼叫 API。
# 逐案檔 → data/interim/p2/per_case/（含 gold，不進 git）；彙總 → results/p2/scores/（只有統計）。
# 命名：<run_id>.jsonl＝方法的實際輸出（B8C／B12C 為集合過濾後，與 run_t3 相同）；<run_id>_pre＝B8C／B12C 過濾前；<run_id>_F＝B8F、B12F。
set -euo pipefail
cd "$(dirname "$0")/.."
PC=data/interim/p2/per_case
OUT=results/p2/scores
mkdir -p "$PC" "$OUT"
S="python scripts/score_t3.py --stage p2 --per-case-dir $PC"

# 卡片集合（B8C 與 B12C 同一份；card_sets_from_runs 會檢查逐案相同）
python scripts/card_sets_from_runs.py --runs t3p2_b8c_rest_p2test t3p2_b12c_rest_p2test --out data/interim/p2/sets/cards_rest.jsonl
python scripts/card_sets_from_runs.py --runs t3p2_b8c_t150_p2test --out data/interim/p2/sets/cards_t150.jsonl

# test_rest_218
$S --gold-split test_rest_218 --out $OUT/rest_none.json \
   --runs t3p2_g1_rest_p2test t3p2_g1v2_rest_p2test t3p2_b11v2_rest_p2test t3p2_b8_rest_p2test t3p2_b12_rest_p2test t3p2_g1v2a1q_rest_p2test
$S --gold-split test_rest_218 --out $OUT/rest_set.json --filter set --set-file data/interim/p2/sets/cards_rest.jsonl --suffix "" \
   --runs t3p2_b8c_rest_p2test t3p2_b12c_rest_p2test
$S --gold-split test_rest_218 --out $OUT/rest_pre.json --suffix pre --runs t3p2_b8c_rest_p2test t3p2_b12c_rest_p2test
$S --gold-split test_rest_218 --out $OUT/rest_universe.json --filter universe --runs t3p2_b8_rest_p2test t3p2_b12_rest_p2test

# test_t3_150（事後對照）
$S --gold-split test_t3_150 --out $OUT/t150_none.json --runs t3p2_g1v2_t150_p2test t3p2_b11v2_t150_p2test
$S --gold-split test_t3_150 --out $OUT/t150_set.json --filter set --set-file data/interim/p2/sets/cards_t150.jsonl --suffix "" \
   --runs t3p2_b8c_t150_p2test
$S --gold-split test_t3_150 --out $OUT/t150_pre.json --suffix pre --runs t3p2_b8c_t150_p2test

# 統計（P1–P3＋Holm、探索性、source × period、事後 t150）、表 8／8b／10、圖 3／4
# P15-e（使用者 12/10 裁決 (a)）：t150 的 3 個事後對照 run 視為 W-19 原執行的復原，不套用 16:00 規則
python scripts/evaluate_p2.py --out results/p2/eval_p2.json \
   --time-rule-exempt t3p2_g1v2_t150_p2test t3p2_b11v2_t150_p2test t3p2_b8c_t150_p2test
# 表 9（U-3 之後）：裁定統計
[ -f data/interim/p2/judge/judge_rest.jsonl ] && python scripts/judge_eval_p2.py
python scripts/make_tables.py --stage p2
python scripts/fig3_error_decomp_p2.py
python scripts/plot_tail_recall.py --out results/figures/fig4_tail_recall.svg

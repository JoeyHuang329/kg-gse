#!/usr/bin/env bash
# M7 一鍵執行（6-3；V-12；62 §7、§9）：驗證 meta → apply_time_rule → score_t3 → evaluate → make_tables。
#   bash scripts/run_m7.sh test        # 正式：test 結果取回後（runs/t3_*_test、runs/t1_test）；表寫到 results/tables
#   bash scripts/run_m7.sh rehearsal   # 預演：val 的 run（含 done_at 的 smoke_tr_*、第二輪 t3_r2_*）＋ T1 calib 預演；不寫 results/
# 任何一步失敗就停止（set -e）。正式模式的時間規則判定檔 results/t3_sample_decision.json 寫入後不可更改；重跑時沿用既有判定。
set -euo pipefail
cd "$(dirname "$0")/.."
MODE="${1:-rehearsal}"
PY=python

if [ "$MODE" = "test" ]; then
  OUT=results; PC=data/interim/t3_scores/test; TBL=results/tables
  DEC=results/t3_sample_decision.json
  T1=runs/t1_test; CAND=runs/t1_test/cand/candidates_test.jsonl; GOLD_T1=test; SPLIT3=test_t3_150
  RUNS3="t3_g1=t3_g1_test t3_b11=t3_b11_test t3_b8=t3_b8_test t3_b12=t3_b12_test"
  $PY scripts/verify_runs.py --out $OUT/t3_verify_test.json
  if [ -f "$DEC" ]; then echo "沿用既有判定 $DEC（不可更改）"; else $PY scripts/apply_time_rule.py; fi
  NB=""
elif [ "$MODE" = "rehearsal" ]; then
  OUT=data/interim/rehearsal_m7; PC=$OUT/t3_scores; TBL=$OUT/tables; mkdir -p $OUT
  DEC=$OUT/t3_sample_decision.json
  T1=runs/rehearsal_calib; CAND=data/interim/cand/candidates_calib.jsonl; GOLD_T1=calib; SPLIT3=val_tune
  # 時間規則與計分：有 done_at 的 val run（0.6B 冒煙；數字無意義，只驗證流程）
  RUNS3="t3_g1=smoke_tr_g1_eta4 t3_b11=smoke_tr_b11 t3_b8=smoke_tr_b8 t3_b12=smoke_tr_b12"
  $PY scripts/verify_runs.py --runs smoke_tr_g1_eta4 smoke_tr_b11 smoke_tr_b8 smoke_tr_b12 --out $OUT/verify.json
  # shellcheck disable=SC2086
  $PY scripts/apply_time_rule.py --split val_tune --runs $RUNS3 --sizes 6 5 --deadline 2099-01-01T00:00:00+08:00 --out $DEC > /dev/null
  NB="--n-boot 2000"
else
  echo "用法：bash scripts/run_m7.sh test|rehearsal"; exit 2
fi

RIDS=$(for kv in $RUNS3; do echo -n "${kv#*=} "; done)
# shellcheck disable=SC2086
$PY scripts/score_t3.py --runs $RIDS --gold-split $SPLIT3 --decision $DEC --per-case-dir $PC --out $PC/summary.json
# shellcheck disable=SC2086
$PY scripts/evaluate.py --t1-dir $T1 --t3-dir $PC --t3-runs $RUNS3 --decision $DEC $NB --out $OUT/eval_$MODE.json
B12=$(for kv in $RUNS3; do case $kv in t3_b12=*) echo "$kv";; esac; done)
H3=""; [ -f data/interim/human_eval/h3_merged.json ] && [ "$MODE" = "test" ] && H3="--h3 data/interim/human_eval/h3_merged.json"
REP=""; [ -f $OUT/representativeness.json ] && REP="--repr $OUT/representativeness.json"
# shellcheck disable=SC2086
$PY scripts/make_tables.py --eval $OUT/eval_$MODE.json --t1-dir $T1 --cand $CAND --gold-split $GOLD_T1 --out-dir $TBL \
    --t3-cost $B12 $H3 $REP --tag $MODE
echo "完成：$TBL"

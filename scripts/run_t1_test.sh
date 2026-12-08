#!/usr/bin/env bash
# T1 test 管線（4-4；62 §10「鎖定順序：/lock-final t1 → test 句向量 → T1 test → /lock-final t3 → T3 test」）。
#
#   bash scripts/run_t1_test.sh <split> [run_id]
#
# 依序：案件句向量 → 候選全集（含上限）→ retrieve（B0／B1／B2／共現／RRF）→ φ 與所有 final 模型推論 → 集合 → metrics.json
#       → 本方法（t1_box_phi）的 CRC 集合匯出給 G1（split 為 test 時是 test_t3_150 的案件）。
# 每一步在 split 為 test 開頭時都會呼叫 common.guard_split → require_test_lock（TEST_LOCK.json＋configs/final/eval.yaml）；
# 沒有鎖定就在第一步停下。所有輸出都在 runs/<run_id>/（emb/、cand/、metrics.json、per_case_*.jsonl、g1_candidates_*.jsonl、timing.json）。
# 預演：bash scripts/run_t1_test.sh calib rehearsal_calib（把 calib 當成 test；結果不寫進 results/tables）。
set -euo pipefail
cd "$(dirname "$0")/.."
SPLIT="${1:?用法：bash scripts/run_t1_test.sh <split> [run_id]}"
RUN_ID="${2:-t1_final_${SPLIT}}"
OUT="runs/${RUN_ID}"
EMB="${OUT}/emb"
CAND="${OUT}/cand"
mkdir -p "${OUT}"
declare -A T
step() {   # step <名稱> <指令…>
  local name="$1"; shift
  local t0=$SECONDS
  echo "▶ ${name}"
  "$@"
  T[$name]=$((SECONDS - t0))
}
step embed       python scripts/embed.py --what cases --split "${SPLIT}" --out-dir "${EMB}"
step universe    python scripts/build_candidates_universe.py --split "${SPLIT}" --out-dir "${CAND}"
step retrieve    python scripts/retrieve.py --split "${SPLIT}" --emb-dir "${EMB}" --out-dir "${CAND}"
step infer       python scripts/infer_t1.py --split "${SPLIT}" --run-id "${RUN_ID}" --emb-dir "${EMB}" --cand-dir "${CAND}"
{
  echo "{"
  first=1
  for k in embed universe retrieve infer; do
    [[ $first -eq 1 ]] || echo ","
    printf '  "%s": %s' "$k" "${T[$k]}"
    first=0
  done
  printf ',\n  "total": %s\n}\n' "$((T[embed] + T[universe] + T[retrieve] + T[infer]))"
} > "${OUT}/timing.json"
cat "${OUT}/timing.json"

#!/usr/bin/env bash
# T1 test 管線（4-4；62 §10「鎖定順序：/lock-final t1 → test 句向量 → T1 test → /lock-final t3 → T3 test」）。
#
#   bash scripts/run_t1_test.sh <split> [run_id]
#
# 依序：begin（開始 run）→ 案件句向量 → 候選全集（含上限）→ retrieve（B0／B1／B2／共現／RRF）→ φ 與所有 final 模型推論
#       → 集合 → metrics.json → 本方法（t1_box_phi）的 CRC 集合匯出給 G1（split 為 test 時是 test_t3_150 的案件）。
# split 為 test 開頭時（4-4 審查第 1–3 點）：
#   - run_id 必須是 TEST_LOCK.json 的 run_ids.t1（t1_test）；預設就用它。
#   - begin 先檢查：TEST_LOCK＋eval.yaml 雜湊、輸入清單（t1_inputs.SHA256SUMS）、t1 沒有完成的 test run、
#     runs/<run_id> 不存在或狀態是 crashed（只允許從斷點續跑）。之後每一步都用 guard_split(mode="step") 再確認一次。
#   - 任何一步失敗 → meta 標成 crashed 並寫明原因（設定不得修改；只能用同一 run_id 重新執行本腳本續跑）。
# 輸出都在 runs/<run_id>/（emb/、cand/、metrics.json、per_case_*.jsonl、g1_candidates_*.jsonl、timing.json）。
# 預演：bash scripts/run_t1_test.sh calib rehearsal_calib（把 calib 當成 test；結果不寫進 results/tables）。
set -euo pipefail
cd "$(dirname "$0")/.."
SPLIT="${1:?用法：bash scripts/run_t1_test.sh <split> [run_id]}"
case "${SPLIT,,}" in
  test*) DEFAULT_ID="t1_test" ;;
  *)     DEFAULT_ID="t1_final_${SPLIT}" ;;
esac
RUN_ID="${2:-${DEFAULT_ID}}"
OUT="runs/${RUN_ID}"
EMB="${OUT}/emb"
CAND="${OUT}/cand"
CURRENT="begin"
on_error() {
  local code=$?
  echo "✖ 步驟 ${CURRENT} 失敗（exit ${code}）" >&2
  if [[ -f "${OUT}/meta.json" ]]; then
    python -m kggse.stages.test_run crash --run-id "${RUN_ID}" --reason "步驟 ${CURRENT} 失敗（exit ${code}）" || true
  fi
  exit "${code}"
}
trap on_error ERR
declare -A T
step() {   # step <名稱> <指令…>
  local name="$1"; shift
  local t0=$SECONDS
  CURRENT="$name"
  echo "▶ ${name}"
  "$@"
  T[$name]=$((SECONDS - t0))
}
export PYTHONPATH="src${PYTHONPATH:+:${PYTHONPATH}}"
step begin       python -m kggse.stages.test_run begin --stage t1 --split "${SPLIT}" --run-id "${RUN_ID}"
mkdir -p "${OUT}"
step embed       python scripts/embed.py --what cases --split "${SPLIT}" --out-dir "${EMB}" --run-id "${RUN_ID}"
step universe    python scripts/build_candidates_universe.py --split "${SPLIT}" --out-dir "${CAND}" --run-id "${RUN_ID}"
step retrieve    python scripts/retrieve.py --split "${SPLIT}" --emb-dir "${EMB}" --out-dir "${CAND}" --run-id "${RUN_ID}"
step infer       python scripts/infer_t1.py --split "${SPLIT}" --run-id "${RUN_ID}" --emb-dir "${EMB}" --cand-dir "${CAND}"
{
  echo "{"
  first=1
  total=0
  for k in begin embed universe retrieve infer; do
    [[ $first -eq 1 ]] || echo ","
    printf '  "%s": %s' "$k" "${T[$k]}"
    total=$((total + T[$k]))
    first=0
  done
  printf ',\n  "total": %s\n}\n' "${total}"
} > "${OUT}/timing.json"
cat "${OUT}/timing.json"

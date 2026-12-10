"""B8C／B12C 的集合過濾檔（score_t3 --filter set --set-file）：取 run 輸出中每案實際給模型看的證據卡（card_ids）。

run_t3 在 B8C／B12C 每案記錄 card_ids（＝CRC 集合依 q 前 max_cards 張）並以它過濾；本機重算時用同一份集合，
使 score_t3 的結果＝方法實際輸出。多個 run 時檢查同一案的 card_ids 是否相同（B8C 與 B12C 應相同）。

用法：python scripts/card_sets_from_runs.py --runs t3p2_b8c_rest_p2test t3p2_b12c_rest_p2test --out data/interim/p2/sets/cards_rest.jsonl
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.stages.common import runs_root  # noqa: E402
from kggse.t3 import load_jsonl  # noqa: E402


def card_sets(run_ids: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for rid in run_ids:
        for r in load_jsonl(runs_root() / rid / "outputs.jsonl"):
            ids = r.get("card_ids")
            if ids is None:
                raise SystemExit(f"{rid} 的 {r['case_id']} 沒有 card_ids（不是 B8C／B12C？）")
            if r["case_id"] in out and out[r["case_id"]] != ids:
                raise SystemExit(f"{r['case_id']}：各 run 的 card_ids 不同（{rid}）")
            out[r["case_id"]] = ids
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    s = card_sets(a.runs)
    p = Path(a.out); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps({"case_id": k, "candidates": v}, ensure_ascii=False) + "\n" for k, v in s.items()),
                 encoding="utf-8")
    print(f"{len(s)} 案 → {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

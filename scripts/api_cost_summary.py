"""API 花費彙總（報告第 9 章的來源）：讀 runs/_ledger/llm_ledger.jsonl（llm_client 的帳本），依任務加總，寫 results/api_cost.json。
只有統計（任務、筆數、美元），不含提示或輸出。用法：python scripts/api_cost_summary.py
"""
from __future__ import annotations
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    rs = [json.loads(l) for l in (ROOT / "runs" / "_ledger" / "llm_ledger.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    by = defaultdict(lambda: {"n": 0, "usd": 0.0})
    for r in rs:
        by[r.get("task")]["n"] += 1
        by[r.get("task")]["usd"] += float(r.get("usd") or 0)
    tot = sum(v["usd"] for v in by.values())
    out = {"n_entries": len(rs), "total_usd": round(tot, 4), "total_usd_2dp": f"{tot:.2f}",
           "by_task": {k: {"n": v["n"], "usd": round(v["usd"], 4)} for k, v in sorted(by.items(), key=lambda x: -x[1]["usd"])}}
    (ROOT / "results" / "api_cost.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""V-12 時間規則（6-3；eval.yaml 的 t3.time_rule）：判定 T3 的主要樣本是 test_t3_150 還是 test_t3_60，寫進 results/t3_sample_decision.json。

規則（eval.yaml，事前固定）：截止時刻 deadline（2026-12-10T12:00:00+08:00）時，methods_required 的每個方法（t3_g1、t3_b11、t3_b8、t3_b12）
若都已「依固定順序」完成前 150 案 → test_t3_150；否則若都完成前 60 案 → test_t3_60；否則 → insufficient（照實記錄，不另訂規則）。

「完成」的判定只看每案輸出的 done_at：必須含時區（ISO 8601，例：2026-12-10T09:31:05+08:00），且 ≤ deadline。
- 沒有 done_at 或 done_at 不含時區的列 → 不算完成，另外計數並寫進紀錄（meta 的 started_at、檔案修改時間都不用）。
- 「依固定順序完成前 N 案」＝固定順序的第 1..N 案每一案都有符合條件的輸出（中間有缺就只算到缺的前一案）。
固定順序＝data/interim/t3/<split>/cases.jsonl（test：v1 的 test_t3_150 順序）。
run_id 預設取 TEST_LOCK 的 run_ids（t3_g1 → t3_g1_test …）；判定寫入後不得更改（檔案已存在 → 拒絕；只有 --out 指到別處的測試可以）。

用法：
  python scripts/apply_time_rule.py                                    # 正式（test_t3_150；寫 results/t3_sample_decision.json）
  python scripts/apply_time_rule.py --split val_tune --runs t3_g1=… … --sizes 20 5 --deadline … --out <暫存檔>   # 測試
"""
from __future__ import annotations
import argparse, datetime as dt, json, sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.stages.common import read_lock, runs_root  # noqa: E402
from kggse.t3 import load_jsonl  # noqa: E402

EVAL = ROOT / "configs" / "final" / "eval.yaml"
OUT = ROOT / "results" / "t3_sample_decision.json"


def parse_ts(s) -> dt.datetime | None:
    """含時區的 ISO 時間 → datetime；沒有或不含時區 → None。"""
    if not s:
        return None
    try:
        t = dt.datetime.fromisoformat(str(s))
    except ValueError:
        return None
    return t if t.tzinfo is not None else None


def prefix_done(order: list[str], rows: list[dict], deadline: dt.datetime) -> tuple[int, dict]:
    """固定順序中，從第 1 案起連續「done_at 含時區且 ≤ deadline」的案數，以及計數明細。"""
    ok, no_tz, late = set(), 0, 0
    for r in rows:
        t = parse_ts(r.get("done_at"))
        if t is None:
            no_tz += 1
        elif t > deadline:
            late += 1
        else:
            ok.add(r["case_id"])
    n = 0
    for cid in order:
        if cid not in ok:
            break
        n += 1
    return n, {"rows": len(rows), "ok_by_deadline": len(ok), "no_tz_or_missing_done_at": no_tz, "after_deadline": late}


def decide(order: list[str], runs: dict[str, list[dict]], deadline: dt.datetime, full: int, minimum: int) -> dict:
    done, detail = {}, {}
    for m, rows in runs.items():
        done[m], detail[m] = prefix_done(order, rows, deadline)
    if all(v >= full for v in done.values()):
        sample = "full"
    elif all(v >= minimum for v in done.values()):
        sample = "min"
    else:
        sample = "insufficient"
    return {"n_done_in_order": done, "detail": detail, "sample": sample}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test_t3_150")
    ap.add_argument("--runs", nargs="*", default=None, help="method=run_id（預設取 TEST_LOCK 的 run_ids）")
    ap.add_argument("--sizes", nargs=2, type=int, default=[150, 60], metavar=("FULL", "MIN"))
    ap.add_argument("--deadline", default=None, help="預設取 eval.yaml（測試才覆寫）")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    rule = yaml.safe_load(EVAL.read_text(encoding="utf-8"))["t3"]["time_rule"]
    out = Path(a.out) if a.out else OUT
    official = out.resolve() == OUT.resolve()
    if official:
        if a.deadline or a.runs or a.split != "test_t3_150" or a.sizes != [150, 60]:
            raise SystemExit("正式判定不得覆寫 deadline／runs／split／sizes（只有 --out 指到別處的測試可以）")
        if OUT.exists():
            raise SystemExit(f"{OUT.relative_to(ROOT)} 已存在：判定之後不得更改（V-12）")
    deadline = parse_ts(a.deadline or rule["deadline"])
    if deadline is None:
        raise SystemExit("deadline 必須含時區")
    if a.runs:
        runs = dict(x.split("=", 1) for x in a.runs)
    else:
        ids = (read_lock() or {}).get("run_ids") or {}
        runs = {m: ids[m] for m in rule["methods_required"]}
    missing = [m for m in rule["methods_required"] if m not in runs]
    if missing:
        raise SystemExit(f"缺少方法：{missing}")
    order = [c["case_id"] for c in load_jsonl(ROOT / "data" / "interim" / "t3" / a.split / "cases.jsonl")]
    rows = {m: (load_jsonl(runs_root() / rid / "outputs.jsonl") if (runs_root() / rid / "outputs.jsonl").exists() else [])
            for m, rid in runs.items()}
    d = decide(order, rows, deadline, *a.sizes)
    names = {"full": rule["primary_if_all_done_150"] if a.sizes == [150, 60] else f"first_{a.sizes[0]}",
             "min": rule["else"] if a.sizes == [150, 60] else f"first_{a.sizes[1]}", "insufficient": "insufficient"}
    rec = {"decided_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "deadline": deadline.isoformat(),
           "split": a.split, "sizes": a.sizes, "runs": runs, "sample": names[d["sample"]],
           **{f"n_done_{m.replace('t3_', '')}": v for m, v in d["n_done_in_order"].items()},
           "detail": d["detail"], "rule": "eval.yaml t3.time_rule（V-12）；完成＝含時區的每案 done_at ≤ deadline，且依固定順序連續",
           "official": official}
    out.write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(rec, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""test run 的開始與當機標記（4-4 審查第 1 點）。

  python -m kggse.stages.test_run begin --stage t1 --split <split> --run-id <run_id>
  python -m kggse.stages.test_run crash --run-id <run_id> --reason "<原因>"

begin：guard_split(mode="begin")（TEST_LOCK、唯一 run_id、輸入清單、沒有完成的 test run、meta 不存在或 crashed）→ open_run（status＝running）。
  之後每一步以 guard_split(mode="step") 確認同一個 run_id 正在進行。非 test split（預演）只建立 meta。
crash：把 meta 標成 crashed 並寫明原因（設定不得修改；之後只能以同一 run_id 重新 begin 從斷點續跑）。
"""
from __future__ import annotations
import argparse, json, hashlib

from .common import DEFAULT_LOCK_CONFIG, ROOT, guard_split, open_run


def begin(stage: str, split: str, run_id: str) -> None:
    guard_split(split, stage=stage, run_id=run_id, mode="begin")
    ev = ROOT / DEFAULT_LOCK_CONFIG
    prev = ROOT / "runs" / run_id / "meta.json"
    resumes = json.loads(prev.read_text(encoding="utf-8")).get("resumes", 0) + 1 if prev.exists() else 0
    cfg = {"run_id": run_id, "task": stage.upper(), "stage": stage, "split": split,
           "_path": DEFAULT_LOCK_CONFIG, "_sha256": hashlib.sha256(ev.read_bytes()).hexdigest()}
    run = open_run(cfg, split)
    f = run / "meta.json"
    m = json.loads(f.read_text(encoding="utf-8"))
    m["resumes"] = resumes
    f.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{run_id}：開始（{split}；續跑次數 {resumes}）")


def crash(run_id: str, reason: str) -> None:
    import datetime as dt
    f = ROOT / "runs" / run_id / "meta.json"
    if not f.exists():
        raise SystemExit(f"{run_id} 沒有 meta.json")
    m = json.loads(f.read_text(encoding="utf-8"))
    if m.get("status") == "done":
        raise SystemExit(f"{run_id} 已完成，不能標成 crashed")
    m.update(status="crashed", crash_reason=reason, crashed_at=dt.datetime.now().isoformat(timespec="seconds"))
    m.setdefault("crash_history", []).append({"at": m["crashed_at"], "reason": reason})
    f.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{run_id}：標記 crashed（{reason}）")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=("begin", "crash"))
    ap.add_argument("--stage", default="t1")
    ap.add_argument("--split", default=None)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--reason", default="")
    a = ap.parse_args()
    if a.action == "begin":
        begin(a.stage, a.split, a.run_id)
    else:
        crash(a.run_id, a.reason or "未提供原因")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

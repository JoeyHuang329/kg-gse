"""M7 第 1 步：驗證要計分的 run 的 meta（6-3；V-12；CC-4、CC-32）。

test（預設）：TEST_LOCK 的每個 T3 run_id（t3_g1_test、t3_b11_test、t3_b8_test、t3_b12_test、t3_qual_test）與 t1_test：
- meta 存在、split 為 test 開頭、run_id 與 TEST_LOCK 一致；
- config_sha256＝TEST_LOCK configs 中該設定檔的雜湊（設定檔沒被改過）；
- git_commit 是 t3（或 t1）鎖定時的 commit 或其後代（Colab 用 COMMIT_TEST；不得早於鎖定）；
- 狀態：done／paused（依 --stop-after 停下）都接受並列出；crashed／running／stopped_budget 列為警告（不擋，由時間規則決定樣本）；
- outputs.jsonl 的每列都有含時區的 done_at（t3；V-12 只認這個）。
rehearsal：--runs 指定的 val run，只檢查 meta 存在、狀態與 outputs 列數。
結果寫到 --out（json）；有錯誤（不是警告）→ exit 1。

用法：python scripts/verify_runs.py --out results/t3_verify_test.json
      python scripts/verify_runs.py --runs smoke_tr_g1_eta4 … --out <暫存>
"""
from __future__ import annotations
import argparse, datetime as dt, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.stages.common import is_test_split, read_lock, runs_root  # noqa: E402


def has_tz(s) -> bool:
    try:
        return dt.datetime.fromisoformat(str(s)).tzinfo is not None
    except (TypeError, ValueError):
        return False


def is_ancestor(old: str, new: str) -> bool:
    return subprocess.run(["git", "merge-base", "--is-ancestor", old, new], cwd=ROOT).returncode == 0


def check(rid: str, lock: dict | None, stage_commit: str | None) -> dict:
    d = runs_root() / rid
    rep = {"run_id": rid, "errors": [], "warnings": []}
    mf = d / "meta.json"
    if not mf.exists():
        rep["errors"].append("沒有 meta.json")
        return rep
    m = json.loads(mf.read_text(encoding="utf-8"))
    rows = [json.loads(l) for l in (d / "outputs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()] \
        if (d / "outputs.jsonl").exists() else []
    rep.update(status=m.get("status"), split=m.get("split"), git_commit=m.get("git_commit"), n_rows=len(rows),
               n_done=m.get("n_done"))
    if m.get("status") not in ("done", "paused"):
        rep["warnings"].append(f"狀態 {m.get('status')}")
    if lock is not None:
        if not is_test_split(m.get("split")):
            rep["errors"].append(f"split 不是 test：{m.get('split')}")
        name = Path(m.get("config_path") or "").name
        if name and lock["configs"].get(name) != m.get("config_sha256"):
            rep["errors"].append(f"{name} 的雜湊與 TEST_LOCK 不同")
        if stage_commit and m.get("git_commit") and not is_ancestor(stage_commit, m["git_commit"]):
            rep["errors"].append(f"git_commit {m.get('git_commit', '')[:7]} 早於鎖定（{stage_commit[:7]}）或不在本 repo")
        if rid.startswith("t3_"):
            bad = sum(not has_tz(r.get("done_at")) for r in rows)
            if bad:
                rep["warnings"].append(f"{bad} 列沒有含時區的 done_at（時間規則不算這些列）")
    return rep


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="*", default=None, help="預演：指定 val run（不做 TEST_LOCK 檢查）")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    reps = []
    if a.runs:
        reps = [check(r, None, None) for r in a.runs]
    else:
        lock = read_lock() or {}
        stages = {s["stage"]: s for s in lock.get("stages", [])}
        if "t3" not in stages:
            raise SystemExit("T3 尚未鎖定")
        for key, rid in lock["run_ids"].items():
            st = stages.get(key.split("_")[0])
            reps.append(check(rid, lock, st.get("git_commit") if st else None))
    errs = [(r["run_id"], e) for r in reps for e in r["errors"]]
    out = {"checked_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "runs": reps, "n_errors": len(errs)}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in reps:
        print(r["run_id"], r.get("status"), r.get("n_rows"), "錯誤：" + "；".join(r["errors"]) if r["errors"] else "",
              "警告：" + "；".join(r["warnings"]) if r["warnings"] else "")
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())

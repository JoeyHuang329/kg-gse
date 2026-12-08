"""/lock-final 的第 4 步：寫入 results/TEST_LOCK.json（.claude/skills/lock-final/SKILL.md；CC-4；4-4 審查第 1–3 點）。

只在使用者明確回覆「鎖定」之後執行。內容：
- configs：該階段設定檔（t1：configs/final/*.yaml；t3：configs/final_t3/*.yaml）的 SHA256；
- run_ids：每個 stage 唯一允許的 test run_id（t1 → t1_test）；
- aux_manifests：test 會讀、但不在 data-v1／kg-v1／final 設定雜湊中的輸入清單（t1：data/interim/frozen_aux/t1_inputs.SHA256SUMS）
  本身的 SHA256（guard_split 與 check_progress --deep 會驗證清單與其中每個檔）；
- stages：[{stage, locked_at, configs, run_id, aux_manifests}]。
檔案已存在（第二階段）：只新增本階段，不改動既有項目與最上層 locked_at；檔名重複或 stage 已鎖定 → 停止。
鎖定前先驗證：輸入清單與其中每個檔一致、該 stage 沒有任何 test run。

用法：python scripts/lock_final.py --stage t1 [--dry-run]
"""
from __future__ import annotations
import argparse, datetime as dt, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.frozen_aux import sha256, verify_list  # noqa: E402
from kggse.stages.common import test_runs  # noqa: E402

LOCK = ROOT / "results" / "TEST_LOCK.json"
STAGES = {"t1": {"dir": "configs/final", "run_id": "t1_test", "aux": ["data/interim/frozen_aux/t1_inputs.SHA256SUMS"]},
          "t3": {"dir": "configs/final_t3", "run_id": "t3_test", "aux": []}}


def build(stage: str) -> dict:
    spec = STAGES[stage]
    files = sorted((ROOT / spec["dir"]).glob("*.yaml"))
    if not files:
        raise SystemExit(f"{spec['dir']} 沒有設定檔")
    for a in spec["aux"]:
        n, bad = verify_list(ROOT / a, ROOT)
        if bad or not n:
            raise SystemExit(f"{a} 不一致：{bad[:5]}")
    if test_runs(stage):
        raise SystemExit(f"{stage} 已有 test run（鎖定前不可有）：{[m['run_id'] for m in test_runs(stage)]}")
    now = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    L = json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.exists() else {
        "locked_at": now, "git_commit": head, "data_version": "v1", "configs": {}, "stages": [], "run_ids": {}, "aux_manifests": {}}
    if any(s.get("stage") == stage for s in L.get("stages", [])):
        raise SystemExit(f"{stage} 已鎖定")
    dup = [f.name for f in files if f.name in L["configs"]]
    if dup:
        raise SystemExit(f"檔名與既有鎖定項目重複：{dup}")
    cfgs = {f.name: sha256(f) for f in files}
    aux = {a: sha256(ROOT / a) for a in spec["aux"]}
    L["configs"].update(cfgs)
    L.setdefault("run_ids", {})[stage] = spec["run_id"]
    L.setdefault("aux_manifests", {}).update(aux)
    L["stages"].append({"stage": stage, "locked_at": now, "git_commit": head, "configs": sorted(cfgs),
                        "run_id": spec["run_id"], "aux_manifests": aux})
    return L


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=sorted(STAGES), default="t1")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    L = build(a.stage)
    txt = json.dumps(L, ensure_ascii=False, indent=1)
    if a.dry_run:
        print(txt)
        return 0
    LOCK.write_text(txt + "\n", encoding="utf-8")
    print(f"已寫入 {LOCK.relative_to(ROOT)}（{a.stage}：{len(L['stages'][-1]['configs'])} 個設定、run_id {L['run_ids'][a.stage]}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

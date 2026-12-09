"""/lock-final 的第 4 步：寫入 results/TEST_LOCK.json（.claude/skills/lock-final/SKILL.md；CC-4；4-4 審查第 1–3 點）。

只在使用者明確回覆「鎖定」之後執行。內容：
- configs：該階段設定檔（t1：configs/final/*.yaml；t3：configs/final_t3/*.yaml）的 SHA256；
- run_ids：每個 stage 唯一允許的 test run_id（t1 → t1_test；t3 每個方法各一：t3_g1 → t3_g1_test …）；
- aux_manifests：test 會讀、但不在 data-v1／kg-v1／final 設定雜湊中的輸入清單（t1：data/interim/frozen_aux/t1_inputs.SHA256SUMS）
  本身的 SHA256（guard_split 與 check_progress --deep 會驗證清單與其中每個檔）；
  t3：aux_manifests＝t3_inputs.SHA256SUMS（Colab 讀的檔，到處驗證）；local_manifests＝t3_sources.SHA256SUMS（產生 t3 輸入的本機來源，
  只在本機驗證；也寫進最上層 aux_manifests，讓 check_progress --deep 驗證）；
- stages：[{stage, locked_at, configs, run_id(s), aux_manifests[, local_manifests]}]。t1 的既有項目一律不動。
檔案已存在（第二階段）：只新增本階段，不改動既有項目與最上層 locked_at；檔名重複或 stage 已鎖定 → 停止。
p2（第二階段；74 §2.7）：dir＝configs/final_p2；run_ids＝每個 test run（鍵 p2_<方法>_<rest|t150>，對應設定檔的 lock_stage）；
  aux＝t3p2_inputs.SHA256SUMS；local＝t3p2_sources.SHA256SUMS（test_rest_218 切分檔、匯出的候選、judge_prompt.txt）；
  eval_p2.yaml 沒有 run_id（no_run_id 白名單）。任何設定檔含 TBD → 停止並列出（q_end 等在階段 1 才定）。
鎖定前先驗證：輸入清單與其中每個檔一致、該 stage 沒有任何 test run。

用法：python scripts/lock_final.py --stage t1 [--dry-run]
"""
from __future__ import annotations
import argparse, datetime as dt, json, re, subprocess, sys

import yaml
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.frozen_aux import sha256, verify_list  # noqa: E402
from kggse.stages.common import test_runs  # noqa: E402

LOCK = ROOT / "results" / "TEST_LOCK.json"
STAGES = {"t1": {"dir": "configs/final", "run_id": "t1_test", "aux": ["data/interim/frozen_aux/t1_inputs.SHA256SUMS"]},
          "t3": {"dir": "configs/final_t3",
                 "run_ids": {"t3_g1": "t3_g1_test", "t3_b11": "t3_b11_test", "t3_b8": "t3_b8_test",
                             "t3_b12": "t3_b12_test", "t3_qual": "t3_qual_test"},
                 "aux": ["data/interim/frozen_aux/t3_inputs.SHA256SUMS"],
                 "local": ["data/interim/frozen_aux/t3_sources.SHA256SUMS"]},
          "p2": {"dir": "configs/final_p2",
                 "run_ids": {f"p2_{m}_{w}": f"t3p2_{m}_{w}_p2test" for m, w in
                             [("g1v2", "rest"), ("g1", "rest"), ("b8", "rest"), ("b11v2", "rest"), ("b8c", "rest"),
                              ("g1v2a1q", "rest"), ("b12", "rest"), ("b12c", "rest"),
                              ("g1v2", "t150"), ("b11v2", "t150"), ("b8c", "t150")]},
                 "no_run_id": ["eval_p2.yaml"],
                 "aux": ["data/interim/frozen_aux/t3p2_inputs.SHA256SUMS"],
                 "local": ["data/interim/frozen_aux/t3p2_sources.SHA256SUMS"]}}


def build(stage: str) -> dict:
    spec = STAGES[stage]
    files = sorted((ROOT / spec["dir"]).glob("*.yaml"))
    if not files:
        raise SystemExit(f"{spec['dir']} 沒有設定檔")
    tbd = [f.name for f in files if re.search(r":\s*TBD\b", f.read_text(encoding="utf-8"))]
    if tbd:
        raise SystemExit(f"設定檔還有 TBD（先填入再鎖定）：{tbd}")
    for a in spec["aux"] + spec.get("local", []):
        n, bad = verify_list(ROOT / a, ROOT)
        if bad or not n:
            raise SystemExit(f"{a} 不一致：{bad[:5]}")
    run_ids = spec.get("run_ids") or {stage: spec["run_id"]}
    for f in files if spec.get("run_ids") else []:          # t3／p2：每個設定檔的 run_id 必須是登記的 test run_id
        if f.name in spec.get("no_run_id", []):
            continue
        y = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        rid = y.get("run_id")
        if rid not in run_ids.values():
            raise SystemExit(f"{f.name} 的 run_id {rid} 不在 {stage} 的 run_ids 中")
        if "lock_stage" in y and run_ids.get(y["lock_stage"]) != rid:
            raise SystemExit(f"{f.name}：lock_stage {y['lock_stage']} 與 run_id {rid} 不對應")
    existing = [m["run_id"] for k in run_ids for m in test_runs(k)]
    existing += [r for r in run_ids.values() if (ROOT / "runs" / r / "meta.json").exists()]
    if existing:
        raise SystemExit(f"{stage} 已有 test run（鎖定前不可有）：{sorted(set(existing))}")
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
    local = {a: sha256(ROOT / a) for a in spec.get("local", [])}
    L["configs"].update(cfgs)
    L.setdefault("run_ids", {}).update(run_ids)
    L.setdefault("aux_manifests", {}).update({**aux, **local})
    entry = {"stage": stage, "locked_at": now, "git_commit": head, "configs": sorted(cfgs), "aux_manifests": aux}
    if spec.get("run_ids"):
        entry["run_ids"] = run_ids
    else:
        entry["run_id"] = spec["run_id"]
    if local:
        entry["local_manifests"] = local
    L["stages"].append(entry)
    return L


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=sorted(STAGES), default="t1")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    before = LOCK.read_text(encoding="utf-8") if LOCK.exists() else None
    L = build(a.stage)
    txt = json.dumps(L, ensure_ascii=False, indent=1)
    if before is not None:                                  # 既有階段（t1）的項目不得改動
        old = json.loads(before)
        for k, v in old.items():
            if k in ("configs", "run_ids", "aux_manifests"):
                assert all(L[k].get(kk) == vv for kk, vv in v.items()), f"{k} 的既有項目被改動"
            elif k == "stages":
                assert L[k][:len(v)] == v, "既有 stages 被改動"
            else:
                assert L[k] == v, f"{k} 被改動"
    if a.dry_run:
        print(txt)
        return 0
    LOCK.write_text(txt + "\n", encoding="utf-8")
    print(f"已寫入 {LOCK.relative_to(ROOT)}（{a.stage}：{len(L['stages'][-1]['configs'])} 個設定、run_id {L['stages'][-1].get('run_ids') or L['stages'][-1].get('run_id')}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

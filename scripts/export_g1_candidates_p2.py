"""第二階段的 T1 候選匯出（74 §2.3(b)；§0.3 #1）：run_id t1_export_p2，只匯出、不產生任何新的評估數字。

為什麼要重推論：runs/t1_test/ 的 per_case 檔只有集合（pred），沒有 q；G1 系列與 B8C、B12C 需要 218 案的 CRC 集合與 q。
做法（與 infer_t1.py 同一算法、同一鎖定的 checkpoint、同一份 test 候選與句向量 runs/t1_test/cand、emb；不計算新的句向量）：
1. 重算 configs/final/eval.yaml 列出的全部 T1 方法在 test 368 案的分數 → top-k 與 CRC 集合；
2. **斷言**：每個方法、每一案的 top-k 與 CRC 集合都和 runs/t1_test/per_case_<方法>_{topk,crc}.jsonl 的 pred 完全相同；
   另斷言本方法匯出的 test_t3_150 候選（含 q，6 位小數）與 runs/t1_test/g1_candidates_test_t3_150.jsonl 逐位元相同。
   任何不同 → 停止，不寫任何匯出檔（meta 狀態 crashed）；
3. 通過 → 寫 g1_candidates_test_rest_218.jsonl（本方法 BOX＋φ 的 CRC 集合＋q，依 test_rest_218 的執行順序）與
   g1_candidates_a1_test_rest_218.jsonl（A1＋φ，G1v2-A1q 選做用），meta.json 標 purpose: export_only。
guard：common.guard_export_only（t1 已鎖定且 t1_test 已完成、p2 尚未鎖定、split＝test、不得 --limit、t1 輸入清單一致）。

用法：python scripts/export_g1_candidates_p2.py
"""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path

import torch
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from kggse.stages.common import close_run, guard_split, load_config, open_run, require_test_lock  # noqa: E402
from kggse.t1 import platt_q, topk_set  # noqa: E402

V1 = ROOT / "data" / "processed" / "v1"
P2 = ROOT / "data" / "processed" / "v1_p2"
FINAL = ROOT / "configs" / "final"
RUN_ID = "t1_export_p2"
T1 = ROOT / "runs" / "t1_test"
SPLIT = "test"
EXPORTS = {"t1_box_phi": "g1_candidates_test_rest_218.jsonl", "t1_a1_phi": "g1_candidates_a1_test_rest_218.jsonl"}


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def cand_rows(cases, qs, sets, keep_order: list[str]) -> list[dict]:
    """infer_t1 的匯出格式：{case_id, event_date, candidates: [{id, q(6 位)}]}，候選依 q 由高到低；列依 keep_order。"""
    by = {c["case_id"]: (c, q, s) for c, q, s in zip(cases, qs, sets)}
    out = []
    for cid in keep_order:
        c, q, s = by[cid]
        out.append({"case_id": cid, "event_date": c["event_date"],
                    "candidates": [{"id": x, "q": round(q[x], 6)} for x in sorted(s, key=lambda x: -q[x])]})
    return out


def compare_sets(name: str, kind: str, cases, sets) -> list[str]:
    ref = {r["case_id"]: set(r["pred"]) for r in load_jsonl(T1 / f"per_case_{name}_{kind}.jsonl")}
    bad = [c["case_id"] for c, s in zip(cases, sets) if ref.get(c["case_id"]) != s]
    if len(ref) != len(cases):
        bad.append(f"<案數 {len(ref)} ≠ {len(cases)}>")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    a = ap.parse_args()
    guard_split(SPLIT, run_id=RUN_ID)
    out_dir = ROOT / "runs" / RUN_ID
    if (out_dir / "meta.json").exists() and json.loads((out_dir / "meta.json").read_text(encoding="utf-8")).get("status") == "done":
        raise SystemExit(f"{RUN_ID} 已完成（匯出只做一次；要重做請先確認原因）")
    t0 = time.time()
    ecfg = yaml.safe_load((FINAL / "eval.yaml").read_text(encoding="utf-8"))
    names = ecfg["t1"]["methods_primary"] + ecfg["t1"]["methods_exploratory"]
    for name in names:
        require_test_lock(load_config(str(FINAL / f"{name}.yaml")), SPLIT, None)
    cases = load_jsonl(V1 / f"{SPLIT}.jsonl")
    rest = json.loads((P2 / "splits_p2.json").read_text(encoding="utf-8"))["test_rest_218"]["case_ids"]
    t150 = [c["case_id"] for c in load_jsonl(V1 / "test_t3_150.jsonl")]
    meta_cfg = {"run_id": RUN_ID, "task": "T1", "stage": "t1_export", "purpose": "export_only", "split": SPLIT, "methods": names,
                "source_run": "t1_test", "_path": "configs/final/eval.yaml"}
    run = open_run(meta_cfg, SPLIT, n_cases=len(cases))

    from infer_t1 import check_hashes
    from train_t1 import Data, T1Model, score_split
    crows = {r["case_id"]: r for r in load_jsonl(T1 / "cand" / f"candidates_{SPLIT}.jsonl")}
    data, problems, keep = None, {}, {}
    try:
        for name in names:
            cfg = yaml.safe_load((FINAL / f"{name}.yaml").read_text(encoding="utf-8"))
            check_hashes(cfg)
            K = cfg["retrieval"]["K"]
            if "score" in cfg:
                key = cfg["score"]["field"]
                scores = {cid: {d["id"]: d[key] - d["rank_rrf"] * 1e-9 for d in r["detail"][:K]} for cid, r in crows.items()}
            else:
                if data is None:
                    data = Data(cfg["model"].get("depth", 1), K=K, phi=True, splits=(SPLIT,), cand_dir=T1 / "cand",
                                emb_dir=T1 / "emb", run_id=RUN_ID)
                    tables = (data.h_rows.to(a.device), data.means.to(a.device), data.has.to(a.device))
                model = T1Model({"model": cfg["model"]}, data).to(a.device)
                model.load_state_dict(torch.load(ROOT / cfg["checkpoint"], map_location=a.device, weights_only=True))
                scores = score_split(model, data, SPLIT, tables, a.device)
            sc = [scores[c["case_id"]] for c in cases]
            qs = [platt_q(s, cfg["platt"]["a"], cfg["platt"]["b"]) for s in sc]
            thr = 1.0 - cfg["crc"]["lambda_hat"]
            tk = [topk_set(s, cfg["topk"]["k"]) for s in sc]
            crc = [{x for x, v in q.items() if v >= thr} for q in qs]
            for kind, sets in (("topk", tk), ("crc", crc)):
                bad = compare_sets(name, kind, cases, sets)
                if bad:
                    problems[f"{name}_{kind}"] = bad[:5] + ([f"…共 {len(bad)} 案"] if len(bad) > 5 else [])
            if name in EXPORTS:
                keep[name] = (qs, crc)
        # 本方法的 test_t3_150 匯出必須與 t1_test 逐位元相同（q 也比）
        qs, crc = keep["t1_box_phi"]
        t150_rows = cand_rows(cases, qs, crc, t150)
        ref = (T1 / "g1_candidates_test_t3_150.jsonl").read_text(encoding="utf-8")
        mine = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in t150_rows)
        if mine != ref:
            problems["g1_candidates_test_t3_150"] = ["與 runs/t1_test 的匯出不同（逐位元比對）"]
    except BaseException as e:
        close_run(run, "crashed", reason=f"{type(e).__name__}: {e}"[:500])
        raise
    if problems:
        close_run(run, "crashed", reason="與 t1_test 不一致", problems=problems)
        print(json.dumps({"status": "FAILED", "problems": problems}, ensure_ascii=False, indent=1))
        return 1
    summary = {}
    for name, fname in EXPORTS.items():
        qs, crc = keep[name]
        rows = cand_rows(cases, qs, crc, rest)
        (run / fname).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        sizes = [len(r["candidates"]) for r in rows]
        summary[fname] = {"n": len(rows), "avg_size": round(sum(sizes) / len(sizes), 3), "max_size": max(sizes),
                          "n_empty": sum(1 for x in sizes if x == 0)}
    check = {"methods_compared": names, "kinds": ["topk", "crc"], "n_cases": len(cases), "per_case_sets_identical": True,
             "g1_candidates_test_t3_150_identical": True}
    close_run(run, "done", purpose="export_only", assertion=check, exports=summary, seconds=round(time.time() - t0, 1),
              note="只匯出候選；沒有寫任何新的指標表（74 §2.3(b)）")
    print(json.dumps({"status": "OK", "assertion": check, "exports": summary}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

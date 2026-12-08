"""T1 final 推論（4-4；test 管線的後半）：所有 configs/final/t1_*.yaml → 分數 → top-k／CRC 集合 → metrics.json；
並匯出本方法（t1_box_phi）的 CRC 集合給 G1（test 時為 test_t3_150 的案件）。

- split 為 test 開頭：common.guard_split（TEST_LOCK.json＋configs/final/eval.yaml 雜湊、不得 --limit）＋open_run（完成後不可重跑）。
- 每個 final 設定檢查：data-v1、kg-v1、句向量、retrieval.yaml、checkpoint 的 SHA256 與設定中記錄的一致，否則停止。
- baselines：在同一組 RRF 前 K 候選上用各自的原始分數（同分以 RRF 名次決勝）；學習方法：載入 checkpoint，φ 由 retrieve.Scorer 重算
  （並核對前 K 名與候選檔一致）。
- 集合：top-k（k＝final 設定的 topk.k）；CRC：q＝σ(a·s+b)（final 的 Platt），S＝{q ≥ 1−λ̂}。
- metrics.json：每個方法的 top-k／CRC 指標（ex-F1、macro-F1、tail-F1、平均集合大小、FNR）、source×period 2×2、
  gold_specific_consistent 敏感度；per_case_<方法>.jsonl：逐案 F1、FNR、|S|、tail 的 TP／FP／FN（bootstrap 用）。
只輸出條文 ID 與統計（不含原文）。

用法：python scripts/infer_t1.py --split <split> --run-id <id> --emb-dir runs/<id>/emb --cand-dir runs/<id>/cand
"""
from __future__ import annotations
import argparse, collections, hashlib, json, sys, time
from pathlib import Path

import torch
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from kggse.metrics import prf, tail_labels  # noqa: E402
from kggse.retrieval import concept_freq  # noqa: E402
from kggse.stages.common import close_run, guard_split, is_test_split, load_config, open_run, require_test_lock  # noqa: E402
from kggse.t1 import platt_q, set_metrics, topk_set  # noqa: E402

V1 = ROOT / "data" / "processed" / "v1"
FINAL = ROOT / "configs" / "final"
EVAL_CFG = FINAL / "eval.yaml"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def check_hashes(cfg: dict) -> None:
    d = cfg["data"]
    pairs = [(ROOT / "data/processed/v1/SHA256SUMS", d["v1_SHA256SUMS_sha256"]),
             (ROOT / "data/interim/frozen_aux/kg-v1.SHA256SUMS", d["kg_v1_manifest_sha256"]),
             (ROOT / "data/interim/emb/docs_ctx.npy", d["doc_embeddings"]["docs_ctx.npy"]),
             (ROOT / "data/interim/emb/nodes_ctx.npy", d["doc_embeddings"]["nodes_ctx.npy"]),
             (ROOT / cfg["retrieval"]["config"], cfg["retrieval"]["config_sha256"])]
    if cfg.get("checkpoint"):
        pairs.append((ROOT / cfg["checkpoint"], cfg["checkpoint_sha256"]))
        pairs.append((ROOT / cfg["train_config"], cfg["train_config_sha256"]))
    for p, h in pairs:
        if sha(p) != h:
            raise SystemExit(f"{cfg['run_id']}：{p.relative_to(ROOT)} 的 SHA256 與 final 設定不符")


def per_case_rows(cases, sets, tail):
    rows = []
    for c, s in zip(cases, sets):
        g = set(c["gold_specific"])
        pt, gt = s & tail, g & tail
        rows.append({"case_id": c["case_id"], "source": c["source"], "period": c["period"], "pred": sorted(s),
                     "f1": prf(s, g)[2], "fnr": (len(g - s) / len(g)) if g else 0.0, "size": len(s),
                     "tail_tp": len(pt & gt), "tail_fp": len(pt - gt), "tail_fn": len(gt - pt),
                     "f1_consistent": prf(s, set(c.get("gold_specific_consistent") or []))[2]
                     if c.get("gold_specific_consistent") else None})
    return rows


def metric_block(cases, sets, tail):
    golds = [set(c["gold_specific"]) for c in cases]
    m = set_metrics(sets, golds, tail)
    strata = {}
    for src in ("osha", "taichung"):
        for per in ("le2018", "ge2019"):
            idx = [i for i, c in enumerate(cases) if c["source"] == src and c["period"] == per]
            if idx:
                mm = set_metrics([sets[i] for i in idx], [golds[i] for i in idx], tail)
                strata[f"{src}×{per}"] = {"n": len(idx), **mm}
    cons = [(sets[i], set(c["gold_specific_consistent"])) for i, c in enumerate(cases) if c.get("gold_specific_consistent")]
    sens = set_metrics([a for a, _ in cons], [b for _, b in cons], tail) if cons else None
    return {**m, "strata": strata, "sensitivity_consistent": {"n": len(cons), **(sens or {})}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True)
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--emb-dir", required=True)
    ap.add_argument("--cand-dir", required=True)
    ap.add_argument("--export-subset", default=None, help="G1 候選要匯出的案件子集（test 預設 test_t3_150；其他 split 預設全部）")
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    args = ap.parse_args()
    run_id = args.run_id or f"t1_final_{args.split}"
    guard_split(args.split, run_id=run_id)                      # TEST_LOCK、唯一 run_id、輸入清單、已 begin
    t0 = time.time()
    ecfg = yaml.safe_load(EVAL_CFG.read_text(encoding="utf-8"))
    names = ecfg["t1"]["methods_primary"] + ecfg["t1"]["methods_exploratory"]
    for name in names:                                          # 4-4 審查第 2 點：每個 final 設定都比對 TEST_LOCK 的雜湊
        require_test_lock(load_config(str(FINAL / f"{name}.yaml")), args.split, None)
    cases = load_jsonl(V1 / f"{args.split}.jsonl")
    meta_cfg = {"run_id": run_id, "task": "T1", "stage": "t1", "split": args.split, "methods": names,
                "_path": str(EVAL_CFG.relative_to(ROOT)), "_sha256": sha(EVAL_CFG)}
    run = open_run(meta_cfg, args.split, n_cases=len(cases))
    emb_dir, cand_dir = Path(args.emb_dir), Path(args.cand_dir)

    from train_t1 import Data, T1Model, score_split
    from build_candidates_universe import load_universe
    concepts = load_universe().idx.concepts

    def concept_of(a):
        vid, k = a.rsplit("/", 1)
        return concepts.get(vid, {}).get(k)
    train = load_jsonl(V1 / "train.jsonl")
    tail, tinfo = tail_labels(concept_freq(train), [a for c in cases for a in c["gold_specific"]],
                              {a: concept_of(a) for c in cases for a in c["gold_specific"]})
    cand_rows = {r["case_id"]: r for r in load_jsonl(cand_dir / f"candidates_{args.split}.jsonl")}

    data = None
    results, timing = {}, {}
    box_q = None
    for name in names:
        t1 = time.time()
        cfg = yaml.safe_load((FINAL / f"{name}.yaml").read_text(encoding="utf-8"))
        check_hashes(cfg)
        K = cfg["retrieval"]["K"]
        if "score" in cfg:
            key = cfg["score"]["field"]
            scores = {cid: {d["id"]: d[key] - d["rank_rrf"] * 1e-9 for d in r["detail"][:K]} for cid, r in cand_rows.items()}
        else:
            if data is None:
                data = Data(cfg["model"].get("depth", 1), K=K, phi=True, splits=(args.split,), cand_dir=cand_dir, emb_dir=emb_dir,
                            run_id=run_id)
                tables = (data.h_rows.to(args.device), data.means.to(args.device), data.has.to(args.device))
            model = T1Model({"model": cfg["model"]}, data).to(args.device)
            model.load_state_dict(torch.load(ROOT / cfg["checkpoint"], map_location=args.device, weights_only=True))
            scores = score_split(model, data, args.split, tables, args.device)
        sc = [scores[c["case_id"]] for c in cases]
        k = cfg["topk"]["k"]
        a, b = cfg["platt"]["a"], cfg["platt"]["b"]
        thr = 1.0 - cfg["crc"]["lambda_hat"]
        qs = [platt_q(s, a, b) for s in sc]
        topk_sets = [topk_set(s, k) for s in sc]
        crc_sets = [{x for x, v in q.items() if v >= thr} for q in qs]
        if name == ecfg["t1"]["crc"]["g1_candidates"]:
            box_q = (qs, crc_sets)
        results[name] = {"method": cfg["method"], "role": cfg["role"], "k": k, "lambda_hat": cfg["crc"]["lambda_hat"],
                         "topk": metric_block(cases, topk_sets, tail), "crc": metric_block(cases, crc_sets, tail)}
        for st, sets in (("topk", topk_sets), ("crc", crc_sets)):
            (run / f"per_case_{name}_{st}.jsonl").write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in per_case_rows(cases, sets, tail)), encoding="utf-8")
        timing[name] = round(time.time() - t1, 1)

    # G1 候選匯出（本方法的 CRC 集合，附 q）
    subset = args.export_subset or ("test_t3_150" if is_test_split(args.split) else args.split)
    keep = {c["case_id"] for c in load_jsonl(V1 / f"{subset}.jsonl")} if subset != args.split else {c["case_id"] for c in cases}
    qs, sets = box_q
    rows = [{"case_id": c["case_id"], "event_date": c["event_date"],
             "candidates": [{"id": x, "q": round(q[x], 6)} for x in sorted(s, key=lambda x: -q[x])]}
            for c, q, s in zip(cases, qs, sets) if c["case_id"] in keep]
    order = {c["case_id"]: i for i, c in enumerate(load_jsonl(V1 / f"{subset}.jsonl"))} if subset != args.split else None
    if order:
        rows.sort(key=lambda r: order[r["case_id"]])
    (run / f"g1_candidates_{subset}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    sizes = [len(r["candidates"]) for r in rows]
    out = {"split": args.split, "n_cases": len(cases), "tail_info": tinfo,
           "periods": dict(collections.Counter(c["period"] for c in cases)),
           "sources": dict(collections.Counter(c["source"] for c in cases)),
           "results": results, "g1_export": {"subset": subset, "n": len(rows), "avg_size": sum(sizes) / max(1, len(sizes)),
                                             "max_size": max(sizes) if sizes else 0},
           "seconds_per_method": timing, "seconds_total": round(time.time() - t0, 1)}
    (run / "metrics.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    close_run(run, "done", seconds=out["seconds_total"])
    print(json.dumps({n: {"ex_f1_topk": round(r["topk"]["ex_f1"], 4), "tail_f1_topk": round(r["topk"]["tail_f1"], 4),
                          "crc_size": round(r["crc"]["avg_size"], 2), "crc_fnr": round(r["crc"]["fnr"], 4)}
                      for n, r in results.items()}, ensure_ascii=False, indent=1))
    print(json.dumps({"g1_export": out["g1_export"], "seconds_total": out["seconds_total"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

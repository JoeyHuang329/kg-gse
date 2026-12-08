"""T1 召回 CLI（4-2a）：B0、B1（BM25 字元二元組）、代碼共現（α=5）、B2（句向量餘弦）、RRF（k=60）。

每案只在候選全集 U(事故日) 內排序。RRF 融合 B1＋B2＋共現（B2 沒有句向量檔時跳過並提示）；B0 只作為 baseline 另外排序。
輸出：
- data/interim/cand/candidates_<split>.jsonl：每案 {case_id, combo_id, n_universe, methods, ranked: [前 100 的 ID],
  detail: [{id, rrf, rank_rrf, <方法>_score, <方法>_rank …}]}
- data/interim/cand/recall_<split>.json：各方法的 Recall@{20,50,100}（案件平均）
test 開頭的 split：TEST_LOCK.json 存在前一律拒絕（CC-1）。

用法：python scripts/retrieve.py --split val_tune [--no-dense] [--top 100]
"""
from __future__ import annotations
import argparse, json, statistics as st, sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.retrieval import BM25, Cooccurrence, concept_freq, rank, recall_at, rrf  # noqa: E402
from kggse.stages.common import is_test_split  # noqa: E402
from kggse.textnorm import norm_text  # noqa: E402

V1 = ROOT / "data" / "processed" / "v1"
EMB = ROOT / "data" / "interim" / "emb"
CAND = ROOT / "data" / "interim" / "cand"
KS = (20, 50, 100)


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def load_dense(split: str):
    files = [EMB / "docs_ctx.npy", EMB / "docs_ctx_ids.json", EMB / f"cases_{split}.npy", EMB / f"cases_{split}_ids.json"]
    if not all(f.exists() for f in files):
        print(f"⚠ 沒有句向量檔（{[f.name for f in files if not f.exists()]}）→ 跳過 B2；先跑 scripts/embed.py")
        return None
    D, dids = np.load(files[0]), json.loads(files[1].read_text(encoding="utf-8"))
    Q, qids = np.load(files[2]), json.loads(files[3].read_text(encoding="utf-8"))
    return D, {d: i for i, d in enumerate(dids)}, Q, {q: i for i, q in enumerate(qids)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True)
    ap.add_argument("--top", type=int, default=100)
    ap.add_argument("--rrf-k", type=int, default=60)
    ap.add_argument("--alpha", type=float, default=5.0)
    ap.add_argument("--no-dense", action="store_true")
    args = ap.parse_args()
    if is_test_split(args.split) and not (ROOT / "results" / "TEST_LOCK.json").exists():
        raise SystemExit(f"拒絕 {args.split}：test 尚未鎖定（CC-1）")
    sys.path.insert(0, str(ROOT / "scripts"))
    from build_candidates_universe import load_universe
    u = load_universe()
    train = load_jsonl(V1 / "train.jsonl")
    cases = load_jsonl(V1 / f"{args.split}.jsonl")
    concepts = u.idx.concepts

    def concept_of(aid: str):
        vid, k = aid.rsplit("/", 1)
        return concepts.get(vid, {}).get(k)

    doc_ids = json.loads((CAND / "doc_ids.json").read_text(encoding="utf-8"))["articles"]
    nt = {r["node_id"]: r["text"] for r in load_jsonl(EMB / "node_texts.jsonl")}
    bm = BM25(doc_ids, [nt[d] for d in doc_ids])
    freq = concept_freq(train)
    co = Cooccurrence(train, alpha=args.alpha)
    dense = None if args.no_dense else load_dense(args.split)
    methods = ["B0", "B1", "cooc"] + (["B2"] if dense else [])
    fused = ["B1", "cooc"] + (["B2"] if dense else [])
    rec = {m: {k: [] for k in KS} for m in methods + ["RRF"]}
    out = []
    for c in cases:
        U = list(u.at(c["event_date"]))
        pos = np.array([bm.pos[a] for a in U])
        sc = {"B1": bm.scores(norm_text(c["X_main"]))[pos].tolist(),
              "B0": [freq.get(concept_of(a), 0) for a in U],
              "cooc": [co.score(concept_of(a), c.get("accident_code"), c.get("agent_code")) for a in U]}
        if dense:
            D, dpos, Q, qpos = dense
            q = Q[qpos[c["case_id"]]]
            sc["B2"] = (D[[dpos[a] for a in U]] @ q).tolist()
        rk = {m: rank(U, sc[m]) for m in methods}
        fr = rrf({m: rk[m] for m in fused}, k=args.rrf_k)
        order = sorted(U, key=lambda a: (-fr[a], a))
        rk["RRF"] = {a: i + 1 for i, a in enumerate(order)}
        for m in methods + ["RRF"]:
            ranked = order if m == "RRF" else sorted(U, key=lambda a: rk[m][a])
            for k in KS:
                rec[m][k].append(recall_at(ranked, c["gold_specific"], k))
        si = {m: dict(zip(U, sc[m])) for m in methods}
        top = order[:args.top]
        out.append({"case_id": c["case_id"], "combo_id": u.combo_id(c["event_date"]), "n_universe": len(U),
                    "methods": fused, "ranked": top,
                    "detail": [{"id": a, "rrf": round(fr[a], 6), "rank_rrf": rk["RRF"][a],
                                **{f"{m}_score": round(float(si[m][a]), 6) for m in methods},
                                **{f"{m}_rank": rk[m][a] for m in methods}} for a in top]})
    CAND.mkdir(parents=True, exist_ok=True)
    (CAND / f"candidates_{args.split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out),
                                                         encoding="utf-8")
    table = {m: {f"R@{k}": round(st.mean(v), 4) for k, v in rec[m].items()} for m in methods + ["RRF"]}
    summary = {"split": args.split, "n_cases": len(cases), "fused": fused, "rrf_k": args.rrf_k, "alpha": args.alpha,
               "recall": table}
    (CAND / f"recall_{args.split}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

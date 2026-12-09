"""T1 召回 CLI（4-2a）：B0、B1（BM25 字元二元組）、代碼共現（α=5）、B2（句向量餘弦）、RRF（k=60）。

每案只在候選全集 U(事故日) 內排序。RRF 融合 B1＋B2＋共現（B2 沒有句向量檔時跳過並提示）；B0 只作為 baseline 另外排序。
輸出：
- data/interim/cand/candidates_<split>.jsonl：每案 {case_id, combo_id, n_universe, methods, ranked: [前 100 的 ID],
  detail: [{id, rrf, rank_rrf, <方法>_score, <方法>_rank …}]}
- data/interim/cand/recall_<split>.json：各方法的 Recall@{20,30,50,100}（案件平均），分層：全部／頭部／尾部
  （tail_labels：train concept 頻率後 50%）× 分母（全集內 gold／全部 gold）；另依 source 分列。
- --doc-text plain：B2 改用 docs_plain（V-11 消融），輸出檔名加 _plain，只算召回、不當定稿候選。
--split train：B0 頻率與共現改用 5 折交叉（CC-25；依 dup_group 分折，seed 20261127）：每折只用其餘四折的 train 統計，
  避免 train 自己的 gold 進入自己的特徵（標籤洩漏）。val_tune／calib 照舊用全部 train。
test 開頭的 split：TEST_LOCK.json 存在前一律拒絕（CC-1）。

用法：python scripts/retrieve.py --split val_tune [--no-dense] [--top 100]
"""
from __future__ import annotations
import argparse, collections, json, sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.metrics import tail_labels  # noqa: E402
from kggse.retrieval import BM25, Cooccurrence, concept_freq, group_folds, rank, rrf, stratified_recall  # noqa: E402
from kggse.stages.common import guard_split, is_test_split  # noqa: E402
from kggse.textnorm import norm_text  # noqa: E402

V1 = ROOT / "data" / "processed" / "v1"
EMB = ROOT / "data" / "interim" / "emb"
CAND = ROOT / "data" / "interim" / "cand"
KS = (20, 30, 50, 100)


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def load_dense(split: str, docs: str = "docs_ctx", case_dir: Path | None = None):
    cd = case_dir or EMB
    files = [EMB / f"{docs}.npy", EMB / f"{docs}_ids.json", cd / f"cases_{split}.npy", cd / f"cases_{split}_ids.json"]
    if not all(f.exists() for f in files):
        print(f"⚠ 沒有句向量檔（{[f.name for f in files if not f.exists()]}）→ 跳過 B2；先跑 scripts/embed.py")
        return None
    D, dids = np.load(files[0]), json.loads(files[1].read_text(encoding="utf-8"))
    Q, qids = np.load(files[2]), json.loads(files[3].read_text(encoding="utf-8"))
    return D, {d: i for i, d in enumerate(dids)}, Q, {q: i for i, q in enumerate(qids)}


class Scorer:
    """逐案計分（retrieve.py 與 train_t1 的召回特徵 φ 共用；CC-26）。
    score_case(c) → (U, {方法: 分數清單}, {方法: {條文: 名次}}, {條文: RRF 分數}, RRF 排序)。
    split="train" 時 B0／共現用 5 折（CC-25）。"""

    def __init__(self, split: str, rrf_k: int = 60, alpha: float = 5.0, folds: int = 5, fold_seed: int = 20261127,
                 dense: bool = True, doc_text: str = "ctx", cases: list[dict] | None = None, emb_dir: Path | None = None,
                 run_id: str | None = None, train_cases: list[dict] | None = None, cv: bool | None = None):
        """train_cases／cv（第二階段滾動驗證；74 §2.9）：B0 頻率與共現改用 train_cases 統計；cv＝True 時對 cases 做 5 折交叉
        （CC-25 的做法，用於 fold 自己的訓練部分）。兩者預設 None＝原本行為（v1 train；split＝"train" 才分折）。"""
        guard_split(split, run_id=run_id)                                              # CC-1：test 需 TEST_LOCK＋eval.yaml
        sys.path.insert(0, str(ROOT / "scripts"))
        from build_candidates_universe import load_universe
        self.u = load_universe()
        self.split, self.rrf_k = split, rrf_k
        train = train_cases if train_cases is not None else load_jsonl(V1 / "train.jsonl")
        self.cases = cases if cases is not None else load_jsonl(V1 / f"{split}.jsonl")
        concepts = self.u.idx.concepts

        def concept_of(aid: str):
            vid, k = aid.rsplit("/", 1)
            return concepts.get(vid, {}).get(k)
        self.concept_of = concept_of
        doc_ids = json.loads((CAND / "doc_ids.json").read_text(encoding="utf-8"))["articles"]
        nt = {r["node_id"]: r["text"] for r in load_jsonl(EMB / "node_texts.jsonl")}
        self.bm = BM25(doc_ids, [nt[d] for d in doc_ids])
        self.freq = concept_freq(train)
        self.co = Cooccurrence(train, alpha=alpha)
        self.fold_stats = None
        self.fold = None
        if (cv if cv is not None else split == "train") and folds > 1:  # CC-25
            self.fold = group_folds(train, folds, fold_seed)
            self.fold_stats = {}
            for f in range(folds):
                rest = [x for x in train if self.fold[x["case_id"]] != f]
                self.fold_stats[f] = (concept_freq(rest), Cooccurrence(rest, alpha=alpha))
        self.dense = load_dense(split, "docs_ctx" if doc_text == "ctx" else "docs_plain", emb_dir) if dense else None
        self.methods = ["B0", "B1", "cooc"] + (["B2"] if self.dense else [])
        self.fused = ["B1", "cooc"] + (["B2"] if self.dense else [])

    def score_case(self, c: dict):
        U = list(self.u.at(c["event_date"]))
        pos = np.array([self.bm.pos[a] for a in U])
        fq, cc = self.fold_stats[self.fold[c["case_id"]]] if self.fold_stats else (self.freq, self.co)
        co = self.concept_of
        sc = {"B1": self.bm.scores(norm_text(c["X_main"]))[pos].tolist(),
              "B0": [fq.get(co(a), 0) for a in U],
              "cooc": [cc.score(co(a), c.get("accident_code"), c.get("agent_code")) for a in U]}
        if self.dense:
            D, dpos, Q, qpos = self.dense
            q = Q[qpos[c["case_id"]]]
            sc["B2"] = (D[[dpos[a] for a in U]] @ q).tolist()
        rk = {m: rank(U, sc[m]) for m in self.methods}
        fr = rrf({m: rk[m] for m in self.fused}, k=self.rrf_k)
        order = sorted(U, key=lambda a: (-fr[a], a))
        rk["RRF"] = {a: i + 1 for i, a in enumerate(order)}
        return U, sc, rk, fr, order


PHI_NAMES = ("z_B1", "z_B2", "z_cooc", "rr_B1", "rr_B2", "rr_cooc", "rr_RRF")


def phi_features(U, sc, rk, rrf_k: int = 60) -> dict[str, list[float]]:
    """CC-26 召回特徵 φ(x,p)：B1、B2、共現分數在該案全集內 z 標準化，加上 B1、B2、共現、RRF 的 1/(rrf_k+名次)。"""
    z = {}
    for m in ("B1", "B2", "cooc"):
        v = np.asarray(sc[m], float)
        z[m] = (v - v.mean()) / (v.std() or 1.0)
    return {a: [float(z["B1"][i]), float(z["B2"][i]), float(z["cooc"][i]),
                1 / (rrf_k + rk["B1"][a]), 1 / (rrf_k + rk["B2"][a]), 1 / (rrf_k + rk["cooc"][a]), 1 / (rrf_k + rk["RRF"][a])]
            for i, a in enumerate(U)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True)
    ap.add_argument("--top", type=int, default=100)
    ap.add_argument("--rrf-k", type=int, default=60)
    ap.add_argument("--alpha", type=float, default=5.0)
    ap.add_argument("--no-dense", action="store_true")
    ap.add_argument("--folds", type=int, default=5, help="train 的 B0／共現交叉折數（CC-25；1＝不分折）")
    ap.add_argument("--fold-seed", type=int, default=20261127)
    ap.add_argument("--doc-text", choices=("ctx", "plain"), default="ctx")
    ap.add_argument("--emb-dir", default=None, help="案件句向量目錄（管線預演／test 用；預設 data/interim/emb）")
    ap.add_argument("--out-dir", default=None, help="輸出目錄（預設 data/interim/cand）")
    ap.add_argument("--run-id", default=None, help="test 時必填（TEST_LOCK 的 run_id）")
    args = ap.parse_args()
    guard_split(args.split, run_id=args.run_id)
    out_dir = Path(args.out_dir) if args.out_dir else CAND
    sc_ = Scorer(args.split, rrf_k=args.rrf_k, alpha=args.alpha, folds=args.folds, fold_seed=args.fold_seed,
                 dense=not args.no_dense, doc_text=args.doc_text, emb_dir=Path(args.emb_dir) if args.emb_dir else None, run_id=args.run_id)
    u, cases, freq, concept_of = sc_.u, sc_.cases, sc_.freq, sc_.concept_of
    dense = sc_.dense
    suffix = "" if args.doc_text == "ctx" else "_plain"
    if suffix and not dense:
        raise SystemExit("--doc-text plain 需要 docs_plain.npy 與案件句向量")
    methods, fused = sc_.methods, sc_.fused
    fold_stats = sc_.fold_stats
    rankings = {m: {} for m in methods + ["RRF"]}
    universe_of = {}
    out = []
    for c in cases:
        U, sc, rk, fr, order = sc_.score_case(c)
        for m in methods + ["RRF"]:
            rankings[m][c["case_id"]] = (order if m == "RRF" else sorted(U, key=lambda a: rk[m][a]))[:max(KS)]
        universe_of[c["case_id"]] = set(U)
        si = {m: dict(zip(U, sc[m])) for m in methods}
        top = order[:args.top]
        out.append({"case_id": c["case_id"], "combo_id": u.combo_id(c["event_date"]), "n_universe": len(U),
                    "methods": fused, "ranked": top,
                    "detail": [{"id": a, "rrf": round(fr[a], 6), "rank_rrf": rk["RRF"][a],
                                **{f"{m}_score": round(float(si[m][a]), 6) for m in methods},
                                **{f"{m}_rank": rk[m][a] for m in methods}} for a in top]})
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"candidates_{args.split}{suffix}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out),
                                                         encoding="utf-8")
    golds_all = {c["case_id"]: set(c["gold_specific"]) for c in cases}
    golds_in = {cid: g & universe_of[cid] for cid, g in golds_all.items()}
    tail, tinfo = tail_labels(freq, [a for g in golds_all.values() for a in g], {a: concept_of(a) for g in golds_all.values() for a in g})
    strata = {"all": None, "head": lambda a: a not in tail, "tail": lambda a: a in tail}
    table = {st_name: {den: stratified_recall(rankings, golds, KS, keep)
                       for den, golds in (("in_universe", golds_in), ("all_gold", golds_all))}
             for st_name, keep in strata.items()}
    by_source = {}
    for src in sorted({c["source"] for c in cases}):
        ids = [c["case_id"] for c in cases if c["source"] == src]
        by_source[src] = stratified_recall(rankings, golds_all, KS, None, ids)
    summary = {"split": args.split, "doc_text": args.doc_text, "n_cases": len(cases), "fused": fused, "rrf_k": args.rrf_k,
               "alpha": args.alpha, "folds": args.folds if fold_stats else 1, "tail_info": tinfo,
               "periods": dict(collections.Counter(c["period"] for c in cases)),
               "sources": dict(collections.Counter(c["source"] for c in cases)),
               "recall": table, "recall_by_source": by_source}
    (out_dir / f"recall_{args.split}{suffix}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

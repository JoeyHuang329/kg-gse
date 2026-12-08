"""T1 訓練（4-3；62 §4；04 MVS v2）：BOX（盒子＋關係聚合＋L_sub）、A1（點向量＋同聚合＋鄰近損失）、A15（盒子、無聚合）。

輸入：
- 案件：data/interim/emb/cases_<split>.npy（train／val_tune／calib；test 開頭一律拒絕，CC-1）。
- 條文特徵：data/interim/emb/nodes_ctx.npy（全部 37,876 節點）→ RelMeanAgg（1 層；has_part_depth 由設定決定），
  只取句向量文件端的列（docs_ctx_ids：候選條文＋包含對節點）。A15 不經聚合。
  節點特徵固定，所以每個關係的鄰居平均事先算好（graph_agg.neighbor_means；與 RelMeanAgg.forward 數學上相同）。
- 候選：data/interim/cand/candidates_<split>.jsonl 前 K=50（CC-20）；train 若 gold 不在前 50 內，強制加入。
- 負例：前 50 的非 gold＋同章節兄弟，每個正例 8 個（每個 epoch 重抽）。
- 損失：L_app ＋ λ1·L_sub（hier_pairs：bracket＋structural；A1 用鄰近損失）＋ λ2·L_vol（只有 box）。
- 優化：AdamW lr 1e-3，最多 40 epoch；每個 epoch 算 val_tune 的 example-F1（top-k，k∈1..10 取最佳）做 early stop（patience 5）。

輸出 runs/<run_id>/：meta.json、history.json（訓練曲線）、ckpt.pt（每 epoch，可續跑）、best.pt、
scores_val_tune.jsonl／scores_calib.jsonl（每案前 K 候選的模型分數＝log 適用機率）、hier_prob.json（box：包含對的平均包含機率）。

用法：python scripts/train_t1.py --config configs/t1/box_d64_T0.1_dep1.yaml [--device cuda]
"""
from __future__ import annotations
import argparse, hashlib, json, random, sys, time
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.geo import (BoxApplicability, PointApplicability, applicability_loss, hierarchy_loss,  # noqa: E402
                       hierarchy_loss_point, volume_loss)
from kggse.graph_agg import DEFAULT_RELATIONS, RelMeanAgg, build_adjacency, forward_precomputed, neighbor_means  # noqa: E402
from kggse.stages.common import close_run, is_test_split, open_run  # noqa: E402
from kggse.t1 import choose_k, negative_pool, sample_negatives, sibling_index  # noqa: E402

V1 = ROOT / "data" / "processed" / "v1"
EMB = ROOT / "data" / "interim" / "emb"
CAND = ROOT / "data" / "interim" / "cand"
KG = ROOT / "data" / "interim" / "kg"
HIER = ROOT / "data" / "interim" / "hier" / "hier_pairs.jsonl"
SPLITS = ("train", "val_tune", "calib")


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def load_config(path: str) -> dict:
    import yaml
    raw = Path(path).read_bytes()
    cfg = yaml.safe_load(raw.decode("utf-8"))
    cfg["_path"] = str(Path(path).resolve().relative_to(ROOT)) if Path(path).resolve().is_relative_to(ROOT) else str(path)
    cfg["_sha256"] = hashlib.sha256(raw).hexdigest()
    return cfg


class Data:
    """條文表（文件端的列）、鄰居平均、案件向量、候選、包含對。"""

    def __init__(self, depth, K: int = 50):
        for s in SPLITS:
            if is_test_split(s):
                raise SystemExit("CC-1")
        node_ids = json.loads((EMB / "node_ids.json").read_text(encoding="utf-8"))
        H = torch.from_numpy(np.load(EMB / "nodes_ctx.npy"))
        nidx = {n: i for i, n in enumerate(node_ids)}
        self.rows = json.loads((EMB / "docs_ctx_ids.json").read_text(encoding="utf-8"))
        self.row = {a: i for i, a in enumerate(self.rows)}
        rows_t = torch.tensor([nidx[a] for a in self.rows])
        self.h_rows = H[rows_t]
        edges = [e for e in load_jsonl(KG / "legal_edges.jsonl") if e["rel"] in DEFAULT_RELATIONS]
        adj = build_adjacency(edges, nidx, DEFAULT_RELATIONS, has_part_depth=depth)
        self.relations = sorted(adj)
        self.means, self.has = neighbor_means(H, adj, self.relations, rows_t)
        self.rel_stats = {r: {"n_rows_with_nbrs": int(self.has[i].sum()),
                              "mean_nbrs_all_nodes": round(float(adj[r]._nnz() / max(1, len(set(adj[r].indices()[0].tolist())))), 2)}
                          for i, r in enumerate(self.relations)}
        self.K = K
        self.cases = {s: load_jsonl(V1 / f"{s}.jsonl") for s in SPLITS}
        self.cand = {s: {r["case_id"]: r["ranked"][:K] for r in load_jsonl(CAND / f"candidates_{s}.jsonl")} for s in SPLITS}
        self.case_vec = {}
        for s in SPLITS:
            ids = json.loads((EMB / f"cases_{s}_ids.json").read_text(encoding="utf-8"))
            M = np.load(EMB / f"cases_{s}.npy")
            self.case_vec[s] = {c: torch.from_numpy(M[i]) for i, c in enumerate(ids)}
        arts = [n for n in load_jsonl(KG / "legal_nodes.jsonl") if n.get("type") == "Article"]
        self.siblings = sibling_index(arts)
        sys.path.insert(0, str(ROOT / "scripts"))
        from build_candidates_universe import load_universe
        self.u = load_universe()
        # 包含對：bracket（concept 的各版本條文 ⊑ basis 節點）＋ structural（款 ⊑ a6/p1）
        by_concept = defaultdict(list)
        for vid, m in self.u.idx.concepts.items():
            for k, c in m.items():
                a = f"{vid}/{k}"
                if a in self.row:
                    by_concept[c].append(a)
        self.pairs = {"bracket": [], "structural": []}
        for p in load_jsonl(HIER):
            gen = p["basis_node"]
            specs = [p["specific_node"]] if p.get("specific_node") else by_concept.get(p["specific_concept"], [])
            for s in specs:
                if s in self.row and gen in self.row:
                    self.pairs[p["kind"]].append((self.row[s], self.row[gen]))


class T1Model(torch.nn.Module):
    def __init__(self, cfg: dict, data: Data):
        super().__init__()
        m = cfg["model"]
        self.method = m["type"]                                   # box | point | box_noagg
        d_in = data.h_rows.shape[1]
        self.agg = None if self.method == "box_noagg" else RelMeanAgg(d_in, m.get("d_agg", 256), data.relations)
        d_prov = d_in + (m.get("d_agg", 256) if self.agg else 0)
        if self.method == "point":
            self.geo = PointApplicability(d_prov, d_in, d_emb=m["d"], temp=m["temp"])
        else:
            self.geo = BoxApplicability(d_prov, d_in, d_box=m["d"], temp=m["temp"], gumbel_beta=m.get("gumbel_beta", 0.1))

    def table(self, h_rows, means, has):
        return h_rows if self.agg is None else forward_precomputed(self.agg, h_rows, means, has)


def batches(items, n, rng):
    items = list(items)
    rng.shuffle(items)
    for i in range(0, len(items), n):
        yield items[i:i + n]


def pad(idx_lists, lab_lists, device):
    L = max(len(x) for x in idx_lists)
    idx = torch.zeros(len(idx_lists), L, dtype=torch.long)
    y = torch.zeros(len(idx_lists), L)
    mask = torch.zeros(len(idx_lists), L)
    for i, (a, b) in enumerate(zip(idx_lists, lab_lists)):
        idx[i, :len(a)] = torch.tensor(a); y[i, :len(b)] = torch.tensor(b, dtype=torch.float); mask[i, :len(a)] = 1
    return idx.to(device), y.to(device), mask.to(device)


@torch.no_grad()
def score_split(model, data, split, tables, device) -> dict[str, dict[str, float]]:
    model.eval()
    F_ = model.table(*tables)
    out = {}
    cs = data.cases[split]
    for i in range(0, len(cs), 64):
        chunk = cs[i:i + 64]
        idx, _, mask = pad([[data.row[a] for a in data.cand[split][c["case_id"]]] for c in chunk],
                           [[0] * len(data.cand[split][c["case_id"]]) for c in chunk], device)
        z = torch.stack([data.case_vec[split][c["case_id"]] for c in chunk]).to(device)
        lp = model.geo.log_contain(z, F_[idx]).cpu().numpy()
        for j, c in enumerate(chunk):
            cand = data.cand[split][c["case_id"]]
            out[c["case_id"]] = {a: float(lp[j, t]) for t, a in enumerate(cand)}
    return out


def evaluate_topk(scores: dict, cases: list[dict]) -> tuple[int, float, dict]:
    sc = [scores[c["case_id"]] for c in cases]
    gd = [set(c["gold_specific"]) for c in cases]
    k, f = choose_k(sc, gd)
    return k, f[k], f


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    args = ap.parse_args()
    cfg = load_config(args.config)
    if is_test_split(cfg.get("split", "val_tune")):
        raise SystemExit("train_t1 只做 val（test 在 /lock-final t1 之後由 M6 的程式處理；CC-1）")
    run = open_run(cfg, "val_tune", n_cases=None)
    meta = json.loads((run / "meta.json").read_text(encoding="utf-8"))
    if (run / "best.pt").exists() and (run / "scores_calib.jsonl").exists() and meta.get("finished_at"):
        print(f"{cfg['run_id']} 已完成，跳過"); close_run(run, "done"); return 0
    t0 = time.time()
    tr = cfg["train"]
    seed = int(cfg.get("seed", 20261127))
    torch.manual_seed(seed); random.seed(seed); np.random.seed(seed)
    dev = args.device
    data = Data(cfg["model"].get("depth", 1), K=cfg["retrieval"]["K"])
    tables = (data.h_rows.to(dev), data.means.to(dev), data.has.to(dev))
    model = T1Model(cfg, data).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=tr["lr"], weight_decay=tr.get("wd", 1e-4))
    pairs = {k: (torch.tensor([s for s, _ in v], device=dev), torch.tensor([g for _, g in v], device=dev))
             for k, v in data.pairs.items() if v}
    lam_sub, lam_vol, kappa = cfg["loss"]["lambda_sub"], cfg["loss"]["lambda_vol"], cfg["loss"].get("kappa", 1.0)

    # train 的正例與負例池（固定），每個 epoch 重抽負例
    train_items = []
    forced = 0
    for c in data.cases["train"]:
        gold = {a for a in c["gold_specific"] if a in data.row}
        top = data.cand["train"][c["case_id"]]
        forced += len(gold - set(top))
        U = set(data.u.at(c["event_date"]))
        pool = [a for a in negative_pool(top, gold, data.siblings, U) if a in data.row]
        train_items.append((c["case_id"], sorted(gold), pool))

    ck = run / "ckpt.pt"
    state = {"epoch": 0, "best": -1.0, "best_epoch": 0, "bad": 0, "history": []}
    if ck.exists():
        saved = torch.load(ck, map_location=dev, weights_only=False)
        model.load_state_dict(saved["model"]); opt.load_state_dict(saved["opt"]); state = saved["state"]
        print(f"續跑：從 epoch {state['epoch']} 開始")
    rng = random.Random(seed + state["epoch"])
    while state["epoch"] < tr["epochs"] and state["bad"] < tr["patience"]:
        model.train()
        tot = {"app": 0.0, "sub": 0.0, "vol": 0.0}
        nb = 0
        for b in batches(train_items, tr["batch_cases"], rng):
            idx_l, lab_l = [], []
            for cid, gold, pool in b:
                neg = sample_negatives(pool, len(gold), tr["neg_per_pos"], rng)
                idx_l.append([data.row[a] for a in gold + neg]); lab_l.append([1] * len(gold) + [0] * len(neg))
            idx, y, mask = pad(idx_l, lab_l, dev)
            z = torch.stack([data.case_vec["train"][cid] for cid, _, _ in b]).to(dev)
            F_ = model.table(*tables)
            logp = model.geo.log_contain(z, F_[idx])
            l_app = applicability_loss(logp, y, mask, kappa)
            l_sub = torch.zeros((), device=dev)
            for s, g in pairs.values():
                l_sub = l_sub + (hierarchy_loss_point(model.geo, F_[g], F_[s]) if model.method == "point"
                                 else hierarchy_loss(model.geo, F_[g], F_[s]))
            l_vol = volume_loss(model.geo, F_[idx[mask.bool()].unique()]) if model.method != "point" else torch.zeros((), device=dev)
            loss = l_app + lam_sub * l_sub + lam_vol * l_vol
            opt.zero_grad(); loss.backward(); opt.step()
            tot["app"] += float(l_app); tot["sub"] += float(l_sub); tot["vol"] += float(l_vol); nb += 1
        sv = score_split(model, data, "val_tune", tables, dev)
        k, f, _ = evaluate_topk(sv, data.cases["val_tune"])
        state["epoch"] += 1
        state["history"].append({"epoch": state["epoch"], **{f"loss_{n}": round(v / nb, 5) for n, v in tot.items()},
                                 "val_ex_f1": round(f, 5), "val_k": k})
        print(json.dumps(state["history"][-1]), flush=True)
        if f > state["best"] + 1e-9:
            state.update(best=f, best_epoch=state["epoch"], bad=0)
            torch.save(model.state_dict(), run / "best.pt")
        else:
            state["bad"] += 1
        torch.save({"model": model.state_dict(), "opt": opt.state_dict(), "state": state}, ck)

    model.load_state_dict(torch.load(run / "best.pt", map_location=dev, weights_only=True))
    res = {}
    for s in ("val_tune", "calib"):
        sc = score_split(model, data, s, tables, dev)
        (run / f"scores_{s}.jsonl").write_text("".join(json.dumps({"case_id": c, "scores": v}, ensure_ascii=False) + "\n"
                                                       for c, v in sc.items()), encoding="utf-8")
        if s == "val_tune":
            k, f, fk = evaluate_topk(sc, data.cases[s])
            res = {"best_k": k, "val_ex_f1_topk": f, "val_ex_f1_by_k": fk}
    hier = {}
    if model.method != "point":
        model.eval()
        with torch.no_grad():
            F_ = model.table(*tables)
            for kind, (s, g) in pairs.items():
                hier[kind] = {"n_pairs": int(len(s)), "mean_prob": float(model.geo.log_cond_prob(F_[g], F_[s]).exp().mean())}
    (run / "hier_prob.json").write_text(json.dumps(hier, ensure_ascii=False, indent=1), encoding="utf-8")
    (run / "history.json").write_text(json.dumps(state["history"], ensure_ascii=False, indent=1), encoding="utf-8")
    close_run(run, "done", n_cases=len(data.cases["val_tune"]), best_epoch=state["best_epoch"], epochs_run=state["epoch"],
              seconds=round(time.time() - t0, 1), forced_gold=forced, n_pairs={k: len(v) for k, v in data.pairs.items()},
              relation_stats=data.rel_stats, hier_prob=hier, **res)
    print(json.dumps({"run": cfg["run_id"], "best_epoch": state["best_epoch"], **res, "hier": hier,
                      "seconds": round(time.time() - t0, 1)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""T1 訓練（4-3、4-3b；62 §4；04 MVS v2；CC-26～CC-28）。

方法（model.type）：
- box：盒子＋關係聚合（RelMeanAgg）；point（A1）：點向量＋同聚合；box_noagg（A15）：盒子、無聚合；
- linear（B5，CC-26）：只有召回特徵的學習融合 logit = wᵀφ + b（沒有幾何項）。
model.phi＝true（第二輪，CC-26）：logit(x,p) = g(x,p) + wᵀφ(x,p) + b；g＝box/A15 的 log_contain、A1 的 (z·e)/T；q＝σ(logit)。
  φ＝B1、B2、共現分數（該案全集內 z 標準化）＋B1、B2、共現、RRF 的 1/(60+名次)（retrieve.Scorer／phi_features；
  train 用 CC-25 的 5 折）。model.phi＝false（第一輪）：分數＝log_contain（與第一輪完全相同）。

輸入：
- 案件：data/interim/emb/cases_<split>.npy（train／val_tune／calib；test 開頭一律拒絕，CC-1）。
- 條文特徵：nodes_ctx.npy（全部節點）→ RelMeanAgg（has_part_depth 由設定決定）；只取文件端的列（docs_ctx_ids）
  ＋這些條的直接項（CC-28 b 用）。鄰居平均事先算好（graph_agg.neighbor_means；與 RelMeanAgg.forward 相同）。
- 候選：candidates_<split>.jsonl 前 K=50（CC-20）；train 若 gold 不在前 50，強制加入。
- 負例：前 50 的非 gold＋同章節兄弟，每個正例 8 個（每個 epoch 重抽）。

損失：L_app ＋ λ1·L_sub ＋ λ2·L_vol（box 系）。
- L_sub（第一輪）：hier_pairs（bracket＋structural）的 −log P(B_basis | B_spec)；A1 為鄰近損失。
- CC-28 a（loss.kuan_neg）：c ⊑ 第 k 款時，對同版本 a6/p1 的其他款 k′ 加 −log(1 − P(B_c ⊆ B_k′))；A1：margin 負例。
- CC-28 b（loss.struct_pairs＞0）：條 ⊒ 其直接項（候選全集內的條）；負例＝同章另一條：−log(1 − P(B_項 ⊆ B_另一條))；
  每個 batch 抽 loss.struct_pairs 對。A1：結構鄰近＋margin 負例。
- CC-28 c（loss.log_vmax_mode＝"median+2"）：體積上限＝條文盒子 log 體積中位數＋loss.log_vmax_offset，
  套用在 batch 條文盒子與母法依據盒子；否則用 configs/geo.yaml 的 log_vmax（第一輪）。

輸出 runs/<run_id>/：meta.json、history.json、ckpt.pt（可續跑）、best.pt、scores_{val_tune,calib}.jsonl
（每案前 K 候選的 logit，另存 g 與 wᵀφ 的分解）、hier_prob.json（包含機率／距離，正例與負例分開）。

用法：python scripts/train_t1.py --config configs/t1/box2_phi_a_c.yaml
"""
from __future__ import annotations
import argparse, hashlib, json, random, re, sys, time
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from kggse.geo import (BoxApplicability, PointApplicability, applicability_loss, hierarchy_loss,  # noqa: E402
                       hierarchy_loss_point, hierarchy_neg_loss, proximity_margin_loss, volume_loss)
from kggse.graph_agg import DEFAULT_RELATIONS, RelMeanAgg, build_adjacency, forward_precomputed, neighbor_means  # noqa: E402
from kggse.stages.common import close_run, guard_split, is_test_split, open_run  # noqa: E402
from kggse.t1 import choose_k, negative_pool, sample_negatives, sibling_index  # noqa: E402

V1 = ROOT / "data" / "processed" / "v1"
EMB = ROOT / "data" / "interim" / "emb"
CAND = ROOT / "data" / "interim" / "cand"
KG = ROOT / "data" / "interim" / "kg"
HIER = ROOT / "data" / "interim" / "hier" / "hier_pairs.jsonl"
SPLITS = ("train", "val_tune", "calib")
N_PHI = 7
KUAN = re.compile(r"^(.*?/a6/p1)/s(\d+)$")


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
    """條文表（文件端的列＋其直接項）、鄰居平均、案件向量、候選、包含對、φ。"""

    def __init__(self, depth, K: int = 50, phi: bool = False, splits=SPLITS, cand_dir: Path = CAND, emb_dir: Path = EMB,
                 run_id: str | None = None, case_files: dict | None = None, scorer_kw: dict | None = None):
        """case_files／scorer_kw（第二階段滾動驗證；75 §2.3）：{split: 案件檔}、{split: Scorer 的 train_cases／cv}。
        預設 None＝原本行為（V1/<split>.jsonl；Scorer 用 v1 train）。"""
        self.scorer_kw = scorer_kw or {}
        for sp in splits:
            guard_split(sp, run_id=run_id)                                          # CC-1：test 需 TEST_LOCK＋eval.yaml
        self.splits, self.emb_dir, self.run_id = tuple(splits), emb_dir, run_id
        node_ids = json.loads((EMB / "node_ids.json").read_text(encoding="utf-8"))
        H = torch.from_numpy(np.load(EMB / "nodes_ctx.npy"))
        nidx = {n: i for i, n in enumerate(node_ids)}
        doc_rows = json.loads((EMB / "docs_ctx_ids.json").read_text(encoding="utf-8"))
        all_edges = load_jsonl(KG / "legal_edges.jsonl")
        doc_set = set(doc_rows)
        para_of = defaultdict(list)                                 # 條 → 直接項（CC-28 b）
        for e in all_edges:
            if e["rel"] == "HAS_PART" and e["src"] in doc_set and re.search(r"/p\d+$", e["dst"]) and e["dst"] in nidx:
                para_of[e["src"]].append(e["dst"])
        extra = sorted({p for ps in para_of.values() for p in ps} - doc_set)
        self.rows = doc_rows + extra
        self.n_doc = len(doc_rows)
        self.row = {a: i for i, a in enumerate(self.rows)}
        rows_t = torch.tensor([nidx[a] for a in self.rows])
        self.h_rows = H[rows_t]
        edges = [e for e in all_edges if e["rel"] in DEFAULT_RELATIONS]
        adj = build_adjacency(edges, nidx, DEFAULT_RELATIONS, has_part_depth=depth)
        self.relations = sorted(adj)
        self.means, self.has = neighbor_means(H, adj, self.relations, rows_t)
        self.K = K
        self.cases = {s: load_jsonl((case_files or {}).get(s, V1 / f"{s}.jsonl")) for s in splits}
        self.cand = {s: {r["case_id"]: r["ranked"][:K] for r in load_jsonl(cand_dir / f"candidates_{s}.jsonl")} for s in splits}
        self.case_vec = {}
        for s in splits:
            ids = json.loads((emb_dir / f"cases_{s}_ids.json").read_text(encoding="utf-8"))
            M = np.load(emb_dir / f"cases_{s}.npy")
            self.case_vec[s] = {c: torch.from_numpy(M[i]) for i, c in enumerate(ids)}
        arts = [n for n in load_jsonl(KG / "legal_nodes.jsonl") if n.get("type") == "Article"]
        self.siblings = sibling_index(arts)
        from build_candidates_universe import load_universe
        self.u = load_universe()
        # 包含對（第一輪）：bracket（concept 的各版本條文 ⊑ basis）＋ structural（款 ⊑ a6/p1）
        by_concept = defaultdict(list)
        for vid, m in self.u.idx.concepts.items():
            for k, c in m.items():
                a = f"{vid}/{k}"
                if a in self.row and self.row[a] < self.n_doc:
                    by_concept[c].append(a)
        self.pairs = {"bracket": [], "structural": []}
        kuan_neg = []
        kuans = defaultdict(list)                                    # a6/p1 → 各款
        for n in doc_rows:
            m = KUAN.match(n)
            if m:
                kuans[m.group(1)].append(n)
        for p in load_jsonl(HIER):
            gen = p["basis_node"]
            specs = [p["specific_node"]] if p.get("specific_node") else by_concept.get(p["specific_concept"], [])
            for s in specs:
                if s in self.row and gen in self.row:
                    self.pairs[p["kind"]].append((self.row[s], self.row[gen]))
                    m = KUAN.match(gen)
                    if p["kind"] == "bracket" and m:                 # CC-28 a：同 a6/p1 的其他款
                        kuan_neg += [(self.row[s], self.row[k2]) for k2 in kuans[m.group(1)] if k2 != gen]
        self.kuan_neg = kuan_neg
        self.basis_rows = sorted({g for v in self.pairs.values() for _, g in v})
        # CC-28 b：條 ⊒ 直接項；負例＝同章另一條（文件端）
        self.struct_pos = [(self.row[p], self.row[a]) for a, ps in para_of.items() for p in ps]   # (spec=項, gen=條)
        self.sib_rows = {self.row[a]: [self.row[s] for s in self.siblings.get(a, []) if s in self.row and self.row[s] < self.n_doc]
                         for a in para_of}
        self.phi = {s: {} for s in splits}
        if phi:
            self._build_phi()

    def _build_phi(self):
        from retrieve import Scorer, phi_features
        for s in self.splits:
            sc = Scorer(s, cases=self.cases[s], emb_dir=self.emb_dir, run_id=self.run_id, **self.scorer_kw.get(s, {}))
            bad = 0
            for c in self.cases[s]:
                U, scores, rk, fr, order = sc.score_case(c)
                if order[:self.K] != self.cand[s][c["case_id"]]:
                    bad += 1
                f = phi_features(U, scores, rk)
                need = set(self.cand[s][c["case_id"]]) | set(c["gold_specific"])
                if s == self.splits[0]:                                   # 訓練部分（預設 "train"）：負例池也要 φ
                    need |= set(negative_pool(self.cand[s][c["case_id"]], set(c["gold_specific"]), self.siblings, set(U)))
                self.phi[s][c["case_id"]] = {a: f[a] for a in need if a in f}
            if bad:
                raise SystemExit(f"φ 與候選檔不一致：{s} 有 {bad} 案的前 {self.K} 名不同（候選檔過期？）")


class T1Model(torch.nn.Module):
    def __init__(self, cfg: dict, data: Data):
        super().__init__()
        m = cfg["model"]
        self.method = m["type"]                                   # box | point | box_noagg | linear
        self.use_phi = bool(m.get("phi", False)) or self.method == "linear"
        d_in = data.h_rows.shape[1]
        self.agg = None if self.method in ("box_noagg", "linear") else RelMeanAgg(d_in, m.get("d_agg", 256), data.relations)
        d_prov = d_in + (m.get("d_agg", 256) if self.agg else 0)
        self.geo = None
        if self.method == "point":
            self.geo = PointApplicability(d_prov, d_in, d_emb=m["d"], temp=m["temp"])
        elif self.method in ("box", "box_noagg"):
            self.geo = BoxApplicability(d_prov, d_in, d_box=m["d"], temp=m["temp"], gumbel_beta=m.get("gumbel_beta", 0.1))
        self.lin = torch.nn.Linear(N_PHI, 1) if self.use_phi else None

    @property
    def is_box(self):
        return self.method in ("box", "box_noagg")

    def table(self, h_rows, means, has):
        return h_rows if self.agg is None else forward_precomputed(self.agg, h_rows, means, has)

    def parts(self, z, P, phi):
        """→ (g, wᵀφ+b)；沒有的部分為 None。"""
        g = None
        if self.geo is not None:
            if not self.use_phi:
                g = self.geo.log_contain(z, P)
            elif self.method == "point":
                g = self.geo.dot_score(z, P)
            else:
                g = self.geo.log_contain(z, P)
        lin = self.lin(phi).squeeze(-1) if self.use_phi else None
        return g, lin

    def logp(self, z, P, phi):
        """applicability_loss 用的 log q。第一輪：log_contain；第二輪：logsigmoid(g + wᵀφ + b)。"""
        g, lin = self.parts(z, P, phi)
        if not self.use_phi:
            return g
        logit = lin if g is None else g + lin
        return F.logsigmoid(logit)


def batches(items, n, rng):
    items = list(items)
    rng.shuffle(items)
    for i in range(0, len(items), n):
        yield items[i:i + n]


def pad(idx_lists, lab_lists, phi_lists, device):
    L = max(len(x) for x in idx_lists)
    B = len(idx_lists)
    idx = torch.zeros(B, L, dtype=torch.long)
    y = torch.zeros(B, L)
    mask = torch.zeros(B, L)
    phi = torch.zeros(B, L, N_PHI)
    for i, (a, b, f) in enumerate(zip(idx_lists, lab_lists, phi_lists)):
        idx[i, :len(a)] = torch.tensor(a); y[i, :len(b)] = torch.tensor(b, dtype=torch.float); mask[i, :len(a)] = 1
        if f:
            phi[i, :len(f)] = torch.tensor(f, dtype=torch.float)
    return idx.to(device), y.to(device), mask.to(device), phi.to(device)


def phi_list(data, split, cid, arts):
    d = data.phi[split].get(cid)
    return [d[a] for a in arts] if d else None


@torch.no_grad()
def score_split(model, data, split, tables, device, with_parts: bool = False):
    model.eval()
    P_ = model.table(*tables) if model.geo is not None else None
    out, parts = {}, {}
    cs = data.cases[split]
    for i in range(0, len(cs), 64):
        chunk = cs[i:i + 64]
        cands = [data.cand[split][c["case_id"]] for c in chunk]
        idx, _, mask, phi = pad([[data.row[a] for a in cd] for cd in cands], [[0] * len(cd) for cd in cands],
                                [phi_list(data, split, c["case_id"], cd) for c, cd in zip(chunk, cands)], device)
        z = torch.stack([data.case_vec[split][c["case_id"]] for c in chunk]).to(device)
        g, lin = model.parts(z, P_[idx] if P_ is not None else None, phi)
        tot = (g if g is not None else 0) + (lin if lin is not None else 0)
        tot = tot.cpu().numpy()
        gn = g.cpu().numpy() if g is not None else None
        ln = lin.cpu().numpy() if lin is not None else None
        for j, (c, cd) in enumerate(zip(chunk, cands)):
            out[c["case_id"]] = {a: float(tot[j, t]) for t, a in enumerate(cd)}
            if with_parts:
                parts[c["case_id"]] = {"g": [float(gn[j, t]) for t in range(len(cd))] if gn is not None else None,
                                       "phi": [float(ln[j, t]) for t in range(len(cd))] if ln is not None else None}
    return (out, parts) if with_parts else out


def evaluate_topk(scores: dict, cases: list[dict]) -> tuple[int, float, dict]:
    sc = [scores[c["case_id"]] for c in cases]
    gd = [set(c["gold_specific"]) for c in cases]
    k, f = choose_k(sc, gd)
    return k, f[k], f


def sub_losses(model, P_, data, cfg, dev, rng, pairs_t, kuan_t):
    """L_sub 與 L_vol（box 系）。回傳 (l_sub, l_vol)。"""
    L = cfg["loss"]
    l_sub = torch.zeros((), device=dev)
    point = model.method == "point"
    for s, g in pairs_t.values():
        l_sub = l_sub + (hierarchy_loss_point(model.geo, P_[g], P_[s]) if point else hierarchy_loss(model.geo, P_[g], P_[s]))
    margin = float(L.get("margin", 1.0))
    if L.get("kuan_neg") and kuan_t is not None:                  # CC-28 a
        s, g = kuan_t
        l_sub = l_sub + (proximity_margin_loss(model.geo, P_[g], P_[s], margin) if point else hierarchy_neg_loss(model.geo, P_[g], P_[s]))
    n = int(L.get("struct_pairs", 0))
    if n and data.struct_pos:                                     # CC-28 b
        pos = rng.sample(data.struct_pos, min(n, len(data.struct_pos)))
        neg = [(p, rng.choice(data.sib_rows[a])) for p, a in pos if data.sib_rows.get(a)]
        ps, pg = torch.tensor([p for p, _ in pos], device=dev), torch.tensor([a for _, a in pos], device=dev)
        if point:
            l_sub = l_sub + hierarchy_loss_point(model.geo, P_[pg], P_[ps])
        else:
            l_sub = l_sub + hierarchy_loss(model.geo, P_[pg], P_[ps])
        if neg:
            ns, ng = torch.tensor([p for p, _ in neg], device=dev), torch.tensor([a for _, a in neg], device=dev)
            l_sub = l_sub + (proximity_margin_loss(model.geo, P_[ng], P_[ns], margin) if point
                             else hierarchy_neg_loss(model.geo, P_[ng], P_[ns]))
    return l_sub


def vol_loss(model, P_, idx_rows, data, cfg, dev):
    L = cfg["loss"]
    if L.get("log_vmax_mode") == "median+2":                      # CC-28 c
        with torch.no_grad():
            lo, hi = model.geo.boxes(P_[:data.n_doc])
            vmax = float(model.geo.log_volume(lo, hi).median()) + float(L.get("log_vmax_offset", 2.0))
        rows = torch.unique(torch.cat([idx_rows, torch.tensor(data.basis_rows, device=dev)]))
        return volume_loss(model.geo, P_[rows], vmax)
    return volume_loss(model.geo, P_[idx_rows])


@torch.no_grad()
def hier_report(model, P_, data, dev, n_struct: int = 2000, seed: int = 0) -> dict:
    """包含機率（box 系）或距離平方（A1），正例與負例分開。"""
    rng = random.Random(seed)
    groups = {"bracket_pos": data.pairs["bracket"], "structural_pos": data.pairs["structural"], "bracket_kuan_neg": data.kuan_neg}
    sp = rng.sample(data.struct_pos, min(n_struct, len(data.struct_pos)))
    groups["article_para_pos"] = [(p, a) for p, a in sp]
    groups["article_para_neg"] = [(p, rng.choice(data.sib_rows[a])) for p, a in sp if data.sib_rows.get(a)]
    out = {}
    for k, v in groups.items():
        if not v:
            continue
        s = torch.tensor([a for a, _ in v], device=dev)
        g = torch.tensor([b for _, b in v], device=dev)
        if model.method == "point":
            d2 = (model.geo.embed(P_[s]) - model.geo.embed(P_[g])).pow(2).sum(-1)
            out[k] = {"n_pairs": len(v), "mean_dist2": float(d2.mean())}
        else:
            out[k] = {"n_pairs": len(v), "mean_prob": float(model.geo.log_cond_prob(P_[g], P_[s]).exp().mean())}
    return out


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
    seed = int(cfg.get("seed", 20261127))
    torch.manual_seed(seed); random.seed(seed); np.random.seed(seed)
    use_phi = bool(cfg["model"].get("phi", False)) or cfg["model"]["type"] == "linear"
    data = Data(cfg["model"].get("depth", 1), K=cfg["retrieval"]["K"], phi=use_phi)
    return fit(cfg, data, run, args.device, t0)


def fit(cfg: dict, data: Data, run: Path, dev: str, t0: float, split_names=SPLITS, model_hook=None) -> int:
    """訓練迴圈（main 與第二階段滾動驗證共用）。split_names＝(訓練, 調參＝early stop 與 k, 另一個要輸出分數的部分)。
    model_hook(model, data, cfg, dev) → 額外損失函式 extra(model, P_, rng) 或 None（W-11 結構盒子用）。"""
    tr_s, tune_s, other_s = split_names
    tr = cfg["train"]
    seed = int(cfg.get("seed", 20261127))
    tables = (data.h_rows.to(dev), data.means.to(dev), data.has.to(dev))
    model = T1Model(cfg, data).to(dev)
    extra = model_hook(model, data, cfg, dev) if model_hook else None
    opt = torch.optim.AdamW(model.parameters(), lr=tr["lr"], weight_decay=tr.get("wd", 1e-4))
    pairs_t = {k: (torch.tensor([s for s, _ in v], device=dev), torch.tensor([g for _, g in v], device=dev))
               for k, v in data.pairs.items() if v}
    kuan_t = ((torch.tensor([s for s, _ in data.kuan_neg], device=dev), torch.tensor([g for _, g in data.kuan_neg], device=dev))
              if data.kuan_neg else None)
    lam_sub, lam_vol, kappa = cfg["loss"]["lambda_sub"], cfg["loss"]["lambda_vol"], cfg["loss"].get("kappa", 1.0)

    train_items, forced = [], 0
    for c in data.cases[tr_s]:
        gold = {a for a in c["gold_specific"] if a in data.row}
        top = data.cand[tr_s][c["case_id"]]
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
            idx_l, lab_l, phi_l = [], [], []
            for cid, gold, pool in b:
                neg = sample_negatives(pool, len(gold), tr["neg_per_pos"], rng)
                arts = gold + neg
                idx_l.append([data.row[a] for a in arts]); lab_l.append([1] * len(gold) + [0] * len(neg))
                phi_l.append(phi_list(data, tr_s, cid, arts))
            idx, y, mask, phi = pad(idx_l, lab_l, phi_l, dev)
            z = torch.stack([data.case_vec[tr_s][cid] for cid, _, _ in b]).to(dev)
            P_ = model.table(*tables) if model.geo is not None else None
            logp = model.logp(z, P_[idx] if P_ is not None else None, phi)
            l_app = applicability_loss(logp, y, mask, kappa)
            l_sub = sub_losses(model, P_, data, cfg, dev, rng, pairs_t, kuan_t) if model.geo is not None else torch.zeros((), device=dev)
            l_vol = vol_loss(model, P_, idx[mask.bool()].unique(), data, cfg, dev) if model.is_box else torch.zeros((), device=dev)
            loss = l_app + lam_sub * l_sub + lam_vol * l_vol
            if extra is not None:
                loss = loss + extra(model, P_, rng)
            opt.zero_grad(); loss.backward(); opt.step()
            tot["app"] += float(l_app); tot["sub"] += float(l_sub); tot["vol"] += float(l_vol); nb += 1
        sv = score_split(model, data, tune_s, tables, dev)
        k, f, _ = evaluate_topk(sv, data.cases[tune_s])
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
    for s in (tune_s, other_s):
        sc, parts = score_split(model, data, s, tables, dev, with_parts=True)
        (run / f"scores_{s}.jsonl").write_text("".join(json.dumps({"case_id": c, "scores": v, **parts[c]}, ensure_ascii=False) + "\n"
                                                       for c, v in sc.items()), encoding="utf-8")
        if s == tune_s:
            k, f, fk = evaluate_topk(sc, data.cases[s])
            res = {"best_k": k, "val_ex_f1_topk": f, "val_ex_f1_by_k": fk}
    hier = {}
    if model.geo is not None:
        model.eval()
        with torch.no_grad():
            hier = hier_report(model, model.table(*tables), data, dev)
    if model.lin is not None:
        res["phi_weights"] = {"w": [round(float(x), 5) for x in model.lin.weight.view(-1)], "b": round(float(model.lin.bias), 5)}
    (run / "hier_prob.json").write_text(json.dumps(hier, ensure_ascii=False, indent=1), encoding="utf-8")
    (run / "history.json").write_text(json.dumps(state["history"], ensure_ascii=False, indent=1), encoding="utf-8")
    close_run(run, "done", n_cases=len(data.cases[tune_s]), best_epoch=state["best_epoch"], epochs_run=state["epoch"],
              seconds=round(time.time() - t0, 1), forced_gold=forced, n_pairs={k: len(v) for k, v in data.pairs.items()},
              n_kuan_neg=len(data.kuan_neg), n_struct_pos=len(data.struct_pos), hier_prob=hier, **res)
    print(json.dumps({"run": cfg["run_id"], "best_epoch": state["best_epoch"], "best_k": res["best_k"],
                      "val_ex_f1_topk": round(res["val_ex_f1_topk"], 4), "hier": hier,
                      "seconds": round(time.time() - t0, 1)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""4-3：T1 共用元件（5 折、預先計算的聚合、負例、Platt、top-k、CRC 退回）。"""
import random
import sys
from pathlib import Path

import numpy as np
import pytest
import torch

from kggse.graph_agg import RelMeanAgg, build_adjacency, forward_precomputed, neighbor_means
from kggse.retrieval import Cooccurrence, concept_freq, group_folds
from kggse.t1 import choose_k, crc_sets, negative_pool, platt_fit, platt_q, sibling_index, topk_set

ROOT = Path(__file__).resolve().parents[1]


def test_group_folds_keeps_dup_groups_together_and_is_deterministic():
    cases = [{"case_id": f"c{i}", "dup_group": f"g{i // 2}"} for i in range(40)]
    f1 = group_folds(cases, 5, 7)
    assert f1 == group_folds(cases, 5, 7)
    for i in range(0, 40, 2):
        assert f1[f"c{i}"] == f1[f"c{i + 1}"]
    assert set(f1.values()) == set(range(5))


def test_fold_stats_exclude_own_fold():
    train = [{"case_id": "a", "dup_group": "g1", "gold_specific": ["L@1/a1"], "concepts": {"L@1/a1": "L#c1"},
              "accident_code": 1, "agent_code": 2},
             {"case_id": "b", "dup_group": "g2", "gold_specific": ["L@1/a2"], "concepts": {"L@1/a2": "L#c2"},
              "accident_code": 1, "agent_code": 2}]
    fold = group_folds(train, 2, 0)
    for f in (0, 1):
        rest = [x for x in train if fold[x["case_id"]] != f]
        own = [x for x in train if fold[x["case_id"]] == f][0]
        assert concept_freq(rest).get(own["concepts"][own["gold_specific"][0]], 0) == 0
        co = Cooccurrence(rest)
        assert co.n_p.get(own["concepts"][own["gold_specific"][0]], 0) == 0


def test_forward_precomputed_equals_forward():
    torch.manual_seed(0)
    nodes = ["L@1/a1", "L@1/a1/p1", "L@1/a1/p2", "L@1/a2", "L@1/a2/p1"]
    idx = {n: i for i, n in enumerate(nodes)}
    edges = [{"src": "L@1/a1", "dst": "L@1/a1/p1", "rel": "HAS_PART"}, {"src": "L@1/a1", "dst": "L@1/a1/p2", "rel": "HAS_PART"},
             {"src": "L@1/a2", "dst": "L@1/a2/p1", "rel": "HAS_PART"}, {"src": "L@1/a2", "dst": "L@1/a1", "rel": "REFERS_TO"}]
    adj = build_adjacency(edges, idx, ("HAS_PART", "REFERS_TO"))
    rels = sorted(adj)
    agg = RelMeanAgg(6, 4, rels)
    h = torch.randn(len(nodes), 6)
    full = agg(h, adj)
    rows = torch.tensor([0, 3])
    means, has = neighbor_means(h, adj, rels, rows)
    assert torch.allclose(forward_precomputed(agg, h[rows], means, has), full[rows], atol=1e-6)


def test_sibling_index_chapter_and_number_fallback():
    arts = [{"node_id": "A@1/a1", "version": "A@1", "chapter": "第一章", "article": 1},
            {"node_id": "A@1/a2", "version": "A@1", "chapter": "第一章", "article": 2},
            {"node_id": "A@1/a9", "version": "A@1", "chapter": "第二章", "article": 9},
            {"node_id": "B@1/a1", "version": "B@1", "chapter": "", "article": 1},
            {"node_id": "B@1/a5", "version": "B@1", "chapter": "", "article": 5},
            {"node_id": "B@1/a20", "version": "B@1", "chapter": "", "article": 20}]
    s = sibling_index(arts)
    assert s["A@1/a1"] == ["A@1/a2"] and s["A@1/a9"] == []
    assert s["B@1/a1"] == ["B@1/a5"] and s["B@1/a20"] == []


def test_negative_pool_excludes_gold_and_respects_universe():
    pool = negative_pool(["x", "g", "y"], {"g"}, {"g": ["s1", "s2", "x"]}, universe={"x", "y", "g", "s1"})
    assert pool == ["s1", "x", "y"]


def test_platt_monotone_and_separable_stable():
    rng = np.random.default_rng(0)
    s = np.concatenate([rng.normal(0, 1, 200), rng.normal(2, 1, 200)])
    y = [0] * 200 + [1] * 200
    a, b = platt_fit(s, y)
    assert a > 0
    q = platt_q({"lo": -1.0, "hi": 3.0}, a, b)
    assert q["hi"] > q["lo"]
    a2, b2 = platt_fit([0, 1, 2, 3], [0, 0, 1, 1])          # 完全可分：不發散成 nan
    assert np.isfinite(a2) and np.isfinite(b2)


def test_topk_and_choose_k_tie_prefers_smaller_k():
    assert topk_set({"a": 1, "b": 3, "c": 2}, 2) == {"b", "c"}
    k, f = choose_k([{"a": 2, "b": 1}], [{"a"}], ks=range(1, 3))
    assert k == 1 and f[1] == 1.0


def test_crc_falls_back_when_alpha_infeasible():
    # gold 有一半永遠不在候選中 → α=0.1 不可行，改 0.2 也不可行時仍回報 feasible=False
    cal = [{"a": 1.0, "b": 0.0}] * 20
    gold = [{"a", "zzz"}] * 20
    r = crc_sets(cal, gold, cal, alpha=0.1, fallback=0.2)
    assert r["fallback_used"] and r["alpha"] == 0.2 and not r["feasible"]


def test_train_t1_refuses_test_config(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts"))
    import yaml
    import train_t1
    cfg = tmp_path / "x.yaml"
    cfg.write_text(yaml.safe_dump({"run_id": "t1_x_test", "split": "test_t3_60"}), encoding="utf-8")
    sys.argv = ["train_t1", "--config", str(cfg)]
    with pytest.raises(SystemExit):
        train_t1.main()


# ---------------- 4-3b 第二輪（CC-26～28） ----------------
def test_phi_features_zscore_and_reciprocal_ranks():
    sys.path.insert(0, str(ROOT / "scripts"))
    from retrieve import PHI_NAMES, phi_features
    U = ["a", "b", "c"]
    sc = {"B1": [3.0, 1.0, 2.0], "B2": [0.1, 0.3, 0.2], "cooc": [-1.0, -1.0, -1.0]}
    rk = {"B1": {"a": 1, "c": 2, "b": 3}, "B2": {"b": 1, "c": 2, "a": 3}, "cooc": {"a": 1, "b": 2, "c": 3},
          "RRF": {"a": 1, "b": 2, "c": 3}}
    f = phi_features(U, sc, rk, rrf_k=60)
    assert len(f["a"]) == len(PHI_NAMES) == 7
    assert abs(sum(f[x][0] for x in U)) < 1e-9 and f["a"][0] > f["c"][0] > f["b"][0]
    assert f["a"][2] == 0.0                                   # 常數分數：std＝0 → z＝0，不出 nan
    assert f["a"][3] == pytest.approx(1 / 61) and f["b"][4] == pytest.approx(1 / 61) and f["c"][6] == pytest.approx(1 / 63)


def test_point_dot_score_consistent_with_log_contain():
    from kggse.geo import PointApplicability
    torch.manual_seed(0)
    m = PointApplicability(8, 6, d_emb=4)
    z, P = torch.randn(2, 6), torch.randn(2, 3, 8)
    assert torch.allclose(m.log_contain(z, P), torch.nn.functional.logsigmoid(m.dot_score(z, P) + m.b))


def test_hierarchy_neg_loss_pushes_boxes_apart():
    from kggse.geo import BoxApplicability, hierarchy_neg_loss
    torch.manual_seed(0)
    m = BoxApplicability(8, 4, d_box=4)
    hg, hs = torch.randn(16, 8), torch.randn(16, 8)
    before = float(m.log_cond_prob(hg, hs).exp().mean())
    opt = torch.optim.Adam(m.parameters(), 1e-2)
    for _ in range(150):
        loss = hierarchy_neg_loss(m, hg, hs)
        opt.zero_grad(); loss.backward(); opt.step()
    assert float(m.log_cond_prob(hg, hs).exp().mean()) < before


def test_proximity_margin_loss_zero_beyond_margin():
    from kggse.geo import PointApplicability, proximity_margin_loss
    m = PointApplicability(2, 2, d_emb=2)
    with torch.no_grad():
        for p in m.e.parameters():
            p.zero_()
        m.e[2].bias.copy_(torch.tensor([0.0, 0.0]))
    h = torch.zeros(3, 2)
    assert float(proximity_margin_loss(m, h, h, margin=1.0)) == pytest.approx(1.0)   # 同點：距離 0 → 罰 m

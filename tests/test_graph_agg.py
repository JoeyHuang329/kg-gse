"""graph_agg：簡化的 R-GCN 式關係聚合（63 §1.7、62 §4；V-05）。"""
import random

import torch

from kggse.graph_agg import INV, RelMeanAgg, build_adjacency

NODES = ["L@1/a1", "L@1/a1/p1", "L@1/a1/p1/s1", "L@1/a2", "L@1/a3", "L@2/a1", "L@1/a9"]
IDX = {n: i for i, n in enumerate(NODES)}
EDGES = [
    {"src": "L@1", "dst": "L@1/a1", "rel": "HAS_PART"},            # LawVersion 不在 index → 不影響
    {"src": "L@1/a1", "dst": "L@1/a1/p1", "rel": "HAS_PART"},
    {"src": "L@1/a1/p1", "dst": "L@1/a1/p1/s1", "rel": "HAS_PART"},
    {"src": "L@1/a2", "dst": "L@1/a1", "rel": "REFERS_TO"},
    {"src": "L@1/a3", "dst": "L@1/a1/p1/s2", "rel": "REFERS_TO"},   # 目標不在 index、也沒有父節點資訊 → 丟掉
    {"src": "L@1/a2", "dst": "L@1/a1", "rel": "DELEGATED_BY"},
    {"src": "L@1/a1", "dst": "L#c0", "rel": "SAME_CONCEPT"},
    {"src": "L@2/a1", "dst": "L#c0", "rel": "SAME_CONCEPT"},
]


def dense(A):
    return A.to_dense()


def test_build_adjacency_relations_and_closure():
    adj = build_adjacency(EDGES, IDX, has_part_depth="all")
    assert set(adj) == {"HAS_PART", "HAS_PART" + INV, "REFERS_TO", "REFERS_TO" + INV,
                        "DELEGATED_BY", "DELEGATED_BY" + INV, "SAME_CONCEPT"}   # SAME_CONCEPT 收縮後對稱，無反向鍵
    hp = dense(adj["HAS_PART"])
    a1, p1, s1 = IDX["L@1/a1"], IDX["L@1/a1/p1"], IDX["L@1/a1/p1/s1"]
    assert hp[a1, p1] == 0.5 and hp[a1, s1] == 0.5          # 條←項、款（遞移閉包），平均
    assert hp[p1, s1] == 1.0
    inv = dense(adj["HAS_PART" + INV])
    assert inv[s1, a1] == 0.5 and inv[s1, p1] == 0.5
    sc = dense(adj["SAME_CONCEPT"])
    assert sc[IDX["L@1/a1"], IDX["L@2/a1"]] == 1.0 and sc[IDX["L@2/a1"], IDX["L@1/a1"]] == 1.0
    assert dense(adj["REFERS_TO"])[IDX["L@1/a3"]].sum() == 0  # 無法 lift 的邊丟掉


def test_lift_to_ancestor_in_index():
    idx = {"L@1/a1": 0, "L@1/a2": 1}
    edges = [{"src": "L@1/a1", "dst": "L@1/a1/p1", "rel": "HAS_PART"},
             {"src": "L@1/a2", "dst": "L@1/a1/p1", "rel": "REFERS_TO"}]   # 指到項 → 升到條
    adj = build_adjacency(edges, idx, relations=["REFERS_TO"])
    assert dense(adj["REFERS_TO"])[1, 0] == 1.0


def test_isolated_node_is_h_concat_zero():
    torch.manual_seed(0)
    adj = build_adjacency(EDGES, IDX)
    m = RelMeanAgg(4, 3, adj.keys())
    h = torch.randn(len(NODES), 4)
    out = m(h, adj)
    i = IDX["L@1/a9"]
    assert out.shape == (len(NODES), 7)
    assert torch.equal(out[i, :4], h[i]) and torch.all(out[i, 4:] == 0)


def test_neighbor_order_invariance():
    torch.manual_seed(0)
    adj1 = build_adjacency(EDGES, IDX)
    shuffled = EDGES[:]
    random.Random(3).shuffle(shuffled)
    adj2 = build_adjacency(shuffled, IDX)
    m = RelMeanAgg(4, 3, adj1.keys())
    h = torch.randn(len(NODES), 4)
    assert torch.allclose(m(h, adj1), m(h, adj2))


def test_single_relation_matches_hand_computation():
    idx = {"a": 0, "b": 1, "c": 2}
    edges = [{"src": "a", "dst": "b", "rel": "REFERS_TO"}, {"src": "a", "dst": "c", "rel": "REFERS_TO"}]
    adj = build_adjacency(edges, idx, relations=["REFERS_TO"], bidirectional=False)
    m = RelMeanAgg(2, 2, adj.keys())
    with torch.no_grad():
        m.W["REFERS_TO"].weight.copy_(torch.tensor([[1.0, 0.0], [0.0, 2.0]]))
    h = torch.tensor([[1.0, 1.0], [2.0, 4.0], [6.0, 0.0]])
    out = m(h, adj)
    # a：mean(b, c) = (4, 2) → W = (4, 4)；b、c 沒有鄰居 → 0
    assert torch.allclose(out[0], torch.tensor([1.0, 1.0, 4.0, 4.0]))
    assert torch.allclose(out[1, 2:], torch.zeros(2)) and torch.allclose(out[2, 2:], torch.zeros(2))


def test_mean_over_relations_with_neighbors_only():
    """|R_p| 只計有鄰居的關係：a 有 REFERS_TO 與 DELEGATED_BY 兩種鄰居 → 兩者訊息相加後除以 2。"""
    idx = {"a": 0, "b": 1, "c": 2}
    edges = [{"src": "a", "dst": "b", "rel": "REFERS_TO"}, {"src": "a", "dst": "c", "rel": "DELEGATED_BY"}]
    adj = build_adjacency(edges, idx, relations=["REFERS_TO", "DELEGATED_BY", "HAS_PART"], bidirectional=False)
    m = RelMeanAgg(1, 1, adj.keys())
    with torch.no_grad():
        for w in m.W.values():
            w.weight.fill_(1.0)
    h = torch.tensor([[0.0], [2.0], [4.0]])
    assert torch.allclose(m(h, adj)[0, 1], torch.tensor(3.0))


def test_gradients_flow():
    adj = build_adjacency(EDGES, IDX)
    m = RelMeanAgg(4, 3, adj.keys())
    h = torch.randn(len(NODES), 4, requires_grad=True)
    m(h, adj).sum().backward()
    assert h.grad is not None and all(w.weight.grad is not None for w in m.W.values())


def test_has_part_depth_1_only_direct_children():
    adj = build_adjacency(EDGES, IDX)                     # 預設 depth=1
    hp = dense(adj["HAS_PART"])
    a1, p1, s1 = IDX["L@1/a1"], IDX["L@1/a1/p1"], IDX["L@1/a1/p1/s1"]
    assert hp[a1, p1] == 1.0 and hp[a1, s1] == 0.0 and hp[p1, s1] == 1.0
    assert dense(adj["HAS_PART" + INV])[s1].tolist() == [0.0, 1.0] + [0.0] * (len(NODES) - 2)


def test_has_part_depth_1_skips_missing_middle_layer():
    idx = {"A/a1": 0, "A/a1/p1/s1": 1, "A/a1/p1/s2": 2}   # 項不在 index → 條直接接到款
    edges = [{"src": "A/a1", "dst": "A/a1/p1", "rel": "HAS_PART"},
             {"src": "A/a1/p1", "dst": "A/a1/p1/s1", "rel": "HAS_PART"},
             {"src": "A/a1/p1", "dst": "A/a1/p1/s2", "rel": "HAS_PART"}]
    hp = dense(build_adjacency(edges, idx, relations=["HAS_PART"], has_part_depth=1)["HAS_PART"])
    assert hp[0, 1] == 0.5 and hp[0, 2] == 0.5


def test_has_part_depth_all_dilution_vs_depth_1():
    """條有 1 項、項下 4 款：depth=1 時條＝項的特徵；閉包時項只占 1/5。"""
    ids = ["A/a1", "A/a1/p1"] + [f"A/a1/p1/s{k}" for k in range(1, 5)]
    idx = {n: i for i, n in enumerate(ids)}
    edges = [{"src": "A/a1", "dst": "A/a1/p1", "rel": "HAS_PART"}] + \
            [{"src": "A/a1/p1", "dst": f"A/a1/p1/s{k}", "rel": "HAS_PART"} for k in range(1, 5)]
    h = torch.tensor([[0.0], [10.0], [0.0], [0.0], [0.0], [0.0]])
    m1 = dense(build_adjacency(edges, idx, relations=["HAS_PART"], bidirectional=False)["HAS_PART"]) @ h
    ma = dense(build_adjacency(edges, idx, relations=["HAS_PART"], bidirectional=False, has_part_depth="all")["HAS_PART"]) @ h
    assert m1[0, 0] == 10.0 and ma[0, 0] == 2.0


def test_has_part_depth_invalid():
    import pytest
    with pytest.raises(ValueError):
        build_adjacency(EDGES, IDX, has_part_depth=2)

"""count_hier_pairs（V-01 包含對）與 CC-19 對齊設定（合成資料）。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("count_hier_pairs", ROOT / "scripts" / "count_hier_pairs.py")
chp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chp)

P = "職業安全衛生法@2013-07-03"


def ref(id_, role, bound):
    return {"id": id_, "role": role, "bound": bound, "unresolved": None, "flags": []}


def blk(*refs):
    return {"section": "measures_raw", "block": "(…)", "refs": list(refs)}


def mk(cid, specs, blocks):
    gs = [f"X@1/a{k}" for k in specs]
    return ({"case_id": cid, "gold_specific": gs, "concepts": {a: f"c{a.split('/a')[1]}" for a in gs}},
            {"case_id": cid, "citations": blocks})


S1 = ref("X/a1", "SPECIFIC", "X@1/a1")
S2 = ref("X/a2", "SPECIFIC", "X@1/a2")
B_P1 = ref("職業安全衛生法/a6/p1", "BASIS", f"{P}/a6")
B_S5 = ref("職業安全衛生法/a6/p1/s5", "BASIS", f"{P}/a6")
B_23 = ref("職業安全衛生法/a23/p1", "BASIS", f"{P}/a23")


def test_finest_keeps_kuan_over_paragraph():
    assert chp.finest([f"{P}/a6/p1", f"{P}/a6/p1/s5", f"{P}/a23/p1"]) == [f"{P}/a23/p1", f"{P}/a6/p1/s5"]


def test_basis_node_keeps_written_level():
    assert chp.basis_node(B_S5) == f"{P}/a6/p1/s5"
    assert chp.basis_node(ref("職業安全衛生法/a6", "BASIS", f"{P}/a6")) == f"{P}/a6"
    assert chp.basis_node({**B_P1, "bound": None, "unresolved": "OLD_NAME"}) is None


def test_bracket_level_only_same_block():
    # 案 1：a1 與 a6/p1 同括號；a2 在另一個括號、和 a23 同括號 → (c2, a6/p1) 不算（跨括號）
    t1, l1 = mk("k1", [1, 2], [blk(S1, B_P1), blk(S2, B_23)])
    pairs = chp.block_pairs(l1, t1["gold_specific"], t1["concepts"])
    assert set(pairs) == {("c1", f"{P}/a6/p1"), ("c2", f"{P}/a23/p1")}


def test_bracket_multiple_specific_and_finest():
    t1, l1 = mk("k1", [1, 2], [blk(S1, S2, B_P1, B_S5)])   # 同括號項與款 → 只留款；兩個 SPECIFIC 各配
    assert set(chp.block_pairs(l1, t1["gold_specific"], t1["concepts"])) == {("c1", f"{P}/a6/p1/s5"), ("c2", f"{P}/a6/p1/s5")}


def test_count_pairs_by_cases_min2():
    data = [mk("k1", [1], [blk(S1, B_P1), blk(S1, B_P1)]),   # 同案兩個括號只算 1
            mk("k2", [1], [blk(S1, B_P1)]),
            mk("k3", [2], [blk(S2, B_P1)])]
    train = [t for t, _ in data]
    labeled = {l["case_id"]: l for _, l in data}
    kept, allc, _ = chp.count_pairs(train, labeled, min_cases=2)
    assert kept == {("c1", f"{P}/a6/p1"): 2} and allc[("c2", f"{P}/a6/p1")] == 1
    assert chp.is_parent_a6(f"{P}/a6/p1/s5") and not chp.is_parent_a6(f"{P}/a23/p1")


def test_align_params_from_config():
    from kggse.version_align import align_params
    cfg = {"alignment": {"keep_tau": 0.35, "same_number_bonus": 0.15, "review_below": 0.5, "split_tau": 0.5}}
    assert align_params(cfg) == {"tau": 0.35, "same_key_bonus": 0.15, "split_tau": 0.5}
    assert align_params({}) == {}


def test_data_yaml_alignment_keys_cc19():
    import yaml
    cfg = yaml.safe_load((ROOT / "configs" / "data.yaml").read_text(encoding="utf-8"))
    assert "concept_min_score" not in cfg
    assert {"keep_tau", "same_number_bonus", "review_below"} <= set(cfg["alignment"])


def test_structural_pairs_cc24():
    N = {f"{P}/a6/p1": {"type": "Paragraph", "law": "職業安全衛生法"},
         f"{P}/a6/p1/s5": {"type": "BasisCategory", "law": "職業安全衛生法", "basis_of": f"{P}/a6/p1"},
         f"{P}/a6/p1/s3": {"type": "BasisCategory", "law": "職業安全衛生法", "basis_of": f"{P}/a6/p1"},
         "X@1/a1/p1/s1": {"type": "Subparagraph", "law": "X"}}
    rows = chp.structural_pairs(N)
    assert {(r["specific_node"], r["basis_node"]) for r in rows} == {(f"{P}/a6/p1/s3", f"{P}/a6/p1"), (f"{P}/a6/p1/s5", f"{P}/a6/p1")}
    assert all(r["kind"] == "structural" and r["n_cases"] is None for r in rows)

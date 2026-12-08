"""count_hier_pairs（V-01 包含對）與 CC-19 對齊設定（合成資料）。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("count_hier_pairs", ROOT / "scripts" / "count_hier_pairs.py")
chp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chp)

P = "職業安全衛生法@2013-07-03"


def case(spec_concepts, basis):
    gs = [f"X@1/a{i}" for i in range(len(spec_concepts))]
    return {"gold_specific": gs, "concepts": dict(zip(gs, spec_concepts)), "gold_basis": basis}


def test_finest_keeps_kuan_over_paragraph():
    assert chp.finest([f"{P}/a6/p1", f"{P}/a6/p1/s5", f"{P}/a23/p1"]) == [f"{P}/a23/p1", f"{P}/a6/p1/s5"]


def test_count_pairs_min_cases_and_finest():
    train = [case(["c1"], [f"{P}/a6/p1", f"{P}/a6/p1/s5"]),     # 同案有項與款 → 只算款
             case(["c1"], [f"{P}/a6/p1/s5"]),
             case(["c1", "c2"], [f"{P}/a6/p1"]),
             case(["c2"], [f"{P}/a6/p1"])]
    kept, allc, dropped = chp.count_pairs(train, min_cases=2)
    assert kept == {("c1", f"{P}/a6/p1/s5"): 2, ("c2", f"{P}/a6/p1"): 2}
    assert allc[("c1", f"{P}/a6/p1")] == 1 and dropped == 1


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

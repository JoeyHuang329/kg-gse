"""P15-1：score_t3 的後綴、evaluate_p2 的 F1 分子分母、P3 的重抽序列與共用 bootstrap 一致、空集合原因。"""
import importlib.util, random, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


score_t3 = _load("score_t3")
ev = _load("evaluate_p2")
from kggse.metrics import paired_bootstrap_ratio  # noqa: E402


def test_name_suffix_defaults_unchanged_and_explicit_empty():
    assert score_t3.name_suffix("none", None) == ""
    assert score_t3.name_suffix("universe", None) == "_F"
    assert score_t3.name_suffix("set", None) == "_C"
    assert score_t3.name_suffix("set", "") == ""
    assert score_t3.name_suffix("none", "pre") == "_pre"


def test_f1_nd_matches_micro_f1():
    rows = [{"pred": ["a", "b"], "gold": ["a", "c"]}, {"pred": [], "gold": ["d"]}, {"pred": ["e"], "gold": ["e"]}]
    num, den = ev.f1_nd(rows)
    import pytest
    assert sum(num) / sum(den) == pytest.approx(ev.prf(rows)[2])


def test_boot_diffs_same_sequence_as_paired_bootstrap_ratio():
    rng = random.Random(3)
    na = [rng.randrange(4) for _ in range(40)]; da = [x + rng.randrange(3) for x in na]
    nb = [rng.randrange(4) for _ in range(40)]; db = [x + rng.randrange(3) for x in nb]
    r = paired_bootstrap_ratio(na, da, nb, db, 500, 7)
    bs = sorted(ev.boot_diffs(na, da, nb, db, 500, 7))
    assert len(bs) == r["n_valid"]
    assert (bs[int(0.025 * len(bs))], bs[min(int(0.975 * len(bs)), len(bs) - 1)]) == tuple(r["ci"])
    assert sum(x <= 0 for x in bs) / len(bs) == r["p"]


def test_empty_reasons_generation_branch():
    rows = [{"case_id": "a", "pred": [], "n_cited": 0, "n_valid": 0, "parse_failure": False},
            {"case_id": "b", "pred": [], "n_cited": 2, "n_valid": 0, "n_filtered": 2, "parse_failure": False},
            {"case_id": "c", "pred": [], "n_cited": 1, "n_valid": 0, "parse_failure": False},
            {"case_id": "d", "pred": ["x"], "n_cited": 1, "n_valid": 1, "parse_failure": False}]
    assert ev.empty_reasons(None, rows) == {"explicit_none": 1, "all_filtered": 1, "all_invalid": 1}


def test_judge_method_stats_definitions():
    je = _load("judge_eval_p2")
    rows = [{"case_id": "a", "pred": ["x", "y", "z"], "gold": ["x"]}, {"case_id": "b", "pred": ["w"], "gold": ["w"]}]
    labs = {"a": {"y": "defensible", "z": "undecidable"}}
    d = je.method_stats(rows, labs, 200, 1)
    assert d["n_pred"] == 4 and d["n_not_in_gold"] == 2 and d["n_defensible"] == 1 and d["n_undecidable"] == 1
    assert d["gold_precision"]["value"] == 0.5
    assert d["adjudicated_precision"]["value"] == 0.75
    assert d["adjudicated_precision_upper"]["value"] == 1.0
    assert d["misuse_rate"]["value"] == 0.0 and d["n_unjudged_not_in_gold"] == 0


def test_fig2_report_mode_has_no_internal_codes():
    fg = _load("fig3_error_decomp_p2")
    res = {k: {"hit": 5, "s1": 1, "s2": 1, "s3": 3, "n_gold": 10} for k, _ in fg.METHODS}
    s = fg.svg(res, report=True)
    for code in ("G1v2", "B11v2", "B8C", "test_rest", "results/", "圖 3", "RRF"):
        assert code not in s
    assert "約束生成（修正停止準則）" in s

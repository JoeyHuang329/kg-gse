from collections import Counter
from kggse.metrics import prf, example_f1, micro_macro_f1, mrr_filtered, recall_at_k, hallucination_profile, paired_bootstrap, holm, bucket_by_train_freq

def test_prf_and_f1():
    assert prf({"a", "b"}, {"a"}) == (0.5, 1.0, 2 / 3)
    assert example_f1([{"a"}, set()], [{"a"}, {"b"}]) == 0.5

def test_micro_macro():
    mi, ma, per = micro_macro_f1([{"a"}, {"a", "b"}], [{"a"}, {"b"}])
    assert abs(mi - 0.8) < 1e-9 and per["b"] == 1.0
    assert set(bucket_by_train_freq(per, Counter({"a": 30, "b": 2}))) == {"head", "tail"}

def test_mrr_filtered():
    assert mrr_filtered(["x", "g1", "g2", "y"], {"g1", "g2"}) == 0.5   # 兩個 gold 前面都只有 1 個非 gold
    assert recall_at_k(["g1", "x", "g2"], {"g1", "g2"}, 2) == 0.5

def test_hallucination():
    h = hallucination_profile(["A", "B", "C", "D"], gold={"A"}, exists_any_version={"A", "B", "C"}, valid_at_tau={"A", "B"})
    assert h == {"H1": 0.25, "H2": 0.25, "H3_candidate": 0.25, "H5_miss": 0.0, "bare_citations": 0}

def test_stats():
    d, ci, p = paired_bootstrap([1.0] * 30, [0.0] * 30, n_boot=500)
    assert d == 1.0 and p == 0.0
    assert holm({"x": 0.01, "y": 0.04, "z": 0.2}) == {"x": True, "y": False, "z": False}

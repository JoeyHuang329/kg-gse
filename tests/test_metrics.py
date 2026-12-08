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


# ---- 4-1：tail、比例型 bootstrap、Wilson、κ、解析失敗率（63 §1.9、62 §6–7） ----
import math
from kggse.metrics import tail_labels, tail_f1, paired_bootstrap_ratio, wilson_ci, cohen_kappa, parse_failure_rate


def test_tail_labels_by_concept_ties_kept_together():
    freq = Counter({"c1": 10, "c2": 3, "c3": 3, "c4": 1})
    concept_of = {"A@2/a1": "c1", "A@2/a2": "c2", "A@2/a3": "c3", "A@2/a4": "c4", "A@2/a5": None}
    tail, info = tail_labels(freq, ["A@2/a1", "A@2/a2", "A@2/a3", "A@2/a4", "A@2/a5", "A@2/a5"], concept_of)
    # 頻率：a5=0、a4=1、a2=3、a3=3、a1=10；n=5 → 第 3 個的頻率＝3 → a2、a3 同頻一起進來
    assert tail == {"A@2/a5", "A@2/a4", "A@2/a2", "A@2/a3"}
    assert info["frac"] == 0.8 and info["cutoff_freq"] == 3 and info["n_zero"] == 1


def test_tail_labels_maps_old_version_freq_via_concept():
    # train 只見過舊版 a7（concept c7）；test 的新版 a8 同 concept → 頻率 5，不是 0
    tail, info = tail_labels(Counter({"c7": 5, "c9": 1}), ["B@2/a8", "B@2/a9"], {"B@2/a8": "c7", "B@2/a9": "c9"})
    assert tail == {"B@2/a9"} and info["frac"] == 0.5


def test_tail_f1_small_example():
    tail = {"t1", "t2"}
    preds = [{"t1", "h"}, {"t2"}, set()]
    golds = [{"t1"}, {"h"}, {"t2"}]
    # 只看 tail：tp=1（t1）、fp=1（案 2 的 t2）、fn=1（案 3 的 t2）→ 2/(2+1+1)
    assert tail_f1(preds, golds, tail) == 0.5
    assert math.isnan(tail_f1([{"h"}], [{"h"}], tail))


def test_paired_bootstrap_direction():
    d, _, p = paired_bootstrap([0.0] * 30, [1.0] * 30, n_boot=200, lower_is_better=True)
    assert d == -1.0 and p == 0.0
    _, _, p2 = paired_bootstrap([0.0] * 30, [1.0] * 30, n_boot=200)
    assert p2 == 1.0


def test_paired_bootstrap_ratio_pooled_and_skips():
    # a：Σnum/Σden = 1/10；b：5/10 → a 較低（越低越好）
    num_a, den_a = [1, 0, 0, 0, 0], [2, 2, 2, 2, 2]
    num_b, den_b = [1, 1, 1, 1, 1], [2, 2, 2, 2, 2]
    r = paired_bootstrap_ratio(num_a, den_a, num_b, den_b, n_boot=300, seed=1, lower_is_better=True)
    assert abs(r["diff"] - (0.1 - 0.5)) < 1e-12 and r["p"] == 0.0 and r["n_valid"] == 300
    # 分母都是 0 的重抽樣本要略過並計數：只有 1 案有引用 → 很多重抽樣本兩邊分母皆 0
    r2 = paired_bootstrap_ratio([1, 0], [1, 0], [0, 0], [1, 0], n_boot=400, seed=0)
    assert r2["n_skipped_both_zero"] > 0 and r2["n_valid"] + r2["n_skipped_both_zero"] + r2["n_skipped_one_zero"] == 400
    r3 = paired_bootstrap_ratio([1, 0], [1, 0], [0, 0], [0, 1], n_boot=400, seed=0)
    assert r3["n_skipped_one_zero"] > 0


def test_wilson_ci_edges():
    lo, hi = wilson_ci(0, 20)
    assert lo == 0.0 and 0.15 < hi < 0.18           # 0/20 → 約 (0, 0.161)
    lo, hi = wilson_ci(20, 20)
    assert hi == 1.0 and 0.82 < lo < 0.85
    lo, hi = wilson_ci(10, 20)
    assert abs((lo + hi) / 2 - 0.5) < 1e-9 and abs(lo - 0.2993) < 1e-3
    assert wilson_ci(0, 0) == (0.0, 1.0)


def test_cohen_kappa_examples():
    assert cohen_kappa([1, 0, 1, 1], [1, 0, 1, 1]) == 1.0
    assert cohen_kappa([1, 1, 0, 0], [1, 0, 1, 0]) == 0.0
    assert cohen_kappa(["y"] * 3, ["y"] * 3) == 1.0          # 期望一致率 1、完全一致
    assert abs(cohen_kappa([1, 1, 1, 0], [1, 1, 0, 0]) - 0.5) < 1e-12


def test_parse_failure_rate():
    assert parse_failure_rate([["a1"], [], None, {"parsed": ["a2"]}, {"citations": []}]) == 0.6
    assert math.isnan(parse_failure_rate([]))

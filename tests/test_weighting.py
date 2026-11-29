import numpy as np
from kggse.weighting import distribution, tvd, coverage_gaps, poststrat_weights, n_eff, weighted_mean_ci

def test_poststrat_recovers_frame_mean():
    frame = ["墜落"] * 50 + ["感電"] * 50
    sample = ["墜落"] * 90 + ["感電"] * 10
    vals = [1.0] * 90 + [0.0] * 10           # 墜落都對、感電都錯
    w = poststrat_weights(sample, frame, cap=20)
    est, lo, hi = weighted_mean_ci(vals, sample, w, B=200)
    assert abs(est - 0.5) < 1e-9 and np.mean(vals) == 0.9
    assert n_eff(w) < len(sample)
    assert abs(tvd(distribution(frame), distribution(sample)) - 0.4) < 1e-9

def test_gaps_and_cap():
    frame = ["A"] * 10 + ["B"] * 10 + ["C"] * 80
    sample = ["A"] * 9 + ["B"] * 1
    assert coverage_gaps(distribution(frame), distribution(sample)) == ["C"]
    w = poststrat_weights(sample, frame, cap=3)
    assert w.max() / w.min() <= 9 + 1e-9

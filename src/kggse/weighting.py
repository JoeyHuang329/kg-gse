"""以事故母體（公開網）評估樣本代表性，並做事後分層加權（post-stratification）。

stratum(case) 例：(年, 災害類型, 行業大類字母)。母體分布 P_F(s)、樣本分布 P_S(s)。
- 代表性：總變異距離 TVD = ½ Σ_s |P_F(s) − P_S(s)|；母體中有、樣本中沒有的層 → coverage gap（無法加權補救，只能報告）。
- 權重：w_s = P_F(s) / P_S(s)，截斷在 [1/cap, cap]，再正規化使平均為 1。
- 有效樣本數：n_eff = (Σw)² / Σw²（權重越不均，n_eff 越小，CI 越寬）。
- 加權指標：Σ w_i m_i / Σ w_i；CI 用「層內重抽」的 bootstrap（保持層的大小）。
"""
from __future__ import annotations
from collections import Counter
import numpy as np


def distribution(strata: list) -> dict:
    c = Counter(strata)
    n = sum(c.values())
    return {k: v / n for k, v in c.items()}


def tvd(pf: dict, ps: dict) -> float:
    keys = set(pf) | set(ps)
    return 0.5 * sum(abs(pf.get(k, 0.0) - ps.get(k, 0.0)) for k in keys)


def coverage_gaps(pf: dict, ps: dict, min_share: float = 0.0) -> list:
    return sorted((k for k, v in pf.items() if v > min_share and k not in ps), key=lambda k: -pf[k])


def poststrat_weights(sample_strata: list, frame_strata: list, cap: float = 5.0) -> np.ndarray:
    pf, ps = distribution(frame_strata), distribution(sample_strata)
    w = np.array([pf.get(s, 0.0) / ps[s] for s in sample_strata], dtype=float)
    w = np.clip(w, 1.0 / cap, cap)
    return w / w.mean()


def n_eff(w: np.ndarray) -> float:
    return float(w.sum() ** 2 / (w ** 2).sum())


def weighted_mean_ci(values: list, strata: list, w: np.ndarray, B: int = 2000, seed: int = 0) -> tuple:
    v = np.asarray(values, dtype=float)
    est = float((w * v).sum() / w.sum())
    rng = np.random.default_rng(seed)
    groups = {}
    for i, s in enumerate(strata):
        groups.setdefault(s, []).append(i)
    idx_lists = [np.array(g) for g in groups.values()]
    boots = []
    for _ in range(B):
        idx = np.concatenate([rng.choice(g, size=len(g), replace=True) for g in idx_lists])
        boots.append((w[idx] * v[idx]).sum() / w[idx].sum())
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return est, float(lo), float(hi)

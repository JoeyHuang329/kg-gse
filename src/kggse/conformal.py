"""Conformal Risk Control：控制可引用條文集合的期望偽陰性率（FNR）。"""
from __future__ import annotations
import numpy as np

def fnr(pred: set, gold: set) -> float:
    return 0.0 if not gold else len(gold - pred) / len(gold)

def predict_set(q: dict, lam: float) -> set:
    """q: {provision_id: 校準後適用機率}；λ 越大集合越大。"""
    return {p for p, v in q.items() if v >= 1.0 - lam}

def crc_lambda(cal_q: list[dict], cal_gold: list[set], alpha: float, grid=None, B: float = 1.0):
    """回傳 (λ̂, feasible)。gold 不在候選中的條文永遠算漏掉 → 若 λ_max 仍不達標則 infeasible。"""
    n = len(cal_q)
    grid = np.linspace(0, 1, 201) if grid is None else np.asarray(grid)
    for lam in grid:
        r = np.mean([fnr(predict_set(q, lam), g) for q, g in zip(cal_q, cal_gold)])
        if n / (n + 1) * r + B / (n + 1) <= alpha:
            return float(lam), True
    return float(grid[-1]), False

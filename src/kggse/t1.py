"""T1 訓練與評估的共用元件（4-3；62 §4、§6；04 MVS v2）。

- 負例：RRF 前 K 中的非 gold ＋ 同章節兄弟條文（同版本同章；沒有章名時取條號 ±5），每個正例 8 個（62 §4）。
- 集合：top-k（k 以 val_tune 的 example-F1 選）與 Platt（calib）→ CRC（α＝0.1，不可行改 0.2；C7）。
- 指標：example-F1、macro-F1（該 split gold 中出現過的條文）、tail-F1、平均集合大小、實際 FNR。
所有函式都不碰 test（呼叫端負責 CC-1）。
"""
from __future__ import annotations
import math, random
from collections import defaultdict
from typing import Iterable, Mapping, Sequence

import numpy as np

from .conformal import crc_lambda, fnr
from .metrics import example_f1, micro_macro_f1, tail_f1


# ---------------- 負例 ----------------
def sibling_index(articles: Iterable[Mapping]) -> dict[str, list[str]]:
    """Article 節點（node_id、version、chapter、article）→ {條文 ID: 同章節兄弟（不含自己）}。
    有章名：同版本同章；沒有章名：同版本、條號差 ≤ 5。"""
    by_ch: dict[tuple, list] = defaultdict(list)
    by_ver: dict[str, list] = defaultdict(list)
    for a in articles:
        if a.get("chapter"):
            by_ch[(a["version"], a["chapter"])].append(a["node_id"])
        by_ver[a["version"]].append((a.get("article") or 0, a["node_id"], a.get("chapter") or ""))
    out: dict[str, list[str]] = {}
    for ids in by_ch.values():
        for x in ids:
            out[x] = [y for y in ids if y != x]
    for v, lst in by_ver.items():
        for n, x, ch in lst:
            if not ch:
                out[x] = [y for m, y, _ in lst if y != x and abs(m - n) <= 5]
    return out


def negative_pool(topk: Sequence[str], gold: set, siblings: Mapping[str, list[str]], universe: set) -> list[str]:
    """前 K 的非 gold ∪ gold 的兄弟條文（限該案全集、非 gold）；排序固定。"""
    pool = {a for a in topk if a not in gold}
    for g in gold:
        pool |= {s for s in siblings.get(g, ()) if s in universe and s not in gold}
    return sorted(pool)


def sample_negatives(pool: Sequence[str], n_pos: int, per_pos: int, rng: random.Random) -> list[str]:
    k = min(len(pool), n_pos * per_pos)
    return rng.sample(list(pool), k)


# ---------------- Platt 與 CRC ----------------
def platt_fit(scores: Sequence[float], labels: Sequence[int], iters: int = 100, l2: float = 1e-6) -> tuple[float, float]:
    """q = σ(a·s + b)：以 Newton 法最大化對數概似（加極小 L2 避免完全可分時發散）。分數先標準化，回傳原尺度的 (a, b)。"""
    s = np.asarray(scores, float)
    y = np.asarray(labels, float)
    mu, sd = s.mean(), s.std() or 1.0
    x = (s - mu) / sd
    w = np.zeros(2)                                  # [a', b']
    X = np.stack([x, np.ones_like(x)], 1)
    for _ in range(iters):
        p = 1 / (1 + np.exp(-(X @ w)))
        g = X.T @ (p - y) + l2 * w
        H = (X * (p * (1 - p))[:, None]).T @ X + l2 * np.eye(2)
        step = np.linalg.solve(H, g)
        w -= step
        if np.abs(step).max() < 1e-10:
            break
    a = w[0] / sd
    return float(a), float(w[1] - a * mu)


def platt_q(scores: Mapping[str, float], a: float, b: float) -> dict[str, float]:
    return {k: float(1 / (1 + math.exp(-(a * v + b)))) for k, v in scores.items()}


def topk_set(scores: Mapping[str, float], k: int) -> set:
    return set(sorted(scores, key=lambda x: (-scores[x], x))[:k])


def choose_k(scores_by_case: Sequence[Mapping[str, float]], golds: Sequence[set], ks=range(1, 11)) -> tuple[int, dict]:
    """val_tune 上 example-F1 最佳的 k（同分取較小的 k）。"""
    f = {k: example_f1([topk_set(s, k) for s in scores_by_case], golds) for k in ks}
    best = max(f, key=lambda k: (f[k], -k))
    return best, f


def crc_sets(cal_scores, cal_golds, eval_scores, alpha: float = 0.1, fallback: float = 0.2) -> dict:
    """Platt（calib）→ CRC（calib）→ 套用到 eval。cal_golds＝全部 gold（候選外的 gold 永遠算漏掉）。
    α 不可行 → 改 fallback（C7），記錄原因。"""
    xs, ys = [], []
    for s, g in zip(cal_scores, cal_golds):
        for k, v in s.items():
            xs.append(v); ys.append(int(k in g))
    a, b = platt_fit(xs, ys)
    cal_q = [platt_q(s, a, b) for s in cal_scores]
    lam, ok = crc_lambda(cal_q, cal_golds, alpha)
    used = alpha
    if not ok:
        used = fallback
        lam, ok = crc_lambda(cal_q, cal_golds, fallback)
    thr = 1.0 - lam
    cal_sets = [{k for k, v in q.items() if v >= thr} for q in cal_q]
    ev_sets = [{k for k, v in platt_q(s, a, b).items() if v >= thr} for s in eval_scores]
    return {"platt": (a, b), "lambda": lam, "alpha": used, "feasible": ok, "alpha_requested": alpha,
            "fallback_used": used != alpha, "cal_sets": cal_sets, "eval_sets": ev_sets,
            "cal_fnr": float(np.mean([fnr(p, g) for p, g in zip(cal_sets, cal_golds)]))}


def set_metrics(preds: Sequence[set], golds: Sequence[set], tail: set) -> dict:
    labels = set().union(*golds) if golds else set()
    _, macro, _ = micro_macro_f1(list(preds), list(golds), labels=labels)
    return {"ex_f1": example_f1(list(preds), list(golds)), "macro_f1": macro, "tail_f1": tail_f1(preds, golds, tail),
            "avg_size": float(np.mean([len(p) for p in preds])),
            "fnr": float(np.mean([fnr(p, g) for p, g in zip(preds, golds)]))}

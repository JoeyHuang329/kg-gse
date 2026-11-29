"""T1／T3 指標與成對統計檢定。"""
from __future__ import annotations
import random, statistics as st
from collections import Counter, defaultdict

def prf(pred: set, gold: set):
    tp = len(pred & gold)
    p = tp / len(pred) if pred else (1.0 if not gold else 0.0)
    r = tp / len(gold) if gold else 1.0
    f = 0.0 if p + r == 0 else 2 * p * r / (p + r)
    return p, r, f

def example_f1(preds: list[set], golds: list[set]) -> float:
    return st.mean(prf(p, g)[2] for p, g in zip(preds, golds))

def micro_macro_f1(preds, golds, labels=None):
    tp, fp, fn = Counter(), Counter(), Counter()
    for p, g in zip(preds, golds):
        for x in p & g: tp[x] += 1
        for x in p - g: fp[x] += 1
        for x in g - p: fn[x] += 1
    labels = labels or set(tp) | set(fn)
    T, P, N = sum(tp.values()), sum(fp.values()), sum(fn.values())
    micro = 0.0 if T == 0 else 2 * T / (2 * T + P + N)
    per = {l: (0.0 if tp[l] == 0 else 2 * tp[l] / (2 * tp[l] + fp[l] + fn[l])) for l in labels}
    return micro, (st.mean(per.values()) if per else 0.0), per

def bucket_by_train_freq(per_label_f1: dict, train_freq: Counter, edges=((20, "head"), (5, "torso"), (1, "tail"), (0, "zero-shot"))):
    out = defaultdict(list)
    for l, f in per_label_f1.items():
        n = train_freq.get(l, 0)
        name = next(nm for th, nm in edges if n >= th)
        out[name].append(f)
    return {k: (st.mean(v), len(v)) for k, v in out.items()}

def mrr_filtered(ranked: list[str], gold: set) -> float:
    """filtered：每個 gold 的名次只計算排在它前面的『非 gold』項目；回傳所有 gold 的平均倒數名次。"""
    if not gold: return float("nan")
    rr, nongold_before = [], 0
    for x in ranked:
        if x in gold: rr.append(1.0 / (nongold_before + 1))
        else: nongold_before += 1
    rr += [0.0] * (len(gold) - len(rr))
    return st.mean(rr)

def recall_at_k(ranked: list[str], gold: set, k: int) -> float:
    return float("nan") if not gold else len(set(ranked[:k]) & gold) / len(gold)

def hallucination_profile(cited: list[str], gold: set, exists_any_version: set, valid_at_tau: set, bare_citations: int = 0):
    """H1 捏造、H2 版本錯、H3* 有效但非 gold（需人工確認才是真 H3）、H5 遺漏；以引用次數為分母。"""
    n = max(len(cited), 1)
    h1 = sum(c not in exists_any_version for c in cited)
    h2 = sum(c in exists_any_version and c not in valid_at_tau for c in cited)
    h3s = sum(c in valid_at_tau and c not in gold for c in cited)
    h5 = len(gold - set(cited)) / len(gold) if gold else 0.0
    return {"H1": h1 / n, "H2": h2 / n, "H3_candidate": h3s / n, "H5_miss": h5, "bare_citations": bare_citations}

def paired_bootstrap(a: list[float], b: list[float], n_boot: int = 10000, seed: int = 0):
    """回傳 (mean(a−b), 95% CI, 單尾 p 值≈P(diff≤0))。a、b 為同一批案件的逐案指標。"""
    rng = random.Random(seed); d = [x - y for x, y in zip(a, b)]; n = len(d)
    boots = sorted(st.mean(d[rng.randrange(n)] for _ in range(n)) for _ in range(n_boot))
    return st.mean(d), (boots[int(0.025 * n_boot)], boots[int(0.975 * n_boot)]), sum(x <= 0 for x in boots) / n_boot

def holm(pvals: dict[str, float], alpha: float = 0.05) -> dict[str, bool]:
    order = sorted(pvals, key=pvals.get); m = len(order); rej = {}; stop = False
    for i, k in enumerate(order):
        if not stop and pvals[k] <= alpha / (m - i): rej[k] = True
        else: stop = True; rej[k] = False
    return rej

"""T1／T3 指標與成對統計檢定。"""
from __future__ import annotations
import math, random, statistics as st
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

def paired_bootstrap(a: list[float], b: list[float], n_boot: int = 10000, seed: int = 0, lower_is_better: bool = False):
    """回傳 (mean(a−b), 95% CI, 單尾 p 值)。a、b 為同一批案件的逐案指標。
    假設方向：lower_is_better=False 時 H1 為「a 較大」，p≈P(diff≤0)；True 時 H1 為「a 較小」，p≈P(diff≥0)。"""
    rng = random.Random(seed); d = [x - y for x, y in zip(a, b)]; n = len(d)
    boots = sorted(st.mean(d[rng.randrange(n)] for _ in range(n)) for _ in range(n_boot))
    p = sum((x >= 0) if lower_is_better else (x <= 0) for x in boots) / n_boot
    return st.mean(d), (boots[int(0.025 * n_boot)], boots[int(0.975 * n_boot)]), p


def _ratio(num, den, idx):
    dn = sum(den[i] for i in idx)
    return None if dn == 0 else sum(num[i] for i in idx) / dn


def paired_bootstrap_ratio(num_a, den_a, num_b, den_b, n_boot: int = 10000, seed: int = 0, lower_is_better: bool = False) -> dict:
    """比例型指標（例：不在 gold 的引用率＝Σ不在 gold 的引用／Σ有效引用）的案件層級成對 bootstrap。
    每次重抽案件後算 Σnum/Σden 的差（a − b）。逐案比例在「沒有引用」的案件上無法定義，所以不能用 paired_bootstrap。
    重抽樣本中兩邊分母都是 0 → 略過並計數（n_skipped_both_zero）；只有一邊是 0 → 比例無法定義，也略過並另外計數。
    CI 與 p 只用有效的重抽樣本。p 的方向同 paired_bootstrap（lower_is_better=True：p≈P(diff≥0)）。"""
    n = len(num_a)
    assert len(den_a) == len(num_b) == len(den_b) == n, "四個序列必須同長（同一批案件）"
    full = list(range(n))
    ra, rb = _ratio(num_a, den_a, full), _ratio(num_b, den_b, full)
    diff = None if ra is None or rb is None else ra - rb
    rng = random.Random(seed)
    boots, both0, one0 = [], 0, 0
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in range(n)]
        xa, xb = _ratio(num_a, den_a, idx), _ratio(num_b, den_b, idx)
        if xa is None and xb is None:
            both0 += 1
        elif xa is None or xb is None:
            one0 += 1
        else:
            boots.append(xa - xb)
    boots.sort()
    m = len(boots)
    ci = (boots[int(0.025 * m)], boots[min(int(0.975 * m), m - 1)]) if m else (float("nan"), float("nan"))
    p = (sum((x >= 0) if lower_is_better else (x <= 0) for x in boots) / m) if m else float("nan")
    return {"ratio_a": ra, "ratio_b": rb, "diff": diff, "ci": ci, "p": p, "n_valid": m,
            "n_skipped_both_zero": both0, "n_skipped_one_zero": one0}


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """比例 k/n 的 Wilson 分數區間（預設 95%）；k=0、k=n 也有定義；n=0 → (0, 1)。"""
    if n == 0:
        return 0.0, 1.0
    ph = k / n
    den = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / den
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return max(0.0, c - h), min(1.0, c + h)


def cohen_kappa(a: list, b: list) -> float:
    """兩位評分者在同一批項目上的 Cohen's κ。期望一致率＝1（兩人都只用同一個類別）時：完全一致回傳 1.0，否則 0.0。"""
    assert len(a) == len(b) and a, "兩個評分序列必須同長且非空"
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    if pe == 1.0:
        return 1.0 if po == 1.0 else 0.0
    return (po - pe) / (1 - pe)


def parse_failure_rate(outputs) -> float:
    """B8／B12：解析不出任何條號的案件比例。每個元素是該案解析出的條號集合（list／set），
    或含 "parsed"／"citations" 鍵的 dict；None、空集合都算失敗。"""
    outputs = list(outputs)
    if not outputs:
        return float("nan")
    def parsed(o):
        if isinstance(o, dict):
            o = o.get("parsed", o.get("citations"))
        return bool(o)
    return sum(not parsed(o) for o in outputs) / len(outputs)


def tail_labels(train_concept_freq: Counter, test_labels, concept_of: dict) -> tuple[set, dict]:
    """tail＝test gold 條文中，train 頻率（以 concept 計；沒有 concept 或 train 沒出現＝0）的後 50%（62 §6）。
    依頻率由低到高排序，切點落在第 ceil(n/2) 個條文的頻率；與切點頻率相同的條文全部一起歸入（不切開），
    所以實際比例可能 > 50%，回報在 info["frac"]。
    回傳 (tail 集合, info)；info：n_labels、n_tail、frac、cutoff_freq、n_zero。"""
    labels = sorted(set(test_labels))
    if not labels:
        return set(), {"n_labels": 0, "n_tail": 0, "frac": float("nan"), "cutoff_freq": None, "n_zero": 0}
    freq = {l: train_concept_freq.get(concept_of.get(l), 0) if concept_of.get(l) else 0 for l in labels}
    ordered = sorted(freq.values())
    cutoff = ordered[math.ceil(len(labels) / 2) - 1]
    tail = {l for l, f in freq.items() if f <= cutoff}
    return tail, {"n_labels": len(labels), "n_tail": len(tail), "frac": len(tail) / len(labels),
                  "cutoff_freq": cutoff, "n_zero": sum(1 for f in freq.values() if f == 0)}


def tail_f1(preds: list[set], golds: list[set], tail: set) -> float:
    """只保留 tail 中的 gold 與預測，計算 micro-F1（62 §6）。tail 中沒有任何 gold 也沒有任何預測 → nan。"""
    tp = fp = fn = 0
    for p, g in zip(preds, golds):
        p, g = set(p) & tail, set(g) & tail
        tp += len(p & g); fp += len(p - g); fn += len(g - p)
    den = 2 * tp + fp + fn
    return float("nan") if den == 0 else 2 * tp / den


def holm(pvals: dict[str, float], alpha: float = 0.05) -> dict[str, bool]:
    order = sorted(pvals, key=pvals.get); m = len(order); rej = {}; stop = False
    for i, k in enumerate(order):
        if not stop and pvals[k] <= alpha / (m - i): rej[k] = True
        else: stop = True; rej[k] = False
    return rej

"""T1 召回（61 §3.2、62 §4、04 §2）：B0、B1（BM25）、代碼共現、B2（句向量）、RRF。

所有方法都只在「該案的候選全集」內排序（全集外的條文不可能出現）。統計（B0、共現）只用 train，以 concept 計數，
再映射到該案全集中同 concept 的條文（舊版條文的統計可以傳到新版對應條文）。
"""
from __future__ import annotations
import math
from collections import Counter, defaultdict
from typing import Iterable, Mapping, Sequence

import numpy as np

from .textnorm import norm_text


# ---------------- BM25（字元二元組；Okapi，k1=1.5、b=0.75） ----------------
def char_bigrams(text: str) -> list[str]:
    t = "".join(norm_text(text).split())
    return [t[i:i + 2] for i in range(len(t) - 1)] or ([t] if t else [])


class BM25:
    """以 scipy 稀疏矩陣實作的 Okapi BM25（避免額外相依；與 rank_bm25 的 BM25Okapi 相同公式，idf 下限 0）。"""

    def __init__(self, ids: Sequence[str], texts: Sequence[str], k1: float = 1.5, b: float = 0.75):
        from scipy.sparse import csr_matrix
        self.ids = list(ids)
        self.pos = {d: i for i, d in enumerate(self.ids)}
        vocab: dict[str, int] = {}
        rows, cols, vals = [], [], []
        dl = np.zeros(len(self.ids))
        for i, t in enumerate(texts):
            c = Counter(char_bigrams(t))
            dl[i] = sum(c.values())
            for g, n in c.items():
                rows.append(i); cols.append(vocab.setdefault(g, len(vocab))); vals.append(n)
        self.vocab = vocab
        tf = csr_matrix((vals, (rows, cols)), shape=(len(self.ids), len(vocab)), dtype=np.float64)
        df = np.bincount(cols, minlength=len(vocab)) if cols else np.zeros(len(vocab))
        n = len(self.ids)
        self.idf = np.maximum(np.log((n - df + 0.5) / (df + 0.5) + 1.0), 0.0)
        avg = dl.mean() if n else 1.0
        tf = tf.tocoo()
        norm = k1 * (1 - b + b * dl[tf.row] / max(avg, 1e-9))
        w = tf.data * (k1 + 1) / (tf.data + norm)
        self.W = csr_matrix((w, (tf.row, tf.col)), shape=tf.shape).tocsc()

    def scores(self, query: str) -> np.ndarray:
        js = sorted({self.vocab[g] for g in char_bigrams(query) if g in self.vocab})   # 查詢中重複的詞只計一次
        if not js:
            return np.zeros(len(self.ids))
        return np.asarray(self.W[:, js] @ self.idf[js]).ravel()


# ---------------- 統計（只用 train；以 concept 計數） ----------------
def concept_freq(train: Iterable[Mapping]) -> Counter:
    """concept → 在 train 的 gold_specific 中出現的案件數。"""
    c = Counter()
    for x in train:
        c.update({x["concepts"][a] for a in x["gold_specific"] if x["concepts"].get(a)})
    return c


class Cooccurrence:
    """04 §2：score(p) = log((n(p,type)+απ(p))/(n(type)+α)) + log((n(p,medium)+απ(p))/(n(medium)+α))，α=5。
    p 以 concept 計；type＝災害類型代碼（accident_code），medium＝媒介物代碼（agent_code）。代碼缺 → n=0（該項退化為 log π(p)）。
    π(p)＝(n(p)+0.5)/(N+0.5·|C|)（加 0.5 平滑，避免 train 沒出現的 concept 得 −∞；N＝train gold concept 出現總數）。"""

    def __init__(self, train: Iterable[Mapping], alpha: float = 5.0):
        train = list(train)
        self.alpha = alpha
        self.n_p = concept_freq(train)
        self.n_type, self.n_med = Counter(), Counter()
        self.n_p_type, self.n_p_med = defaultdict(Counter), defaultdict(Counter)
        for x in train:
            cs = {x["concepts"][a] for a in x["gold_specific"] if x["concepts"].get(a)}
            t, m = x.get("accident_code"), x.get("agent_code")
            if t is not None:
                self.n_type[t] += 1
                self.n_p_type[t].update(cs)
            if m is not None:
                self.n_med[m] += 1
                self.n_p_med[m].update(cs)
        self.N = sum(self.n_p.values())
        self.C = len(self.n_p)

    def prior(self, concept: str | None) -> float:
        n = self.n_p.get(concept, 0) if concept else 0
        return (n + 0.5) / (self.N + 0.5 * max(self.C, 1))

    def score(self, concept: str | None, type_code, medium_code) -> float:
        a, pi = self.alpha, self.prior(concept)
        nt = self.n_p_type[type_code].get(concept, 0) if (type_code is not None and concept) else 0
        nm = self.n_p_med[medium_code].get(concept, 0) if (medium_code is not None and concept) else 0
        return (math.log((nt + a * pi) / (self.n_type.get(type_code, 0) + a)) +
                math.log((nm + a * pi) / (self.n_med.get(medium_code, 0) + a)))


def group_folds(cases: Iterable[Mapping], n_folds: int = 5, seed: int = 20261127, key: str = "dup_group") -> dict[str, int]:
    """CC-25：依 dup_group 分折（同一組整組落在同一折）→ {case_id: 折號}。組別排序後以 seed 洗牌，輪流分配。"""
    import random
    cases = list(cases)
    groups = sorted({c.get(key) or c["case_id"] for c in cases})
    random.Random(seed).shuffle(groups)
    g2f = {g: i % n_folds for i, g in enumerate(groups)}
    return {c["case_id"]: g2f[c.get(key) or c["case_id"]] for c in cases}


# ---------------- 排序與融合 ----------------
def rank(cands: Sequence[str], scores: Sequence[float]) -> dict[str, int]:
    """分數由高到低（同分依 ID），名次從 1 起。"""
    order = sorted(range(len(cands)), key=lambda i: (-scores[i], cands[i]))
    return {cands[i]: r + 1 for r, i in enumerate(order)}


def rrf(ranks: Mapping[str, Mapping[str, int]], k: int = 60) -> dict[str, float]:
    """ranks：{方法: {條文: 名次}} → {條文: Σ 1/(k+名次)}（缺名次的方法不計）。"""
    out: dict[str, float] = defaultdict(float)
    for r in ranks.values():
        for d, n in r.items():
            out[d] += 1.0 / (k + n)
    return dict(out)


def recall_at(ranked: Sequence[str], gold: Iterable[str], k: int) -> float:
    g = set(gold)
    return float("nan") if not g else len(set(ranked[:k]) & g) / len(g)


def stratified_recall(rankings: Mapping[str, Mapping[str, Sequence[str]]], golds: Mapping[str, Iterable[str]],
                      ks: Sequence[int], keep=None, cases: Iterable[str] | None = None) -> dict:
    """rankings：{方法: {case_id: 排序}}；golds：{case_id: gold 集合}。keep(gold_id) 決定該層要算的 gold（例：只算 tail）；
    該層沒有任何 gold 的案件不計。回傳 {方法: {"R@k": 平均, …, "n_cases": n}}。"""
    out = {}
    ids = list(cases) if cases is not None else list(golds)
    for m, rk in rankings.items():
        vals = {k: [] for k in ks}
        for cid in ids:
            g = {a for a in golds[cid] if keep is None or keep(a)}
            if not g:
                continue
            for k in ks:
                vals[k].append(len(set(rk[cid][:k]) & g) / len(g))
        n = len(vals[ks[0]])
        out[m] = {**{f"R@{k}": (round(sum(v) / n, 4) if n else None) for k, v in vals.items()}, "n_cases": n}
    return out

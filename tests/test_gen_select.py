"""gen_select.select_citations 的第二階段修改（74 §2.2；W-03）：min_k、empty_reason。假計分函式，不需要 GPU。"""
from __future__ import annotations
import hashlib, math, random

import pytest

from kggse.gen_select import select_citations


class Tok:
    """假的切詞器：每個字一個 token。"""
    class _R:
        def __init__(self, ids):
            self.input_ids = ids

    def __call__(self, text, add_special_tokens=False):
        return self._R([ord(ch) for ch in text])


def make_scorer(seed: int, end_bonus: float = 0.0):
    """確定性的假計分：log p(cont | prefix) 由 (seed, prefix, cont) 的雜湊決定；end_bonus 加在結束選項上。"""
    def f(model, tok, prefix, conts):
        out = []
        for c in conts:
            h = int(hashlib.sha256(f"{seed}|{prefix}|{c}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
            out.append(-5.0 * h + (end_bonus if c.startswith("〔") else 0.0))
        return out
    return f


CANDS = [f"職業安全衛生設施規則第{n}條" for n in (19, 21, 224, 225, 281, 286)]


# ---- 第一階段（commit 6875ea5）的 select_citations，逐字複製，作為回歸基準 ----
import torch  # noqa: E402  （原函式的 import 環境）
from kggse.gen_select import continuation_logprobs  # noqa: E402,F401


def _select_v1(model, tok, context: str, cands: list[str], q: dict[str, float], eta: float,
                     domain_prefix: str = "適用條文：<cite>", open_tag: str = "<cite>", close_tag: str = "</cite>",
                     end_option: str = "〔無其他適用條文〕", q_end: float = 0.5, max_k: int = 8, use_pmi: bool = True,
                     scorer=None, lm_norm: str = "sum", stop_rule: str = "end_option"):
    """逐槽選擇條文，直到「結束選項」勝出（或達 max_k）。回傳 (chosen, trace)。
    scorer：計分函式（預設 continuation_logprobs；run_t3 用 continuation_logprobs_cached）。
    lm_norm：sum（逐 token 加總，預設）｜mean（LM 與 domain 的 log p 都除以續寫的 token 數；候選與結束選項相同；CC-30 b）。
    stop_rule：end_option（結束選項勝出才停）｜q_threshold（另外：最佳候選的 q < q_end 也停；CC-30 備案）。
    trace：每槽 {"opts": {選項: [lm, dom, prior, n_tok]}, "pick": 選項或 None}（lm、dom 已依 lm_norm 處理；PMI＝lm−dom）。"""
    scorer = scorer or continuation_logprobs
    if lm_norm not in ("sum", "mean") or stop_rule not in ("end_option", "q_threshold"):
        raise ValueError(f"lm_norm={lm_norm} stop_rule={stop_rule}")
    chosen, trace = [], []
    dom_cache: dict[str, float] = {}
    ntok: dict[str, int] = {}

    def n_of(o):
        if o not in ntok:
            ntok[o] = len(tok(o + close_tag, add_special_tokens=False).input_ids)
        return ntok[o]
    while len(chosen) < max_k:
        remaining = [c for c in cands if c not in chosen]
        options = remaining + [end_option]
        prefix = context + "".join(f"{open_tag}{c}{close_tag}" for c in chosen) + open_tag
        lm = scorer(model, tok, prefix, [o + close_tag for o in options])
        if lm_norm == "mean":
            lm = [v / n_of(o) for v, o in zip(lm, options)]
        dom = [0.0] * len(options)
        if use_pmi:
            need = [o for o in options if o not in dom_cache]
            for o, v in zip(need, scorer(model, tok, domain_prefix, [o + close_tag for o in need])):
                dom_cache[o] = v / n_of(o) if lm_norm == "mean" else v
            dom = [dom_cache[o] for o in options]
        prior = [eta * math.log(max(q[c], 1e-6)) for c in remaining] + [eta * math.log(q_end)]
        total = [a - d + b for a, d, b in zip(lm, dom, prior)]
        best = max(range(len(options)), key=lambda i: total[i])
        pick = options[best]
        if pick != end_option and stop_rule == "q_threshold" and q[pick] < q_end:
            pick = end_option
        trace.append({"opts": {o: [round(a, 4), round(d, 4), round(b, 4), n_of(o)] for o, a, d, b in zip(options, lm, dom, prior)},
                      "pick": None if pick == end_option else pick})
        if pick == end_option:
            break
        chosen.append(pick)
    return chosen, trace


def _strip(trace):
    return [{k: v for k, v in t.items() if k != "empty_reason"} for t in trace]


@pytest.mark.parametrize("seed", range(40))
@pytest.mark.parametrize("lm_norm,stop_rule", [("sum", "end_option"), ("mean", "end_option"), ("mean", "q_threshold")])
def test_min_k0_identical_to_phase1(seed, lm_norm, stop_rule):
    rng = random.Random(seed)
    cands = CANDS[: rng.randint(1, len(CANDS))]
    q = {c: rng.uniform(0.01, 0.99) for c in cands}
    kw = dict(eta=rng.choice([0.0, 1.0, 4.0]), q_end=rng.choice([0.2, 0.5]), max_k=min(len(cands), 8),
              scorer=make_scorer(seed, end_bonus=rng.choice([0.0, 3.0, 10.0])), lm_norm=lm_norm, stop_rule=stop_rule)
    old = _select_v1(None, Tok(), "案情", cands, q, **kw)
    new = select_citations(None, Tok(), "案情", cands, q, **kw)                 # min_k 預設 0
    assert new[0] == old[0]
    assert _strip(new[1]) == old[1]
    if not new[0]:
        assert new[1][-1]["empty_reason"] == "end_chosen"
    assert all("empty_reason" not in t for t in new[1][:-1])


def test_min_k1_never_ends_in_first_slot():
    q = {c: 0.05 for c in CANDS}
    for seed in range(20):
        sc = make_scorer(seed, end_bonus=100.0)                                   # 結束選項分數再高
        ch0, _ = select_citations(None, Tok(), "x", CANDS, q, eta=4.0, q_end=0.9, max_k=8, scorer=sc)
        assert ch0 == []                                                          # min_k=0：第一槽就結束
        ch1, tr1 = select_citations(None, Tok(), "x", CANDS, q, eta=4.0, q_end=0.9, max_k=8, scorer=sc, min_k=1)
        assert len(ch1) == 1 and ch1[0] in CANDS                                  # min_k=1：第一槽必選一條，之後結束
        assert "〔無其他適用條文〕" in tr1[0]["opts"] and tr1[0]["pick"] == ch1[0]   # 結束選項仍計分、記入 trace
        assert tr1[-1]["pick"] is None and "empty_reason" not in tr1[-1]
        ch1q, _ = select_citations(None, Tok(), "x", CANDS, q, eta=4.0, q_end=0.9, max_k=8, scorer=sc, min_k=1,
                                   stop_rule="q_threshold")
        assert len(ch1q) == 1                                                     # q_threshold 在 min_k 之前不觸發


def test_min_k1_picks_best_candidate_not_end():
    q = {c: 0.5 for c in CANDS}
    sc = make_scorer(3, end_bonus=100.0)
    ch, tr = select_citations(None, Tok(), "x", CANDS, q, eta=0.0, q_end=0.5, max_k=8, scorer=sc, min_k=1, use_pmi=False)
    opts = tr[0]["opts"]
    best = max(CANDS, key=lambda c: opts[c][0] - opts[c][1] + opts[c][2])
    assert ch == [best]


def test_empty_candidates_empty_set_with_reason():
    sc = make_scorer(0)
    for mk in (0, 1, 2):
        ch, tr = select_citations(None, Tok(), "x", [], {}, eta=4.0, q_end=0.5, max_k=8, scorer=sc, min_k=mk)
        assert ch == [] and tr[-1]["empty_reason"] == "no_candidates"


def test_max_k_still_applies():
    q = {c: 0.99 for c in CANDS}
    sc = make_scorer(1, end_bonus=-100.0)                                         # 結束選項永遠不會勝出
    for mk, mx in ((0, 3), (1, 2), (2, 2), (1, 1)):
        ch, _ = select_citations(None, Tok(), "x", CANDS, q, eta=4.0, q_end=0.5, max_k=mx, scorer=sc, min_k=mk)
        assert len(ch) == mx
    ch, tr = select_citations(None, Tok(), "x", CANDS, q, eta=4.0, q_end=0.5, max_k=0, scorer=sc, min_k=1)
    assert ch == [] and tr == []


def test_min_k_larger_than_candidates_ends_when_exhausted():
    q = {c: 0.5 for c in CANDS[:2]}
    ch, tr = select_citations(None, Tok(), "x", CANDS[:2], q, eta=1.0, q_end=0.5, max_k=8,
                              scorer=make_scorer(2, end_bonus=100.0), min_k=5)
    assert sorted(ch) == sorted(CANDS[:2]) and tr[-1]["pick"] is None             # 候選用完 → 照常結束

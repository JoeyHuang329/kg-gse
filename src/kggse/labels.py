"""階層式標籤：法規（大）→ 條（中，主要評估單位）→ 項／款（小，由 LLM 在選定的條之下選擇）。

ID 規則（與 citations.CitationRef.canonical_id 一致，但前綴是「版本 ID」）：
    <law>@<effective_from>/a<條>[-<之>][/p<項>][/s<款>][/i<目>]
例如：營造安全衛生設施標準@<施行日>/a19/p1/s2

評估：
- 主指標：條層級（to_article）的 example-F1。
- 次指標：條＋項＋款（fine）的 example-F1，只在 gold 有細粒度資訊的案件上計算。
- 條件式細粒度正確率：在「條」已預測正確的前提下，項／款是否正確（分開檢驗 LLM 的子條文選擇能力）。
"""
from __future__ import annotations
import re

_LEVELS = ("p", "s", "i")


def to_article(cid: str) -> str:
    return re.sub(r"(/a\d+(?:-\d+)?)(/.*)?$", r"\1", cid)


def to_paragraph(cid: str) -> str:
    return re.sub(r"(/a\d+(?:-\d+)?(?:/p\d+)?)(/.*)?$", r"\1", cid)


def is_fine(cid: str) -> bool:
    return bool(re.search(r"/(p|s|i)\d+", cid))


def strip_version(cid: str) -> str:
    """「法規@日期/a19」→「法規/a19」，供跨版本比較（搭配 concept_id 時不需要）。"""
    return re.sub(r"@\d{4}-\d{2}-\d{2}", "", cid)


def _f1(p: set, g: set) -> float:
    if not p and not g:
        return 1.0
    if not p or not g:
        return 0.0
    tp = len(p & g)
    return 2 * tp / (len(p) + len(g))


def hierarchical_scores(pred: list[str], gold: list[str]) -> dict:
    pa, ga = {to_article(x) for x in pred}, {to_article(x) for x in gold}
    out = {"article_f1": _f1(pa, ga)}
    gf = {x for x in gold if is_fine(x)}
    if gf:
        # 只在 gold 有細粒度的條文上比較細粒度
        arts_with_fine = {to_article(x) for x in gf}
        pf = {x for x in pred if to_article(x) in arts_with_fine and is_fine(x)}
        out["fine_f1"] = _f1(pf, gf)
        hit = pa & arts_with_fine
        if hit:
            ok = 0
            for a in hit:
                g = {x for x in gf if to_article(x) == a}
                p = {x for x in pf if to_article(x) == a}
                ok += int(p == g)
            out["fine_given_article_acc"] = ok / len(hit)
    return out

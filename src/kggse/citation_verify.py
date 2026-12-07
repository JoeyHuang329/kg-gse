"""引用核對：報告寫的條號，真的是它改寫的那一條嗎？

職災報告的「災害防止對策」幾乎都是「把條文改寫成一句話（後面括號附條號）」：
    雇主對於在高度 2 公尺以上之高處作業，勞工有墜落之虞者，應使勞工確實使用安全帶……
    （職業安全衛生設施規則第 281 條第 1 項暨職業安全衛生法第 6 條第 1 項）
所以「句子 vs. 條文」的文字相似度可以用來：
  (1) 抓出條號寫錯（SUSPECT_NUMBER：同法另一條更像）；
  (2) 抓出版本錯置（SUSPECT_VERSION：同條號在另一個版本更像，例如報告沿用舊版條號）；
  (3) 對沒有寫條號的彙編（例如職安署 110 年版只有「參、防災對策」的改寫句）推論 silver 標籤。
silver 標籤只能用於訓練，不得進入 val/test 的 gold（見 docs/context/03）。
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field

import numpy as np

from .citations import find_blocks, normalize
from .textnorm import norm_text

ITEM_SPLIT_RE = re.compile(r"(?:^|\n|。)\s*(?:[（(][一二三四五六七八九十]+[)）]|[一二三四五六七八九十]+、|\d+[、.．])")


def pair_sentences_with_blocks(countermeasures: str) -> list[tuple[str, str | None]]:
    """把對策段落拆成 (改寫句, 括號引用區塊或 None)。"""
    t = normalize(countermeasures)
    t = re.sub(r"([。)）])", r"\1\n", t)
    items = [x.strip() for x in ITEM_SPLIT_RE.split(t) if x and x.strip()]
    out = []
    for it in items:
        blocks = find_blocks(it)
        sent = it
        for b in blocks:
            sent = sent.replace(b, "")
        sent = sent.strip(" \n。；;")
        if len(sent) < 6:
            continue
        out.append((sent, blocks[-1] if blocks else None))
    return out


@dataclass
class VerifyResult:
    status: str                 # CONSISTENT / SUSPECT_NUMBER / SUSPECT_VERSION / UNVERIFIABLE / NOT_FOUND
    s_cited: float
    best_key: str | None
    s_best: float
    best_vid: str | None = None
    notes: list[str] = field(default_factory=list)


def article_units(article: dict) -> dict[str, str]:
    """條文 JSON → 比對單位（CC-10）：每一項「p<N>」＝項首句＋其下各款；每一款「p<N>/s<M>」＝項首句＋該款（含其下的目）。
    沒有分項的條 → {"p1": 全文}。"""
    out: dict[str, str] = {}

    def flat(n: dict) -> str:
        return n.get("text", "") + "".join(flat(c) for c in n.get("children", []))
    for p in article.get("paragraphs") or []:
        head = p.get("text", "")
        out[f"p{p['num']}"] = flat(p)
        for c in p.get("children", []):
            out[f"p{p['num']}/s{c['num']}"] = head + flat(c)
    if not out:
        out["p1"] = article.get("text_flat") or article.get("text") or ""
    return out


def _clean(t: str) -> str:
    return re.sub(r"\s+", "", norm_text(t))


class ArticleMatcher:
    """corpus: {vid: {article_key: text}}，vid 例如「職業安全衛生設施規則@2014-07-03」。
    units（選用，CC-10）：{vid: {article_key: {unit_id: text}}}，unit_id＝p<N> 或 p<N>/s<M>（見 article_units）。"""

    def __init__(self, corpus: dict[str, dict[str, str]], units: dict[str, dict[str, dict[str, str]]] | None = None):
        from sklearn.feature_extraction.text import TfidfVectorizer
        self.index: list[tuple[str, str]] = [(v, k) for v, arts in corpus.items() for k in arts]
        texts = [_clean(corpus[v][k]) for v, k in self.index]
        self.vec = TfidfVectorizer(analyzer="char", ngram_range=(2, 3), sublinear_tf=True, min_df=1)
        self.X = self.vec.fit_transform(texts)
        self.pos = {vk: i for i, vk in enumerate(self.index)}
        self.units = units or {}
        self.uindex: list[tuple[str, str, str]] = [(v, k, u) for v, arts in self.units.items()
                                                   for k, us in arts.items() for u in us]
        self.utext = [_clean(self.units[v][k][u]) for v, k, u in self.uindex]
        self.U = self.vec.transform(self.utext) if self.uindex else None
        self.upos: dict[tuple[str, str], dict[str, int]] = {}
        for i, (v, k, u) in enumerate(self.uindex):
            self.upos.setdefault((v, k), {})[u] = i

    def scores(self, sentence: str) -> np.ndarray:
        q = self.vec.transform([re.sub(r"\s+", "", norm_text(sentence))])
        return (self.X @ q.T).toarray().ravel()

    def topk(self, sentence: str, vid: str | None = None, k: int = 5) -> list[tuple[str, str, float]]:
        s = self.scores(sentence)
        idx = [i for i, (v, _) in enumerate(self.index) if vid is None or v == vid]
        idx.sort(key=lambda i: -s[i])
        return [(self.index[i][0], self.index[i][1], float(s[i])) for i in idx[:k]]

    def verify(self, sentence: str, vid: str, key: str, other_vids: list[str] = (),
               tau_ok: float = 0.30, margin: float = 0.12, min_len: int = 12) -> VerifyResult:
        if (vid, key) not in self.pos:
            return VerifyResult("NOT_FOUND", 0.0, None, 0.0, notes=[f"{vid}/{key} 不在語料中"])
        s = self.scores(sentence)
        s_c = float(s[self.pos[(vid, key)]])
        same = [i for i, (v, _) in enumerate(self.index) if v == vid and self.index[i][1] != key]
        j = max(same, key=lambda i: s[i]) if same else None
        s_b = float(s[j]) if j is not None else 0.0
        b_key = self.index[j][1] if j is not None else None
        if len(re.sub(r"\s+", "", sentence)) < min_len:
            return VerifyResult("UNVERIFIABLE", s_c, b_key, s_b, notes=["TOO_SHORT"])
        # 版本錯置：同條號在其他版本明顯更像（先檢查，因為在本版本裡可能「哪條都不像」）
        for ov in other_vids:
            if (ov, key) in self.pos:
                s_o = float(s[self.pos[(ov, key)]])
                if s_o - s_c >= margin and s_o >= tau_ok:
                    return VerifyResult("SUSPECT_VERSION", s_c, key, s_o, best_vid=ov)
        if max(s_c, s_b) < tau_ok * 0.5:
            return VerifyResult("UNVERIFIABLE", s_c, b_key, s_b, notes=["LOW_SIMILARITY"])
        if s_b - s_c >= margin and s_b >= tau_ok:
            return VerifyResult("SUSPECT_NUMBER", s_c, b_key, s_b, best_vid=vid)
        return VerifyResult("CONSISTENT", s_c, b_key, s_b)

    # ---- CC-10：逐項逐款比對
    def _unit_score(self, su, s_art, vid: str, key: str, sel: list[str] | None) -> float:
        """sel＝引用寫到的單位（p<N> 或 p<N>/s<M>）；None → 各項取最大值。沒有單位資料 → 整條分數。"""
        ups = self.upos.get((vid, key))
        if not ups:
            return float(s_art[self.pos[(vid, key)]]) if (vid, key) in self.pos else 0.0
        ids = [u for u in (sel or []) if u in ups]
        if not ids:
            ids = [u for u in ups if "/" not in u]
        return max(float(su[ups[u]]) for u in ids)

    def _unit_text(self, vid: str, key: str, sel: list[str] | None) -> str:
        ups = self.upos.get((vid, key)) or {}
        ids = [u for u in (sel or []) if u in ups] or [u for u in ups if "/" not in u]
        return "".join(self.utext[ups[u]] for u in ids)

    def verify_units(self, sentence: str, vid: str, key: str, sel: list[str] | None = None, other_vids=(),
                     tau_ok: float = 0.30, margin: float = 0.12, min_len: int = 12,
                     version_text_same: float = 0.90) -> VerifyResult:
        """引用寫到項、款 → 只和那些項、款（含項首句）比；只寫到條 → 各項取最大值。
        SUSPECT_NUMBER：同版本另一條（各項最大值）明顯更像。
        SUSPECT_VERSION：其他版本同條（同一項款）明顯更像，且兩版本對應項款的文字明顯不同（相似度 < version_text_same）。"""
        import difflib
        if (vid, key) not in self.pos:
            return VerifyResult("NOT_FOUND", 0.0, None, 0.0, notes=[f"{vid}/{key} 不在語料中"])
        q = self.vec.transform([_clean(sentence)])
        s_art = (self.X @ q.T).toarray().ravel()
        su = (self.U @ q.T).toarray().ravel() if self.U is not None else s_art
        s_c = self._unit_score(su, s_art, vid, key, sel)
        b_key, s_b = None, 0.0
        for (v, k) in self.pos:
            if v == vid and k != key:
                sc = self._unit_score(su, s_art, v, k, None)
                if sc > s_b:
                    b_key, s_b = k, sc
        if len(_clean(sentence)) < min_len:
            return VerifyResult("UNVERIFIABLE", s_c, b_key, s_b, notes=["TOO_SHORT"])
        for ov in other_vids:
            if (ov, key) not in self.pos:
                continue
            s_o = self._unit_score(su, s_art, ov, key, sel)
            if s_o - s_c >= margin and s_o >= tau_ok:
                same = difflib.SequenceMatcher(None, self._unit_text(vid, key, sel), self._unit_text(ov, key, sel)).ratio()
                if same < version_text_same:
                    return VerifyResult("SUSPECT_VERSION", s_c, key, s_o, best_vid=ov, notes=[f"text_ratio={same:.2f}"])
        if max(s_c, s_b) < tau_ok * 0.5:
            return VerifyResult("UNVERIFIABLE", s_c, b_key, s_b, notes=["LOW_SIMILARITY"])
        if s_b - s_c >= margin and s_b >= tau_ok:
            return VerifyResult("SUSPECT_NUMBER", s_c, b_key, s_b, best_vid=vid)
        return VerifyResult("CONSISTENT", s_c, b_key, s_b)

    def infer_silver(self, sentence: str, vid_set: list[str], tau: float = 0.45, margin: float = 0.10):
        """沒有條號的改寫句 → (vid, key, score) 或 None。只在第一名明顯勝出時給答案。"""
        s = self.scores(sentence)
        idx = sorted((i for i, (v, _) in enumerate(self.index) if v in set(vid_set)), key=lambda i: -s[i])
        if not idx:
            return None
        top = idx[0]
        second = float(s[idx[1]]) if len(idx) > 1 else 0.0
        if s[top] >= tau and s[top] - second >= margin:
            return (*self.index[top], float(s[top]))
        return None


# ---------------------------------------------------------------- 3-2（63 §1.5；V-02）
STATUSES = ("CONSISTENT", "SUSPECT_NUMBER", "SUSPECT_VERSION", "UNVERIFIABLE")


def verify_thresholds(cfg: dict | None = None, path: str | None = None) -> dict:
    """門檻從 configs/data.yaml 的 verify 讀取（不寫死）：tau_ok、margin。"""
    if cfg is None:
        import yaml
        from pathlib import Path
        p = Path(path) if path else Path(__file__).resolve().parents[2] / "configs" / "data.yaml"
        cfg = yaml.safe_load(p.read_text(encoding="utf-8"))
    v = cfg.get("verify", {})
    return {"tau_ok": float(v["tau_ok"]), "margin": float(v["margin"])}


def _sel_of(refs) -> list[str] | None:
    """同一（句, 條）的所有引用 → 比對單位；有任何一個只寫到條 → None（各項取最大值）。"""
    sel = []
    for r in refs:
        p, k = getattr(r, "paragraph", None), getattr(r, "subparagraph", None)
        if p is None and k is None:
            return None
        sel.append(f"p{p or 1}/s{k}" if k else f"p{p}")
    return sorted(set(sel))


def verify_case(case: dict, gold_refs, matcher: "ArticleMatcher", other_vids_of=None, thresholds: dict | None = None,
                version_text_same: float = 0.90) -> list[dict]:
    """案件的對策 → (改寫句, 引用區塊) 配對；每個（改寫句, 已解析的 SPECIFIC 條）一列（CC-10：同一配對只算一次）。
    gold_refs: callable(block) → [(ref, 條 ID「<vid>/a<條>」)]（只含已解析的 SPECIFIC）。
    other_vids_of: callable(vid) → 同一法規的其他版本（SUSPECT_VERSION 用）。
    matcher 有項款單位（units）→ 逐項逐款比對（verify_units）；沒有 → 整條比對（verify）。
    回傳列：case_id、source、period、sentence、block、article_id、units、status、score、best_alt、best_score。"""
    th = thresholds or verify_thresholds()
    rows, seen = [], set()
    for sent, block in pair_sentences_with_blocks(case.get("measures_raw") or ""):
        if not block:
            continue
        grouped: dict[str, list] = {}
        for ref, art_id in gold_refs(block):
            grouped.setdefault(art_id, []).append(ref)
        for art_id, refs in grouped.items():
            if (sent, art_id) in seen:
                continue
            seen.add((sent, art_id))
            vid, key = art_id.rsplit("/", 1)
            others = other_vids_of(vid) if other_vids_of else ()
            sel = _sel_of(refs)
            if matcher.uindex:
                r = matcher.verify_units(sent, vid, key, sel, other_vids=others, version_text_same=version_text_same, **th)
            else:
                r = matcher.verify(sent, vid, key, other_vids=others, **th)
            status = r.status if r.status in STATUSES else "UNVERIFIABLE"     # NOT_FOUND（不應發生）歸入無法核對
            alt = f"{r.best_vid or vid}/{r.best_key}" if r.best_key else None
            rows.append({"case_id": case.get("case_id"), "source": case.get("source"), "period": case.get("period"),
                         "sentence": sent, "block": block, "article_id": art_id, "units": ";".join(sel or ["*"]),
                         "status": status, "score": round(r.s_cited, 4), "best_alt": alt, "best_score": round(r.s_best, 4),
                         "notes": r.notes + ([r.status] if r.status not in STATUSES else [])})
    return rows


def summarize(rows: list[dict], by=("source", "period")) -> str:
    """t1b 表（只有數字）：每組 n 與四類計數（比例）。最後一列為合計。四類加總＝n。"""
    import collections
    groups = collections.defaultdict(collections.Counter)
    for r in rows:
        groups[tuple(r.get(k) for k in by)][r["status"]] += 1
    head = "| " + " | ".join(by) + " | n | " + " | ".join(STATUSES) + " |"
    sep = "|" + "---|" * (len(by) + 1 + len(STATUSES))
    lines = [head, sep]

    def row(key, c):
        n = sum(c.values())
        cells = [f"{c[s]} ({c[s] / n:.1%})" if n else "0" for s in STATUSES]
        return "| " + " | ".join(str(x) for x in key) + f" | {n} | " + " | ".join(cells) + " |"
    for key in sorted(groups, key=lambda k: tuple(str(x) for x in k)):
        lines.append(row(key, groups[key]))
    tot = collections.Counter()
    for c in groups.values():
        tot.update(c)
    lines.append(row(("合計",) + ("",) * (len(by) - 1), tot))
    return "\n".join(lines)

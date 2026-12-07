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


_BLOCK_RE = re.compile(r"\([^()]*?第\d+條[^()]*?\)")
_MARK = r"(?:\([一二三四五六七八九十]+\)|[一二三四五六七八九十]+、|\d+[、.])"
# 單句切分（3-3 修正 2）：空行（¶）；或「。；」之後緊接（列舉符號＋）「雇主」開頭的另一義務句
_SENT_SPLIT_RE = re.compile(rf"¶+|(?<=[。;；])(?={_MARK}?雇主)")
_LEAD_MARK_RE = re.compile(rf"^(?:{_MARK}|[.…]+)+")


def _sentences(seg: str) -> list[str]:
    out = []
    for x in _SENT_SPLIT_RE.split(seg):
        x = _LEAD_MARK_RE.sub("", x.replace("¶", "").strip(" 。；;,，")).strip(" 。；;,，")
        if len(x) >= 6:
            out.append(x)
    return out


def pair_candidates(countermeasures: str) -> list[tuple[list[str], str | None]]:
    """對策段落 → [(候選單句, 括號引用區塊或 None)]（3-3 修正 2）。
    每個括號只和「上一個括號之後到它之前」的文字配對（原本整個列舉項的文字都配給最後一個括號，前面的括號沒被核對）；
    那段文字再切成單句（空行、或多個「雇主…」開頭的義務句）。最後一個括號之後的文字 → 區塊為 None。
    列舉符號不切（條文原文裡的「一、二、」各款常被報告整段照抄，切開會只剩最後一款）。"""
    t = normalize(re.sub(r"\n[ \t\u3000]*\n", "¶", countermeasures or ""))
    out, pos = [], 0
    for m in _BLOCK_RE.finditer(t):
        cands = _sentences(t[pos:m.start()])
        pos = m.end()
        if cands:
            out.append((cands, m.group(0)))
    tail = _sentences(t[pos:])
    out += [([x], None) for x in tail]
    return out


def pair_sentences_with_blocks(countermeasures: str) -> list[tuple[str, str | None]]:
    """相容介面：(改寫句, 區塊)；多個候選單句時取最後一句（緊鄰括號者）。核對請用 pair_candidates。"""
    return [(c[-1], b) for c, b in pair_candidates(countermeasures)]


def _strip(x: str) -> str:
    return re.sub(r"[^\u4e00-\u9fff0-9A-Za-z]", "", norm_text(x or ""))


def covered_positions(sentence: str, text: str, min_block: int = 4) -> set[int]:
    """句子（去標點後）中，逐字出現在 text 的字元位置：該字落在某個「出現在 text 的 min_block 字片段」之內。
    不要求順序（difflib 只找單調對齊；PDF 重複貼上的片段會讓覆蓋率隨對齊順序變動 → VERSION_TEXT 誤判）。"""
    a, b = _strip(sentence), _strip(text)
    if len(a) < min_block or len(b) < min_block:
        return set()
    grams = {b[i:i + min_block] for i in range(len(b) - min_block + 1)}
    out: set[int] = set()
    for i in range(len(a) - min_block + 1):
        if a[i:i + min_block] in grams:
            out.update(range(i, i + min_block))
    return out


def char_coverage(sentence: str, text: str, min_block: int = 4) -> float:
    """句子在條文中逐字出現的比例（3-3 修正 3）：只算長度 ≥ min_block 的共同片段；忽略標點與空白。"""
    n = len(_strip(sentence))
    return len(covered_positions(sentence, text, min_block)) / n if n else 0.0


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
                     version_text_same: float = 0.90, coverage_ok: float = 0.90, version_text_min_chars: int = 6) -> VerifyResult:
        """引用寫到項、款 → 只和那些項、款（含項首句）比；只寫到條 → 各項取最大值。
        SUSPECT_NUMBER：同版本另一條（各項最大值）明顯更像。
        VERSION_TEXT（CC-17，取代原 SUSPECT_VERSION）：句子含有只出現在非事故日版本同條同項款的文字
          （≥ version_text_min_chars 字；兩版本對應項款文字相似度 < version_text_same 才檢查）。
        句子逐字見於 cited 的對應項款（覆蓋率 ≥ coverage_ok）→ CONSISTENT（不判 SUSPECT_NUMBER）。"""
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
        cov_c = None

        def cited_cov():
            nonlocal cov_c
            if cov_c is None:
                cov_c = char_coverage(sentence, self._unit_text(vid, key, sel))
            return cov_c
        if max(s_c, s_b) < tau_ok * 0.5:
            return VerifyResult("UNVERIFIABLE", s_c, b_key, s_b, notes=["LOW_SIMILARITY"])
        if s_b - s_c >= margin and s_b >= tau_ok:
            if cited_cov() >= coverage_ok:      # 句子逐字見於 cited 的對應項款（通用句「其他為維持…」常見於多條）→ 一致
                return VerifyResult("CONSISTENT", s_c, b_key, s_b, notes=["VERBATIM_IN_CITED", f"cov_cited={cov_c:.2f}"])
            return VerifyResult("SUSPECT_NUMBER", s_c, b_key, s_b, best_vid=vid)
        # CC-17 VERSION_TEXT：句子含有只出現在非事故日版本（同條同項款）的文字（≥ version_text_min_chars 個字，以 ≥4 字的逐字片段計）
        cited_txt = self._unit_text(vid, key, sel)
        pos_c = None
        for ov in other_vids:
            if (ov, key) not in self.pos:
                continue
            other_txt = self._unit_text(ov, key, sel)
            if other_txt == cited_txt or difflib.SequenceMatcher(None, cited_txt, other_txt).ratio() >= version_text_same:
                continue
            if pos_c is None:
                pos_c = covered_positions(sentence, cited_txt)
            only = covered_positions(sentence, other_txt) - pos_c
            if len(only) >= version_text_min_chars:
                s_o = self._unit_score(su, s_art, ov, key, sel)
                return VerifyResult("VERSION_TEXT", s_c, key, s_o, best_vid=ov, notes=[f"only_in_other={len(only)}"])
        return VerifyResult("CONSISTENT", s_c, b_key, s_b)

    def cited_unit_score(self, sentence: str, vid: str, key: str, sel: list[str] | None = None) -> float:
        """句子對 cited 條（項款單位）的分數——配對可信度用（3-3 修正 2）。"""
        if (vid, key) not in self.pos:
            return 0.0
        q = self.vec.transform([_clean(sentence)])
        s_art = (self.X @ q.T).toarray().ravel()
        su = (self.U @ q.T).toarray().ravel() if self.U is not None else s_art
        return self._unit_score(su, s_art, vid, key, sel)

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
STATUSES = ("CONSISTENT", "SUSPECT_NUMBER", "VERSION_TEXT", "UNVERIFIABLE", "PAIRING_UNCERTAIN")   # CC-17


def verify_thresholds(cfg: dict | None = None, path: str | None = None) -> dict:
    """門檻從 configs/data.yaml 的 verify 讀取（不寫死）：tau_ok、margin。"""
    if cfg is None:
        import yaml
        from pathlib import Path
        p = Path(path) if path else Path(__file__).resolve().parents[2] / "configs" / "data.yaml"
        cfg = yaml.safe_load(p.read_text(encoding="utf-8"))
    v = cfg.get("verify", {})
    out = {"tau_ok": float(v["tau_ok"]), "margin": float(v["margin"])}
    for k in ("pair_min", "coverage_ok", "version_text_min_chars"):
        if k in v:
            out[k] = float(v[k])
    return out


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
    other_vids_of: callable(vid) → 同一法規的其他版本（VERSION_TEXT 用）。
    matcher 有項款單位（units）→ 逐項逐款比對（verify_units）；沒有 → 整條比對（verify）。
    回傳列：case_id、source、period、sentence、block、article_id、units、status、score、best_alt、best_score。"""
    th = dict(thresholds or verify_thresholds())
    pair_min = th.pop("pair_min", 0.15)
    coverage_ok = th.pop("coverage_ok", 0.90)
    vt_min = int(th.pop("version_text_min_chars", 6))
    rows, seen = [], set()
    for cands, block in pair_candidates(case.get("measures_raw") or ""):
        if not block:
            continue
        grouped: dict[str, list] = {}
        for ref, art_id in gold_refs(block):
            grouped.setdefault(art_id, []).append(ref)
        for art_id, refs in grouped.items():
            vid, key = art_id.rsplit("/", 1)
            sel = _sel_of(refs)
            notes = []
            if len(cands) > 1:
                # 括號前有多個單句：取與 cited 項款最像的一句；最像的也低於 pair_min → 配對不確定，不判 SUSPECT
                sc = [matcher.cited_unit_score(x, vid, key, sel) for x in cands]
                i = max(range(len(cands)), key=lambda j: (sc[j], j))
                sent = cands[i]
                notes.append(f"N_CANDIDATES={len(cands)}")
            else:
                sent, sc, i = cands[0], None, 0
            if (sent, art_id) in seen:
                continue
            seen.add((sent, art_id))
            others = other_vids_of(vid) if other_vids_of else ()
            if matcher.uindex:
                r = matcher.verify_units(sent, vid, key, sel, other_vids=others, version_text_same=version_text_same,
                                         coverage_ok=coverage_ok, version_text_min_chars=vt_min, **th)
            else:
                r = matcher.verify(sent, vid, key, other_vids=others, **th)
            status = r.status if r.status in STATUSES else "UNVERIFIABLE"     # NOT_FOUND（不應發生）歸入無法核對
            if sc is not None and sc[i] < pair_min:
                status = "PAIRING_UNCERTAIN"
            alt = f"{r.best_vid or vid}/{r.best_key}" if r.best_key else None
            rows.append({"case_id": case.get("case_id"), "source": case.get("source"), "period": case.get("period"),
                         "sentence": sent, "block": block, "article_id": art_id, "units": ";".join(sel or ["*"]),
                         "status": status, "score": round(r.s_cited, 4), "best_alt": alt, "best_score": round(r.s_best, 4),
                         "notes": notes + r.notes + ([r.status] if r.status not in STATUSES else [])})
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

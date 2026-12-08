"""同一部法規兩個版本之間的條文對齊（舊條號 → 新條號）。

用途：
1. 2014 年「勞工安全衛生法 → 職業安全衛生法」等改名改號：舊報告寫舊條號，需要對到新體系才能共享標籤空間。
2. 同名法規多次修正：條文新增（第 N-1 條）、刪除、移位、拆分、合併。
3. 讓「同一義務」在不同版本中有同一個 concept_id（標籤跨年份可比）。

方法（可解釋、無需訓練）：
- 相似度：字元 n-gram（n=2,3）的 TF-IDF 餘弦，加上「同條號」小幅加分（多數修正不改號）。
- 一對一指派：匈牙利演算法（scipy.optimize.linear_sum_assignment），低於門檻的配對不採用。
- 一對多偵測：某舊條文除了被指派的新條文外，與另一個新條文的相似度也高於 split_tau → 標 SPLIT；反之標 MERGE。
- 型別：SAME（文字相同）／MODIFIED（同號、相似）／RENUMBERED（不同號、相似）／DELETED／ADDED。

輸出一律要人工抽查（data/interim/alignment/<law>__<old>__<new>.csv 有 review 欄）。
"""
from __future__ import annotations
import re
from dataclasses import dataclass

import numpy as np

from .textnorm import norm_text


def _clean(t: str) -> str:
    t = re.sub(r"\s+", "", norm_text(t))
    t = re.sub(r"[，。、；：（）()「」]", "", t)
    return t


def similarity_matrix(old_texts: list[str], new_texts: list[str]) -> np.ndarray:
    from sklearn.feature_extraction.text import TfidfVectorizer
    vec = TfidfVectorizer(analyzer="char", ngram_range=(2, 3), sublinear_tf=True)
    X = vec.fit_transform([_clean(t) for t in old_texts + new_texts])
    A, B = X[: len(old_texts)], X[len(old_texts):]
    return (A @ B.T).toarray()


@dataclass
class AlignRow:
    old_key: str | None
    new_key: str | None
    kind: str          # SAME / MODIFIED / RENUMBERED / DELETED / ADDED / SPLIT / MERGE
    score: float
    also: str = ""     # SPLIT/MERGE 時的另一個條號


ALIGN_KEYS = {"keep_tau": "tau", "same_number_bonus": "same_key_bonus", "split_tau": "split_tau"}


def align_params(cfg: dict) -> dict:
    """CC-19：data.yaml 的 alignment 區塊 → align_versions 的關鍵字參數（keep_tau→tau、same_number_bonus→same_key_bonus、
    split_tau）。缺的鍵用 align_versions 的預設值。review_below 不影響配對，只由 stages.align_versions 用來標 NEEDS_REVIEW。"""
    a = (cfg or {}).get("alignment", {}) or {}
    return {arg: float(a[k]) for k, arg in ALIGN_KEYS.items() if k in a}


def align_versions(old: dict[str, str], new: dict[str, str], tau: float = 0.35,
                   same_key_bonus: float = 0.15, split_tau: float = 0.5) -> list[AlignRow]:
    """old/new: {條號 key: 條文文字}。刪除條文（「（刪除）」）請先排除，或保留讓它被標成 DELETED。"""
    from scipy.optimize import linear_sum_assignment
    ok, nk = list(old), list(new)
    if not ok or not nk:
        return [AlignRow(k, None, "DELETED", 0.0) for k in ok] + [AlignRow(None, k, "ADDED", 0.0) for k in nk]
    S = similarity_matrix([old[k] for k in ok], [new[k] for k in nk])
    bonus = np.array([[same_key_bonus if a == b else 0.0 for b in nk] for a in ok])
    r, c = linear_sum_assignment(-(S + bonus))
    rows, used_o, used_n = [], set(), set()
    for i, j in zip(r, c):
        s = float(S[i, j])
        if s < tau:
            continue
        a, b = ok[i], nk[j]
        if _clean(old[a]) == _clean(new[b]):
            kind = "SAME" if a == b else "RENUMBERED"
        else:
            kind = "MODIFIED" if a == b else "RENUMBERED"
        rows.append(AlignRow(a, b, kind, round(s, 4)))
        used_o.add(i); used_n.add(j)
    # 一對多：未被指派的新條文若與某舊條文高度相似 → 該舊條文被拆分
    for j in set(range(len(nk))) - used_n:
        i = int(S[:, j].argmax())
        if S[i, j] >= split_tau and i in used_o:
            rows.append(AlignRow(ok[i], nk[j], "SPLIT", round(float(S[i, j]), 4)))
            used_n.add(j)
    for i in set(range(len(ok))) - used_o:
        j = int(S[i].argmax())
        if S[i, j] >= split_tau and j in used_n:
            rows.append(AlignRow(ok[i], nk[j], "MERGE", round(float(S[i, j]), 4)))
            used_o.add(i)
    rows += [AlignRow(ok[i], None, "DELETED", 0.0) for i in sorted(set(range(len(ok))) - used_o)]
    rows += [AlignRow(None, nk[j], "ADDED", 0.0) for j in sorted(set(range(len(nk))) - used_n)]
    # SPLIT/MERGE 的 also：同一舊條（或新條）在一對一指派中的另一端，方便人工確認時並排看
    main = [r for r in rows if r.kind in ("SAME", "MODIFIED", "RENUMBERED")]
    for r in rows:
        if r.kind == "SPLIT":
            r.also = next((m.new_key for m in main if m.old_key == r.old_key), "") or ""
        elif r.kind == "MERGE":
            r.also = next((m.old_key for m in main if m.new_key == r.new_key), "") or ""
    return rows


def concept_ids(chain: list[list[AlignRow]], first_keys: list[str], law: str) -> list[dict[str, str]]:
    """把一串相鄰版本的對齊結果串成 concept_id：同一義務在每個版本的條號。
    chain[t] 是版本 t → t+1 的對齊。回傳每個版本的 {條號: concept_id}。"""
    maps = [{k: f"{law}#c{n}" for n, k in enumerate(first_keys)}]
    nxt = len(first_keys)
    for rows in chain:
        prev, cur = maps[-1], {}
        for r in rows:
            if r.new_key is None:
                continue
            if r.old_key is not None and r.kind in ("SAME", "MODIFIED", "RENUMBERED") and r.old_key in prev:
                cur[r.new_key] = prev[r.old_key]
        for r in rows:
            if r.new_key is not None and r.new_key not in cur:
                cur[r.new_key] = f"{law}#c{nxt}"; nxt += 1
        maps.append(cur)
    return maps

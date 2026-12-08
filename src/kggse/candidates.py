"""T1 候選全集（61 §3.1、62 §4）。

U(事故日)＝事故日有效版本中，law_classes ∈ {obligation, structure, parent} 的條文（不含已刪除），
扣除職安法中角色為 BASIS／MANAGEMENT／PENALTY 的條文（與 citations.assign_role 同一張條號表）。
每一條各自綁版本（LawIndex.bind：CC-9 條文施行日覆寫；事故日早於該條施行日 → 前一版本）。
以事故日為鍵快取；內容相同的全集（同一個有效版本組合）只存一份（combo_id）。
"""
from __future__ import annotations
import hashlib, re
from collections import defaultdict
from functools import lru_cache

from .citations import BASIS_ARTS_IN_PARENT, MGMT_ARTS_IN_PARENT, PARENT_LAWS, PENALTY_ARTS_IN_PARENT

CANDIDATE_CLASSES = ("obligation", "structure", "parent")
EXCLUDED_PARENT_ROLES = {"BASIS": BASIS_ARTS_IN_PARENT, "MANAGEMENT": MGMT_ARTS_IN_PARENT, "PENALTY": PENALTY_ARTS_IN_PARENT}


def article_number(akey: str) -> int | None:
    m = re.match(r"a(\d+)", akey)
    return int(m.group(1)) if m else None


def parent_role_excluded(law: str, akey: str) -> str | None:
    """職安法條文被排除的角色（BASIS／MANAGEMENT／PENALTY）；其他 → None。只看條號（含「之N」條：第6條之1 不算第6條）。"""
    if law not in PARENT_LAWS or "-" in akey:
        return None
    n = article_number(akey)
    for role, arts in EXCLUDED_PARENT_ROLES.items():
        if n in arts:
            return role
    return None


class Universe:
    def __init__(self, idx, classes=CANDIDATE_CLASSES):
        """idx：labels.LawIndex（registry、articles、law_class、effective）。"""
        self.idx = idx
        self.classes = set(classes)
        self.laws = sorted(l for l in idx.registry.by_law if idx.law_class.get(l) in self.classes)
        self.keys: dict[str, list[str]] = {}
        for law in self.laws:
            ks = set()
            for v in idx.registry.by_law[law]:
                ks |= set(idx.articles.get(v.vid, {}))
            self.keys[law] = sorted(ks)
        self._combo: dict[str, str] = {}

    @lru_cache(maxsize=None)
    def at(self, date: str) -> tuple[str, ...]:
        """事故日 → 候選條文 ID（<vid>/<akey>），排序後的 tuple。"""
        out = []
        for law in self.laws:
            for k in self.keys[law]:
                if parent_role_excluded(law, k):
                    continue
                vid = self.idx.bind(law, date, k)
                if vid is None:
                    continue
                arts = self.idx.articles.get(vid, {})
                if k in arts and not arts[k]:
                    out.append(f"{vid}/{k}")
        return tuple(sorted(out))

    def combo_id(self, date: str) -> str:
        ids = self.at(date)
        h = hashlib.sha1("\n".join(ids).encode("utf-8")).hexdigest()[:12]
        return f"u_{h}"

    def why_not(self, art_id: str, date: str) -> str | None:
        """gold 條文 ID 不在 U(date) 的原因；在 → None。"""
        if art_id in set(self.at(date)):
            return None
        vid, akey = art_id.rsplit("/", 1)
        law = vid.split("@")[0]
        cls = self.idx.law_class.get(law)
        if cls not in self.classes:
            return f"LAW_CLASS_{cls or 'UNLISTED'}"
        role = parent_role_excluded(law, akey)
        if role:
            return f"PARENT_ROLE_{role}"
        arts = self.idx.articles.get(vid, {})
        if akey not in arts:
            return "ARTICLE_NOT_IN_VERSION"
        if arts[akey]:
            return "ARTICLE_DELETED"
        bound = self.idx.bind(law, date, akey)
        if bound != vid:
            return "VERSION_MISMATCH"
        return "OTHER"

    def boundary_dates(self, start: str, end: str) -> list[str]:
        """版本表頭日期與 CC-9 覆寫日期中落在 [start, end] 的日期＋start：每個可能的有效版本組合至少出現一次。"""
        ds = {start}
        for law in self.laws:
            for v in self.idx.registry.by_law[law]:
                ds.add(v.effective_from)
                e = self.idx.effective.get(v.vid) or {}
                if e.get("version"):
                    ds.add(e["version"])
                ds |= set((e.get("articles") or {}).values()) | set((e.get("paragraphs") or {}).values())
        return sorted(d for d in ds if d and start <= d <= end)

    def all_ever(self, start: str, end: str) -> list[str]:
        """[start, end] 期間任何事故日可能出現的候選條文聯集（句向量文件端用；不需要讀任何案件）。"""
        s = set()
        for d in self.boundary_dates(start, end):
            s |= set(self.at(d))
        return sorted(s)


def group_by_combo(u: Universe, dates) -> dict[str, dict]:
    """事故日清單 → {combo_id: {"dates": [...], "articles": [...]}}（同一組合只存一份）。"""
    out: dict[str, dict] = defaultdict(lambda: {"dates": [], "articles": None})
    for d in sorted(set(dates)):
        c = u.combo_id(d)
        out[c]["dates"].append(d)
        if out[c]["articles"] is None:
            out[c]["articles"] = list(u.at(d))
    return dict(out)

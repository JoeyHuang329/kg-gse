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


# ---------------------------------------------------------------- 3-2：四層標籤（63 §1.4；V-03、V-01、V-02）
from dataclasses import dataclass, field as _field

PARENT_LAW = "職業安全衛生法"
B5_PARENT_SPECIFIC = {5, 16, 24, 26, 27, 37}    # B5 (ii)＋B5-ext：職安法中屬 SPECIFIC 的條文（「母法直接義務」子集）
ENFORCEMENT_RULES = "職業安全衛生法施行細則"
CONSISTENT = "CONSISTENT"


@dataclass
class LawIndex:
    """版本綁定與條文存在性：registry（version_at）＋各版本的條文鍵與刪除旗標＋concept_id。"""
    registry: object                                     # versions.VersionRegistry
    articles: dict[str, dict[str, bool]] = _field(default_factory=dict)   # vid → {akey: deleted}
    concepts: dict[str, dict[str, str]] = _field(default_factory=dict)    # vid → {akey: concept_id}
    law_class: dict[str, str] = _field(default_factory=dict)              # 法規 → obligation/structure/...
    # CC-9 施行日覆寫（configs/article_effective_overrides.yaml，只收 applied）：
    # vid → {"version": 日期, "articles": {akey: 日期}, "paragraphs": {(akey, 項): 日期}}
    effective: dict[str, dict] = _field(default_factory=dict)

    @classmethod
    def load(cls, interim, law_classes_path=None, effective_path="configs/article_effective_overrides.yaml"):
        import json, yaml
        from pathlib import Path
        from .versions import VersionRegistry
        interim = Path(interim)
        reg = VersionRegistry.load(interim / "versions" / "registry.json")
        arts = {}
        for f in sorted((interim / "laws").glob("*@*.json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            arts[d["version_id"]] = {a["key"]: bool(a.get("deleted")) for a in d["articles"]}
        cp = interim / "alignment" / "concepts.json"
        concepts = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else {}
        lc = {}
        if law_classes_path and Path(law_classes_path).exists():
            for k, v in (yaml.safe_load(Path(law_classes_path).read_text(encoding="utf-8")) or {}).items():
                for law in v or []:
                    lc[law] = k
        eff = load_effective_overrides(Path(__file__).resolve().parents[2] / effective_path
                                       if effective_path and not Path(effective_path).is_absolute() else effective_path)
        return cls(reg, arts, concepts, lc, eff)

    def effective_of(self, v, akey: str | None = None, paragraph: int | None = None) -> str:
        """版本 v 中某條（項）的施行日＝max(表頭日期, 最具體的覆寫日)（CC-9）。"""
        e = self.effective.get(v.vid) or {}
        d = None
        if akey and paragraph is not None:
            d = (e.get("paragraphs") or {}).get((akey, paragraph))
        if d is None and akey:
            d = (e.get("articles") or {}).get(akey)
        if d is None:
            d = e.get("version")
        return max(v.effective_from, d) if d else v.effective_from

    def bind_ref(self, law: str, date: str, akey: str | None = None, paragraph: int | None = None):
        """→ (vid, None) 或 (None, 原因)。事故日早於該條（項）在候選版本的施行日 → 改綁前一版本；
        沒有前一版本 → UNRESOLVED_NO_VERSION；事故日早於最早版本表頭日期 → NO_VERSION_AT_DATE。"""
        lst = self.registry.by_law.get(law, [])
        v = self.registry.version_at(law, date)
        if v is None:
            return None, "NO_VERSION_AT_DATE"
        i = lst.index(v)
        while i >= 0:
            if self.effective_of(lst[i], akey, paragraph) <= date:
                return lst[i].vid, None
            i -= 1
        return None, "UNRESOLVED_NO_VERSION"

    def bind(self, law: str, date: str, akey: str | None = None, paragraph: int | None = None) -> str | None:
        return self.bind_ref(law, date, akey, paragraph)[0]


def load_effective_overrides(path) -> dict[str, dict]:
    """configs/article_effective_overrides.yaml → LawIndex.effective（只收 applied: true）。檔不存在 → {}。"""
    from pathlib import Path
    import yaml
    if not path or not Path(path).exists():
        return {}
    d = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    out: dict[str, dict] = {}
    for e in d.get("entries") or []:
        if not e.get("applied"):
            continue
        o = out.setdefault(e["version"], {"version": None, "articles": {}, "paragraphs": {}})
        if e["scope"] == "version":
            o["version"] = e["effective_from"]
        elif e["scope"] == "article":
            o["articles"][e["article"]] = e["effective_from"]
        elif e["scope"] == "paragraph":
            for p in e.get("paragraphs") or []:
                o["paragraphs"][(e["article"], p)] = e["effective_from"]
    return out


def _akey(ref) -> str:
    return f"a{ref.article}" + (f"-{ref.article_sub}" if ref.article_sub else "")


def _fine(art_id: str, ref) -> str:
    out = art_id
    if ref.paragraph:
        out += f"/p{ref.paragraph}"
    if ref.subparagraph:
        out += f"/s{ref.subparagraph}"
    if ref.item:
        out += f"/i{ref.item}"
    return out


def role_undecided(ref, law_class: dict[str, str]) -> str | None:
    """B5 規則沒有涵蓋 → 回傳原因（不進 gold；列給使用者裁決，硬規則 7）。涵蓋 → None。"""
    if ref.law == PARENT_LAW and ref.role == "SPECIFIC" and ref.article not in B5_PARENT_SPECIFIC:
        return f"B5_PARENT_ARTICLE_{ref.article}"
    if ref.law == ENFORCEMENT_RULES:
        # B5-ext：跟著同一括號「暨」後的母法條文角色（citations.parse_citation_block 打 ROLE_FROM_JI_PARENT）；
        # 沒有「暨」（或暨後條文角色不一致）→ 未決
        decided = {"ROLE_FROM_JI_PARENT", "ROLE_ENFORCEMENT_DEFAULT"} & set(ref.flags)
        return None if decided else "B5_ENFORCEMENT_RULES_NO_JI"
    if (ref.role == "SPECIFIC" and ref.law and ref.law != PARENT_LAW and law_class
            and law_class.get(ref.law) not in ("obligation", "structure", None)):
        return f"B5_CLASS_{law_class.get(ref.law)}"
    return None


def resolve_ref(ref, event_date: str, idx: LawIndex) -> tuple[str | None, str | None]:
    """→ (條層級 ID「<vid>/a<條>」, None) 或 (None, UNRESOLVED 原因)。"""
    if ref.law is None:
        return None, "LAW_UNKNOWN_NAME" if "LAW_UNKNOWN_NAME" in ref.flags else "LAW_MISSING"
    if ref.law == "<ANAPHORA_LAW>":
        return None, "ANAPHORA_LAW"
    if "OLD_NAME" in ref.flags:
        return None, "OLD_NAME"
    if ref.role == "OUT_OF_SCOPE":
        return None, "OUT_OF_SCOPE_LAW"
    if ref.law not in idx.registry.by_law:
        return None, "LAW_NOT_IN_CORPUS"
    k = _akey(ref)
    vid, why = idx.bind_ref(ref.law, event_date, k, ref.paragraph)     # CC-9：條（項）層級施行日
    if vid is None:
        return None, why
    arts = idx.articles.get(vid, {})
    if k not in arts:
        return None, "ARTICLE_NOT_IN_VERSION"
    if arts[k]:
        return None, "ARTICLE_DELETED"
    return f"{vid}/{k}", None


def build_gold(refs, event_date: str, versions: LawIndex, verify_status: dict | None = None) -> dict:
    """四層標籤（V-03）：
    gold_specific             SPECIFIC → 條層級版本化 ID（主評估）
    gold_specific_fine        SPECIFIC 且原文寫到項／款／目 → 細粒度 ID
    gold_basis                BASIS（職安法母法依據，含項款）→ 細粒度 ID（V-01 包含對）
    gold_specific_consistent  gold_specific 中，引用核對至少一次為 CONSISTENT 者（V-02 敏感度分析）
    unresolved                [(原字串, 原因)]：不進評估、計數
    另回傳 concepts（條 ID → concept_id）、other_roles（MANAGEMENT／PENALTY 等，不進主評估，B9）、role_undecided。"""
    out = {"gold_specific": [], "gold_specific_fine": [], "gold_basis": [], "gold_specific_consistent": [],
           "unresolved": [], "concepts": {}, "other_roles": {}, "role_undecided": [], "parent_direct": []}
    for ref in refs:
        art_id, why = resolve_ref(ref, event_date, versions)
        if why:
            out["unresolved"].append((ref.raw, why))
            continue
        und = role_undecided(ref, versions.law_class)
        if und:
            out["role_undecided"].append((ref.raw, und))
            out["unresolved"].append((ref.raw, "ROLE_UNDECIDED"))
            continue
        vid, k = art_id.rsplit("/", 1)
        cid = versions.concepts.get(vid, {}).get(k)
        if ref.role == "SPECIFIC":
            out["gold_specific"].append(art_id)
            if ref.law == PARENT_LAW:
                out["parent_direct"].append(art_id)          # B5：「母法直接義務」子集（另報）
            out["concepts"][art_id] = cid
            if ref.paragraph or ref.subparagraph or ref.item:
                out["gold_specific_fine"].append(_fine(art_id, ref))
        elif ref.role == "BASIS":
            out["gold_basis"].append(_fine(art_id, ref))
        else:
            out["other_roles"].setdefault(ref.role, []).append(_fine(art_id, ref))
    for k in ("gold_specific", "gold_specific_fine", "gold_basis", "parent_direct"):
        out[k] = sorted(set(out[k]))
    out["other_roles"] = {r: sorted(set(v)) for r, v in out["other_roles"].items()}
    if verify_status:
        out["gold_specific_consistent"] = sorted(a for a in out["gold_specific"]
                                                 if CONSISTENT in (verify_status.get(a) or []))
    return out

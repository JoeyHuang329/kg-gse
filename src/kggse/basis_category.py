"""母法款別（BasisCategory）：職業安全衛生法第 6 條第 1 項各款。

款次與文字**只能來自 PDF**（版本 JSON 的 a6 → 第 1 項 → 款），不用記憶補。
節點 ID＝`<職安法版本 ID>/a6/p1/s<k>`；與條文切分產生的「款」節點同一個 ID（BasisCategory 是它的角色，
所以 build_kg 對這些款只輸出一個節點、type=BasisCategory、level=subparagraph）。

三個版本之間的款層級對齊（`align_basis`）：
  SAME      同款次、文字相同
  MODIFIED  同款次、文字不同（附相似度）
  MOVED     文字相同但款次不同（可能是增刪款造成的移位）——人工確認
  ADDED / DELETED  只出現在新版／舊版
不自動修正；變動列入 alignment_review.md 的獨立一節。
"""
from __future__ import annotations
import difflib
import json
import re
from pathlib import Path

from .versions import VersionRegistry

PARENT_LAW = "職業安全衛生法"
ARTICLE_KEY = "a6"
PARAGRAPH_NUM = 1
_LEAD_RE = re.compile(r"^\s*[一二三四五六七八九十]+、\s*")


def extract_basis_categories(version: dict, article_key: str = ARTICLE_KEY, paragraph_num: int = PARAGRAPH_NUM) -> list[dict]:
    """從一個職安法版本 JSON 抽出第 6 條第 1 項各款。回傳 [{id, version, num, text, text_body, article_text_head}]。"""
    art = next((a for a in version["articles"] if a["key"] == article_key), None)
    if art is None:
        return []
    para = next((p for p in art.get("paragraphs", []) if p.get("num") == paragraph_num), None)
    if para is None:
        return []
    out = []
    for ch in para.get("children", []):
        text = re.sub(r"\s+", "", ch["text"])
        out.append({"id": f"{version['version_id']}/{article_key}/p{paragraph_num}/s{ch['num']}",
                    "version": version["version_id"], "num": ch["num"], "text": text,
                    "text_body": _LEAD_RE.sub("", text), "lead": re.sub(r"\s+", "", para["text"])})
    return out


def _norm(t: str) -> str:
    return re.sub(r"[\s，。、；：]", "", _LEAD_RE.sub("", t))


def align_basis(old: list[dict], new: list[dict]) -> list[dict]:
    """相鄰版本的款層級對齊。回傳 [{old, new, kind, score}]（old／new 是款次，可為 None）。"""
    rows: list[dict] = []
    used_new: set[int] = set()
    used_old: set[int] = set()
    onum = {c["num"]: c for c in old}
    nnum = {c["num"]: c for c in new}
    for k in sorted(set(onum) & set(nnum)):
        a, b = onum[k], nnum[k]
        if _norm(a["text"]) == _norm(b["text"]):
            rows.append({"old": k, "new": k, "kind": "SAME", "score": 1.0})
            used_old.add(k); used_new.add(k)
    for k in sorted(set(onum) - used_old):
        # 文字相同但款次不同
        hit = [j for j in nnum if j not in used_new and _norm(nnum[j]["text"]) == _norm(onum[k]["text"])]
        if hit:
            rows.append({"old": k, "new": hit[0], "kind": "MOVED", "score": 1.0})
            used_old.add(k); used_new.add(hit[0])
    for k in sorted((set(onum) & set(nnum)) - used_old - used_new):
        s = difflib.SequenceMatcher(None, _norm(onum[k]["text"]), _norm(nnum[k]["text"])).ratio()
        rows.append({"old": k, "new": k, "kind": "MODIFIED", "score": round(s, 3)})
        used_old.add(k); used_new.add(k)
    for k in sorted(set(onum) - used_old):
        rows.append({"old": k, "new": None, "kind": "DELETED", "score": 0.0})
    for k in sorted(set(nnum) - used_new):
        rows.append({"old": None, "new": k, "kind": "ADDED", "score": 0.0})
    rows.sort(key=lambda r: (r["new"] if r["new"] is not None else 10**6, r["old"] if r["old"] is not None else 10**6))
    return rows


def build_basis_table(versions: dict[str, dict], registry: VersionRegistry, parent_law: str = PARENT_LAW) -> dict:
    """versions: version_id → 版本 JSON。回傳 {"versions": [{version, effective_from, valid_to, n, categories:[…]}], "alignment": […]}。"""
    vs = []
    for v in registry.by_law.get(parent_law, []):
        d = versions.get(v.vid)
        if not d:
            continue
        lo, hi = registry.interval(v)
        cats = extract_basis_categories(d)
        for c in cats:
            c.update(valid_from=lo, valid_to=hi, law_name_at_version=d.get("law_name_at_version"))
        vs.append({"version": v.vid, "effective_from": lo, "valid_to": hi, "flags": list(v.flags), "n": len(cats),
                   "categories": cats})
    align = []
    for a, b in zip(vs, vs[1:]):
        align.append({"old_version": a["version"], "new_version": b["version"],
                      "rows": align_basis(a["categories"], b["categories"])})
    return {"parent_law": parent_law, "article": f"{ARTICLE_KEY}/p{PARAGRAPH_NUM}", "versions": vs, "alignment": align}


def basis_category_at(event_date: str, registry: VersionRegistry | None = None, table: dict | None = None,
                      root: Path | None = None) -> list[dict]:
    """事故發生日當時有效的職安法第 6 條第 1 項各款（[{id, num, text, version, valid_from, valid_to}]）。

    registry／table 不給時從 data/interim/versions/registry.json 與 data/interim/kg/basis_categories.json 載入。
    當時沒有有效版本（日期早於最早版本）→ 回傳 []，呼叫端要報缺版本，不要用其他版本代替。"""
    if root is None:
        root = Path(__file__).resolve().parents[2]
    if registry is None:
        registry = VersionRegistry.load(root / "data/interim/versions/registry.json")
    if table is None:
        table = json.loads((root / "data/interim/kg/basis_categories.json").read_text(encoding="utf-8"))
    v = registry.version_at(table.get("parent_law", PARENT_LAW), event_date)
    if v is None:
        return []
    for blk in table["versions"]:
        if blk["version"] == v.vid:
            return list(blk["categories"])
    return []

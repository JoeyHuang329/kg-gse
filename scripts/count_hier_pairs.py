"""包含對（V-01；61 §4.2、62 §4；CC-21 括號層級）：只用 train。

只有「同一個括號區塊」中 SPECIFIC 條文與母法依據（BASIS，通常寫在「暨」之後）的配對才算；一個括號有多個
SPECIFIC 時，每個都和同括號的母法依據配對。案件層級的跨括號共現一律不算（CC-21，取代 4-1 的案件層級版本）。
- specific：括號中 SPECIFIC 引用綁定的條（須在該案 gold_specific），以 concept 表示（v1 train 的 concepts）。
- basis：括號中 BASIS 引用寫到的最細層級（款 > 項 > 條）：綁定的條 ID ＋ 原文寫到的項款（例 a6 ＋ /p1/s5）；
  同一括號同時有上層與下層（a6/p1 與 a6/p1/s5）時只留下層。
- 以「案件數」計數（同一案多個括號重複出現只算 1），≥ min_cases（預設 2）才保留。

輸入：data/processed/v1/train.jsonl（案件集合與 concepts）、data/interim/cases/cases_labeled.jsonl（括號區塊）、
      legal_nodes／legal_edges（v1）。
輸出（data/interim/hier/）：
- hier_pairs.jsonl：specific_concept、basis_node、n_cases
- hier_summary.json：統計；hier_nonA6_blocks.jsonl：basis 不在職安法第 6 條之下的配對與括號原文（給使用者判斷）
- basis_nodes.jsonl：用到的 basis 節點與 CC-22 文字（kggse.node_text.basis_text）
舊的案件層級輸出改名為 hier_pairs_caselevel_superseded.jsonl（保留，不使用）。

CC-24 母法內部結構配對：職安法每個版本的 a6/p1/sK ⊑ a6/p1（全部款，不需共現門檻），kind=structural；
括號配對 kind=bracket。兩類合併寫入 hier_pairs.jsonl。欄位：kind、specific_concept（bracket）、specific_node（structural）、
basis_node、n_cases（structural 為 null）。括號配對寫到款（例 c ⊑ a6/p1/s5）時，經 a6/p1/s5 ⊑ a6/p1 連到項。

用法：python scripts/count_hier_pairs.py [--min-cases 2]
"""
from __future__ import annotations
import argparse, collections, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.node_text import basis_text  # noqa: E402

V1 = ROOT / "data" / "processed" / "v1"
LABELED = ROOT / "data" / "interim" / "cases" / "cases_labeled.jsonl"
OUT = ROOT / "data" / "interim" / "hier"
PARENT = "職業安全衛生法"


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def finest(nodes) -> list[str]:
    """有下層節點時去掉上層（a6/p1 與 a6/p1/s5 並存 → 只留 a6/p1/s5）。"""
    s = set(nodes)
    return sorted(n for n in s if not any(o != n and o.startswith(n + "/") for o in s))


def is_parent_a6(node_id: str) -> bool:
    """職安法第 6 條（含其項款）。"""
    parts = node_id.split("/")
    return parts[0].split("@")[0] == PARENT and len(parts) > 1 and parts[1] == "a6"


def basis_node(ref: dict) -> str | None:
    """BASIS 引用 → 最細節點：綁定的條 ID ＋ 原文寫到的項款。例：id 職業安全衛生法/a6/p1/s5、bound …@2013-07-03/a6 → …/a6/p1/s5。"""
    if not ref.get("bound") or ref.get("unresolved"):
        return None
    tail = ref["id"].split("/")[2:]
    return "/".join([ref["bound"]] + tail)


def block_pairs(case_labeled: dict, gold_specific, concepts: dict):
    """一案 → {(specific_concept, basis_node): [括號原文…]}（只計同一括號內的配對）。"""
    gold = set(gold_specific)
    out = collections.defaultdict(list)
    for b in case_labeled.get("citations") or []:
        specs = {r["bound"] for r in b["refs"] if r["role"] == "SPECIFIC" and r.get("bound") and not r.get("unresolved")
                 and r["bound"] in gold and concepts.get(r["bound"])}
        basis = finest(n for r in b["refs"] if r["role"] == "BASIS" for n in [basis_node(r)] if n)
        for s in specs:
            for bn in basis:
                out[(concepts[s], bn)].append(b["block"])
    return out


def structural_pairs(N: dict) -> list[dict]:
    """CC-24：職安法各版本 a6/p1 底下的全部款（BasisCategory 節點，basis_of＝a6/p1）→ (款 ⊑ a6/p1)。"""
    rows = []
    for nid, n in sorted(N.items()):
        if n.get("type") == "BasisCategory" and n.get("law") == PARENT and n.get("basis_of", "").endswith("/a6/p1"):
            rows.append({"kind": "structural", "specific_concept": None, "specific_node": nid,
                         "basis_node": n["basis_of"], "n_cases": None})
    return rows


def count_pairs(train: list[dict], labeled: dict, min_cases: int = 2):
    cnt: collections.Counter = collections.Counter()
    blocks = collections.defaultdict(list)
    for c in train:
        cl = labeled.get(c["case_id"])
        if cl is None:
            continue
        for k, bl in block_pairs(cl, c["gold_specific"], c["concepts"]).items():
            cnt[k] += 1
            blocks[k].append((c["case_id"], bl[0]))
    kept = {k: v for k, v in cnt.items() if v >= min_cases}
    return kept, cnt, blocks


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-cases", type=int, default=2)
    args = ap.parse_args()
    train = load_jsonl(V1 / "train.jsonl")
    ids = {c["case_id"] for c in train}
    labeled = {c["case_id"]: c for c in load_jsonl(LABELED) if c["case_id"] in ids}
    N = {n["node_id"]: n for n in load_jsonl(V1 / "legal_nodes.jsonl")}
    children = collections.defaultdict(list)
    for e in load_jsonl(V1 / "legal_edges.jsonl"):
        if e["rel"] == "HAS_PART":
            children[e["src"]].append(e["dst"])
    kept, allc, blocks = count_pairs(train, labeled, args.min_cases)
    OUT.mkdir(parents=True, exist_ok=True)
    rows = sorted(({"kind": "bracket", "specific_concept": s, "specific_node": None, "basis_node": b, "n_cases": n}
                   for (s, b), n in kept.items()),
                  key=lambda r: (-r["n_cases"], r["specific_concept"], r["basis_node"]))
    struct = structural_pairs(N)
    (OUT / "hier_pairs.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows + struct),
                                          encoding="utf-8")
    struct_set = {(r["specific_node"], r["basis_node"]) for r in struct}
    kuan_bracket = sorted({r["basis_node"] for r in rows if "/p1/s" in r["basis_node"]})
    chained = {b: any(sn == b for sn, _ in struct_set) for b in kuan_bracket}

    basis_used = sorted({r["basis_node"] for r in rows} | {x for r in struct for x in (r["specific_node"], r["basis_node"])})
    bn = [{"node_id": b, "type": N.get(b, {}).get("type"),
           "text_source": "text_with_context" if N.get(b, {}).get("text_with_context") else "derived",
           "text": basis_text(b, N, children) if b in N else ""} for b in basis_used]
    (OUT / "basis_nodes.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in bn), encoding="utf-8")

    non_a6 = [{"specific_concept": s, "basis_node": b, "n_cases": n, "kept": n >= args.min_cases,
               "blocks": [{"case_id": cid, "block": bl} for cid, bl in blocks[(s, b)]]}
              for (s, b), n in sorted(allc.items(), key=lambda kv: (-kv[1], kv[0]))
              if not is_parent_a6(b)]
    (OUT / "hier_nonA6_blocks.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in non_a6), encoding="utf-8")

    # train gold 中有包含對的比例：該案中，此條的 concept 與同括號的某 basis 構成保留的配對
    occ = cov = 0
    for c in train:
        cl = labeled.get(c["case_id"])
        have = {s for (s, b) in (block_pairs(cl, c["gold_specific"], c["concepts"]) if cl else {}) if (s, b) in kept}
        for a in c["gold_specific"]:
            occ += 1
            cov += c["concepts"].get(a) in have
    train_concepts = {c["concepts"][a] for c in train for a in c["gold_specific"] if c["concepts"].get(a)}
    by_basis, by_basis_cases = collections.Counter(), collections.Counter()
    for r in rows:
        by_basis[r["basis_node"]] += 1
        by_basis_cases[r["basis_node"]] += r["n_cases"]
    summary = {
        "level": "bracket（CC-21）＋structural（CC-24）", "n_structural": len(struct),
        "bracket_kuan_chained_to_a6p1": chained, "min_cases": args.min_cases, "n_train_cases": len(train),
        "n_pairs_all": len(allc), "n_pairs_kept": len(rows),
        "n_specific_concepts_covered": len({s for s, _ in kept}), "n_train_gold_concepts": len(train_concepts),
        "n_basis_nodes": len(basis_used),
        "basis_by_pairs": [[b, by_basis[b], by_basis_cases[b]] for b, _ in by_basis.most_common()],
        "train_gold_occurrences": occ, "train_gold_occurrences_with_pair": cov,
        "frac_train_gold_with_pair": round(cov / occ, 4) if occ else None,
        "n_nonA6_pairs_all": len(non_a6), "n_nonA6_pairs_kept": sum(r["kept"] for r in non_a6),
        "basis_missing_in_legal_nodes": [b for b in basis_used if b not in N],
        "basis_type_counts": dict(collections.Counter(N[b]["type"] for b in basis_used if b in N)),
    }
    (OUT / "hier_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if len(rows) < 30:
        print("⚠ 包含對 < 30：照做，並在 PROGRESS 記下限制（61 §4.2）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""包含對（V-01；61 §4.2、62 §4）：只用 train。

每案的 (gold_specific 的 concept, gold_basis 的節點) 配對，以「同時出現的 train 案件數」計數，≥ min_cases（預設 2）才保留。
basis 節點：同一案中若同時有某節點與其下層節點（例：a6/p1 與 a6/p1/s5），只保留最細的一層（寫到款就用款）。

輸出（data/interim/hier/，可重建）：
- hier_pairs.jsonl：specific_concept、basis_node、n_cases
- hier_summary.json：統計（配對數、涵蓋 concept、basis 分布、train gold 有包含對的比例、缺 text_with_context 的節點）
- basis_nodes.jsonl：被用到的 basis 節點；legal_nodes 只有「條」有 text_with_context，項、款沒有 →
  另外組一段 derived_text（法規名｜章｜第N條第M項第K款：項首句＋款文字），標 text_source="derived"，供 M4 編碼用（待確認）。

用法：python scripts/count_hier_pairs.py [--min-cases 2]
"""
from __future__ import annotations
import argparse, collections, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "data" / "processed" / "v1"
OUT = ROOT / "data" / "interim" / "hier"
CONTEXT_MAX = 1800


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def finest(nodes) -> list[str]:
    """同一案的 basis 節點：有下層節點時去掉上層（a6/p1 與 a6/p1/s5 並存 → 只留 a6/p1/s5）。"""
    s = set(nodes)
    return sorted(n for n in s if not any(o != n and o.startswith(n + "/") for o in s))


def count_pairs(train: list[dict], min_cases: int = 2):
    cnt: collections.Counter = collections.Counter()
    dropped_coarse = 0
    for c in train:
        spec = {c["concepts"][a] for a in c["gold_specific"] if c["concepts"].get(a)}
        basis = finest(c.get("gold_basis") or [])
        dropped_coarse += len(set(c.get("gold_basis") or [])) - len(basis)
        for s in spec:
            for b in basis:
                cnt[(s, b)] += 1
    kept = {k: v for k, v in cnt.items() if v >= min_cases}
    return kept, cnt, dropped_coarse


def _label(node: dict, art: dict) -> str:
    key = art.get("key", "")
    num = key[1:].replace("-", "條之") if "-" in key else key[1:]
    s = f"第{num}條" if "條之" not in num else f"第{num}"
    parts = node["node_id"][len(art["node_id"]):].strip("/").split("/") if node["node_id"] != art["node_id"] else []
    for p in parts:
        s += f"第{p[1:]}項" if p.startswith("p") else f"第{p[1:]}款" if p.startswith("s") else f"第{p[1:]}目" if p.startswith("i") else ""
    return s


def derived_text(nid: str, N: dict, children: dict) -> str:
    """項、款節點的 text_with_context 替代：法規名｜章｜條項款標籤：上層項首句（款時）＋本節點與其下層文字。"""
    parts = nid.split("/")
    art = N.get("/".join(parts[:2]))
    node = N[nid]
    if art is None:
        return node.get("text", "")
    def order(ch):                                       # 款、目依編號數值排序（edges 中是字串順序：s1, s10, s11, s2…）
        tail = ch.rsplit("/", 1)[-1]
        return (tail[:1], int(tail[1:]) if tail[1:].isdigit() else 0, tail)

    def flat(x):
        return " ".join([N[x].get("text", "")] + [flat(ch) for ch in sorted(children.get(x, []), key=order)]).strip()
    lead = ""
    if len(parts) >= 4:                                  # 款、目：加上所屬項的首句
        lead = N.get("/".join(parts[:3]), {}).get("text", "") + " "
    head = "｜".join(x for x in (art.get("law"), art.get("chapter") if art.get("chapter") not in (None, "None") else None,
                                   _label(node, art)) if x)
    return (head + "：" + lead + flat(nid))[:CONTEXT_MAX]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-cases", type=int, default=2)
    args = ap.parse_args()
    train = load_jsonl(V1 / "train.jsonl")
    N = {n["node_id"]: n for n in load_jsonl(V1 / "legal_nodes.jsonl")}
    children = collections.defaultdict(list)
    for e in load_jsonl(V1 / "legal_edges.jsonl"):
        if e["rel"] == "HAS_PART":
            children[e["src"]].append(e["dst"])
    kept, allc, dropped = count_pairs(train, args.min_cases)
    OUT.mkdir(parents=True, exist_ok=True)
    rows = sorted(({"specific_concept": s, "basis_node": b, "n_cases": n} for (s, b), n in kept.items()),
                  key=lambda r: (-r["n_cases"], r["specific_concept"], r["basis_node"]))
    (OUT / "hier_pairs.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")

    basis_used = sorted({r["basis_node"] for r in rows})
    missing_node = [b for b in basis_used if b not in N]
    no_twc = [b for b in basis_used if b in N and not N[b].get("text_with_context")]
    bn = []
    for b in basis_used:
        n = N.get(b, {})
        twc = n.get("text_with_context")
        bn.append({"node_id": b, "type": n.get("type"), "text_source": "text_with_context" if twc else "derived",
                   "text": twc or (derived_text(b, N, children) if b in N else "")})
    (OUT / "basis_nodes.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in bn), encoding="utf-8")

    kept_concepts = {s for s, _ in kept}
    occ = cov = 0
    kept_set = set(kept)
    for c in train:
        basis = finest(c.get("gold_basis") or [])
        for a in c["gold_specific"]:
            occ += 1
            s = c["concepts"].get(a)
            if s and any((s, b) in kept_set for b in basis):
                cov += 1
    train_concepts = {c["concepts"][a] for c in train for a in c["gold_specific"] if c["concepts"].get(a)}
    by_basis = collections.Counter()
    by_basis_cases = collections.Counter()
    for r in rows:
        by_basis[r["basis_node"]] += 1
        by_basis_cases[r["basis_node"]] += r["n_cases"]
    summary = {
        "min_cases": args.min_cases, "n_train_cases": len(train),
        "n_pairs_all": len(allc), "n_pairs_kept": len(rows),
        "n_specific_concepts_covered": len(kept_concepts), "n_train_gold_concepts": len(train_concepts),
        "n_basis_nodes": len(basis_used),
        "basis_top10_by_pairs": [[b, by_basis[b], by_basis_cases[b]] for b, _ in by_basis.most_common(10)],
        "train_gold_occurrences": occ, "train_gold_occurrences_with_pair": cov,
        "frac_train_gold_with_pair": round(cov / occ, 4) if occ else None,
        "n_coarse_basis_dropped": dropped,
        "basis_missing_in_legal_nodes": missing_node,
        "basis_without_text_with_context": no_twc,
        "basis_type_counts": dict(collections.Counter(N[b]["type"] for b in basis_used if b in N)),
    }
    (OUT / "hier_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "basis_without_text_with_context"}, ensure_ascii=False, indent=1))
    print(f"缺 text_with_context（以 derived_text 代替）：{len(no_twc)} 個節點")
    if len(rows) < 30:
        print("⚠ 包含對 < 30：照做，並在 PROGRESS 記下限制（61 §4.2）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

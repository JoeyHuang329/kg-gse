"""4-2a 句向量的唯一輸入來源（CC-22；4-1b 第 4 點）：圖中全部條、項、款、目與母法依據節點的編碼文字（NFKC）。

- 條：text_with_context；項、款、目：「法規名｜第N條第M項（第K款）：該節點原文」；
- 母法依據（BasisCategory 節點，以及 hier_pairs 中當作 basis 的項）：CC-22 文字（kggse.node_text.basis_text）。
- docs_plain（V-11 消融，只有條）：「法規名：條文」。
輸入：data/processed/v1/legal_nodes.jsonl、legal_edges.jsonl、data/interim/hier/hier_pairs.jsonl。
輸出：data/interim/emb/node_texts.jsonl、data/interim/emb/docs_plain.jsonl（node_id、type、text_kind、text）。

用法：python scripts/make_node_texts.py
"""
from __future__ import annotations
import collections, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.node_text import basis_text, part_text, plain_text  # noqa: E402

V1 = ROOT / "data" / "processed" / "v1"
OUT = ROOT / "data" / "interim" / "emb"
TYPES = ("Article", "Paragraph", "Subparagraph", "Item", "BasisCategory")


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def main() -> int:
    N = {n["node_id"]: n for n in load_jsonl(V1 / "legal_nodes.jsonl")}
    children = collections.defaultdict(list)
    for e in load_jsonl(V1 / "legal_edges.jsonl"):
        if e["rel"] == "HAS_PART":
            children[e["src"]].append(e["dst"])
    hp = ROOT / "data" / "interim" / "hier" / "hier_pairs.jsonl"
    basis = {r["basis_node"] for r in load_jsonl(hp)} if hp.exists() else set()
    rows, plain = [], []
    for nid, n in N.items():
        t = n.get("type")
        if t not in TYPES:
            continue
        if t == "BasisCategory" or nid in basis:
            kind, text = "basis_cc22", basis_text(nid, N, children)
        elif t == "Article":
            kind, text = "text_with_context", basis_text(nid, N, children)   # 條：text_with_context（NFKC）
            plain.append({"node_id": nid, "type": t, "text_kind": "plain", "text": plain_text(nid, N)})
        else:
            kind, text = "part", part_text(nid, N)
        rows.append({"node_id": nid, "type": t, "text_kind": kind, "text": text})
    OUT.mkdir(parents=True, exist_ok=True)
    for name, rs in (("node_texts.jsonl", rows), ("docs_plain.jsonl", plain)):
        (OUT / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rs), encoding="utf-8")
    c = collections.Counter((r["type"], r["text_kind"]) for r in rows)
    lens = sorted(len(r["text"]) for r in rows)
    print(json.dumps({"n_nodes": len(rows), "by_type_kind": {f"{a}/{b}": v for (a, b), v in sorted(c.items())},
                      "n_docs_plain": len(plain), "empty_text": sum(1 for r in rows if not r["text"].split("：", 1)[-1].strip()),
                      "chars_median": lens[len(lens) // 2], "chars_p95": lens[int(len(lens) * .95)], "chars_max": lens[-1]},
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

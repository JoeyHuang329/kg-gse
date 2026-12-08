"""圖 2（V-11；61 §1.2）：從 kg-v1 匯出「公式 → 變數 → 附表（LOOKUP_IN）」的子圖，存成 JSON 與 Mermaid 草稿。

預設：升降機安全檢查構造標準@2014-06-27 第 8 條（三行分數 → 合併算式 → 變數 ω（挫曲係數）→ 附表）。
做法：以條文節點為起點，沿 HAS_FORMULA、VARIABLE_OF、LOOKUP_IN、CITES_APPENDIX、HAS_TABLE 擴展兩層（兩個方向）；
附表列（AppendixRow）最多列 --max-rows 個。節點附 page（若圖譜有記錄），供對回原 PDF 頁碼（61 §1.2 驗收）。
只含法規條文（公開資料），不含任何報告內容。

輸出：results/figures/fig2_formula_appendix.json、fig2_formula_appendix.md（Mermaid）。
用法：python scripts/export_fig2.py [--article 升降機安全檢查構造標準@2014-06-27/a8]
"""
from __future__ import annotations
import argparse, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELS = {"HAS_FORMULA", "VARIABLE_OF", "LOOKUP_IN", "CITES_APPENDIX", "HAS_TABLE"}


def load(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def label(n: dict) -> str:
    t = n.get("type")
    nid = n["node_id"]
    if t == "Article":
        return f"{n.get('law', '')} {nid.rsplit('/', 1)[-1].replace('a', '第', 1)}條"
    if t == "Formula":
        return f"公式：{n.get('expr', '')}"
    if t == "Variable":
        return f"變數 {n.get('symbol') or nid.rsplit(':', 1)[-1]}：{str(n.get('description') or n.get('text') or '')[:30]}"
    if t in ("Appendix", "Table"):
        md = [r for r in str(n.get("markdown") or "").splitlines() if r.startswith("|") and not r.startswith("|---")]
        ex = "；".join(" ".join(c.strip() for c in r.strip("|").split("|") if c.strip())[:40] for r in md[:2])
        return f"附表：{str(n.get('title') or nid.rsplit('/', 1)[-1])[:30]}（{n.get('n_pages') or '?'} 頁）" + (f"｜{ex}…" if ex else "")
    if t == "AppendixRow":
        return "附表列：" + str(n.get("text") or n.get("cells") or "")[:40]
    return f"{t}：{nid.rsplit('/', 1)[-1]}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--article", default="升降機安全檢查構造標準@2014-06-27/a8")
    ap.add_argument("--max-rows", type=int, default=4)
    ap.add_argument("--out-dir", default=str(ROOT / "results" / "figures"))
    a = ap.parse_args()
    kg = ROOT / "data" / "processed" / "v1"
    nodes = {n["node_id"]: n for n in load(kg / "legal_nodes.jsonl")}
    edges = load(kg / "legal_edges.jsonl")
    if a.article not in nodes:
        raise SystemExit(f"圖譜沒有 {a.article}")
    keep, frontier = {a.article}, {a.article}
    for _ in range(3):
        nxt = set()
        for e in edges:
            if (e.get("rel") or e.get("type")) not in RELS:
                continue
            for x, y in ((e["src"], e["dst"]), (e["dst"], e["src"])):
                if x in frontier and y not in keep and (y.startswith(a.article) or (e.get("rel") == "LOOKUP_IN")
                                                        or x.startswith(a.article)):
                    nxt.add(y)
        keep |= nxt
        frontier = nxt
    # 附表的列（HAS_PART）：最多 max_rows 個
    apps = [k for k in keep if nodes.get(k, {}).get("type") in ("Appendix", "Table") or "/appendix/" in k]
    rows = []
    for e in edges:
        if (e.get("rel") or e.get("type")) == "HAS_PART" and e["src"] in apps and nodes.get(e["dst"], {}).get("type") == "AppendixRow":
            rows.append(e["dst"])
    keep |= set(rows[:a.max_rows])
    sub_e = [e for e in edges if e["src"] in keep and e["dst"] in keep and (e.get("rel") or e.get("type")) in RELS | {"HAS_PART"}]
    sub_n = [{"node_id": k, "type": nodes.get(k, {}).get("type"), "label": label(nodes.get(k, {"node_id": k})),
              "page": nodes.get(k, {}).get("page")} for k in sorted(keep)]
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "fig2_formula_appendix.json").write_text(json.dumps({"article": a.article, "nodes": sub_n, "edges": sub_e,
                                                               "n_rows_total": len(rows)}, ensure_ascii=False, indent=1),
                                                    encoding="utf-8")
    ids = {n["node_id"]: f"n{i}" for i, n in enumerate(sub_n)}
    esc = lambda s: re.sub(r'["\[\]{}|<>]', " ", s)
    md = [f"# 圖 2 公式 → 附表子圖（{a.article}；kg-v1；由 scripts/export_fig2.py 產生）", "", "```mermaid", "flowchart LR"]
    md += [f'  {ids[n["node_id"]]}["{esc(n["label"])}{(" (p." + str(n["page"]) + ")") if n["page"] else ""}"]' for n in sub_n]
    md += [f'  {ids[e["src"]]} -->|{e.get("rel") or e.get("type")}| {ids[e["dst"]]}' for e in sub_e]
    md += ["```", "", f"- 節點 {len(sub_n)}、邊 {len(sub_e)}；附表列共 {len(rows)} 列，圖中只列前 {min(len(rows), a.max_rows)} 列。",
           "- 報告時再美化版面；節點的頁碼（p.）用來對回原 PDF（61 §1.2 驗收）。"]
    (out / "fig2_formula_appendix.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"節點 {len(sub_n)}、邊 {len(sub_e)}：{[n['label'][:30] for n in sub_n]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

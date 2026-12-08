"""P2：法規知識圖譜 → data/interim/kg/{legal_nodes.jsonl, legal_edges.jsonl, legal_unresolved.jsonl, kg_stats.md}

    python -m kggse.stages.build_kg --config configs/data.yaml

前置：parse_laws → build_registry → align_versions。輸入與約定見 kggse.kg_builder 模組說明。
不建 BASIS_CATEGORY、CO_CITED、BASIS_OF 邊（只能用 train 統計，P5 之後）。
"""
from __future__ import annotations
import csv, json
from collections import Counter
from pathlib import Path

from .common import ROOT, load_config, parse_args


def load_alignment_pairs(align_dir: Path) -> list[dict]:
    pf = align_dir / "pairs.json"
    if not pf.exists():
        return []
    out = []
    for p in json.loads(pf.read_text(encoding="utf-8")):
        with (align_dir / p["file"]).open(encoding="utf-8-sig", newline="") as f:
            rows = [{"old_key": r["old_key"] or None, "new_key": r["new_key"] or None, "kind": r["kind"],
                     "score": float(r["score"])} for r in csv.DictReader(f)]
        out.append({**p, "rows": rows})
    return out


def build(cfg: dict):
    from ..versions import VersionRegistry
    from ..kg_builder import KGBuilder
    from ..text_corrections import load_corrections
    from .parse_laws import load_versions
    from .align_versions import law_class_map
    from ..labels import load_effective_overrides
    interim = ROOT / cfg.get("interim", "data/interim")
    reg = VersionRegistry.load(interim / "versions" / "registry.json")
    versions = load_versions(interim / "laws")
    appendices = [json.loads(f.read_text(encoding="utf-8")) for f in sorted((interim / "appendix").glob("*.json"))]
    aliases_p = interim / "laws" / "aliases.json"
    aliases = json.loads(aliases_p.read_text(encoding="utf-8")) if aliases_p.exists() else None
    concepts_p = interim / "alignment" / "concepts.json"
    concepts = json.loads(concepts_p.read_text(encoding="utf-8")) if concepts_p.exists() else {}
    corr_path = ROOT / cfg.get("text_corrections", "configs/text_corrections.yaml")
    kgc = cfg.get("kg", {})
    b = KGBuilder(versions, reg, appendices, concepts, load_alignment_pairs(interim / "alignment"), None,
                  load_corrections(corr_path), aliases, law_class_map(cfg), as_of=str(cfg.get("as_of", "2026-11-29")),
                  scope_start=str(cfg.get("alignment", {}).get("scope_start", "2014-07-03")),
                  context_max_chars=int(kgc.get("context_max_chars", 1800)),
                  table_summary_rows=int(kgc.get("table_summary_rows", 3)), table_summary_chars=int(kgc.get("table_summary_chars", 400)),
                  range_max_articles=int(kgc.get("range_max_articles", 60)),
                  effective_overrides=load_effective_overrides(ROOT / "configs" / "article_effective_overrides.yaml"))
    b.build()
    return b


def write_stats(path: Path, b, nodes: list[dict], edges: list[dict]) -> dict:
    nt = Counter(n["type"] for n in nodes)
    er = Counter(e["rel"] for e in edges)
    unres = Counter(u["rel"] for u in b.unresolved)
    un_reason = Counter((u["rel"], u["reason"]) for u in b.unresolved)
    ref_ok = Counter(e.get("ref_kind") for e in edges if e["rel"] == "REFERS_TO")
    ref_bad = Counter(u.get("ref_kind") for u in b.unresolved if u["rel"] == "REFERS_TO")
    L = ["# 法規知識圖譜統計（build_kg）", "", f"- 版本數：{nt['LawVersion']}；法規數：{nt['Law']}；as_of：{b.as_of}", "",
         "## 節點（type）", "", "| type | 數量 |", "|---|---|"]
    order = ["Law", "LawVersion", "Article", "Paragraph", "Subparagraph", "Item", "Concept", "BasisCategory", "Term", "NumericConstraint",
             "Formula", "Variable", "Appendix", "AppendixRow", "Exception", "Table"]
    for t in order + sorted(set(nt) - set(order)):
        L.append(f"| {t} | {nt.get(t, 0)} |")
    L.append(f"| **合計** | {len(nodes)} |")
    L += ["", "## 邊（rel）與解析不到（unresolved；不連邊）", "", "| rel | 邊數 | unresolved |", "|---|---|---|"]
    rels = ["HAS_PART", "NEXT_VERSION", "SAME_CONCEPT", "DELEGATED_BY", "REFERS_TO", "CITES_APPENDIX", "DEFINES", "USES_TERM",
            "USES_TERM_CANDIDATE", "HAS_THRESHOLD", "HAS_FORMULA", "VARIABLE_OF", "LOOKUP_IN", "HAS_EXCEPTION", "HAS_TABLE"]
    for r in rels + sorted(set(er) - set(rels)):
        L.append(f"| {r} | {er.get(r, 0)} | {unres.get(r, 0) if r in unres else ''} |")
    L.append(f"| **合計** | {len(edges)} | {len(b.unresolved)} |")
    L += ["", "（不含 BASIS_CATEGORY、CO_CITED、BASIS_OF：只能用 train 統計。）", "",
          "## unresolved 原因", "", "| rel | 原因 | 數量 | 說明 |", "|---|---|---|---|"]
    from ..kg_builder import UNRESOLVED_REASONS
    for (rel, reason), n in sorted(un_reason.items()):
        L.append(f"| {rel} | {reason} | {n} | {UNRESOLVED_REASONS.get(reason, '')} |")
    L += ["", "## REFERS_TO 解析率（以「來源條×目標」的參照次數計；同一對（條，目標）合併為一條邊，所以邊數 ≤ 次數）", "",
          "| kind | 已連（邊） | unresolved（次） | 解析率（邊／(邊+次)） |", "|---|---|---|---|"]
    tot_ok = tot_bad = 0
    for k in ("internal", "relative", "external"):
        ok, bad = ref_ok.get(k, 0), ref_bad.get(k, 0)
        tot_ok += ok; tot_bad += bad
        L.append(f"| {k} | {ok} | {bad} | {ok / (ok + bad):.1%} |" if ok + bad else f"| {k} | 0 | 0 | — |")
    L.append(f"| 合計 | {tot_ok} | {tot_bad} | {tot_ok / max(1, tot_ok + tot_bad):.1%} |")
    via_first = Counter(e.get("via") for e in edges if e["rel"] == "REFERS_TO")
    via_any = Counter(v for e in edges if e["rel"] == "REFERS_TO" for v in ([e.get("via")] + e.get("vias", [])[1:]))
    un_mode = Counter(u.get("mode") for u in b.unresolved if u["rel"] == "REFERS_TO")
    L += ["", "### REFERS_TO 依建邊機制（via）", "",
          "direct＝明寫條號；carried＝承接前綴（「本法第 X 條及第 Y 條」）或承接條號的裸項／款（「第 X 條第 P 項及第 Q 項」）；RANGE＝範圍展開（第 X 條至第 Y 條、第 P 項至第 Q 項）；relative＝前條／前項／本條（含細項）。"
          "同一對（src,dst）由多種機制產生時合成一條邊：`via` 記第一個、`vias` 記全部。", "",
          "| via | 邊數（以 via 計） | 邊數（含 vias 中出現） | unresolved（次，依來源參照的機制） |", "|---|---|---|---|"]
    for v in ("direct", "carried", "RANGE", "relative"):
        L.append(f"| {v} | {via_first.get(v, 0)} | {via_any.get(v, 0)} | {un_mode.get(v, 0)} |")
    L.append(f"| 合計 | {sum(via_first.values())} | | {sum(un_mode.values())} |")
    ext_bad = Counter(u["reason"] for u in b.unresolved if u["rel"] == "REFERS_TO" and u["ref_kind"] == "external")
    L += ["", f"external 未解析原因：{dict(ext_bad)}；其中語料外法規字串前 10 名："
          + str(Counter(u.get("target_text") for u in b.unresolved if u["rel"] == "REFERS_TO" and u.get("reason") == "EXTERNAL_LAW_NOT_IN_CORPUS").most_common(10)), ""]
    L += ["## 用詞（R4-13）", "",
          f"- Term 節點：{nt['Term']}；DEFINES：{er['DEFINES']}",
          f"- USES_TERM（同版本，進 text_with_context）：{er['USES_TERM']}",
          f"- USES_TERM_CANDIDATE（跨法規同詞，不進 text_with_context）：{er['USES_TERM_CANDIDATE']}",
          f"- 本版沒有定義條、其他版本有（不跨版本套用，只標記 DEFINITIONS_IN_OTHER_VERSION_ONLY）：{b.stats['terms']['versions_without_definitions_but_other_has']} 版："
          + "、".join(n["node_id"] for n in nodes if n["type"] == "LawVersion" and "DEFINITIONS_IN_OTHER_VERSION_ONLY" in n.get("flags", [])), ""]
    arts = [n for n in nodes if n["type"] == "Article"]
    lens = sorted(len(n["text_with_context"]) for n in arts)
    L += ["## text_with_context", "",
          f"- 上限 {b.cap} 字；Article {len(arts)}；長度中位數 {lens[len(lens)//2]}、P95 {lens[int(len(lens)*0.95)]}、最大 {lens[-1]}；"
          f"被截斷（CONTEXT_TRUNCATED）{sum(1 for n in arts if 'CONTEXT_TRUNCATED' in n['flags'])}",
          f"- 含用詞定義 {sum(1 for n in arts if '【用詞定義】' in n['text_with_context'])}；含表格摘要 {sum(1 for n in arts if '【表格】' in n['text_with_context'])}", ""]
    nye = [n for n in arts if "NOT_YET_EFFECTIVE" in n["flags"]]
    L += ["## 施行日（R4-11）與校正（R4-14）", "",
          f"- NOT_YET_EFFECTIVE 版本：{sum(1 for n in nodes if n['type'] == 'LawVersion' and 'NOT_YET_EFFECTIVE' in n['flags'])}；NOT_YET_EFFECTIVE 條：{len(nye)}（分布於 {len({n['version'] for n in nye})} 版）",
          f"- SOURCE_CORRECTED 條：{sum(1 for n in arts if 'SOURCE_CORRECTED' in n['flags'])}："
          + "、".join(n["node_id"] for n in arts if "SOURCE_CORRECTED" in n["flags"]), ""]
    fn = [n for n in nodes if n["type"] == "Formula"]
    L += ["## 公式", "",
          f"- Formula {len(fn)}（STACKED_FRACTION {sum(1 for n in fn if 'STACKED_FRACTION' in n['flags'] and 'LAYOUT_UNRELIABLE' not in n['flags'])}；"
          f"LAYOUT_UNRELIABLE［條文排版無法完整呈現或框線字元畫的算式，抽取不可信］{sum(1 for n in fn if 'LAYOUT_UNRELIABLE' in n['flags'])}）、Variable {nt['Variable']}、LOOKUP_IN {er['LOOKUP_IN']}；"
          f"沒有偵測到算式行而略過的佔位 {b.stats['formula']['placeholder_skipped']}", ""]
    ap = [n for n in nodes if n["type"] == "Appendix"]
    L += ["## 附表", "",
          f"- Appendix {len(ap)}（有檔 {sum(1 for n in ap if 'APPENDIX_FILE_MISSING' not in n['flags'])}；APPENDIX_FILE_MISSING {sum(1 for n in ap if 'APPENDIX_FILE_MISSING' in n['flags'])}）、"
          f"AppendixRow {nt['AppendixRow']}、CITES_APPENDIX {er['CITES_APPENDIX']}（其中 APPENDIX_VERSION_ASSUMED "
          f"{sum(1 for e in edges if e['rel'] == 'CITES_APPENDIX' and 'APPENDIX_VERSION_ASSUMED' in e.get('flags', []))}）", ""]
    dl = Counter(e["src"].split("@")[0] for e in edges if e["rel"] == "DELEGATED_BY")
    L += ["## DELEGATED_BY", "", f"- 邊 {er['DELEGATED_BY']}；有邊的法規 {len(dl)}；unresolved {unres.get('DELEGATED_BY', 0)}（見 legal_unresolved.jsonl）", ""]
    path.write_text("\n".join(L), encoding="utf-8")
    return {"nodes": dict(nt), "edges": dict(er), "unresolved": dict(unres), "unresolved_reasons": {f"{a}:{b_}": n for (a, b_), n in un_reason.items()},
            "refs": {"ok": dict(ref_ok), "bad": dict(ref_bad)}}


def main() -> None:
    args = parse_args("P2 build_kg", lambda ap: ap.add_argument("--force", action="store_true", help="覆寫 kg-v1 已登記的檔案（CC-23）"))
    cfg = load_config(args.config)
    from ..frozen_aux import guard_overwrite
    out = ROOT / cfg.get("interim", "data/interim") / "kg"
    guard_overwrite([out / "legal_nodes.jsonl", out / "legal_edges.jsonl"], args.force)   # CC-23
    b = build(cfg)
    nodes, edges, unres = b.output()
    out = ROOT / cfg.get("interim", "data/interim") / "kg"
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("legal_nodes.jsonl", nodes), ("legal_edges.jsonl", edges), ("legal_unresolved.jsonl", unres)):
        with (out / name).open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    st = write_stats(out / "kg_stats.md", b, nodes, edges)
    print(json.dumps(st, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

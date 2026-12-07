"""案件 → 四層標籤（61 §1.4、62 §1、63 §1.4；P4）。只讀 data/interim/cases/cases_raw.jsonl。

用法：python scripts/build_labels.py [--config configs/data.yaml]
輸出：
  data/interim/cases/cases_labeled.jsonl   每案＝cases_raw 欄位＋labels（四層）＋citations（區塊與解析）＋included
  data/interim/citations/review50.csv       50 個引用區塊（osha 35、taichung 15；seed）供人工核對解析（不進 git）
  data/interim/citations/role_undecided.csv B5 沒有涵蓋的角色（硬規則 7：不進 gold，等使用者裁決）
  data/interim/cases/label_stats.json       統計（資料卡用；引用核對後由 verify_citations.py 補 consistent）
引用只從原因分析＋對策的括號區塊抽取（citations.find_blocks_in_sections），不用全文。
"""
from __future__ import annotations
import argparse, collections, csv, json, random, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.citations import find_blocks_in_sections, normalize, parse_citation_block  # noqa: E402
from kggse.labels import LawIndex, build_gold, resolve_ref  # noqa: E402
from kggse.annotation import ensure_exceptions, judged, read_rows, write_rows  # noqa: E402

CASES = ROOT / "data" / "interim" / "cases"
CIT = ROOT / "data" / "interim" / "citations"
REVIEW_STRATA = {"osha": 35, "taichung": 15}
# docs/plans/65 的欄位（case_id、event_date、block、parsed、role、version_id、ok?、error_type、note）＋輔助欄
REVIEW_COLS = ["case_id", "source", "event_date", "section", "block", "parsed", "role", "version_id", "unresolved",
               "article_text_120", "ok?", "error_type", "note"]
RERUN_COLS = ["parsed_rerun", "role_rerun", "version_id_rerun", "unresolved_rerun", "changed_since_review"]


def article_text(interim: Path, cache: dict, art_id: str, n: int = 120) -> str:
    vid, key = art_id.rsplit("/", 1)
    if vid not in cache:
        f = interim / "laws" / f"{vid}.json"
        d = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"articles": []}
        cache[vid] = {a["key"]: (a.get("text_flat") or a.get("text") or "") for a in d["articles"]}
    return " ".join(cache[vid].get(key, "").split())[:n]


def label_case(case: dict, idx: LawIndex, verify_status: dict | None = None) -> dict:
    blocks = find_blocks_in_sections(case)
    refs, cites = [], []
    for sec, b in blocks:
        rs = parse_citation_block(b)
        refs += rs
        cites.append({"section": sec, "block": b,
                      "refs": [{"id": r.canonical_id(), "role": r.role, "flags": r.flags,
                                "bound": resolve_ref(r, case["event_date"], idx)[0],
                                "unresolved": resolve_ref(r, case["event_date"], idx)[1]} for r in rs]})
    g = build_gold(refs, case["event_date"], idx, verify_status)
    return {**case, "labels": g, "citations": cites, "included": bool(g["gold_specific"])}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/data.yaml")
    args = ap.parse_args()
    import yaml
    cfg = yaml.safe_load((ROOT / args.config).read_text(encoding="utf-8"))
    seed = cfg.get("split_rule", {}).get("seed", 20261127)
    interim = ROOT / cfg.get("interim", "data/interim")
    idx = LawIndex.load(interim, ROOT / cfg.get("law_classes", "configs/law_classes.yaml"))
    cases = [json.loads(l) for l in (CASES / "cases_raw.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    out = [label_case(c, idx) for c in cases]
    CIT.mkdir(parents=True, exist_ok=True)
    with (CASES / "cases_labeled.jsonl").open("w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # review50：依 source 分層抽引用區塊；已判定 → 保留原列（凍結），只更新 *_rerun 欄
    write_review50(out, interim, seed)
    ensure_exceptions(CIT / "annotation_exceptions.csv")

    # role_undecided 清單（B5 沒涵蓋）
    und = collections.Counter()
    und_cases = collections.defaultdict(set)
    for r in out:
        for raw, why in r["labels"]["role_undecided"]:
            und[(why, raw)] += 1
            und_cases[why].add(r["case_id"])
    with (CIT / "role_undecided.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f); w.writerow(["reason", "raw", "n_refs"])
        for (why, raw), n in sorted(und.items(), key=lambda x: (-x[1], x[0])):
            w.writerow([why, raw, n])

    # 統計
    stats = label_stats(out)
    stats["role_undecided"] = {why: {"refs": sum(n for (w, _), n in und.items() if w == why), "cases": len(cs)}
                               for why, cs in und_cases.items()}
    (CASES / "label_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in stats.items() if k != "zero_specific_cases"}, ensure_ascii=False, indent=1))
    print(f"SPECIFIC 為 0 的案件：{len(stats['zero_specific_cases'])}（不進評估；清單在 label_stats.json）")
    return 0


def _review_cells(r: dict, c: dict, interim: Path, cache: dict) -> dict:
    bound = [x["bound"] for x in c["refs"] if x["bound"]]
    return {"parsed": "; ".join(x["id"] for x in c["refs"]), "role": "; ".join(x["role"] for x in c["refs"]),
            "version_id": "; ".join(bound),
            "unresolved": "; ".join(x["unresolved"] for x in c["refs"] if x["unresolved"]),
            "article_text_120": " ｜ ".join(article_text(interim, cache, b) for b in dict.fromkeys(bound))}


def write_review50(out: list[dict], interim: Path, seed: int) -> None:
    path = CIT / "review50.csv"
    cache: dict = {}
    old = read_rows(path)
    if judged(old, ("ok?", "error_type", "note")):
        by_key = {}
        for r in out:
            for c in r["citations"]:
                by_key.setdefault((r["case_id"], c["section"], c["block"]), (r, c))
        rows = []
        for o in old:
            hit = by_key.get((o["case_id"], o.get("section", ""), normalize(o["block"])))   # 區塊以目前的 normalize 比對
            now = _review_cells(*hit, interim, cache) if hit else {}
            o.update({f"{k}_rerun": now.get(k, "") for k in ("parsed", "role", "version_id", "unresolved")})
            diff = [k for k in ("parsed", "role", "version_id") if hit and now[k] != o.get(k, "")]
            o["changed_since_review"] = ("CASE_OR_BLOCK_GONE" if not hit else ",".join(diff))
            rows.append(o)
        write_rows(path, REVIEW_COLS + RERUN_COLS, rows)
        return
    rnd = random.Random(seed)
    pool = collections.defaultdict(list)
    for r in out:
        for c in r["citations"]:
            pool[r["source"]].append((r, c))
    rows = []
    for src, k in REVIEW_STRATA.items():
        for r, c in rnd.sample(pool[src], min(k, len(pool[src]))):
            rows.append({"case_id": r["case_id"], "source": r["source"], "event_date": r["event_date"],
                         "section": c["section"], "block": c["block"], **_review_cells(r, c, interim, cache)})
    write_rows(path, REVIEW_COLS, rows)


def label_stats(out: list[dict]) -> dict:
    n = len(out)
    per = [len(r["labels"]["gold_specific"]) for r in out]
    spec = sum(per)
    fine = sum(len(r["labels"]["gold_specific_fine"]) for r in out)
    arts_with_fine = collections.Counter()
    for r in out:
        for x in r["labels"]["gold_specific_fine"]:
            arts_with_fine[(r["case_id"], x.split("/p")[0].split("/s")[0].split("/i")[0])] += 1
    roles = collections.Counter(x["role"] for r in out for c in r["citations"] for x in c["refs"])
    unres = collections.Counter(why for r in out for _, why in r["labels"]["unresolved"])
    by_src = collections.defaultdict(lambda: [0, 0])
    for r in out:
        by_src[(r["source"], r["period"])][0] += 1
        by_src[(r["source"], r["period"])][1] += r["included"]
    return {
        "n_cases": n, "n_included": sum(r["included"] for r in out),
        "included_by_source_period": {f"{s}|{p}": {"cases": a, "included": b} for (s, p), (a, b) in sorted(by_src.items())},
        "specific_per_case": {"mean_all": round(spec / n, 3) if n else 0,
                              "mean_included": round(spec / max(1, sum(1 for x in per if x)), 3),
                              "dist": dict(sorted(collections.Counter(per).items()))},
        "n_gold_specific": spec, "n_gold_specific_fine": fine,
        "fine_ratio": round(fine / spec, 4) if spec else None,
        "articles_with_fine": len(arts_with_fine),
        "mean_fine_per_article_with_fine": round(sum(arts_with_fine.values()) / len(arts_with_fine), 3) if arts_with_fine else None,
        "roles": dict(roles.most_common()),
        "unresolved": dict(unres.most_common()),
        "out_of_scope_by_law": dict(collections.Counter(
            x["id"].split("/")[0] for r in out for c in r["citations"] for x in c["refs"]
            if x["unresolved"] == "OUT_OF_SCOPE_LAW").most_common()),
        "parent_direct": {"refs": sum(len(r["labels"]["parent_direct"]) for r in out),
                          "cases": sum(1 for r in out if r["labels"]["parent_direct"])},
        "gold_basis_coverage": round(sum(1 for r in out if r["labels"]["gold_basis"]) / n, 4) if n else None,
        "concept_missing": sum(1 for r in out for a, c in r["labels"]["concepts"].items() if not c),
        "zero_specific_cases": [r["case_id"] for r in out if not r["included"]],
    }


if __name__ == "__main__":
    raise SystemExit(main())

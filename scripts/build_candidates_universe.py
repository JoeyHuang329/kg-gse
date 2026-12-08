"""候選全集（61 §3.1、62 §4）與上限分析（Recall 天花板）。

輸出（data/interim/cand/）：
- universe.jsonl：每個有效版本組合一列 {combo_id, dates, n, articles}（只含 train／val_tune／calib 的事故日）
- case_combo.json：case_id → combo_id（同上三個 split）
- universe_ceiling.json：各 split 的 gold_specific 落在該案全集內的比例，與全集外的原因分布
- doc_ids.json：句向量文件端的 ID ＝ [2014-07-03, as_of] 期間任何事故日可能出現的候選條文（由版本與施行日邊界推得，
  不讀任何案件）∪ hier_pairs 用到的 basis 節點。test 案件的全集在 /lock-final t1 之後才建（CC-1）。

用法：python scripts/build_candidates_universe.py [--splits train,val_tune,calib]
"""
from __future__ import annotations
import argparse, collections, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.candidates import Universe, group_by_combo  # noqa: E402
from kggse.labels import LawIndex  # noqa: E402
from kggse.stages.common import guard_split  # noqa: E402

V1 = ROOT / "data" / "processed" / "v1"
OUT = ROOT / "data" / "interim" / "cand"


def load_split(name: str, run_id: str | None = None) -> list[dict]:
    guard_split(name, run_id=run_id)                       # test 開頭：/lock-final t1 之後才可用（CC-1）
    return [json.loads(l) for l in (V1 / f"{name}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


def load_universe() -> Universe:
    idx = LawIndex.load(ROOT / "data" / "interim", ROOT / "configs" / "law_classes.yaml")
    return Universe(idx)


def single_split(split: str, out: Path, run_id: str | None = None) -> int:
    """管線模式：universe_<split>.jsonl、case_combo_<split>.json、universe_ceiling_<split>.json。"""
    cs = load_split(split, run_id)
    u = load_universe()
    out.mkdir(parents=True, exist_ok=True)
    groups = group_by_combo(u, [c["event_date"] for c in cs])
    with (out / f"universe_{split}.jsonl").open("w", encoding="utf-8") as f:
        for cid, g in sorted(groups.items(), key=lambda kv: kv[1]["dates"][0]):
            f.write(json.dumps({"combo_id": cid, "dates": g["dates"], "n": len(g["articles"]), "articles": g["articles"]},
                               ensure_ascii=False) + "\n")
    (out / f"case_combo_{split}.json").write_text(json.dumps({c["case_id"]: u.combo_id(c["event_date"]) for c in cs},
                                                             ensure_ascii=False, indent=0), encoding="utf-8")
    doc = set(json.loads((OUT / "doc_ids.json").read_text(encoding="utf-8"))["articles"])
    tot = inside = not_embedded = 0
    why = collections.Counter()
    for c in cs:
        for a in u.at(c["event_date"]):
            not_embedded += a not in doc
        for a in c["gold_specific"]:
            tot += 1
            r = u.why_not(a, c["event_date"])
            inside += r is None
            if r:
                why[r] += 1
    summ = {"split": split, "n_cases": len(cs), "n_combos": len(groups), "gold": tot, "inside": inside,
            "frac_inside": round(inside / tot, 4) if tot else None, "outside_reasons": dict(why),
            "universe_articles_not_in_doc_ids": not_embedded}
    (out / f"universe_ceiling_{split}.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False))
    if not_embedded:
        raise SystemExit(f"{not_embedded} 個全集條文沒有文件端句向量（doc_ids.json）")
    return 0


def main() -> int:
    import yaml
    ap = argparse.ArgumentParser()
    ap.add_argument("--splits", default="train,val_tune,calib")
    ap.add_argument("--split", default=None, help="管線模式（4-4）：只建這個 split 的全集與上限，寫到 --out-dir，不動 doc_ids.json")
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--run-id", default=None, help="test 時必填（TEST_LOCK 的 run_id）")
    args = ap.parse_args()
    if args.split:
        return single_split(args.split, Path(args.out_dir) if args.out_dir else OUT, args.run_id)
    splits = [s for s in args.splits.split(",") if s]
    cfg = yaml.safe_load((ROOT / "configs" / "data.yaml").read_text(encoding="utf-8"))
    u = load_universe()
    cases = {s: load_split(s) for s in splits}
    OUT.mkdir(parents=True, exist_ok=True)

    groups = group_by_combo(u, [c["event_date"] for cs in cases.values() for c in cs])
    with (OUT / "universe.jsonl").open("w", encoding="utf-8") as f:
        for cid, g in sorted(groups.items(), key=lambda kv: kv[1]["dates"][0]):
            f.write(json.dumps({"combo_id": cid, "dates": g["dates"], "n": len(g["articles"]), "articles": g["articles"]},
                               ensure_ascii=False) + "\n")
    case_combo = {c["case_id"]: u.combo_id(c["event_date"]) for cs in cases.values() for c in cs}
    (OUT / "case_combo.json").write_text(json.dumps(case_combo, ensure_ascii=False, indent=0), encoding="utf-8")

    ceiling = {}
    for s, cs in cases.items():
        tot = inside = 0
        why = collections.Counter()
        ex = collections.defaultdict(list)
        case_full = 0
        for c in cs:
            ok_all = True
            for a in c["gold_specific"]:
                tot += 1
                r = u.why_not(a, c["event_date"])
                if r is None:
                    inside += 1
                else:
                    ok_all = False
                    why[r] += 1
                    if len(ex[r]) < 5:
                        ex[r].append(f"{c['case_id']}:{a}")
            case_full += ok_all
        ceiling[s] = {"n_cases": len(cs), "gold": tot, "inside": inside, "frac_inside": round(inside / tot, 4) if tot else None,
                      "cases_all_gold_inside": case_full, "frac_cases_all_inside": round(case_full / len(cs), 4) if cs else None,
                      "outside_reasons": dict(why.most_common()), "examples": dict(ex)}
    sizes = sorted(len(g["articles"]) for g in groups.values())
    summary = {"n_combos": len(groups), "universe_size_min": sizes[0], "universe_size_max": sizes[-1], "ceiling": ceiling}
    (OUT / "universe_ceiling.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")

    start = str(cfg.get("event_window", {}).get("start", "2014-07-03"))
    ever = u.all_ever(start, str(cfg.get("as_of", "2026-12-31")))
    hp = ROOT / "data" / "interim" / "hier" / "hier_pairs.jsonl"
    basis = sorted({json.loads(l)["basis_node"] for l in hp.read_text(encoding="utf-8").splitlines() if l.strip()} |
                   {json.loads(l)["specific_node"] for l in hp.read_text(encoding="utf-8").splitlines()
                    if l.strip() and json.loads(l).get("specific_node")}) if hp.exists() else []
    (OUT / "doc_ids.json").write_text(json.dumps({"articles": ever, "basis": basis}, ensure_ascii=False, indent=0), encoding="utf-8")
    print(json.dumps({**{k: v for k, v in summary.items() if k != "ceiling"},
                      "ceiling": {s: {k: v for k, v in d.items() if k != "examples"} for s, d in ceiling.items()},
                      "n_doc_articles": len(ever), "n_doc_basis": len(basis)}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

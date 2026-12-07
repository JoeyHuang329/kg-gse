"""引用核對：名稱一致 vs 內容一致（61 §1.5、62 §1、63 §1.5；V-02）。只算數，不改 gold_specific。

用法：python scripts/verify_citations.py [--config configs/data.yaml]（先跑 build_labels.py）
輸入：data/interim/cases/cases_labeled.jsonl、data/interim/laws/*.json
輸出：
  results/tables/t1b_citation_verify.md        依 source × period 的四類分布（只有數字）
  data/interim/citations/verify_rows.jsonl     每個（改寫句, 引用條文）一列（含原文，不進 git）
  data/interim/citations/suspect20.csv         SUSPECT 隨機 20 筆（seed）＋判定欄；已判定則保留原列、只更新 *_rerun 欄
  cases_labeled.jsonl 回填 labels.gold_specific_consistent；label_stats.json 補 verify 摘要
門檻：configs/data.yaml 的 verify.tau_ok、verify.margin（不調參，62：用預設值）。
"""
from __future__ import annotations
import argparse, collections, csv, json, random, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.citation_verify import ArticleMatcher, STATUSES, article_units, summarize, verify_case, verify_thresholds  # noqa: E402
from kggse.citations import normalize, parse_citation_block  # noqa: E402
from kggse.labels import LawIndex, resolve_ref, role_undecided, CONSISTENT  # noqa: E402
from kggse.annotation import judged, read_rows, write_rows  # noqa: E402

CASES = ROOT / "data" / "interim" / "cases"
CIT = ROOT / "data" / "interim" / "citations"
TABLES = ROOT / "results" / "tables"
# docs/plans/65 的欄位（case_id、event_date、sentence、cited_id、cited_text、alt_id、alt_text、status、判定、note）＋輔助欄
SUSPECT_COLS = ["case_id", "source", "event_date", "status", "sentence", "block", "cited_id", "cited_text", "score",
                "alt_id", "alt_text", "alt_score", "判定", "note"]
RERUN_COLS = ["status_rerun", "cited_id_rerun", "alt_id_rerun", "changed_since_review"]
SEED_V2 = 20261128          # CC-10：suspect20_v2 的抽樣種子（與 dev 樣本不同）


def _key(case_id: str, sentence: str, block: str) -> tuple[str, str, str]:
    return case_id, sentence, normalize(block)


def write_suspect20_dev(rows: list[dict], dates: dict) -> None:
    """舊的 suspect20（開發樣本：CC-10 依它修改核對器，所以不用來估計精確度）→ suspect20_dev.csv，保留判定、只更新 *_rerun。"""
    path = CIT / "suspect20_dev.csv"
    if not path.exists() and (CIT / "suspect20.csv").exists():
        (CIT / "suspect20.csv").rename(path)
    old = read_rows(path)
    if not old:
        return
    by_key = {}
    for r in rows:
        by_key.setdefault(_key(r["case_id"], r["sentence"], r["block"]), r)
    for o in old:
        o["event_date"] = o.get("event_date") or dates.get(o["case_id"], "")
        hit = by_key.get(_key(o["case_id"], o["sentence"], o["block"]))
        o["status_rerun"] = hit["status"] if hit else "PAIR_GONE"
        o["cited_id_rerun"] = hit["article_id"] if hit else ""
        o["alt_id_rerun"] = (hit["best_alt"] or "") if hit else ""
        o["changed_since_review"] = ("PAIR_GONE" if not hit else ",".join(
            k for k, a, b in (("status", o["status"], hit["status"]), ("cited_id", o["cited_id"], hit["article_id"]))
            if a != b))
    write_rows(path, SUSPECT_COLS + RERUN_COLS, old)


def write_suspect20_v2(rows: list[dict], full: dict, dates: dict, seed: int) -> None:
    """CC-10 之後的新 SUSPECT 抽 20（排除 dev 樣本中的配對）→ suspect20_v2.csv；已判定就保留。"""
    path = CIT / "suspect20_v2.csv"
    old = read_rows(path)
    if judged(old, ("判定", "note")):
        by_key = {_key(r["case_id"], r["sentence"], r["block"]): r for r in rows}
        for o in old:
            hit = by_key.get(_key(o["case_id"], o["sentence"], o["block"]))
            o["status_rerun"] = hit["status"] if hit else "PAIR_GONE"
            o["changed_since_review"] = "" if hit and hit["status"] == o["status"] else "status"
        write_rows(path, SUSPECT_COLS + ["status_rerun", "changed_since_review"], old)
        return
    dev = {_key(o["case_id"], o["sentence"], o["block"]) for o in read_rows(CIT / "suspect20_dev.csv")}
    sus = [r for r in rows if r["status"].startswith("SUSPECT") and _key(r["case_id"], r["sentence"], r["block"]) not in dev]
    pick = random.Random(seed).sample(sus, min(20, len(sus)))
    write_rows(path, SUSPECT_COLS + ["units"], [{
        "case_id": r["case_id"], "source": r["source"], "event_date": dates.get(r["case_id"], ""), "status": r["status"],
        "sentence": r["sentence"], "block": r["block"], "cited_id": r["article_id"],
        "cited_text": full.get(r["article_id"], ""), "score": r["score"], "alt_id": r["best_alt"] or "",
        "alt_text": full.get(r["best_alt"] or "", ""), "alt_score": r["best_score"], "units": r["units"]} for r in pick])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/data.yaml")
    args = ap.parse_args()
    import yaml
    cfg = yaml.safe_load((ROOT / args.config).read_text(encoding="utf-8"))
    th = verify_thresholds(cfg)
    seed = cfg.get("split_rule", {}).get("seed", 20261127)
    interim = ROOT / cfg.get("interim", "data/interim")
    idx = LawIndex.load(interim, ROOT / cfg.get("law_classes", "configs/law_classes.yaml"))
    cases = [json.loads(l) for l in (CASES / "cases_labeled.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]

    # 語料：gold 用到的法規的所有版本（SUSPECT_VERSION 需要其他版本）
    laws = {a.split("@")[0] for c in cases for a in c["labels"]["gold_specific"]}
    corpus, full, units = {}, {}, {}
    for f in sorted((interim / "laws").glob("*@*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        if d["law"] in laws:
            live = [a for a in d["articles"] if not a.get("deleted")]
            corpus[d["version_id"]] = {a["key"]: (a.get("text_flat") or a.get("text") or "") for a in live}
            units[d["version_id"]] = {a["key"]: article_units(a) for a in live}       # CC-10：逐項逐款
    for vid, arts in corpus.items():
        for k, t in arts.items():
            full[f"{vid}/{k}"] = " ".join(t.split())
    matcher = ArticleMatcher(corpus, units)
    same = float(cfg.get("verify", {}).get("version_text_same", 0.90))
    vids_by_law = collections.defaultdict(list)
    for vid in corpus:
        vids_by_law[vid.split("@")[0]].append(vid)

    rows = []
    for c in cases:
        def gold_refs(block, c=c):
            out = []
            for r in parse_citation_block(block):
                if r.role != "SPECIFIC":
                    continue
                art_id, why = resolve_ref(r, c["event_date"], idx)
                if why or role_undecided(r, idx.law_class):
                    continue
                out.append((r, art_id))
            return out
        rows += verify_case(c, gold_refs, matcher,
                            other_vids_of=lambda v: [x for x in vids_by_law[v.split("@")[0]] if x != v], thresholds=th,
                            version_text_same=same)

    CIT.mkdir(parents=True, exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)
    with (CIT / "verify_rows.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    tot = collections.Counter(r["status"] for r in rows)
    table = summarize(rows, by=("source", "period"))
    md = ["# 表 1b 引用核對：名稱一致 vs 內容一致（全部 gold_specific 引用的改寫句配對）", "",
          f"門檻：tau_ok={th['tau_ok']}、margin={th['margin']}（configs/data.yaml verify；未調參）。"
          f"配對總數 {len(rows)}；四類加總 {sum(tot[s] for s in STATUSES)}。", "", table, "",
          "註：SUSPECT_NUMBER＝同法另一條更像改寫句；SUSPECT_VERSION＝同條號在其他版本更像；UNVERIFIABLE＝句子太短或相似度過低。"
          "比對單位：引用寫到項、款 → 只比那些項款（含項首句）；只寫到條 → 各項取最大值（CC-10）。同一（句, 條）只算一次。"
          "人工判定：suspect20_v2（獨立抽樣）；suspect20_dev 為開發樣本，不用來估計精確度。"]
    (TABLES / "t1b_citation_verify.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    # suspect20：已判定 → 保留原列（凍結），只更新 *_rerun 欄；未判定 → 重抽
    dates = {c["case_id"]: c["event_date"] for c in cases}
    write_suspect20_dev(rows, dates)
    write_suspect20_v2(rows, full, dates, SEED_V2)

    # 回填 gold_specific_consistent（gold_specific 不改）
    st = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in rows:
        st[r["case_id"]][r["article_id"]].append(r["status"])
    for c in cases:
        c["labels"]["gold_specific_consistent"] = sorted(a for a in c["labels"]["gold_specific"]
                                                         if CONSISTENT in st[c["case_id"]].get(a, []))
    with (CASES / "cases_labeled.jsonl").open("w", encoding="utf-8") as f:
        for c in cases:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    sp = CASES / "label_stats.json"
    stats = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
    n_gold = sum(len(c["labels"]["gold_specific"]) for c in cases)
    covered = sum(len(st[c["case_id"]]) for c in cases)
    stats["verify"] = {"pairs": len(rows), "status": {s: tot[s] for s in STATUSES},
                       "thresholds": th, "gold_specific_with_pair": covered, "gold_specific": n_gold,
                       "gold_specific_consistent": sum(len(c["labels"]["gold_specific_consistent"]) for c in cases)}
    sp.write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(md))
    print(json.dumps(stats["verify"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

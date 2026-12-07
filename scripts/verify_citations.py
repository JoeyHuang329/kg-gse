"""引用核對：名稱一致 vs 內容一致（61 §1.5、62 §1、63 §1.5；V-02）。只算數，不改 gold_specific。

用法：python scripts/verify_citations.py [--config configs/data.yaml]（先跑 build_labels.py）
輸入：data/interim/cases/cases_labeled.jsonl、data/interim/laws/*.json
輸出：
  results/tables/t1b_citation_verify.md        依 source × period 的四類分布（只有數字）
  data/interim/citations/verify_rows.jsonl     每個（改寫句, 引用條文）一列（含原文，不進 git）
  data/interim/citations/suspect_v3.csv        3-3 修正後的 SUSPECT（≤20 全取；排除 dev 配對）＋判定欄；已判定則保留原列、只更新 *_rerun 欄
  data/interim/citations/suspect20_dev.csv、suspect20_v2_superseded.csv   開發樣本（保留判定、只更新 *_rerun）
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
SEED_V3 = 20261129          # 3-3：suspect_v3 的抽樣種子（suspect20_v2＝20261128，已 superseded）


def report_cutoff(case_id: str) -> str:
    """VERSION_TEXT 只比對報告寫成前已公布的版本（CC-17）：檔案年度（case_id 的民國年）的次年年底。
    例：osha-106-003-17 → 2018-12-31（彙編多在次年出版）；報告不可能引用之後才公布的版本。"""
    roc = int(case_id.split("-")[1])
    return f"{roc + 1911 + 1}-12-31"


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


def write_suspect20_v2_superseded(rows: list[dict]) -> None:
    """suspect20_v2（3-3 核對器修正前產生，修正 1–3 依它而來）→ suspect20_v2_superseded.csv：保留判定，只更新 *_rerun。
    不用來估計核對器精確度（資料卡註明）。"""
    path = CIT / "suspect20_v2_superseded.csv"
    if not path.exists() and (CIT / "suspect20_v2.csv").exists():
        (CIT / "suspect20_v2.csv").rename(path)
    old = read_rows(path)
    if not old:
        return
    by_key, by_art = {}, {}
    for r in rows:
        by_key.setdefault(_key(r["case_id"], r["sentence"], r["block"]), r)
        by_art.setdefault((r["case_id"], normalize(r["block"]), r["article_id"]), r)
    for o in old:
        hit = (by_key.get(_key(o["case_id"], o["sentence"], o["block"]))
               or by_art.get((o["case_id"], normalize(o["block"]), o["cited_id"])))   # 修正 2 後句子可能變短 → 以（案, 區塊, 條）找
        o["status_rerun"] = hit["status"] if hit else "PAIR_GONE"
        o["cited_id_rerun"] = hit["article_id"] if hit else ""
        o["alt_id_rerun"] = (hit["best_alt"] or "") if hit else ""
        o["changed_since_review"] = ("PAIR_GONE" if not hit else ",".join(
            k for k, a, b in (("status", o["status"], hit["status"]), ("cited_id", o["cited_id"], hit["article_id"]))
            if a != b))
    write_rows(path, SUSPECT_COLS + ["units"] + RERUN_COLS, old)


V3_COLS = SUSPECT_COLS + ["units", "in_v2_superseded"]
V3_JUDGMENTS = ("一致", "不一致", "無法判斷", "配對錯誤")


def write_suspect_v3(rows: list[dict], full: dict, dates: dict, seed: int) -> list[dict]:
    """3-3 修正後的全部 SUSPECT（≤ 20 全取；> 20 以 seed 抽 20），排除 dev 樣本（suspect20_dev）中的配對 → suspect_v3.csv。
    判定值：一致／不一致／無法判斷／配對錯誤。已判定就保留（只更新 *_rerun）。in_v2_superseded＝同一（案, 區塊, 條）曾出現在
    suspect20_v2（修正依據），估計精確度時可另外排除。"""
    path = CIT / "suspect_v3.csv"
    old = read_rows(path)
    if judged(old, ("判定", "note")):
        by_key, by_art = {}, {}
        for r in rows:
            by_key.setdefault(_key(r["case_id"], r["sentence"], r["block"]), r)
            by_art.setdefault((r["case_id"], normalize(r["block"]), r["article_id"]), r)
        for o in old:
            hit = (by_key.get(_key(o["case_id"], o["sentence"], o["block"]))
                   or by_art.get((o["case_id"], normalize(o["block"]), o["cited_id"])))    # 句子切分改變後以（案, 區塊, 條）找
            o["status_rerun"] = hit["status"] if hit else "PAIR_GONE"
            o["sentence_rerun"] = (hit["sentence"] if hit and hit["sentence"] != o["sentence"] else "")
            o["changed_since_review"] = ("PAIR_GONE" if not hit else ",".join(
                k for k, ch in (("status", hit["status"] != o["status"]), ("sentence", bool(o["sentence_rerun"]))) if ch))
        write_rows(path, V3_COLS + ["status_rerun", "sentence_rerun", "changed_since_review"], old)
        return old
    dev = {(o["case_id"], normalize(o["block"]), o["cited_id"]) for o in read_rows(CIT / "suspect20_dev.csv")}
    v2 = {(o["case_id"], normalize(o["block"]), o["cited_id"]) for o in read_rows(CIT / "suspect20_v2_superseded.csv")}
    sus = [r for r in rows if r["status"] in ("SUSPECT_NUMBER", "VERSION_TEXT")
           and (r["case_id"], normalize(r["block"]), r["article_id"]) not in dev]
    pick = sus if len(sus) <= 20 else random.Random(seed).sample(sus, 20)
    out = [{"case_id": r["case_id"], "source": r["source"], "event_date": dates.get(r["case_id"], ""), "status": r["status"],
            "sentence": r["sentence"], "block": r["block"], "cited_id": r["article_id"],
            "cited_text": full.get(r["article_id"], ""), "score": r["score"], "alt_id": r["best_alt"] or "",
            "alt_text": full.get(r["best_alt"] or "", ""), "alt_score": r["best_score"], "units": r["units"],
            "in_v2_superseded": "y" if (r["case_id"], normalize(r["block"]), r["article_id"]) in v2 else ""} for r in pick]
    write_rows(path, V3_COLS, out)
    return out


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

    # 語料：gold 用到的法規的所有版本（VERSION_TEXT 需要其他版本）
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
        cutoff = report_cutoff(c["case_id"])
        rows += verify_case(c, gold_refs, matcher,
                            other_vids_of=lambda v, cutoff=cutoff: [x for x in vids_by_law[v.split("@")[0]]
                                                                     if x != v and x.split("@")[1] <= cutoff],
                            thresholds=th, version_text_same=same)

    CIT.mkdir(parents=True, exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)
    with (CIT / "verify_rows.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    tot = collections.Counter(r["status"] for r in rows)
    table = summarize(rows, by=("source", "period"))
    md = ["# 表 1b 引用核對：名稱一致 vs 內容一致（全部 gold_specific 引用的改寫句配對）", "",
          f"門檻：tau_ok={th['tau_ok']}、margin={th['margin']}（configs/data.yaml verify；未調參）。"
          f"配對總數 {len(rows)}；{len(STATUSES)} 類加總 {sum(tot[s] for s in STATUSES)}。", "", table, "",
          "註：SUSPECT_NUMBER＝同法另一條更像改寫句；VERSION_TEXT＝句子含有只出現在非事故日版本（同條同項款）的文字（CC-17，"
          "取代 SUSPECT_VERSION；≥ version_text_min_chars 字；只比對報告檔案年度次年年底前已公布的版本）；"
          "UNVERIFIABLE＝句子太短或相似度過低；PAIRING_UNCERTAIN＝括號前有多個單句、最像的一句與 cited 項款的分數仍低於 pair_min。"
          "比對單位：引用寫到項、款 → 只比那些項款（含項首句）；只寫到條 → 各項取最大值（CC-10）。同一（句, 條）只算一次。"
          "句子逐字見於 cited 項款（覆蓋率 ≥ coverage_ok）→ 一致。"
          "人工判定：suspect_v3（修正後產生）；suspect20_dev 與 suspect20_v2_superseded 為開發樣本，不用來估計精確度。"]
    (TABLES / "t1b_citation_verify.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    # suspect20：已判定 → 保留原列（凍結），只更新 *_rerun 欄；未判定 → 重抽
    dates = {c["case_id"]: c["event_date"] for c in cases}
    write_suspect20_dev(rows, dates)
    write_suspect20_v2_superseded(rows)
    v3 = write_suspect_v3(rows, full, dates, SEED_V3)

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
    print("suspect_v3:", len(v3), collections.Counter(r["status"] for r in v3),
          "in_v2_superseded:", sum(1 for r in v3 if r.get("in_v2_superseded") == "y"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

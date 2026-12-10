"""第二階段統計（75 §3.1 第 3 步；configs/final_p2/eval_p2.yaml，已鎖定）。

輸入：score_t3 的逐案檔（scripts/run_p15_1.sh 產生；data/interim/p2/per_case/）：
  <run_id>.jsonl＝方法實際輸出（B8C／B12C 為集合過濾後）；<run_id>_F＝B8F、B12F（--filter universe）；<run_id>_pre＝B8C／B12C 過濾前。
  test_t3_150 的第一階段方法：data/interim/t3_scores/test/t3_<m>_test.jsonl；B8F、B12F：data/interim/p2/posthoc/t3_<m>_test_F.jsonl。
  空集合的原因另讀 runs/<run_id>/outputs.jsonl（G1 系列的 n_candidates、empty_reason；不讀 gold）。

主要比較（eval_p2 的 main_comparisons；Holm 3 項、α=0.05、單尾；案件層級成對 bootstrap 10,000 次、seed 20261127）：
  P1 G1v2 vs G1：引用 F1＝Σ2TP／Σ(2TP+FP+FN)（比例型，metrics.paired_bootstrap_ratio；a_greater → p＝P(diff ≤ 0)）
  P2 G1v2 vs B8F：不在 gold 引用率＝Σ不在 gold／Σ有效引用（a_lower → p＝P(diff ≥ 0)）
  P3 B12C vs B12：引用 F1 不劣性，邊界 0.05：p＝bootstrap 差值 ≤ −0.05 的比例（與 P1 同一個重抽序列）
描述性：strict_precision（TP ÷（有效預測條數＋無效引用數）；不進主要比較、不進 Holm）。
探索性（不做 Holm）：eval_p2 的 exploratory 三組（P／R／F1 差與 95% CI、不在 gold 引用率差與 CI）、source × period。
事後（test_rest_218，未登記）：G1v2 vs B8C 的成對差（只報 CI）。
事後（test_t3_150）：新方法與第一階段方法的點估計並列，以及 G1v2 vs G1、B11v2 vs B11、B8C vs B8 的成對差（只報 CI）。
時間規則（eval_p2 time_rule：12/10 16:00 前未完成的方法標「未執行」）：逐 run 以最後一案的 done_at 判定並記錄；
  是否套用到 W-19 重跑的 run 由使用者裁決（--time-rule-exempt 列出的 run 標為「經使用者裁決不套用」）。

輸出：--out（json；只有統計，沒有案件文字）。
用法：python scripts/evaluate_p2.py --out results/p2/eval_p2.json
"""
from __future__ import annotations
import argparse, datetime as dt, json, random, sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from kggse.metrics import holm, paired_bootstrap_ratio  # noqa: E402
from kggse.stages.common import runs_root  # noqa: E402
from kggse.t3 import load_jsonl  # noqa: E402
from evaluate import align, paired_prf, ratio_ci, t3_strata  # noqa: E402

EVAL = ROOT / "configs" / "final_p2" / "eval_p2.yaml"
PC = ROOT / "data" / "interim" / "p2" / "per_case"
T3S = ROOT / "data" / "interim" / "t3_scores" / "test"
POST = ROOT / "data" / "interim" / "p2" / "posthoc"
TW = dt.timezone(dt.timedelta(hours=8))
DEADLINE = dt.datetime(2026, 12, 10, 16, 0, tzinfo=TW)


# ---------------------------------------------------------------- 逐案量
def f1_nd(rows):
    """引用 F1 的逐案分子、分母：2TP、|pred|＋|gold|（＝2TP＋FP＋FN）。"""
    num = [2 * len(set(r["pred"]) & set(r["gold"])) for r in rows]
    den = [len(set(r["pred"])) + len(set(r["gold"])) for r in rows]
    return num, den


def prf(rows):
    tp = sum(len(set(r["pred"]) & set(r["gold"])) for r in rows)
    npred = sum(len(set(r["pred"])) for r in rows)
    ngold = sum(len(set(r["gold"])) for r in rows)
    P = tp / npred if npred else 0.0
    R = tp / ngold if ngold else 0.0
    return P, R, (2 * P * R / (P + R) if P + R else 0.0)


def strict_precision(rows):
    """eval_p2 descriptive：TP ÷（有效預測條數＋無效引用數）；無效＝H1、H2、OUT_OF_SCOPE。與 p2_posthoc 相同。"""
    tp = sum(len(set(r["pred"]) & set(r["gold"])) for r in rows)
    den = sum(len(r["pred"]) + (r["n_cited"] - r["n_valid"]) for r in rows)
    return tp / den if den else 0.0


def boot_diffs(num_a, den_a, num_b, den_b, n_boot, seed):
    """與 metrics.paired_bootstrap_ratio 相同的重抽序列，回傳有效重抽的差值（a − b）；用於 P3 的不劣性 p。"""
    n = len(num_a)
    rng = random.Random(seed)
    out = []
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in range(n)]
        da, db = sum(den_a[i] for i in idx), sum(den_b[i] for i in idx)
        if da and db:
            out.append(sum(num_a[i] for i in idx) / da - sum(num_b[i] for i in idx) / db)
    return out


# ---------------------------------------------------------------- 空集合原因
def empty_reasons(rid: str | None, rows: list[dict]) -> dict[str, int]:
    """空集合（pred 為空）的原因：G1 系列＝no_candidates／end_chosen（第一槽選結束）；
    生成式＝explicit_none（模型沒有任何引用標籤）／all_filtered（有引用但全被事後或集合過濾掉）／all_invalid（有引用但全部無效，未過濾）／parse_failure。"""
    raw = {}
    if rid:
        f = runs_root() / rid / "outputs.jsonl"
        raw = {r["case_id"]: r for r in load_jsonl(f)} if f.exists() else {}
    out: dict[str, int] = {}
    for r in rows:
        if r["pred"]:
            continue
        o = raw.get(r["case_id"], {})
        if "n_candidates" in o:
            k = o.get("empty_reason") or ("no_candidates" if not o["n_candidates"] else "end_chosen")
        elif r.get("parse_failure"):
            k = "parse_failure"
        elif (r.get("n_filtered") or 0) > 0 and r["n_valid"] == 0:
            k = "all_filtered"
        elif r["n_cited"] == 0:
            k = "explicit_none"
        else:
            k = "all_invalid"
        out[k] = out.get(k, 0) + 1
    return out


def points(rows, n_boot, seed, rid=None):
    P, R, F = prf(rows)
    cited = sum(r["n_cited"] for r in rows)
    npred = sum(len(r["pred"]) for r in rows)
    d = {"n_cases": len(rows), "cite_p": P, "cite_r": R, "cite_f1": F, "strict_p": strict_precision(rows),
         "not_in_gold": ratio_ci([r["n_not_in_gold"] for r in rows], [r["n_valid"] for r in rows], n_boot, seed),
         "n_cited": cited, "n_h1": sum(r["n_h1"] for r in rows), "n_h2": sum(r["n_h2"] for r in rows),
         "n_oos": sum(r.get("n_out_of_scope") or 0 for r in rows),
         "h1_rate": sum(r["n_h1"] for r in rows) / cited if cited else 0.0,
         "h2_rate": sum(r["n_h2"] for r in rows) / cited if cited else 0.0,
         "parse_failure_rate": sum(bool(r["parse_failure"]) for r in rows) / len(rows) if rows else None,
         "n_empty": sum(not r["pred"] for r in rows), "empty_reasons": empty_reasons(rid, rows),
         "avg_pred": npred / len(rows) if rows else None, "avg_cited": cited / len(rows) if rows else None}
    if any("pre_n_h1" in r for r in rows):
        d.update(pre_h1=sum(r.get("pre_n_h1", r["n_h1"]) for r in rows), pre_h2=sum(r.get("pre_n_h2", r["n_h2"]) for r in rows),
                 n_filtered=sum(r.get("n_filtered") or 0 for r in rows))
    return d


def finished_at(rid: str) -> dict:
    f = runs_root() / rid / "outputs.jsonl"
    if not f.exists():
        return {"status": "未執行"}
    ts = [dt.datetime.fromisoformat(r["done_at"]) for r in load_jsonl(f)]
    last = max(ts).astimezone(TW)
    return {"last_done_at_tw": last.isoformat(timespec="seconds"), "before_16": last < DEADLINE,
            "n_before_16": sum(t.astimezone(TW) < DEADLINE for t in ts), "n": len(ts)}


# ---------------------------------------------------------------- 主程式
def per_case_files(ev: dict) -> dict[str, tuple[Path, str | None]]:
    """方法名 → (逐案檔, 原始 run_id)；rest 與 t150 分開命名（<方法>、<方法>@t150）。"""
    m = {}
    for meth, rid in ev["run_ids"]["rest"].items():
        m[meth] = (PC / f"{rid}.jsonl", rid)
        if meth in ("t3p2_b8c", "t3p2_b12c"):
            m[meth + "_pre"] = (PC / f"{rid}_pre.jsonl", rid)
    for name, spec in ev["derived"].items():
        rid = ev["run_ids"]["rest"][spec["from"]]
        m[name] = (PC / f"{rid}_{'F' if spec['filter'] == 'universe' else 'C'}.jsonl", rid)
    for meth, rid in ev["run_ids"]["t150"].items():
        m[meth + "@t150"] = (PC / f"{rid}.jsonl", rid)
        if meth == "t3p2_b8c":
            m[meth + "_pre@t150"] = (PC / f"{rid}_pre.jsonl", rid)
    for k in ("g1", "b11", "b8", "b12"):                              # 第一階段（test_t3_150；已看過）
        m[f"t3_{k}@t150"] = (T3S / f"t3_{k}_test.jsonl", f"t3_{k}_test")
    for k in ("b8", "b12"):
        m[f"t3_{k}f@t150"] = (POST / f"t3_{k}_test_F.jsonl", f"t3_{k}_test")
    return m


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--n-boot", type=int, default=None, help="預設取 eval_p2.yaml（10,000）")
    ap.add_argument("--time-rule-exempt", nargs="*", default=[], help="經使用者裁決不套用 16:00 規則的 run_id")
    a = ap.parse_args()
    ev = yaml.safe_load(EVAL.read_text(encoding="utf-8"))
    nb, seed = a.n_boot or int(ev["n_boot"]), int(ev["seed"])
    files = per_case_files(ev)
    rows = {k: load_jsonl(f) for k, (f, _) in files.items() if f.exists()}
    missing = sorted(k for k, (f, _) in files.items() if not f.exists())

    # 時間規則（記錄；不自行排除）
    timing = {}
    for grp in ("rest", "t150"):
        for meth, rid in ev["run_ids"][grp].items():
            t = finished_at(rid)
            t["exempt_by_user"] = rid in a.time_rule_exempt
            timing[rid] = t

    pts = {k: points(v, nb, seed, files[k][1]) for k, v in rows.items()}

    # 主要比較
    main_res, pv = {}, {}
    for c in ev["main_comparisons"]:
        cid = c["id"]
        if c["a"] not in rows or c["b"] not in rows:
            main_res[cid] = {"status": "缺資料，不檢定", **c}
            continue
        A, B = align(rows[c["a"]], rows[c["b"]])
        if c["metric"] == "t3_citation_f1":
            (na, da), (nb_, db) = f1_nd(A), f1_nd(B)
        elif c["metric"] == "t3_not_in_gold_rate":
            na, da = [x["n_not_in_gold"] for x in A], [x["n_valid"] for x in A]
            nb_, db = [x["n_not_in_gold"] for x in B], [x["n_valid"] for x in B]
        else:
            raise SystemExit(f"未知的 metric {c['metric']}")
        lower = c.get("direction") == "a_lower"
        r = paired_bootstrap_ratio(na, da, nb_, db, nb, seed, lower_is_better=lower)
        res = {**c, "n": len(A), "a_value": r["ratio_a"], "b_value": r["ratio_b"], "diff": r["diff"], "ci95": list(r["ci"]),
               "n_valid_boot": r["n_valid"], "n_skipped_both_zero": r["n_skipped_both_zero"],
               "n_skipped_one_zero": r["n_skipped_one_zero"]}
        if c.get("test") == "noninferiority":
            bs = boot_diffs(na, da, nb_, db, nb, seed)
            assert len(bs) == r["n_valid"]
            bs.sort()
            res["p"] = sum(x <= -float(c["margin"]) for x in bs) / len(bs)
            res["one_sided_95_lower"] = bs[int(0.05 * len(bs))]
            res["p_note"] = "bootstrap 差值 ≤ −margin 的比例（H0：B12C 比 B12 差 margin 以上）"
        else:
            res["p"] = r["p"]
            res["direction_as_hypothesized"] = (r["diff"] > 0) if c["direction"] == "a_greater" else (r["diff"] < 0)
        if c["metric"] == "t3_not_in_gold_rate":
            res["n_cases_a_no_valid_citation"] = sum(x["n_valid"] == 0 for x in A)
            res["n_cases_b_no_valid_citation"] = sum(x["n_valid"] == 0 for x in B)
        main_res[cid] = res
        pv[cid] = res["p"]
    rej = holm(pv, float(ev["holm_alpha"])) if pv else {}
    for k, v in main_res.items():
        v["holm_reject"] = rej.get(k)

    # 探索性
    expl = {}
    for pair in ev["exploratory"]:
        if not isinstance(pair, list):
            continue
        x, y = pair
        key = f"{x} vs {y}"
        if x not in rows or y not in rows:
            expl[key] = {"status": "缺資料"}
            continue
        A, B = align(rows[x], rows[y])
        d = paired_prf(A, B, nb, seed)
        r = paired_bootstrap_ratio([q["n_not_in_gold"] for q in A], [q["n_valid"] for q in A],
                                   [q["n_not_in_gold"] for q in B], [q["n_valid"] for q in B], nb, seed, lower_is_better=True)
        d["not_in_gold"] = {"a": r["ratio_a"], "b": r["ratio_b"], "diff": r["diff"], "ci": list(r["ci"])}
        expl[key] = d
    strata = t3_strata({k: v for k, v in rows.items() if "@t150" not in k}, nb, seed)

    # 事後：test_t3_150
    post = {}
    for x, y in (("t3p2_g1v2@t150", "t3_g1@t150"), ("t3p2_b11v2@t150", "t3_b11@t150"), ("t3p2_b8c@t150", "t3_b8@t150"),
                 ("t3p2_g1v2@t150", "t3_b8f@t150")):
        if x in rows and y in rows:
            post[f"{x} vs {y}"] = paired_prf(*align(rows[x], rows[y]), nb, seed)

    # 事後（test_rest_218；不在 eval_p2 登記，看過表 8 後才加；不檢定、不進 Holm）
    post_rest = {}
    for x, y in (("t3p2_g1v2", "t3p2_b8c"),):
        if x in rows and y in rows:
            A, B = align(rows[x], rows[y])
            d = paired_prf(A, B, nb, seed)
            r = paired_bootstrap_ratio([q["n_not_in_gold"] for q in A], [q["n_valid"] for q in A],
                                       [q["n_not_in_gold"] for q in B], [q["n_valid"] for q in B], nb, seed, lower_is_better=True)
            d["not_in_gold"] = {"a": r["ratio_a"], "b": r["ratio_b"], "diff": r["diff"], "ci": list(r["ci"])}
            post_rest[f"{x} vs {y}"] = d

    out = {"eval": str(EVAL.relative_to(ROOT)), "posthoc_rest": post_rest, "n_boot": nb, "seed": seed, "missing_per_case": missing, "timing": timing,
           "time_rule": ev.get("time_rule"), "points": pts, "main": main_res,
           "holm": {"alpha": float(ev["holm_alpha"]), "m": len(pv)}, "exploratory": expl, "source_x_period": strata,
           "posthoc_t150": post}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in main_res.items():
        print(k, {q: (round(w, 4) if isinstance(w, float) else w) for q, w in v.items() if q in
                  ("a", "b", "a_value", "b_value", "diff", "ci95", "p", "holm_reject", "one_sided_95_lower", "status")})
    print("缺檔：", missing)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

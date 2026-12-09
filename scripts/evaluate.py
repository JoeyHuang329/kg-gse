"""M7 統計（62 §7；configs/final/eval.yaml）：4 項主要比較＋Holm、探索性比較 a–d、source × period 2×2、T3 點估計。

輸入：
- T1：<t1-dir>/per_case_<方法>_{topk,crc}.jsonl（infer_t1 的逐案檔：f1、fnr、size、tail_tp／fp／fn、f1_consistent、source、period）
  正式＝runs/t1_test；預演＝runs/rehearsal_calib。
- T3：<t3-dir>/<run>.jsonl（score_t3.py --per-case-dir 的逐案檔：n_valid、n_not_in_gold、pred、gold…），--t3-runs 指定方法→run。
  樣本（150／60）由 apply_time_rule 的判定決定，score_t3 已依判定取前 N 案。

主要比較（單尾、Holm α=0.05、bootstrap 10,000 次、seed 20261127，以案件為單位）：
  ① BOX＋φ vs B1：top-k ex-F1（逐案 f1 的平均）→ metrics.paired_bootstrap
  ② BOX＋φ vs A15＋φ：同上
  ③ G1 vs B8：不在 gold 引用率＝Σ不在 gold／Σ有效引用 → metrics.paired_bootstrap_ratio(lower_is_better=True)；兩邊分母皆 0 的重抽略過並計數
  ④ BOX＋φ vs A1＋φ：tail micro-F1＝Σ2TP／Σ(2TP+FP+FN) → paired_bootstrap_ratio
探索性（不做 Holm；點估計＋95% CI）：a CRC 效率（平均集合大小、FNR）；b φ 的貢獻（*_phi − *_nophi 的 ex-F1 與 tail-F1）；
c source × period 2×2（各方法；格子 n < 10 只報 n 與點估計）；d 敏感度（gold_specific_consistent 的 ex-F1）。
T3 另報每個方法的 H1／H2（比率與筆數）、引用 P／R／F1、不在 gold 引用率、解析失敗率（比較 ③ 必須和 P／R／F1 一起呈現）。

用法：
  python scripts/evaluate.py --t1-dir runs/t1_test --t3-dir <score_t3 逐案資料夾> --t3-runs t3_g1=t3_g1_test t3_b8=t3_b8_test … --out results/eval_test.json
  預演：--t1-dir runs/rehearsal_calib --t3-runs t3_g1=t3_r2_g1_eta4_val t3_b8=t3_r2_b8_val … --n-boot 2000 --out <暫存>
"""
from __future__ import annotations
import argparse, json, math, random, sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.metrics import holm, paired_bootstrap, paired_bootstrap_ratio  # noqa: E402

EVAL = ROOT / "configs" / "final" / "eval.yaml"


def load(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def align(a: list[dict], b: list[dict]) -> tuple[list[dict], list[dict]]:
    ib = {r["case_id"]: r for r in b}
    ids = [r["case_id"] for r in a if r["case_id"] in ib]
    if len(ids) != len(a) or len(ids) != len(b):
        raise SystemExit(f"成對比較的案件不一致：{len(a)} vs {len(b)}（共同 {len(ids)}）")
    ia = {r["case_id"]: r for r in a}
    return [ia[i] for i in ids], [ib[i] for i in ids]


def mean_ci(xs: list[float], n_boot: int, seed: int) -> dict:
    xs = [x for x in xs if x is not None and not (isinstance(x, float) and math.isnan(x))]
    n = len(xs)
    if n == 0:
        return {"n": 0, "mean": None, "ci": None}
    rng = random.Random(seed)
    bs = sorted(sum(xs[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_boot))
    return {"n": n, "mean": sum(xs) / n, "ci": [bs[int(0.025 * n_boot)], bs[min(int(0.975 * n_boot), n_boot - 1)]]}


def ratio_ci(num: list[float], den: list[float], n_boot: int, seed: int) -> dict:
    n = len(num)
    d = sum(den)
    point = None if d == 0 else sum(num) / d
    if n == 0:
        return {"n": 0, "value": None, "ci": None}
    rng = random.Random(seed)
    bs = []
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in range(n)]
        dd = sum(den[i] for i in idx)
        if dd:
            bs.append(sum(num[i] for i in idx) / dd)
    bs.sort()
    m = len(bs)
    return {"n": n, "value": point, "ci": [bs[int(0.025 * m)], bs[min(int(0.975 * m), m - 1)]] if m else None, "n_valid_boot": m}


def tail_nd(rows):
    return [2 * r["tail_tp"] for r in rows], [2 * r["tail_tp"] + r["tail_fp"] + r["tail_fn"] for r in rows]


def t1_rows(d: Path, method: str, s: str) -> list[dict]:
    f = d / f"per_case_{method}_{s}.jsonl"
    if not f.exists():
        raise SystemExit(f"缺 {f}")
    return load(f)


def main_comparisons(ev: dict, t1d: Path, t3: dict, n_boot: int, seed: int) -> dict:
    out = {}
    for c in ev["main_comparisons"]:
        cid = str(c["id"])
        if c["metric"] == "t1_example_f1":
            a, b = align(t1_rows(t1d, c["a"], c["set"]), t1_rows(t1d, c["b"], c["set"]))
            mdiff, ci, p = paired_bootstrap([r["f1"] for r in a], [r["f1"] for r in b], n_boot, seed)
            out[cid] = {"name": c["name"], "metric": c["metric"], "n": len(a), "a": sum(r["f1"] for r in a) / len(a),
                        "b": sum(r["f1"] for r in b) / len(b), "diff": mdiff, "ci": list(ci), "p": p, "direction": c["direction"]}
        elif c["metric"] == "t1_tail_f1":
            a, b = align(t1_rows(t1d, c["a"], c["set"]), t1_rows(t1d, c["b"], c["set"]))
            (na, da), (nb, db) = tail_nd(a), tail_nd(b)
            r = paired_bootstrap_ratio(na, da, nb, db, n_boot, seed, lower_is_better=False)
            out[cid] = {"name": c["name"], "metric": c["metric"], "n": len(a), "a": r["ratio_a"], "b": r["ratio_b"],
                        "diff": r["diff"], "ci": list(r["ci"]), "p": r["p"], "direction": c["direction"],
                        "n_valid_boot": r["n_valid"], "n_skipped_both_zero": r["n_skipped_both_zero"],
                        "n_skipped_one_zero": r["n_skipped_one_zero"]}
        elif c["metric"] == "t3_not_in_gold_rate":
            if c["a"] not in t3 or c["b"] not in t3:
                out[cid] = {"name": c["name"], "metric": c["metric"], "status": "T3 結果未提供"}
                continue
            a, b = align(t3[c["a"]], t3[c["b"]])
            r = paired_bootstrap_ratio([x["n_not_in_gold"] for x in a], [x["n_valid"] for x in a],
                                       [x["n_not_in_gold"] for x in b], [x["n_valid"] for x in b], n_boot, seed, lower_is_better=True)
            out[cid] = {"name": c["name"], "metric": c["metric"], "n": len(a), "a": r["ratio_a"], "b": r["ratio_b"],
                        "diff": r["diff"], "ci": list(r["ci"]), "p": r["p"], "direction": c["direction"],
                        "n_valid_boot": r["n_valid"], "n_skipped_both_zero": r["n_skipped_both_zero"],
                        "n_skipped_one_zero": r["n_skipped_one_zero"],
                        "n_cases_a_no_valid_citation": sum(x["n_valid"] == 0 for x in a),
                        "n_cases_b_no_valid_citation": sum(x["n_valid"] == 0 for x in b)}
        else:
            raise SystemExit(f"未知的 metric：{c['metric']}")
    pv = {k: v["p"] for k, v in out.items() if v.get("p") is not None and not math.isnan(v["p"])}
    rej = holm(pv, ev["stats"]["holm_alpha"]) if pv else {}
    for k, v in out.items():
        v["holm_reject"] = rej.get(k)
        if "diff" in v and v["diff"] is not None:
            want = v["direction"] in ("a_greater",) and v["diff"] > 0 or v["direction"] == "a_lower" and v["diff"] < 0
            v["direction_as_hypothesized"] = bool(want)
    return {"comparisons": out, "holm": {"alpha": ev["stats"]["holm_alpha"], "m": len(pv)}}


def exploratory(ev: dict, t1d: Path, n_boot: int, seed: int) -> dict:
    ex = {c["id"]: c for c in ev["exploratory_comparisons"] if "id" in c}
    methods = ev["t1"]["methods_primary"] + ev["t1"]["methods_exploratory"]
    res = {}
    # a：CRC 效率
    res["a"] = {m: {"avg_set_size": mean_ci([r["size"] for r in t1_rows(t1d, m, "crc")], n_boot, seed),
                    "fnr": mean_ci([r["fnr"] for r in t1_rows(t1d, m, "crc")], n_boot, seed)} for m in ex["a"]["methods"]}
    # b：φ 的貢獻
    res["b"] = {}
    for pa, pb in ex["b"]["pairs"]:
        a, b = align(t1_rows(t1d, pa, "topk"), t1_rows(t1d, pb, "topk"))
        md, ci, _ = paired_bootstrap([r["f1"] for r in a], [r["f1"] for r in b], n_boot, seed)
        (na, da), (nb, db) = tail_nd(a), tail_nd(b)
        tr = paired_bootstrap_ratio(na, da, nb, db, n_boot, seed)
        res["b"][f"{pa}−{pb}"] = {"ex_f1_diff": md, "ex_f1_ci": list(ci), "tail_f1_diff": tr["diff"], "tail_f1_ci": list(tr["ci"])}
    # c：source × period 2×2
    min_n = ex["c"]["min_cell_n_for_ci"]
    res["c"] = {}
    for m in methods:
        cells = {}
        for s_ in ("topk", "crc"):
            rows = t1_rows(t1d, m, s_)
            for src in ex["c"]["strata"]["source"]:
                for per in ex["c"]["strata"]["period"]:
                    sub = [r for r in rows if r.get("source") == src and r.get("period") == per]
                    key = f"{src}×{per}"
                    n = len(sub)
                    nb_ = n_boot if n >= min_n else 0
                    num, den = tail_nd(sub)
                    cell = {"n": n,
                            "ex_f1": (mean_ci([r["f1"] for r in sub], nb_, seed) if nb_ else
                                      {"n": n, "mean": (sum(r["f1"] for r in sub) / n) if n else None, "ci": None}),
                            "tail_f1": (ratio_ci(num, den, nb_, seed) if nb_ else
                                        {"n": n, "value": (sum(num) / sum(den)) if sum(den) else None, "ci": None}),
                            "avg_size": (sum(r["size"] for r in sub) / n) if n else None,
                            "fnr": (sum(r["fnr"] for r in sub) / n) if n else None,
                            "ci_reported": n >= min_n}
                    cells.setdefault(s_, {})[key] = cell
        res["c"][m] = cells
    # d：敏感度（gold_specific_consistent）
    res["d"] = {m: mean_ci([r.get("f1_consistent") for r in t1_rows(t1d, m, "topk")], n_boot, seed) for m in methods}
    res["d_note"] = "tail-F1 的 consistent 版本沒有逐案欄位（infer_t1 只輸出 f1_consistent）；只報 ex-F1"
    return res


def t3_points(t3: dict, n_boot: int, seed: int) -> dict:
    out = {}
    for m, rows in t3.items():
        n = len(rows)
        tp = sum(len(set(r["pred"]) & set(r["gold"])) for r in rows)
        npred = sum(len(r["pred"]) for r in rows)
        ngold = sum(len(r["gold"]) for r in rows)
        P = tp / npred if npred else 0.0
        R = tp / ngold if ngold else 0.0
        cited = sum(r["n_cited"] for r in rows)
        out[m] = {"n_cases": n, "cite_p": P, "cite_r": R, "cite_f1": 2 * P * R / (P + R) if P + R else 0.0,
                  "not_in_gold": ratio_ci([r["n_not_in_gold"] for r in rows], [r["n_valid"] for r in rows], n_boot, seed),
                  "n_h1": sum(r["n_h1"] for r in rows), "n_h2": sum(r["n_h2"] for r in rows), "n_cited": cited,
                  "h1_rate": sum(r["n_h1"] for r in rows) / cited if cited else 0.0,
                  "h2_rate": sum(r["n_h2"] for r in rows) / cited if cited else 0.0,
                  "parse_failure_rate": sum(bool(r["parse_failure"]) for r in rows) / n if n else None,
                  "n_empty_pred": sum(not r["pred"] for r in rows), "avg_pred": npred / n if n else None,
                  "avg_seconds": sum(r.get("seconds") or 0 for r in rows) / n if n else None}
    return out


def prf(rows: list[dict]) -> tuple[float, float, float]:
    """引用 P／R／F1（micro；以條文為單位）。"""
    tp = sum(len(set(r["pred"]) & set(r["gold"])) for r in rows)
    npred = sum(len(r["pred"]) for r in rows)
    ngold = sum(len(r["gold"]) for r in rows)
    P = tp / npred if npred else 0.0
    R = tp / ngold if ngold else 0.0
    return P, R, (2 * P * R / (P + R) if P + R else 0.0)


def paired_prf(a: list[dict], b: list[dict], n_boot: int, seed: int) -> dict:
    """探索性 e：同一批案件上 A−B 的引用 P／R／F1 差，案件層級成對 bootstrap 的 95% CI（不做檢定）。"""
    a, b = align(a, b)
    n = len(a)
    pa, pb = prf(a), prf(b)
    rng = random.Random(seed)
    bs = {k: [] for k in ("p", "r", "f1")}
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in range(n)]
        xa, xb = prf([a[i] for i in idx]), prf([b[i] for i in idx])
        for j, k in enumerate(("p", "r", "f1")):
            bs[k].append(xa[j] - xb[j])
    out = {"n": n}
    for j, k in enumerate(("p", "r", "f1")):
        v = sorted(bs[k])
        out[k] = {"a": pa[j], "b": pb[j], "diff": pa[j] - pb[j],
                  "ci": [v[int(0.025 * n_boot)], v[min(int(0.975 * n_boot), n_boot - 1)]]}
    out["empty_a"] = sum(not r["pred"] for r in a)
    out["empty_b"] = sum(not r["pred"] for r in b)
    return out


def t3_strata(t3: dict, n_boot: int, seed: int, min_n: int = 10) -> dict:
    """T3 的 source × period 2×2（62 §8；V-09）：每格 n、P／R／F1、不在 gold 引用率；n < min_n 只報點估計。"""
    out = {}
    for m, rows in t3.items():
        cells = {}
        for src in ("osha", "taichung"):
            for per in ("le2018", "ge2019"):
                sub = [r for r in rows if r.get("source") == src and r.get("period") == per]
                key = f"{src}×{per}"
                if not sub:
                    cells[key] = {"n": 0}
                    continue
                P, R, F = prf(sub)
                ng = ratio_ci([r["n_not_in_gold"] for r in sub], [r["n_valid"] for r in sub], n_boot, seed)
                if len(sub) < min_n:
                    ng["ci"] = None
                cells[key] = {"n": len(sub), "cite_p": P, "cite_r": R, "cite_f1": F, "not_in_gold": ng,
                              "n_empty_pred": sum(not r["pred"] for r in sub), "ci_reported": len(sub) >= min_n}
        out[m] = cells
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--t1-dir", required=True)
    ap.add_argument("--t3-dir", default=None)
    ap.add_argument("--t3-runs", nargs="*", default=[])
    ap.add_argument("--n-boot", type=int, default=None, help="預設取 eval.yaml（10,000）；預演可調小")
    ap.add_argument("--decision", default=None, help="apply_time_rule 的判定檔（記錄用）")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    ev = yaml.safe_load(EVAL.read_text(encoding="utf-8"))
    nb, seed = a.n_boot or ev["stats"]["bootstrap"], ev["stats"]["seed"]
    t1d = Path(a.t1_dir) if Path(a.t1_dir).is_absolute() else ROOT / a.t1_dir
    t3 = {}
    for kv in a.t3_runs:
        m, rid = kv.split("=", 1)
        t3[m] = load(Path(a.t3_dir) / f"{rid}.jsonl")
    res = {"t1_dir": str(a.t1_dir), "t3_runs": dict(kv.split("=", 1) for kv in a.t3_runs), "n_boot": nb, "seed": seed,
           "decision": json.loads(Path(a.decision).read_text(encoding="utf-8")) if a.decision else None,
           "main": main_comparisons(ev, t1d, t3, nb, seed), "exploratory": exploratory(ev, t1d, nb, seed),
           "t3": t3_points(t3, nb, seed),
           "t3_exploratory": {
               "e_g1_vs_b11": paired_prf(t3["t3_g1"], t3["t3_b11"], nb, seed) if {"t3_g1", "t3_b11"} <= set(t3) else None,
               "e_note": "探索性（不在 eval.yaml 的主要比較中；不做檢定、不做 Holm）：G1 與 B11 用同一份候選與同一提示，只差幾何先驗 η·log q（η=4 vs 0）",
               "c_t3_strata": t3_strata(t3, nb, seed)}}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in res["main"]["comparisons"].items():
        print(k, v["name"], {x: (round(v[x], 4) if isinstance(v.get(x), float) else v.get(x)) for x in ("a", "b", "diff", "p", "holm_reject")})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

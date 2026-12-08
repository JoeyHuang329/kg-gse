"""T1 val_tune 彙整（4-3）：每個方法的最佳設定 → top-k 與 Platt＋CRC 集合 → results/tables/t1_val_tune.md、results/t1_val_tune.json。

- 學習方法（BOX、A1、A15）：讀 runs/t1_*_val/ 的 scores_{val_tune,calib}.jsonl；最佳設定＝val_tune top-k example-F1 最高
  （同分取 configs 中較早列出者）。
- Baselines（B0、B1、B2、RRF）：在同一組 RRF 前 K=50 候選上，用各自的原始分數重排（62 §4：所有方法共用 RRF@K 候選）；
  同分以 RRF 名次決勝（分數加 −名次×1e-9）。
- CRC：Platt 在 calib 擬合、λ̂ 在 calib 求（全部 gold 為分母；候選外的 gold 算漏掉），α=0.1 不可行改 0.2（C7）。
- tail：train concept 頻率後 50%（tail_labels，以 val_tune 的 gold 條文為標籤集合）。
只有統計（V-14）。test 開頭的 split 不讀（CC-1）。

用法：python scripts/summarize_t1.py
"""
from __future__ import annotations
import json, math, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.metrics import tail_labels  # noqa: E402
from kggse.retrieval import concept_freq  # noqa: E402
from kggse.t1 import choose_k, crc_sets, set_metrics, topk_set  # noqa: E402

V1 = ROOT / "data" / "processed" / "v1"
CAND = ROOT / "data" / "interim" / "cand"
RUNS = ROOT / "runs"
K = 50
METHOD_RUNS = {   # 第二輪（CC-26～28）：本方法＝BOX＋φ；第一輪的設定另列為參考（照實記錄，不重算）
    "B5": ["b5_linear"],
    "BOX": ["box2_phi_a_c", "box2_phi_a_b_c"],
    "A1": ["a1_2_phi_neg", "a1_2_phi_neg_struct"],
    "A15": ["a15_2_phi_a_c"],
    "BOX-r1": ["box_d64_T0.1_dep1", "box_d64_T0.2_dep1", "box_d64_T0.1_depall"],
    "A1-r1": ["a1_d64", "a1_d128", "a1_d256"],
    "A15-r1": ["a15_d64_T0.1", "a15_d64_T0.2", "a15_d32_T0.1"]}
BASELINES = {"B0": "B0_score", "B1": "B1_score", "B2": "B2_score", "RRF": "rrf"}


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def baseline_scores(split: str, key: str) -> dict[str, dict[str, float]]:
    out = {}
    for r in load_jsonl(CAND / f"candidates_{split}.jsonl"):
        out[r["case_id"]] = {d["id"]: d[key] - d["rank_rrf"] * 1e-9 for d in r["detail"][:K]}
    return out


def run_scores(tag: str, split: str):
    f = RUNS / f"t1_{tag}_val" / f"scores_{split}.jsonl"
    return {r["case_id"]: r["scores"] for r in load_jsonl(f)} if f.exists() else None


def contributions(tag: str) -> dict | None:
    """val_tune 前 K 候選上，幾何項 g 與 wᵀφ 對 logit 的貢獻：平均絕對值占比，與「案內標準差」占比（排序真正用到的變異）。"""
    f = RUNS / f"t1_{tag}_val" / "scores_val_tune.jsonl"
    rows = load_jsonl(f) if f.exists() else []
    if not rows or rows[0].get("g") is None or rows[0].get("phi") is None:
        return None
    import numpy as np
    ag, ap, sg, sp = [], [], [], []
    for r in rows:
        g, ph = np.asarray(r["g"]), np.asarray(r["phi"])
        ag.append(np.abs(g).mean()); ap.append(np.abs(ph).mean()); sg.append(g.std()); sp.append(ph.std())
    ag, ap, sg, sp = map(lambda x: float(np.mean(x)), (ag, ap, sg, sp))
    return {"mean_abs_g": ag, "mean_abs_phi": ap, "share_abs_g": ag / (ag + ap),
            "within_case_std_g": sg, "within_case_std_phi": sp, "share_std_g": sg / (sg + sp)}


def evaluate(name, sv, sc, val, cal, tail, alpha=0.1):
    gv = [set(c["gold_specific"]) for c in val]
    gc = [set(c["gold_specific"]) for c in cal]
    v_scores = [sv[c["case_id"]] for c in val]
    c_scores = [sc[c["case_id"]] for c in cal]
    k, fk = choose_k(v_scores, gv)
    topk_v = [topk_set(s, k) for s in v_scores]
    topk_c = [topk_set(s, k) for s in c_scores]
    crc = crc_sets(c_scores, gc, v_scores, alpha=alpha)
    tk = set_metrics(topk_v, gv, tail)
    tk["fnr_calib"] = set_metrics(topk_c, gc, set())["fnr"]
    cr = set_metrics(crc["eval_sets"], gv, tail)
    cr["fnr_calib"] = crc["cal_fnr"]
    return {"name": name, "k": k, "ex_f1_by_k": fk, "topk": tk, "crc": cr,
            "crc_info": {k_: crc[k_] for k_ in ("platt", "lambda", "alpha", "feasible", "alpha_requested", "fallback_used")}}


def main() -> int:
    val = load_jsonl(V1 / "val_tune.jsonl")
    cal = load_jsonl(V1 / "calib.jsonl")
    train = load_jsonl(V1 / "train.jsonl")
    sys.path.insert(0, str(ROOT / "scripts"))
    from build_candidates_universe import load_universe
    concepts = load_universe().idx.concepts

    def concept_of(a):
        vid, k = a.rsplit("/", 1)
        return concepts.get(vid, {}).get(k)
    labels = [a for c in val for a in c["gold_specific"]]
    tail, tinfo = tail_labels(concept_freq(train), labels, {a: concept_of(a) for a in labels})

    results, configs = {}, {}
    for b, key in BASELINES.items():
        results[b] = evaluate(b, baseline_scores("val_tune", key), baseline_scores("calib", key), val, cal, tail)
    for m, tags in METHOD_RUNS.items():
        cand = []
        for i, t in enumerate(tags):
            sv, sc = run_scores(t, "val_tune"), run_scores(t, "calib")
            if sv is None or sc is None:
                continue
            r = evaluate(m, sv, sc, val, cal, tail)
            meta = json.loads((RUNS / f"t1_{t}_val" / "meta.json").read_text(encoding="utf-8"))
            r.update(config=t, best_epoch=meta.get("best_epoch"), seconds=meta.get("seconds"), hier_prob=meta.get("hier_prob"),
                     contrib=contributions(t), phi_weights=meta.get("phi_weights"))
            cand.append((r["topk"]["ex_f1"], -i, r))
            configs.setdefault(m, []).append({"config": t, "val_ex_f1_topk": round(r["topk"]["ex_f1"], 4), "k": r["k"],
                                              "best_epoch": meta.get("best_epoch"), "seconds": meta.get("seconds")})
        if cand:
            results[m] = max(cand, key=lambda x: x[:2])[2]

    def f(x):
        return "—" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.3f}"
    md = ["# T1 val_tune（n=125；4-3）", "",
          "| 方法 | 設定 | k | ex-F1 top-k | ex-F1 CRC | macro-F1 top-k | macro-F1 CRC | tail-F1 top-k | tail-F1 CRC | "
          "\\|S\\| top-k | \\|S\\| CRC | FNR calib top-k | FNR val top-k | FNR calib CRC | FNR val CRC |",
          "|---|---|---|" + "---|" * 12]
    for name in ("B0", "B1", "B2", "RRF", "B5", "A15", "A1", "BOX", "A15-r1", "A1-r1", "BOX-r1"):
        if name not in results:
            continue
        r = results[name]
        t, c = r["topk"], r["crc"]
        md.append(f"| {name} | {r.get('config', '—')} | {r['k']} | {f(t['ex_f1'])} | {f(c['ex_f1'])} | {f(t['macro_f1'])} | "
                  f"{f(c['macro_f1'])} | {f(t['tail_f1'])} | {f(c['tail_f1'])} | {t['avg_size']:.2f} | {c['avg_size']:.2f} | "
                  f"{f(t['fnr_calib'])} | {f(t['fnr'])} | {f(c['fnr_calib'])} | {f(c['fnr'])} |")
    md += ["", "**CRC（Platt＋CRC 都在 calib；α 依 C7）**", "", "| 方法 | α | 可行 | λ̂ | 門檻 q ≥ 1−λ̂ |", "|---|---|---|---|---|"]
    for name, r in results.items():
        ci = r["crc_info"]
        md.append(f"| {name} | {ci['alpha']} | {'是' if ci['feasible'] else '否'} | {ci['lambda']:.3f} | {1 - ci['lambda']:.3f} |")
    md += ["", "**各方法的超參數（val_tune top-k ex-F1；每法 ≤ 3 組、1 種子）**", "",
           "| 方法 | 設定 | ex-F1 | k | 最佳 epoch | 秒 |", "|---|---|---|---|---|---|"]
    for m, cs in configs.items():
        for c in cs:
            md.append(f"| {m} | {c['config']} | {c['val_ex_f1_topk']:.4f} | {c['k']} | {c['best_epoch']} | {c['seconds']} |")
    md += ["", "**包含機率 P(B_一般 | B_具體)（box 系）／距離平方 ‖e_s − e_g‖²（A1），最佳設定；正例與負例分開**", "",
           "| 方法 | 設定 | bracket 正例 | structural（款⊑a6/p1）正例 | 括號款負例（CC-28 a） | 條⊒項 正例（CC-28 b） | 條⊒項 負例（同章另一條） |",
           "|---|---|---|---|---|---|---|"]
    for name in ("BOX", "A1", "A15", "BOX-r1"):
        hp = dict((results.get(name) or {}).get("hier_prob") or {})
        for old, new in (("bracket", "bracket_pos"), ("structural", "structural_pos")):   # 第一輪的鍵名
            if old in hp:
                hp[new] = hp.pop(old)
        if not hp:
            continue
        key = "mean_dist2" if name in ("A1", "A1-r1") else "mean_prob"
        cell = lambda k: f"{hp[k][key]:.4f}（{hp[k]['n_pairs']}）" if k in hp and key in hp[k] else "—"
        md.append(f"| {name} | {results[name]['config']} | {cell('bracket_pos')} | {cell('structural_pos')} | {cell('bracket_kuan_neg')} | "
                  f"{cell('article_para_pos')} | {cell('article_para_neg')} |")
    md += ["", "**logit＝g＋wᵀφ＋b 的分解（val_tune 前 50 候選；最佳設定）**", "",
           r"| 方法 | 平均\|g\| | 平均\|wᵀφ+b\| | g 占比（絕對值） | 案內標準差 g | 案內標準差 wᵀφ | g 占比（案內變異） |", "|---|---|---|---|---|---|---|"]
    for name in ("BOX", "A1", "A15"):
        c = (results.get(name) or {}).get("contrib")
        if c:
            md.append(f"| {name} | {c['mean_abs_g']:.3f} | {c['mean_abs_phi']:.3f} | {c['share_abs_g']:.1%} | {c['within_case_std_g']:.3f} | "
                      f"{c['within_case_std_phi']:.3f} | {c['share_std_g']:.1%} |")
    comps = []
    base = max(("B0", "B1", "B2", "RRF", "B5"), key=lambda b: (results[b]["topk"]["ex_f1"] if b in results else -1))   # CC-27
    if "BOX" in results:
        for lab, a, b, met in (("1 BOX vs 最佳 baseline（" + base + "）", "BOX", base, "ex_f1"), ("2 BOX vs A15", "BOX", "A15", "ex_f1"),
                               ("4 BOX vs A1", "BOX", "A1", "tail_f1")):
            if b in results:
                d = results[a]["topk"][met] - results[b]["topk"][met]
                comps.append(f"- {lab}，{met}（top-k）：{results[a]['topk'][met]:.3f} vs {results[b]['topk'][met]:.3f}，差 {d:+.3f}"
                             f"（{'符合' if d > 0 else '不符合'}假設方向）")
        if "B5" in results:
            d = results["BOX"]["topk"]["ex_f1"] - results["B5"]["topk"]["ex_f1"]
            comps.append(f"- 事前規則（4-3b）：BOX top-k ex-F1 {results['BOX']['topk']['ex_f1']:.3f} {'≥' if d >= 0 else '<'} "
                         f"B5 {results['B5']['topk']['ex_f1']:.3f} → {'幾何項帶來增益' if d >= 0 else '幾何項在 val 上未帶來增益（接受負面結果）'}")
    md += ["", "**主要比較的方向（CC-27：一律用 top-k 集合；描述，不檢定；比較 3 為 T3）**", ""] + comps
    md += ["", "註：",
           "- val 全部來自職安署 2017 年（無臺中市、無 ge2019）。",
           f"- tail：{tinfo['n_tail']}/{tinfo['n_labels']} 個 gold 條文（切點頻率 {tinfo['cutoff_freq']}，其中 {tinfo['n_zero']} 個 train 未出現）。",
           "- 所有方法共用 RRF 前 50 候選；FNR 以全部 gold 為分母（候選外 gold 算漏掉）。",
           "- 最佳 baseline＝val_tune top-k ex-F1 最高者（含 B5；CC-27，鎖定時寫死於 eval.yaml）。CRC 只報 FNR 與集合大小，並作為 G1 候選。",
           "- 第二輪（BOX、A1、A15、B5）的設計是看過第一輪 val 結果後決定的（CC-26，鎖定前、未碰 test）；-r1 列為第一輪的最佳設定。"]
    out = ROOT / "results" / "tables" / "t1_val_tune.md"
    out.write_text("\n".join(md) + "\n", encoding="utf-8")
    (ROOT / "results" / "t1_val_tune.json").write_text(json.dumps({"tail_info": tinfo, "best_baseline": base, "configs": configs,
                                                                     "results": results}, ensure_ascii=False, indent=1, default=str),
                                                          encoding="utf-8")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

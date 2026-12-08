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
METHOD_RUNS = {"BOX": ["box_d64_T0.1_dep1", "box_d64_T0.2_dep1", "box_d64_T0.1_depall", "box_d64_T0.2_depall"],
               "A1": ["a1_d64", "a1_d128", "a1_d256"],
               "A15": ["a15_d64_T0.1", "a15_d64_T0.2", "a15_d32_T0.1"]}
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
            r.update(config=t, best_epoch=meta.get("best_epoch"), seconds=meta.get("seconds"), hier_prob=meta.get("hier_prob"))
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
    for name in ("B0", "B1", "B2", "RRF", "A15", "A1", "BOX"):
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
    if "BOX" in results and results["BOX"].get("hier_prob"):
        md += ["", "**BOX 包含對的平均包含機率 P(B_basis | B_specific)（最佳設定）**", ""]
        for kind, v in results["BOX"]["hier_prob"].items():
            note = "specific＝該 concept 在文件端的各版本條文" if kind == "bracket" else "職安法各版本 a6/p1/sK ⊑ a6/p1"
            md.append(f"- {kind}：{v['mean_prob']:.4f}（{v['n_pairs']} 對；{note}）")
    comps = []
    base = max(("B0", "B1", "B2", "RRF"), key=lambda b: results[b]["crc"]["ex_f1"])
    if "BOX" in results:
        for lab, a, b, met in (("1 BOX vs 最佳 baseline（" + base + "）", "BOX", base, "ex_f1"), ("2 BOX vs A15", "BOX", "A15", "ex_f1"),
                               ("4 BOX vs A1", "BOX", "A1", "tail_f1")):
            if b in results:
                for st in ("crc", "topk"):
                    d = results[a][st][met] - results[b][st][met]
                    comps.append(f"- {lab}，{met}（{st}）：{results[a][st][met]:.3f} vs {results[b][st][met]:.3f}，差 {d:+.3f}"
                                 f"（{'符合' if d > 0 else '不符合'}假設方向）")
    md += ["", "**主要比較的方向（描述，不檢定；比較 3 為 T3）**", ""] + comps
    md += ["", "註：",
           "- val 全部來自職安署 2017 年（無臺中市、無 ge2019）。",
           f"- tail：{tinfo['n_tail']}/{tinfo['n_labels']} 個 gold 條文（切點頻率 {tinfo['cutoff_freq']}，其中 {tinfo['n_zero']} 個 train 未出現）。",
           "- 所有方法共用 RRF 前 50 候選；FNR 以全部 gold 為分母（候選外 gold 算漏掉）。",
           "- 最佳 baseline 以 CRC ex-F1 選（鎖定時寫死於 eval.yaml）。"]
    out = ROOT / "results" / "tables" / "t1_val_tune.md"
    out.write_text("\n".join(md) + "\n", encoding="utf-8")
    (ROOT / "results" / "t1_val_tune.json").write_text(json.dumps({"tail_info": tinfo, "best_baseline": base, "configs": configs,
                                                                     "results": results}, ensure_ascii=False, indent=1, default=str),
                                                          encoding="utf-8")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

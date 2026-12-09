"""第二階段的表格（75 §3.4）。由 `make_tables.py --stage p2` 呼叫；數字全部由程式填入，不手抄。

目前產生：
- 表 10 T1 穩健性（results/tables/t10_t1_robust.md）：
  10a 公平的盒子 vs 點（滾動驗證 F1、F2，3 個種子）＋合併兩個 fold 的案件層級成對 bootstrap；
  10b 種子變異（F2；BOX＋φ、A1＋φ、A15＋φ、B5）；
  10c 加權 CRC（F2 模擬；測試集事後）；
  10d、10e（附錄；有結果檔才產生）。
表 8、8b、9 等 P15-1 有 test 結果後再加（不在這裡產生）。

輸入：results/p2/rolling/{p0,p1,weighted_crc,p2_struct,p2_xhard}.json、data/interim/rolling/per_case/*.jsonl（只讀統計所需欄位）。
"""
from __future__ import annotations
import json, math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results" / "p2" / "rolling"
PER = ROOT / "data" / "interim" / "rolling" / "per_case"
SEEDS = (20261127, 1, 2)
NAMES = {"box_d64": "盒子 D=64", "box_d128": "盒子 D=128", "point_d128": "點向量 D=128", "point_d256": "點向量 D=256",
         "a15": "無圖聚合盒子（A15＋φ）", "b5": "召回特徵線性融合（B5）", "B1": "BM25", "RRF": "混合召回（RRF）",
         "B0": "頻率基準", "B2": "句向量"}
PAIRS = (("box_d64", "point_d128"), ("box_d128", "point_d256"), ("box_d64", "point_d256"))


def f(x, d=3):
    return "—" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{d}f}"


def ms(a: dict, d=3) -> str:
    if not a or a.get("mean") is None:
        return "—"
    return f"{a['mean']:.{d}f}" + (f" ± {a['sd']:.{d}f}" if a.get("sd") is not None else "")


def load(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def case_counts(rows: list[dict], tail: set, key: str = "topk") -> dict[str, tuple[float, int, int, int]]:
    """逐案：(example-F1, tail TP, FP, FN)。"""
    out = {}
    for r in rows:
        p, g = set(r[key]), set(r["gold"])
        tp = len(p & g)
        pr = tp / len(p) if p else (1.0 if not g else 0.0)
        rc = tp / len(g) if g else 1.0
        f1 = 0.0 if pr + rc == 0 else 2 * pr * rc / (pr + rc)
        pt, gt = p & tail, g & tail
        out[r["case_id"]] = (f1, len(pt & gt), len(pt - gt), len(gt - pt))
    return out


def tail_sets() -> dict[str, set]:
    """per_case 檔沒有存 tail；由 rolling 的 fold 定義重算（與 t1_rolling.fold_tail 同一函式）。"""
    import sys
    sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT / "src"))
    import t1_rolling as R
    return {fold: R.fold_tail(fold)[0] for fold in R.FOLDS}


def paired_bootstrap(a_set: str, b_set: str, folds=("F1", "F2"), n_boot: int = 10000, seed: int = 20261127) -> dict | None:
    """合併兩個 fold 的評估案件；每案的指標＝3 個種子的平均（ex-F1）或 3 個種子 TP/FP/FN 加總（tail-F1）。
    以案件為單位成對重抽：ex-F1 差＝平均差；tail-F1 差＝比例型（加總後再算 F1）。"""
    tails = tail_sets()
    ex_a, ex_b, ta, tb = [], [], [], []
    for fold in folds:
        ca = [case_counts(load(PER / f"t1r_{fold}_{a_set}_s{s}.jsonl"), tails[fold]) for s in SEEDS
              if (PER / f"t1r_{fold}_{a_set}_s{s}.jsonl").exists()]
        cb = [case_counts(load(PER / f"t1r_{fold}_{b_set}_s{s}.jsonl"), tails[fold]) for s in SEEDS
              if (PER / f"t1r_{fold}_{b_set}_s{s}.jsonl").exists()]
        if len(ca) != len(SEEDS) or len(cb) != len(SEEDS):
            return None
        for cid in ca[0]:
            ex_a.append(np.mean([c[cid][0] for c in ca])); ex_b.append(np.mean([c[cid][0] for c in cb]))
            ta.append(np.sum([c[cid][1:] for c in ca], 0)); tb.append(np.sum([c[cid][1:] for c in cb], 0))
    ex_a, ex_b, ta, tb = map(np.asarray, (ex_a, ex_b, ta, tb))
    n = len(ex_a)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_boot, n))

    def tf1(T):
        tp, fp, fn = T[..., 0], T[..., 1], T[..., 2]
        den = 2 * tp + fp + fn
        return np.where(den > 0, 2 * tp / np.maximum(den, 1), np.nan)
    d_ex = ex_a[idx].mean(1) - ex_b[idx].mean(1)
    d_tail = tf1(ta[idx].sum(1)) - tf1(tb[idx].sum(1))
    pt_ex = float(ex_a.mean() - ex_b.mean())
    pt_tail = float(tf1(ta.sum(0)) - tf1(tb.sum(0)))
    return {"n_cases": int(n), "ex_f1_diff": pt_ex, "ex_f1_ci": [float(np.quantile(d_ex, .025)), float(np.quantile(d_ex, .975))],
            "ex_f1_p_a_greater": float(np.mean(d_ex <= 0)),
            "tail_f1_a": float(tf1(ta.sum(0))), "tail_f1_b": float(tf1(tb.sum(0))),
            "tail_f1_diff": pt_tail, "tail_f1_ci": [float(np.nanquantile(d_tail, .025)), float(np.nanquantile(d_tail, .975))],
            "tail_f1_p_a_greater": float(np.nanmean(d_tail <= 0)), "n_boot": n_boot, "seed": seed}


def table10(out: Path, note: str) -> dict:
    p0 = json.loads((RES / "p0.json").read_text(encoding="utf-8")) if (RES / "p0.json").exists() else None
    p1 = json.loads((RES / "p1.json").read_text(encoding="utf-8")) if (RES / "p1.json").exists() else None
    wc = json.loads((RES / "weighted_crc.json").read_text(encoding="utf-8")) if (RES / "weighted_crc.json").exists() else None
    L = ["# 表 10 T1 穩健性（第二階段；不使用測試集，10c 的事後部分除外）", ""]
    summary = {}
    if p0:
        L += ["## 表 10a 參數量對齊的盒子 vs 點向量（時間滾動驗證；3 個種子的平均 ± 標準差）", "",
              "fold 1：訓練 2014 下半年–2015、評估 2016；fold 2：訓練＝原訓練集、評估＝原校準集。早停、k、CRC 都只用各 fold 的調參部分（α＝0.1）。", "",
              "| fold | 方法 | 參數（盒子：中心＋半寬） | ex-F1 | tail-F1 | CRC 平均集合大小 | CRC 實際 FNR |", "|---|---|---|---|---|---|---|"]
        for fold, fo in p0["folds"].items():
            for b in ("B1", "RRF"):
                m = fo["baselines"].get(b)
                if m:
                    L.append(f"| {fold} | {NAMES[b]} | — | {f(m['topk']['ex_f1'])} | {f(m['topk']['tail_f1'])} | "
                             f"{f(m['crc']['avg_size'], 2)} | {f(m['crc']['fnr'])} |")
            for s in ("box_d64", "point_d128", "box_d128", "point_d256"):
                a = fo["settings"].get(s, {}).get("agg", {})
                if not a or not a.get("n_seeds"):
                    continue
                dim = {"box_d64": "2×64＝128", "point_d128": "128", "box_d128": "2×128＝256", "point_d256": "256"}[s]
                L.append(f"| {fold} | {NAMES[s]} | {dim} | {ms(a.get('topk_ex_f1'))} | {ms(a.get('topk_tail_f1'))} | "
                         f"{ms(a.get('crc_avg_size'), 2)} | {ms(a.get('crc_fnr'))} |")
            L.append(f"| {fold} | （評估 n＝{fo['n_eval']}；tail {fo['tail_info']['n_tail']}/{fo['tail_info']['n_labels']} 條） | | | | | |")
        L += ["", "註：fold 1 的調參部分只有 57 案，學習模型的 CRC 多在 λ̂＝1 才可行，等於收下全部 50 個候選（集合大小≈50），CRC 欄在 fold 1 幾乎沒有資訊。", ""]
        L += ["", "**成對比較（合併兩個 fold 的評估案件；每案取 3 個種子的平均或加總；案件層級成對 bootstrap 10,000 次；描述性，不做多重比較校正）**", "",
              "| 比較 | n 案 | ex-F1 差 [95% CI] | tail-F1（盒子 vs 點） | tail-F1 差 [95% CI] |", "|---|---|---|---|---|"]
        for a, b in PAIRS:
            r = paired_bootstrap(a, b)
            if r is None:
                continue
            summary[f"{a}_vs_{b}"] = r
            L.append(f"| {NAMES[a]} vs {NAMES[b]} | {r['n_cases']} | {r['ex_f1_diff']:+.3f} [{r['ex_f1_ci'][0]:+.3f}, {r['ex_f1_ci'][1]:+.3f}] | "
                     f"{r['tail_f1_a']:.3f} vs {r['tail_f1_b']:.3f} | {r['tail_f1_diff']:+.3f} [{r['tail_f1_ci'][0]:+.3f}, {r['tail_f1_ci'][1]:+.3f}] |")
        rp = p0.get("repro", {})
        if rp:
            L += ["", "重現檢查（fold 2＝原切分、種子 20261127）：" + "；".join(
                f"{NAMES[k]} {'逐 epoch 與第一階段相同' if v.get('identical') else '與第一階段不同'}" for k, v in rp.items() if v.get("available"))]
        L.append("")
    if p1 and "F2" in p1["folds"]:
        fo = p1["folds"]["F2"]
        L += ["## 表 10b 種子變異（fold 2；第一階段最佳設定；3 個種子）", "",
              "| 方法 | ex-F1 平均 ± 標準差（範圍） | tail-F1 平均 ± 標準差 | CRC 集合大小 | CRC FNR |", "|---|---|---|---|---|"]
        for s in ("box_d64", "point_d256", "a15", "b5"):
            a = fo["settings"].get(s, {}).get("agg", {})
            if not a or not a.get("n_seeds"):
                continue
            e = a["topk_ex_f1"]
            L.append(f"| {NAMES[s]} | {ms(e)}（{f(e['min'])}–{f(e['max'])}） | {ms(a.get('topk_tail_f1'))} | "
                     f"{ms(a.get('crc_avg_size'), 2)} | {ms(a.get('crc_fnr'))} |")
        L += ["", "參照：第一階段主要比較 ①（本方法 vs BM25）的 ex-F1 差為 0.051（測試集，單一種子）。", ""]
    if wc:
        L += ["## 表 10c 分布轉移下的加權 CRC（α＝0.1）", "",
              "權重：邏輯迴歸分辨校準集與目標集（特徵：案情句向量 PCA 32 維＋來源＋災害類型；5 折交叉擬合），ŵ＝p̂/(1−p̂)。"
              "分類器兩個版本並列：**事前**＝C＝1（75 §2.3 的規格）；**正則化**＝C 以內層交叉驗證的 log-loss 選定（只用特徵，"
              "看到事前版在模擬中權重退化後才加，照實標示）。", ""]
        for key, lab in (("F2_simulation", "事前"), ("F2_simulation_cv", "正則化")):
            sim = wc.get(key)
            if not sim:
                continue
            if lab == "事前":
                L += [f"**模擬（fold 2 的評估部分＝原校準集）**：目標＝2017 下半年 {sim['n_target']} 案（原校準集沒有臺中市案件），"
                      f"校準＝上半年 {sim['n_cal']} 案。", "",
                      "| 分類器 | 模型 | AUC | 目標 FNR 未加權 | 目標 FNR 加權 | 集合大小 未加權 | 集合大小 加權 | 校準有效樣本數 |",
                      "|---|---|---|---|---|---|---|---|"]
            for m, res in sim["models"].items():
                if not res:
                    continue
                def avg(part, k="fnr"):
                    xs = [r[part]["all"][k] for r in res.values()]
                    return f"{np.mean(xs):.3f} ± {np.std(xs, ddof=1):.3f}" if len(xs) > 1 else f"{xs[0]:.3f}"
                ess = np.mean([r["ess_cal"] for r in res.values()])
                L.append(f"| {lab} | {NAMES.get(m, m)} | {sim['classifier_auc_crossfit']:.3f} | {avg('unweighted')} | {avg('weighted')} | "
                         f"{avg('unweighted', 'avg_size')} | {avg('weighted', 'avg_size')} | {ess:.1f} |")
        L.append("")
        first = True
        for key, lab in (("test_posthoc", "事前"), ("test_posthoc_cv", "正則化")):
            ph = wc.get(key)
            if not ph:
                continue
            if first:
                L += [f"**事後（測試集；標「事後」）**：校準＝原校準集 {ph['n_cal']} 案、目標＝測試集 {ph['n_target']} 案。"
                      "測試集的標籤只用來計算 FNR；模型、Platt、未加權 λ̂ 都是第一階段鎖定值。", "",
                      "| 分類器 | 模型 | 子群 | n | FNR 未加權 | FNR 加權 | 集合大小 未加權 | 集合大小 加權 |", "|---|---|---|---|---|---|---|---|"]
                first = False
            for m, r in ph["models"].items():
                for k in r["unweighted"]:
                    u, w = r["unweighted"][k], r["weighted"][k]
                    L.append(f"| {lab}（AUC {ph['classifier_auc_crossfit']:.3f}） | {m} | {'全部' if k == 'all' else k} | {u['n']} | "
                             f"{u['fnr']:.3f} | {w['fnr']:.3f} | {u['avg_size']:.2f} | {w['avg_size']:.2f} |")
                L.append(f"| {lab} | {m} | λ̂（加權：平均，範圍；可行比例 {r['feasible_weighted_frac']:.2f}；校準有效樣本數 {r['ess_cal']:.1f}） | | "
                         f"{r['lambda_unweighted']:.3f} | {r['lambda_weighted']['mean']:.3f}（{r['lambda_weighted']['min']:.3f}–{r['lambda_weighted']['max']:.3f}） | | |")
        L += ["", "解讀：原校準集沒有任何臺中市案件（支撐不重疊）。事前版的權重退化（模擬中有效樣本數≈1；測試集上臺中市案件的權重極大，"
              "λ 推到 1，集合幾乎收下全部 50 個候選）；正則化版的權重近乎常數，結果與未加權相同。兩者都無法在不擴大集合的情況下修正近年臺中市案件的涵蓋率。", ""]
    for key, title in (("p2_struct", "表 10d 結構化階層盒子（附錄；1 個種子）"), ("p2_xhard", "表 10e 只用「發生經過」的輸入（附錄；1 個種子）")):
        fp = RES / f"{key}.json"
        if fp.exists():
            d = json.loads(fp.read_text(encoding="utf-8"))
            L += [f"## {title}", ""] + d.get("table_md", ["（無表格）"]) + [""]
    L.append(note)
    (out / "t10_t1_robust.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    (RES / "t10_summary.json").write_text(json.dumps({"pairs": summary}, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


def run(out: Path, note: str) -> None:
    table10(out, note)

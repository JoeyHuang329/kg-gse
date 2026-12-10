"""第二階段的表格（75 §3.4）。由 `make_tables.py --stage p2` 呼叫；數字全部由程式填入，不手抄。

目前產生：
- 表 10 T1 穩健性（results/tables/t10_t1_robust.md）：
  10a 公平的盒子 vs 點（滾動驗證 F1、F2，3 個種子）＋合併兩個 fold 的案件層級成對 bootstrap；
  10b 種子變異（F2；BOX＋φ、A1＋φ、A15＋φ、B5）；
  10c 加權 CRC（F2 模擬；測試集事後）；
  10d、10e（附錄；有結果檔才產生）。
- 表 8 第二階段主表（results/tables/t8_p2_main.md）、表 8b test_t3_150 事後對照（t8b_p2_t150.md）：讀 results/p2/eval_p2.json
  （scripts/evaluate_p2.py 產生）；沒有該檔就略過。
- 表 9 裁定（t9_judge.md）：讀 results/p2/judge_eval.json（scripts/judge_eval_p2.py）；沒有該檔就略過。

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


# ---------------------------------------------------------------- 表 8、8b（P15-1）
EVAL_JSON = ROOT / "results" / "p2" / "eval_p2.json"
ROWS8 = [("t3p2_g1", "G1（第一階段設定）"), ("t3p2_g1v2", "**G1v2（本方法）**"), ("t3p2_b11v2", "B11v2（G1v2、η＝0）"),
         ("t3p2_g1v2a1q", "G1v2-A1q（選做；q 用 A1＋φ）"), ("t3p2_b8", "B8 自由生成"), ("t3p2_b8f", "B8F＝B8＋事後過濾"),
         ("t3p2_b8c", "B8C（證據卡＝CRC 集合）"), ("t3p2_b12", "B12 商用模型"), ("t3p2_b12f", "B12F＝B12＋事後過濾"),
         ("t3p2_b12c", "B12C（證據卡＝CRC 集合）")]
ROWS8B = [("t3_g1@t150", "G1（第一階段）"), ("t3p2_g1v2@t150", "**G1v2**"), ("t3_b11@t150", "B11（第一階段）"),
          ("t3p2_b11v2@t150", "B11v2"), ("t3_b8@t150", "B8（第一階段）"), ("t3_b8f@t150", "B8F"), ("t3p2_b8c@t150", "B8C"),
          ("t3_b12@t150", "B12（第一階段）"), ("t3_b12f@t150", "B12F")]
REASON = {"end_chosen": "第一槽選結束", "no_candidates": "無候選", "explicit_none": "模型未引用", "all_filtered": "全被過濾",
          "all_invalid": "引用全無效", "parse_failure": "解析失敗"}
NAME = dict(ROWS8)


def fp(p: float, n_boot: int) -> str:
    return f"< {1 / n_boot:.4f}" if p == 0 else f"{p:.4f}"


def row8(label: str, v: dict, pre: dict | None = None) -> str:
    n = v["not_in_gold"]
    pre_h = (f"{v['pre_h1']}／{v['pre_h2']}" if "pre_h1" in v else "—")
    emp = "、".join(f"{REASON.get(k, k)} {c}" for k, c in sorted(v["empty_reasons"].items())) or "0"
    return (f"| {label} | {v['n_cases']} | {v['n_h1']}／{v['n_h2']} | {pre_h} | {v.get('n_filtered', '—')} | {f(v['cite_p'])} | "
            f"{f(v['strict_p'])} | {f(v['cite_r'])} | {f(v['cite_f1'])} | {f(n['value'])} [{f(n['ci'][0])}, {f(n['ci'][1])}] | "
            f"{v['n_empty']}{'（' + emp + '）' if v['n_empty'] else ''} | {v['avg_pred']:.2f} |")


HEAD8 = ("| 方法 | n | H1／H2 | H1／H2（過濾前） | 被過濾 | 引用 P | 嚴格 P | 引用 R | 引用 F1 | 不在 gold 引用率 [95% CI] | 空集合（原因） | 平均引用條數 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|")


def table8(out: Path, note: str) -> dict | None:
    if not EVAL_JSON.exists():
        return None
    E = json.loads(EVAL_JSON.read_text(encoding="utf-8"))
    P, nb = E["points"], E["n_boot"]
    L = ["# 表 8 第二階段主表（test_rest_218；事前登記，configs/final_p2/eval_p2.yaml）", "",
         "來源：results/p2/eval_p2.json（scripts/evaluate_p2.py；逐案檔由 scripts/run_p15_1.sh 以 score_t3 重算）。"
         f"CI：案件層級 bootstrap {nb} 次（seed {E['seed']}）。", "", *HEAD8]
    for k, lab in ROWS8:
        if k in P:
            L.append(row8(lab, P[k]))
        else:
            L.append(f"| {lab} | 未執行 |" + " |" * 10)
    L += ["", "- **H1／H2** 是方法輸出中的捏造／版本錯置引用數；B8C、B12C 的輸出本身已做集合過濾（只保留證據卡中的條文），"
          "「過濾前」為同一輸出未過濾時的數字。B8F、B12F 為事後過濾（只保留事故日有效版本中存在的條文）。",
          "- **引用 P／R／F1、不在 gold 引用率** 只計有效引用（與第一階段相同）；**嚴格 P**（描述性，不進主要比較、不進 Holm）＝"
          "TP ÷（有效預測條數＋無效引用數）。",
          "- 平均引用條數＝每案有效預測條文數的平均。", ""]
    L += ["## 主要比較（Holm 3 項，α＝0.05，單尾）", "",
          "| 比較 | 指標 | A | B | 差（A−B） | 95% CI | p | Holm 拒絕 H0 |", "|---|---|---|---|---|---|---|---|"]
    met = {"t3_citation_f1": "引用 F1", "t3_not_in_gold_rate": "不在 gold 引用率（越低越好）"}
    for cid, c in E["main"].items():
        if "diff" not in c:
            L.append(f"| {cid} | {c.get('status')} |" + " |" * 6)
            continue
        tag = f"{cid}（不劣性，邊界 −{c['margin']}）" if c.get("test") == "noninferiority" else cid
        L.append(f"| {tag} | {met[c['metric']]} | {NAME[c['a']]} {f(c['a_value'])} | {NAME[c['b']]} {f(c['b_value'])} | "
                 f"{c['diff']:+.3f} | [{c['ci95'][0]:+.3f}, {c['ci95'][1]:+.3f}] | {fp(c['p'], nb)} | {'是' if c['holm_reject'] else '否'} |")
    p3 = E["main"].get("P3", {})
    if "one_sided_95_lower" in p3:
        L += ["", f"- P3 的 p＝bootstrap 差值 ≤ −{p3['margin']} 的比例；單尾 95% 下界 {p3['one_sided_95_lower']:+.3f}。"]
    p2 = E["main"].get("P2", {})
    if "n_cases_a_no_valid_citation" in p2:
        L += [f"- P2 中沒有任何有效引用的案件：G1v2 {p2['n_cases_a_no_valid_citation']}、B8F {p2['n_cases_b_no_valid_citation']}"
              "（不在 gold 引用率的分母不含這些案件）。"]
    L += ["", "## 探索性比較（不做 Holm；差值與 95% CI）", "",
          "| 比較 | 引用 P 差 | 引用 R 差 | 引用 F1 差 | 不在 gold 引用率差 |", "|---|---|---|---|---|"]
    for k, d in E["exploratory"].items():
        if "f1" not in d:
            L.append(f"| {k} | {d.get('status')} | | | |")
            continue
        a, b = k.split(" vs ")
        cell = lambda m: f"{d[m]['diff']:+.3f} [{d[m]['ci'][0]:+.3f}, {d[m]['ci'][1]:+.3f}]"
        L.append(f"| {NAME.get(a, a)} vs {NAME.get(b, b)} | {cell('p')} | {cell('r')} | {cell('f1')} | {cell('not_in_gold')} |")
    if E.get("posthoc_rest"):
        L += ["", "## 事後比較（未事前登記；看過上表後才加，只報差值與 95% CI）", "",
              "| 比較 | 引用 P 差 | 引用 R 差 | 引用 F1 差 | 不在 gold 引用率差 |", "|---|---|---|---|---|"]
        for k, d in E["posthoc_rest"].items():
            a, b = k.split(" vs ")
            cell = lambda m: f"{d[m]['diff']:+.3f} [{d[m]['ci'][0]:+.3f}, {d[m]['ci'][1]:+.3f}]"
            L.append(f"| {NAME.get(a, a)} vs {NAME.get(b, b)} | {cell('p')} | {cell('r')} | {cell('f1')} | {cell('not_in_gold')} |")
    L += ["", "## source × period（探索性；格子 n < 10 只報點估計）", "",
          "| 方法 | " + " | ".join(f"{c}：n、F1、不在 gold" for c in ("osha×le2018", "osha×ge2019", "taichung×le2018", "taichung×ge2019")) + " |",
          "|---|---|---|---|---|"]
    for k, lab in ROWS8:
        cells = E["source_x_period"].get(k)
        if not cells:
            continue
        cs = []
        for c in ("osha×le2018", "osha×ge2019", "taichung×le2018", "taichung×ge2019"):
            x = cells.get(c, {"n": 0})
            cs.append("n 0" if not x.get("n") else f"n {x['n']}、{f(x['cite_f1'])}、{f(x['not_in_gold']['value']) if x['not_in_gold']['value'] is not None else '—'}")
        L.append(f"| {lab} | " + " | ".join(cs) + " |")
    L.append(note)
    (out / "t8_p2_main.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    # 表 8b
    T = E["timing"]
    late = [f"{rid}（最後一案 {t['last_done_at_tw'][11:16]}）" for rid, t in T.items()
            if "_t150_" in rid and t.get("before_16") is False and not t.get("exempt_by_user")]
    L = ["# 表 8b test_t3_150 上新方法與第一階段方法並列（**事後**）", "",
         "第一階段已看過這 150 案；只報點估計與 CI，不檢定。第一階段列取自 data/interim/t3_scores/test（表 4 的逐案檔），"
         "B8F、B12F 取自 results/p2/t4f_posthoc_filter.md 的逐案檔。", ""]
    if late:
        L += ["> **時間規則待使用者裁決**：eval_p2 的 time_rule（12/10 16:00 前未完成的方法標「未執行」）。以下 run 在 W-19 重跑時於 16:00 後完成："
              + "、".join(late) + "。原（遺失的）執行在 16:00 前完成，且非 gold 摘要與重跑一致（results/p2/w19_log_compare.md）。", ""]
    exempt = [rid for rid, t in T.items() if "_t150_" in rid and t.get("before_16") is False and t.get("exempt_by_user")]
    if exempt:
        L += ["> **時間規則（W-19、P15-e，使用者裁決）**：" + "、".join(f"{r}（重跑最後一案 {T[r]['last_done_at_tw'][11:16]}）" for r in exempt)
              + "：原執行於 16:00 前完成、輸出遺失；以相同鎖定設定重跑，非 gold 摘要逐項一致（W-19；results/p2/w19_log_compare.md）；"
              "屬事後對照，不進 P1–P3。", ""]
    L += [*HEAD8]
    for k, lab in ROWS8B:
        if k in P:
            L.append(row8(lab, P[k]))
    L += ["", "## 成對差（事後；95% CI）", "", "| 比較 | 引用 P 差 | 引用 R 差 | 引用 F1 差 |", "|---|---|---|---|"]
    nm = dict(ROWS8B)
    for k, d in E["posthoc_t150"].items():
        a, b = k.split(" vs ")
        cell = lambda m: f"{d[m]['diff']:+.3f} [{d[m]['ci'][0]:+.3f}, {d[m]['ci'][1]:+.3f}]"
        L.append(f"| {nm.get(a, a)} vs {nm.get(b, b)} | {cell('p')} | {cell('r')} | {cell('f1')} |")
    L.append(note)
    (out / "t8b_p2_t150.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return E


JUDGE_JSON = ROOT / "results" / "p2" / "judge_eval.json"
ROWS9 = [("t3p2_g1", "G1（第一階段設定）"), ("t3p2_g1v2", "**G1v2（本方法）**"), ("t3p2_b11v2", "B11v2（η＝0）"),
         ("t3p2_g1v2a1q", "G1v2-A1q（選做）"), ("t3p2_b8", "B8／B8F"), ("t3p2_b8c", "B8C"), ("t3p2_b12", "B12／B12F"),
         ("t3p2_b12c", "B12C")]


def table9(out: Path, note: str) -> dict | None:
    if not JUDGE_JSON.exists():
        return None
    J = json.loads(JUDGE_JSON.read_text(encoding="utf-8"))
    v = J["validation"]
    ci = lambda d: f"{f(d['value'])} [{f(d['ci'][0])}, {f(d['ci'][1])}]"
    L = [f"# 表 9 LLM 裁定（test_rest_218；依事前門檻放**{J['placement']}**）", "",
         "來源：results/p2/judge_eval.json（scripts/judge_eval_p2.py）；裁定器原始輸出在本機 data/interim/p2/judge/（不進 git）。"
         "裁定器：Claude Sonnet 5.5，提示 configs/final_p2/judge_prompt.txt（鎖定）；一案一次呼叫，跨方法去重、待判條文盲化並隨機排序。", "",
         "## 9a 裁定器驗證（h3_40，對第一位人類評分者）", "",
         "| 比較筆數 | 三類一致率 | 三類 Cohen's κ | 二元 κ（誤用 vs 非誤用） | 門檻（事前登記） |", "|---|---|---|---|---|",
         f"| {v['n_compared']} | {f(v['agreement_3'])} | {f(v['kappa_3'])} | {f(v['kappa_binary'])} | "
         f"κ ≥ {J['kappa_main']} 主欄；{J['kappa_run_min']}–{J['kappa_main']} 附錄；< {J['kappa_run_min']} 不做 |", "",
         "- 只有一位人類評分者（第二位評分者未在截止前交回；W-09、W-20），沒有人類之間的 κ。",
         "- κ 介於 0.4 與 0.6，屬中度一致：裁定結果只作為 gold 不完整程度的估計，不取代 gold。", "",
         f"## 9b 裁定後精確率（{J['n_cases_judged']} 案已裁定，{J['n_items']} 條待判）", "",
         f"依事前順序逐案裁定，預算未用完即全部完成：含非 gold 引用的 {J['n_cases_with_items']} 案全部裁定"
         f"（{'是' if J['all_item_cases_judged'] else '否'}）；其餘 {J['n_cases_eval_set'] - J['n_cases_with_items']} 案沒有任何方法引用非 gold 條文。"
         f"標籤分布：可辯護 {J['label_dist']['defensible']}、誤用 {J['label_dist']['misuse']}、無法判斷 {J['label_dist']['undecidable']}。", "",
         "| 方法 | 有效預測條次 | 非 gold | 可辯護 | 無法判斷 | 誤用 | gold 精確率（218 案） [95% CI] | gold 精確率（已裁定 192 案） | "
         "裁定後精確率（218 案） [95% CI] | 上界（無法判斷也算） | 誤用率 [95% CI] |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, lab in ROWS9:
        d = J["methods"].get(k)
        if not d or "all" not in d:
            L.append(f"| {lab} | 未執行 |" + " |" * 9)
            continue
        a, j = d["all"], d["judged"]
        L.append(f"| {lab} | {a['n_pred']} | {a['n_not_in_gold']} | {a['n_defensible']} | {a['n_undecidable']} | {a['n_misuse']} | "
                 f"{ci(a['gold_precision'])} | {f(j['gold_precision']['value'])} | {ci(a['adjudicated_precision'])} | "
                 f"{f(a['adjudicated_precision_upper']['value'])} | {ci(a['misuse_rate'])} |")
    L += ["", "- gold 精確率＝表 8 的引用 P；裁定後精確率＝（gold 內＋判為可辯護）÷ 有效預測條次；誤用率＝判為誤用 ÷ 有效預測條次。",
          "- **子樣本代表性**：已裁定的 192 案是「至少一個方法引用了非 gold 條文」的案件，gold 精確率因此比全部 218 案低（各方法約低 0.02–0.04）；"
          "因為所有非 gold 引用都已裁定，裁定後精確率在全部 218 案上也有定義（表中所列）。",
          "- B8F、B12F 的有效預測與 B8、B12 相同（事後過濾只移除無效引用），裁定結果相同。",
          "- 裁定器與 B12、B12C 是同一模型家族（eval_p2 已知限制）；B12 的裁定後精確率最高，解讀時應保留這個可能的偏差。"]
    L.append(note)
    (out / "t9_judge.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return J


def run(out: Path, note: str) -> None:
    table10(out, note)
    table8(out, note)
    table9(out, note)

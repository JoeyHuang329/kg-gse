"""第二階段的零成本立即結果（74 §2.5）：只用已鎖定、已看過的輸出；全部標「事後」，不做檢定、不進 Holm。

產出（results/p2/；只有統計，沒有案件文字）：
- t4f_posthoc_filter.md：test_t3_150 上 B8F、B12F（score_t3 --filter universe）的 P／R／F1、不在 gold 引用率 [95% CI]、
  過濾前 H1／H2、被過濾的筆數；並列 B8、B12、G1 對照。
- error_decomp.md：G1、B11、B8、B12 的每一條 gold（test_t3_150）：命中；① 不在 RRF 前 50；② 在前 50 但不在本方法 CRC 集合；
  ③ 在 CRC 集合但沒被選。B8／B12 另拆 ③ 與 ② 中「不在自己的 RRF 前 10 證據卡」的筆數。
- matched_coverage.md：BOX＋φ、A1＋φ、RRF 各自在 calib 上調 q 門檻使實際 FNR（案件平均）最接近且不超過 0.10，
  比較 calib（樣本內）與 test（事後）的平均集合大小與 FNR。
- tail_recall.md＋tail_recall.json：test gold 依 train 概念頻率分組（0、1–2、3–10、>10）× T1 方法的 top-k 召回（圖另由
  scripts/plot_tail_recall.py 產生）。
- version_shift_recall.md：test gold 中「版本 ID 不在 train 的 gold、概念在 train 出現過」的條次，各方法 top-k 與 CRC 的召回。
來源：runs/t1_test（per_case、cand）、runs/t1_export_p2（scores_test_*；只匯出的重推論）、runs/t3_*_test、
data/interim/t3_scores/test（第一階段逐案）、final 設定的 Platt 與訓練 run 的 scores_calib。

用法：python scripts/p2_posthoc.py [--n-boot 10000]
"""
from __future__ import annotations
import argparse, json, random, subprocess, sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from kggse.t1 import platt_q  # noqa: E402
from kggse.t3 import load_jsonl  # noqa: E402

OUT = ROOT / "results" / "p2"
PC = ROOT / "data" / "interim" / "p2" / "posthoc"
V1 = ROOT / "data" / "processed" / "v1"
T1 = ROOT / "runs" / "t1_test"
EXP = ROOT / "runs" / "t1_export_p2"
T3S = ROOT / "data" / "interim" / "t3_scores" / "test"
FINAL = ROOT / "configs" / "final"
SEED = 20261127
HEAD = "> **事後**（74 §2.5）：只用已鎖定、已看過的 test 輸出；不做檢定、不進 Holm。不含案件文字。\n"
T1_METHODS = ["t1_b0", "t1_b1", "t1_b2", "t1_rrf", "t1_b5", "t1_box_phi", "t1_a1_phi", "t1_a15_phi"]
LABEL = {"t1_b0": "B0 頻率", "t1_b1": "B1 BM25", "t1_b2": "B2 句向量", "t1_rrf": "RRF", "t1_b5": "B5 學習融合（無幾何）",
         "t1_box_phi": "**BOX＋φ（本方法）**", "t1_a1_phi": "A1 點向量＋φ", "t1_a15_phi": "A15 盒子無聚合＋φ"}


def f3(x):
    return "—" if x is None else f"{x:.3f}"


def ci(c):
    return "" if not c else f" [{c[0]:.3f}, {c[1]:.3f}]"


def boot_ratio(num, den, n_boot, seed=SEED):
    n = len(num)
    rng = random.Random(seed)
    pt = sum(num) / sum(den) if sum(den) else None
    bs = []
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in range(n)]
        d = sum(den[i] for i in idx)
        if d:
            bs.append(sum(num[i] for i in idx) / d)
    bs.sort()
    return pt, ([bs[int(0.025 * len(bs))], bs[int(0.975 * len(bs)) - 1]] if bs else None)


def boot_mean(xs, n_boot, seed=SEED):
    n = len(xs)
    rng = random.Random(seed)
    bs = sorted(sum(xs[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_boot))
    return sum(xs) / n, [bs[int(0.025 * n_boot)], bs[int(0.975 * n_boot) - 1]]


def strict_precision(rows):
    """嚴格精確率（使用者 12/10）：TP ÷（有效預測條數＋無效引用數）；無效引用（H1、H2、OUT_OF_SCOPE）也算 FP。"""
    tp = sum(len(set(r["pred"]) & set(r["gold"])) for r in rows)
    den = sum(len(r["pred"]) + (r["n_cited"] - r["n_valid"]) for r in rows)
    return tp / den if den else 0.0


def prf(rows):
    tp = sum(len(set(r["pred"]) & set(r["gold"])) for r in rows)
    npred = sum(len(r["pred"]) for r in rows)
    ngold = sum(len(r["gold"]) for r in rows)
    P = tp / npred if npred else 0.0
    R = tp / ngold if ngold else 0.0
    return P, R, (2 * P * R / (P + R) if P + R else 0.0)


# ---------------------------------------------------------------- 表 4F
def t4f(n_boot):
    PC.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "score_t3.py"), "--runs", "t3_b8_test", "t3_b12_test",
                        "--gold-split", "test_t3_150", "--first", "150", "--filter", "universe", "--per-case-dir", str(PC),
                        "--out", str(PC / "summary_universe.json")], capture_output=True, text=True, cwd=ROOT)
    if r.returncode:
        raise SystemExit(r.stderr[-800:])
    summ = json.loads((PC / "summary_universe.json").read_text(encoding="utf-8"))
    rows_out, res = [], {}
    for name, f, label in (("G1", T3S / "t3_g1_test.jsonl", "G1（本方法；參考）"), ("B8", T3S / "t3_b8_test.jsonl", "B8（未過濾）"),
                           ("B8F", PC / "t3_b8_test_F.jsonl", "**B8F**＝B8＋事後過濾"),
                           ("B12", T3S / "t3_b12_test.jsonl", "B12（未過濾）"), ("B12F", PC / "t3_b12_test_F.jsonl", "**B12F**＝B12＋事後過濾")):
        rows = load_jsonl(f)
        P, R, F = prf(rows)
        nig, c = boot_ratio([x["n_not_in_gold"] for x in rows], [x["n_valid"] for x in rows], n_boot)
        cited = sum(x["n_cited"] for x in rows)
        h1, h2 = sum(x["n_h1"] for x in rows), sum(x["n_h2"] for x in rows)
        pre = {"pre_h1": sum(x.get("pre_n_h1", x["n_h1"]) for x in rows), "pre_h2": sum(x.get("pre_n_h2", x["n_h2"]) for x in rows),
               "n_filtered": sum(x.get("n_filtered", 0) for x in rows)}
        res[name] = {"n": len(rows), "P": P, "strict_P": strict_precision(rows), "R": R, "F1": F, "not_in_gold": nig, "not_in_gold_ci": c, "n_cited": cited,
                     "h1": h1, "h2": h2, "n_empty": sum(1 for x in rows if not x["pred"]), **pre}
        rows_out.append(f"| {label} | {len(rows)} | {h1}／{h2} | {pre['pre_h1']}／{pre['pre_h2']} | {pre['n_filtered']} | {f3(P)} | "
                        f"{f3(res[name]['strict_P'])} | {f3(R)} | "
                        f"{f3(F)} | {f3(nig)}{ci(c)} | {res[name]['n_empty']} |")
    md = ["# 表 4F 事後過濾（B8F、B12F；test_t3_150）", "", HEAD,
          "來源：runs/t3_b8_test、runs/t3_b12_test 的輸出字串，以 score_t3.py --filter universe 重算（只保留能解析為事故日有效版本中"
          "存在的條文；H1、H2、OUT_OF_SCOPE 丟掉）；G1、B8、B12 列取自 data/interim/t3_scores/test（第一階段表 4 的逐案檔）。",
          f"不在 gold 引用率的 CI：案件層級 bootstrap {n_boot} 次（seed {SEED}）。", "",
          "| 方法 | n | H1／H2（過濾後） | H1／H2（過濾前） | 被過濾的引用數 | 引用 P | 嚴格 P | 引用 R | 引用 F1 | 不在 gold 引用率 [95% CI] | 空集合案數 |",
          "|---|---|---|---|---|---|---|---|---|---|---|", *rows_out, "",
          "- **嚴格 P**（描述性，不進主要比較、不進 Holm）：TP ÷（有效預測條數＋無效引用數）；無效引用（H1、H2、OUT_OF_SCOPE）也算 FP。"
          "引用 P 只算有效引用；過濾後兩者相同。",
          "- **P／R／F1 與不在 gold 引用率過濾前後完全相同**：第一階段的計分本來就只用 VALID 引用（pred 與不在 gold 的分母都只算 VALID），"
          "所以事後過濾只把 H1、H2（與 OUT_OF_SCOPE）從輸出中移除，不改變引用品質的數字。",
          *[f"- {k[:-1]} 過濾掉 {res[k]['n_filtered']} 筆：過濾前 H1 {res[k]['pre_h1']}、H2 {res[k]['pre_h2']}、OUT_OF_SCOPE "
            f"{res[k]['n_filtered'] - res[k]['pre_h1'] - res[k]['pre_h2']}。" for k in ("B8F", "B12F")],
          "- 因此「零捏造、零版本錯置」本身可以由事後過濾取得；G1 與 B8F 的差別在引用的取捨（P、R），見第二階段的 P2（test_rest_218，事前登記）。"]
    (OUT / "t4f_posthoc_filter.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return res, summ


# ---------------------------------------------------------------- 錯誤分解
def error_decomp():
    rrf = {r["case_id"]: r["ranked"] for r in load_jsonl(T1 / "cand" / "candidates_test.jsonl")}
    crc = {r["case_id"]: {x["id"] for x in r["candidates"]} for r in load_jsonl(T1 / "g1_candidates_test_t3_150.jsonl")}
    res, md_rows = {}, []
    for name, rid in (("G1", "t3_g1_test"), ("B11", "t3_b11_test"), ("B8", "t3_b8_test"), ("B12", "t3_b12_test")):
        rows = load_jsonl(T3S / f"{rid}.jsonl")
        cnt = Counter()
        for r in rows:
            cid, pred = r["case_id"], set(r["pred"])
            top50, top10 = set(rrf[cid][:50]), set(rrf[cid][:10])
            for g in r["gold"]:
                if g in pred:
                    cnt["hit"] += 1
                    cnt["hit_in_crc"] += g in crc[cid]
                    continue
                seg = "s1_not_rrf50" if g not in top50 else ("s2_not_crc" if g not in crc[cid] else "s3_not_selected")
                cnt[seg] += 1
                if name in ("B8", "B12"):
                    cnt[f"{seg}__not_in_cards"] += g not in top10
        n = sum(cnt[k] for k in ("hit", "s1_not_rrf50", "s2_not_crc", "s3_not_selected"))
        res[name] = {"n_gold": n, **cnt}
        pct = lambda k: f"{cnt[k]}（{cnt[k] / n:.1%}）"
        extra = ""
        if name in ("B8", "B12"):
            extra = (f"② 中 {cnt['s2_not_crc__not_in_cards']}、③ 中 {cnt['s3_not_selected__not_in_cards']} 筆不在自己的 RRF 前 10 證據卡；"
                     f"命中中 {cnt['hit'] - cnt['hit_in_crc']} 筆不在 CRC 集合")
        md_rows.append(f"| {name} | {n} | {pct('hit')} | {pct('s1_not_rrf50')} | {pct('s2_not_crc')} | {pct('s3_not_selected')} | {extra} |")
    md = ["# 錯誤分解（test_t3_150；每一條 gold 條次）", "", HEAD,
          "來源：data/interim/t3_scores/test（各方法逐案 pred 與 gold）、runs/t1_test/cand/candidates_test.jsonl（RRF 排序）、"
          "runs/t1_test/g1_candidates_test_t3_150.jsonl（本方法 BOX＋φ 的 CRC 集合）。",
          "分段（互斥）：命中；① 不在 RRF 前 50（任何學習方法都看不到）；② 在前 50 但不在 CRC 集合；③ 在 CRC 集合但沒被選。"
          "B8、B12 的候選是 RRF 前 10，不是 CRC 集合，所以 ②③ 對它們是「相對於本方法 CRC 集合」的位置，另列不在其證據卡中的筆數。", "",
          "| 方法 | gold 條次 | 命中 | ① 不在 RRF 前 50 | ② 前 50 內、不在 CRC | ③ 在 CRC、沒被選 | 備註 |",
          "|---|---|---|---|---|---|---|", *md_rows, "",
          f"- G1 的漏失主要在 ③：{res['G1']['s3_not_selected']}／{res['G1']['n_gold']} 條 gold 在 CRC 集合內卻沒被選"
          f"（① {res['G1']['s1_not_rrf50']}、② {res['G1']['s2_not_crc']}）；這是第二階段 G1v2（min_k＝1、q_end 重新校準）要處理的部分。"]
    (OUT / "error_decomp.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return res


# ---------------------------------------------------------------- 相同涵蓋率
def fnr_size(qs, golds, t):
    sets = [{x for x, v in q.items() if v >= t} for q in qs]
    fnr = [len(g - s) / len(g) for s, g in zip(sets, golds)]
    return fnr, [len(s) for s in sets]


def match_threshold(qs, golds, target=0.10):
    """最大的 t 使 calib 的平均 FNR ≤ target（候選 t＝所有出現過的 q 值）。"""
    vals = sorted({round(v, 9) for q in qs for v in q.values()}, reverse=True)
    lo, hi = 0, len(vals) - 1                     # FNR 隨 t 下降而單調不增 → 二分搜尋第一個 FNR ≤ target 的 t（由大到小）
    best = None
    while lo <= hi:
        mid = (lo + hi) // 2
        fnr, _ = fnr_size(qs, golds, vals[mid])
        if sum(fnr) / len(fnr) <= target:
            best, hi = vals[mid], mid - 1
        else:
            lo = mid + 1
    return best


def method_scores(name, split):
    cfg = yaml.safe_load((FINAL / f"{name}.yaml").read_text(encoding="utf-8"))
    a, b = cfg["platt"]["a"], cfg["platt"]["b"]
    if "score" in cfg:
        key, K = cfg["score"]["field"], cfg["retrieval"]["K"]
        src = (ROOT / "data" / "interim" / "cand" / "candidates_calib.jsonl") if split == "calib" else (T1 / "cand" / "candidates_test.jsonl")
        sc = {r["case_id"]: {d["id"]: d[key] - d["rank_rrf"] * 1e-9 for d in r["detail"][:K]} for r in load_jsonl(src)}
    else:
        src = (ROOT / Path(cfg["checkpoint"]).parent / "scores_calib.jsonl") if split == "calib" else (EXP / f"scores_test_{name}.jsonl")
        sc = {r["case_id"]: r["scores"] for r in load_jsonl(src)}
    return {cid: platt_q(s, a, b) for cid, s in sc.items()}, cfg


def matched_coverage(n_boot):
    res, md_rows = {}, []
    cal = load_jsonl(V1 / "calib.jsonl")
    test = load_jsonl(V1 / "test.jsonl")
    for name in ("t1_box_phi", "t1_a1_phi", "t1_rrf"):
        qc, cfg = method_scores(name, "calib")
        qt, _ = method_scores(name, "test")
        qs_c, g_c = [qc[c["case_id"]] for c in cal], [set(c["gold_specific"]) for c in cal]
        qs_t, g_t = [qt[c["case_id"]] for c in test], [set(c["gold_specific"]) for c in test]
        t = match_threshold(qs_c, g_c)
        fc, sc_ = fnr_size(qs_c, g_c, t)
        ft, st = fnr_size(qs_t, g_t, t)
        crc_t = 1 - cfg["crc"]["lambda_hat"]
        fct, sct = fnr_size(qs_t, g_t, crc_t)
        s_mean, s_ci = boot_mean(st, n_boot)
        f_mean, f_ci = boot_mean(ft, n_boot)
        res[name] = {"t_match": t, "calib_fnr": sum(fc) / len(fc), "calib_size": sum(sc_) / len(sc_), "test_fnr": f_mean,
                     "test_fnr_ci": f_ci, "test_size": s_mean, "test_size_ci": s_ci, "crc_threshold": crc_t,
                     "crc_test_size": sum(sct) / len(sct), "crc_test_fnr": sum(fct) / len(fct)}
        r = res[name]
        md_rows.append(f"| {LABEL[name]} | {r['t_match']:.4f} | {r['calib_fnr']:.3f} | {r['calib_size']:.2f} | {r['test_fnr']:.3f}{ci(r['test_fnr_ci'])} | "
                       f"{r['test_size']:.2f}{ci(r['test_size_ci'])} | {r['crc_test_size']:.2f}（FNR {r['crc_test_fnr']:.3f}） |")
    md = ["# 相同涵蓋率的集合大小（calib 上調門檻使實際 FNR＝0.10）", "", HEAD,
          "來源：calib＝各方法 final 設定的 Platt q（BOX＋φ、A1＋φ：訓練 run 的 scores_calib.jsonl；RRF：data/interim/cand/candidates_calib.jsonl）；"
          "test＝runs/t1_export_p2/scores_test_*.jsonl（BOX＋φ、A1＋φ；與 t1_test 逐案相同的確定性重推論）、runs/t1_test/cand（RRF）。",
          "門檻：calib 上「案件平均 FNR ≤ 0.10」的最大 q 門檻（樣本內，沒有 conformal 校正）；同一門檻用在 test（事後）。"
          f"test 欄的 CI：案件 bootstrap {n_boot} 次。最後一欄是第一階段的 CRC 門檻（1−λ̂）在 test 上的結果，供對照。", "",
          "| 方法 | 門檻 q | calib FNR | calib 平均集合大小 | test FNR [95% CI] | test 平均集合大小 [95% CI] | CRC 門檻的 test 集合大小 |",
          "|---|---|---|---|---|---|---|", *md_rows, "",
          "- calib 欄是樣本內調出的（FNR 依構造約 0.10）；test 欄才是相同門檻在新資料上的表現。calib 全部是職安署 2017 年案件，"
          "test 有三分之一是臺中市 2019 年以後的案件，所以 test FNR 可能高於 0.10（同第一階段 CRC 的觀察）。"]
    (OUT / "matched_coverage.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return res


# ---------------------------------------------------------------- 長尾、版本轉換
def concept_tools():
    from build_candidates_universe import load_universe
    from kggse.retrieval import concept_freq
    concepts = load_universe().idx.concepts

    def concept_of(a):
        vid, k = a.rsplit("/", 1)
        return concepts.get(vid, {}).get(k)
    train = load_jsonl(V1 / "train.jsonl")
    return concept_of, concept_freq(train), train


def group_of(f):
    return "0" if f == 0 else ("1–2" if f <= 2 else ("3–10" if f <= 10 else ">10"))


GROUPS = ["0", "1–2", "3–10", ">10"]


def tail_and_shift():
    concept_of, freq, train = concept_tools()
    test = load_jsonl(V1 / "test.jsonl")
    gold = {c["case_id"]: set(c["gold_specific"]) for c in test}
    train_ids = {a for c in train for a in c["gold_specific"]}
    train_concepts = {concept_of(a) for a in train_ids}
    preds = {m: {k: {r["case_id"]: set(r["pred"]) for r in load_jsonl(T1 / f"per_case_{m}_{k}.jsonl")} for k in ("topk", "crc")}
             for m in T1_METHODS}
    # 長尾
    tail = {m: {g: [0, 0] for g in GROUPS} for m in T1_METHODS}
    ng = Counter()
    for cid, gs in gold.items():
        for a in gs:
            g = group_of(freq.get(concept_of(a), 0))
            ng[g] += 1
            for m in T1_METHODS:
                tail[m][g][1] += 1
                tail[m][g][0] += a in preds[m]["topk"][cid]
    tj = {"groups": GROUPS, "n_gold": {g: ng[g] for g in GROUPS},
          "recall_topk": {m: {g: (v[0] / v[1] if v[1] else None) for g, v in tail[m].items()} for m in T1_METHODS}}
    (OUT / "tail_recall.json").write_text(json.dumps(tj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    md = ["# 長尾頻率 vs 召回（test，top-k 集合；gold 條次）", "", HEAD,
          "來源：runs/t1_test/per_case_<方法>_topk.jsonl（第一階段鎖定的 top-k 集合）、v1 test 的 gold、train 的概念頻率（concept_freq，只用 train）。",
          "分組：gold 條文所屬概念在 train gold 中出現的案次（0、1–2、3–10、>10）。召回＝該組 gold 條次中被 top-k 集合命中的比例。"
          "圖：results/p2/fig_tail_recall.svg（scripts/plot_tail_recall.py）。", "",
          "| 方法 | " + " | ".join(f"{g}（n={ng[g]}）" for g in GROUPS) + " |", "|---|" + "---|" * len(GROUPS)]
    md += [f"| {LABEL[m]} | " + " | ".join(f3(tj['recall_topk'][m][g]) for g in GROUPS) + " |" for m in T1_METHODS]
    (OUT / "tail_recall.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    # 版本轉換
    shift = [(cid, a) for cid, gs in gold.items() for a in sorted(gs) if a not in train_ids and concept_of(a) in train_concepts]
    same = [(cid, a) for cid, gs in gold.items() for a in sorted(gs) if a in train_ids]
    rows, sj = [], {"n_shift": len(shift), "n_same_id": len(same), "recall": {}}
    for m in T1_METHODS:
        r = {k: sum(a in preds[m][k][cid] for cid, a in shift) / len(shift) for k in ("topk", "crc")}
        r0 = {k: sum(a in preds[m][k][cid] for cid, a in same) / len(same) for k in ("topk", "crc")}
        sj["recall"][m] = {"shift": r, "same_id": r0}
        rows.append(f"| {LABEL[m]} | {f3(r['topk'])} | {f3(r0['topk'])} | {f3(r['crc'])} | {f3(r0['crc'])} |")
    md = ["# 版本轉換條次的召回（test）", "", HEAD,
          "來源：runs/t1_test/per_case_<方法>_{topk,crc}.jsonl、v1 test／train 的 gold、kg-v1 的概念對應（SAME_CONCEPT）。",
          f"版本轉換條次：test gold 中「版本 ID 沒有出現在 train gold、但概念在 train gold 出現過」者，共 {len(shift)} 條次"
          f"（資料卡記載 279）；對照組：版本 ID 本身在 train gold 出現過的 {len(same)} 條次。", "",
          "| 方法 | top-k 召回（版本轉換） | top-k 召回（同版本 ID） | CRC 召回（版本轉換） | CRC 召回（同版本 ID） |", "|---|---|---|---|---|", *rows]
    (OUT / "version_shift_recall.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return tj, sj


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-boot", type=int, default=10000)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    r4f, _ = t4f(a.n_boot)
    ed = error_decomp()
    mc = matched_coverage(a.n_boot)
    tj, sj = tail_and_shift()
    summary = {"what": "74 §2.5 零成本事後結果（事後；不做檢定）", "t4f": r4f, "error_decomp": ed, "matched_coverage": mc,
               "tail_recall": tj, "version_shift": sj}
    (OUT / "posthoc_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"t4f": {k: {kk: (round(vv, 3) if isinstance(vv, float) else vv) for kk, vv in v.items() if kk in
                                  ("P", "R", "F1", "not_in_gold", "n_filtered", "pre_h1", "pre_h2")} for k, v in r4f.items()},
                      "error_decomp": ed, "matched": {k: {kk: (round(vv, 3) if isinstance(vv, float) else vv) for kk, vv in v.items()
                                                           if not kk.endswith("_ci")} for k, v in mc.items()},
                      "version_shift_n": sj["n_shift"]}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""第二階段 T1：分布轉移下的加權 CRC（75 §2.3 P1；71 §4；W-12）→ 表 10c。

做法：機率分類器（邏輯迴歸）分辨「校準集 vs 目標集」，特徵只用輸入：X_main 句向量的 PCA 32 維＋來源＋災害類型（one-hot）。
權重 ŵ(x)＝p̂/(1−p̂)·(n_校準/n_目標)，p̂ 用 5 折交叉擬合（每個點的權重來自沒看過它的分類器）。
對每個目標點求加權 CRC 的 λ（kggse.conformal.crc_lambda_weighted；α＝0.1），和未加權 CRC 並列：實際 FNR、平均集合大小。
Platt 只在校準集擬合（與第一階段相同）。

① 模擬（F2，不碰 test）：F2 的評估部分＝calib（全部職安署 2017 年；**沒有臺中市案件**）。
   轉移子群＝2017 下半年（event_date ≥ 2017-07-01）；校準＝其餘（上半年）。模型＝F2 的 BOX＋φ d64、A1＋φ d256，各 3 個種子。
② **事後**（test）：校準＝calib、目標＝test 368 案。只讀 test 的特徵（句向量 runs/t1_test/emb、來源、災害類型）與 T1 已鎖定的輸出
   （runs/t1_export_p2/scores_test_t1_{box,a1}_phi.jsonl，與 t1_test 逐案相同的確定性重推論；Platt 取 configs/final 鎖定值的同一擬合）；
   test 的標籤只用來報 FNR。分 stratum（來源 × 時期）報告。未加權的 λ̂ 必須等於鎖定值（斷言）。

輸出：results/p2/rolling/weighted_crc.json（只有統計）。
用法：python scripts/t1_weighted_crc.py
"""
from __future__ import annotations
import json, sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from kggse.conformal import crc_lambda, crc_lambda_weighted, fnr  # noqa: E402
from kggse.t1 import platt_fit, platt_q  # noqa: E402

V1 = ROOT / "data" / "processed" / "v1"
ROLL = ROOT / "data" / "interim" / "rolling"
RES = ROOT / "results" / "p2" / "rolling"
ALPHA = 0.1
SEEDS = (20261127, 1, 2)
SHIFT_FROM = "2017-07-01"


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def features(emb: np.ndarray, cases: list[dict], n_pca: int = 32, codes: list | None = None) -> np.ndarray:
    from sklearn.decomposition import PCA
    from sklearn.preprocessing import StandardScaler
    Z = PCA(n_components=min(n_pca, emb.shape[0] - 1, emb.shape[1]), random_state=0).fit_transform(emb)
    srcs = sorted({c["source"] for c in cases})
    codes = codes or sorted({str(c.get("accident_code")) for c in cases})
    oh = np.array([[c["source"] == s for s in srcs] + [str(c.get("accident_code")) == k for k in codes] for c in cases], float)
    return np.hstack([StandardScaler().fit_transform(Z), oh])


CS = np.logspace(-4, 1, 11)


def shift_weights(X: np.ndarray, is_target: np.ndarray, seed: int = 20261127, reg: str = "fixed") -> tuple[np.ndarray, float]:
    """交叉擬合的 p̂(目標|x) → ŵ＝p̂/(1−p̂)·(n_校準/n_目標)；回傳 (每個點的 ŵ, 交叉擬合 AUC)。
    reg＝fixed：事前規格（C＝1）；reg＝cv：每個外層折內以 5 折交叉驗證的 log-loss 選 C（CS 網格；只用特徵與「校準／目標」標記，
    不用任何條文標籤）。cv 版是看到 fixed 版在 F2 模擬中權重退化（有效樣本數≈1）後加的，兩者並列報告。"""
    from sklearn.linear_model import LogisticRegression, LogisticRegressionCV
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import StratifiedKFold
    p = np.zeros(len(X))
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=seed).split(X, is_target):
        if reg == "cv":
            clf = LogisticRegressionCV(Cs=CS, cv=5, scoring="neg_log_loss", max_iter=5000).fit(X[tr], is_target[tr])
        else:
            clf = LogisticRegression(C=1.0, max_iter=5000).fit(X[tr], is_target[tr])
        p[te] = clf.predict_proba(X[te])[:, 1]
    p = np.clip(p, 1e-4, 1 - 1e-4)
    n_c, n_t = (~is_target).sum(), is_target.sum()
    return p / (1 - p) * (n_c / n_t), float(roc_auc_score(is_target, p))


def compare(cal_scores, cal_gold, tgt_scores, tgt_gold, w_cal, w_tgt, strata=None, platt=None) -> dict:
    """未加權 vs 加權 CRC：目標集的實際 FNR、平均集合大小（全部與各 stratum）。"""
    if platt is None:
        xs, ys = [], []
        for s, g in zip(cal_scores, cal_gold):
            for k, v in s.items():
                xs.append(v); ys.append(int(k in g))
        platt = platt_fit(xs, ys)
    a, b = platt
    cq = [platt_q(s, a, b) for s in cal_scores]
    tq = [platt_q(s, a, b) for s in tgt_scores]
    lam, ok = crc_lambda(cq, cal_gold, ALPHA)
    lw, okw = crc_lambda_weighted(cq, cal_gold, w_cal, w_tgt, ALPHA)
    un = [{k for k, v in q.items() if v >= 1 - lam} for q in tq]
    we = [{k for k, v in q.items() if v >= 1 - l} for q, l in zip(tq, lw)]

    def stats(sets, idx):
        return {"n": len(idx), "fnr": float(np.mean([fnr(sets[i], tgt_gold[i]) for i in idx])),
                "avg_size": float(np.mean([len(sets[i]) for i in idx]))}
    allidx = list(range(len(tgt_scores)))
    out = {"platt": list(platt), "lambda_unweighted": lam, "feasible_unweighted": bool(ok),
           "lambda_weighted": {"mean": float(np.mean(lw)), "min": float(np.min(lw)), "max": float(np.max(lw))},
           "feasible_weighted_frac": float(np.mean(okw)),
           "ess_cal": float(w_cal.sum() ** 2 / (w_cal ** 2).sum()), "n_cal": len(cal_scores),
           "unweighted": {"all": stats(un, allidx)}, "weighted": {"all": stats(we, allidx)}}
    if strata:
        by = defaultdict(list)
        for i, s in enumerate(strata):
            by[s].append(i)
        for s, idx in sorted(by.items()):
            out["unweighted"][s] = stats(un, idx)
            out["weighted"][s] = stats(we, idx)
    return out


def simulate_f2(reg: str = "fixed") -> dict:
    from kggse.stages.common import runs_root
    cal = load_jsonl(ROLL / "F2" / "eval.jsonl")
    ids = json.loads((ROLL / "F2" / "emb" / "cases_F2_eval_ids.json").read_text(encoding="utf-8"))
    E = np.load(ROLL / "F2" / "emb" / "cases_F2_eval.npy")
    pos = {c: i for i, c in enumerate(ids)}
    emb = np.stack([E[pos[c["case_id"]]] for c in cal])
    is_t = np.array([c["event_date"] >= SHIFT_FROM or c["source"] == "taichung" for c in cal])
    X = features(emb, cal)
    w, auc = shift_weights(X, is_t, reg=reg)
    out = {"reg": reg, "what": "F2 模擬：calib 內，2017 下半年（＋臺中市，但 calib 沒有）為轉移子群；校準＝其餘",
           "n_cal": int((~is_t).sum()), "n_target": int(is_t.sum()), "n_taichung_in_calib": sum(c["source"] == "taichung" for c in cal),
           "classifier_auc_crossfit": auc, "models": {}}
    ci = [i for i in range(len(cal)) if not is_t[i]]
    ti = [i for i in range(len(cal)) if is_t[i]]
    for setting in ("box_d64", "point_d256"):
        res = {}
        for seed in SEEDS:
            f = runs_root() / f"t1r_F2_{setting}_s{seed}" / "scores_F2_eval.jsonl"
            if not f.exists():
                continue
            sc = {r["case_id"]: r["scores"] for r in load_jsonl(f)}
            S = [sc[c["case_id"]] for c in cal]
            G = [set(c["gold_specific"]) for c in cal]
            res[str(seed)] = compare([S[i] for i in ci], [G[i] for i in ci], [S[i] for i in ti], [G[i] for i in ti],
                                     w[ci], w[ti])
        out["models"][setting] = res
    return out


def posthoc_test(reg: str = "fixed") -> dict:
    """事後：校準＝calib、目標＝test。只讀 test 特徵與 T1 已鎖定的輸出；標籤只用來報 FNR。"""
    import yaml
    cal = load_jsonl(V1 / "calib.jsonl")
    tst = load_jsonl(V1 / "test.jsonl")
    def emb_of(npy, ids_json, cases):
        M = np.load(npy); pos = {c: i for i, c in enumerate(json.loads(Path(ids_json).read_text(encoding="utf-8")))}
        return np.stack([M[pos[c["case_id"]]] for c in cases])
    emb = np.vstack([emb_of(ROOT / "data/interim/emb/cases_calib.npy", ROOT / "data/interim/emb/cases_calib_ids.json", cal),
                     emb_of(ROOT / "runs/t1_test/emb/cases_test.npy", ROOT / "runs/t1_test/emb/cases_test_ids.json", tst)])
    allc = cal + tst
    is_t = np.array([False] * len(cal) + [True] * len(tst))
    X = features(emb, allc)
    w, auc = shift_weights(X, is_t, reg=reg)
    out = {"reg": reg, "what": "事後：校準＝calib（125）、目標＝test（368）；test 標籤只用來報 FNR", "posthoc": True,
           "n_cal": len(cal), "n_target": len(tst), "classifier_auc_crossfit": auc, "models": {}}
    strata = [f"{c['source']}×{c['period']}" for c in tst]
    for name, val_run, final in (("BOX＋φ", "t1_box2_phi_a_b_c_val", "t1_box_phi"), ("A1＋φ", "t1_a1_2_phi_neg_val", "t1_a1_phi")):
        fc = yaml.safe_load((ROOT / "configs" / "final" / f"{final}.yaml").read_text(encoding="utf-8"))
        sc = {r["case_id"]: r["scores"] for r in load_jsonl(ROOT / "runs" / val_run / "scores_calib.jsonl")}
        st = {r["case_id"]: r["scores"] for r in load_jsonl(ROOT / "runs" / "t1_export_p2" / f"scores_test_{final}.jsonl")}
        r = compare([sc[c["case_id"]] for c in cal], [set(c["gold_specific"]) for c in cal],
                    [st[c["case_id"]] for c in tst], [set(c["gold_specific"]) for c in tst],
                    w[:len(cal)], w[len(cal):], strata=strata, platt=(fc["platt"]["a"], fc["platt"]["b"]))
        if abs(r["lambda_unweighted"] - fc["crc"]["lambda_hat"]) > 1e-9:
            raise SystemExit(f"{name}：未加權 λ̂ {r['lambda_unweighted']} ≠ 鎖定值 {fc['crc']['lambda_hat']}")
        r["locked_lambda_reproduced"] = True
        out["models"][name] = r
    return out


def main() -> int:
    out = {"alpha": ALPHA, "features": "X_main 句向量 PCA 32 維（標準化）＋來源＋災害類型 one-hot；5 折交叉擬合",
           "classifier": {"fixed": "邏輯迴歸 C＝1（事前規格）", "cv": "邏輯迴歸，C 以內層 5 折交叉驗證 log-loss 選（看過 fixed 的權重退化後加；並列）"},
           "F2_simulation": simulate_f2("fixed"), "test_posthoc": posthoc_test("fixed"),
           "F2_simulation_cv": simulate_f2("cv"), "test_posthoc_cv": posthoc_test("cv")}
    RES.mkdir(parents=True, exist_ok=True)
    (RES / "weighted_crc.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for key in ("F2_simulation", "F2_simulation_cv"):
        for m, res in out[key]["models"].items():
            print(key, m, {s: (round(r["unweighted"]["all"]["fnr"], 3), round(r["weighted"]["all"]["fnr"], 3), round(r["ess_cal"], 1))
                           for s, r in res.items()})
    sim, ph = out["F2_simulation_cv"], out["test_posthoc_cv"]
    print(json.dumps({"sim_auc": sim["classifier_auc_crossfit"], "test_auc": ph["classifier_auc_crossfit"]}, ensure_ascii=False))
    for m, r in ph["models"].items():
        print(m, {k: (r["unweighted"][k]["fnr"], r["weighted"][k]["fnr"], r["unweighted"][k]["avg_size"], r["weighted"][k]["avg_size"])
                  for k in r["unweighted"]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

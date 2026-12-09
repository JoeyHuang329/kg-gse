"""T1 時間滾動驗證的準備（74 §2.9；71 §1；W-10）：產生 fold F1、F2 的切分、案件句向量子集、候選（含 φ），**不訓練、不碰 test**。

| fold | 訓練 | 調參（early stop） | 評估 |
|---|---|---|---|
| F1 | 2014 下半年–2015（扣掉調參部分） | 2015 年依 dup_group 抽 20%（seed 20261127） | 2016（原屬 train） |
| F2 | train（2014 下半年–2016） | val_tune | calib |

- 候選與 φ 用 retrieve.Scorer，B0 頻率與代碼共現**只用該 fold 的訓練部分**統計；訓練部分自己用 5 折交叉（CC-25 的做法）。
  BM25 與句向量不依賴 train。句向量直接取既有的 cases_{train,val_tune,calib}.npy 的列（不計算新的句向量）。
- F2 的三個部分在定義上就是原本的 train／val_tune／calib：重算後**斷言與 data/interim/cand 的候選檔逐位元相同**
  （驗證 Scorer 的 train_cases／cv 參數沒有改變原本的行為）。
- 輸出：data/interim/rolling/<fold>/{splits.json, <part>.jsonl, emb/, cand/candidates_<part>.jsonl, phi/phi_<part>.jsonl}
  （含案件文字，只在 data/ 下）；results/p2/rolling/folds_summary.json（案數、來源、R@50；只有統計）。
  phi_<part>.jsonl：每案 RRF 前 50 ∪ gold 的 φ（訓練時的負例池仍由 train_t1.Data 以同一個 Scorer 重算）。
訓練本身留到階段 2（75 §2.3）。

用法：python scripts/rolling_folds.py [--folds F1 F2]
"""
from __future__ import annotations
import argparse, json, math, random, sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

V1 = ROOT / "data" / "processed" / "v1"
EMB = ROOT / "data" / "interim" / "emb"
CAND = ROOT / "data" / "interim" / "cand"
OUT = ROOT / "data" / "interim" / "rolling"
RES = ROOT / "results" / "p2" / "rolling"
SEED = 20261127
TUNE_FRAC = 0.2
TOP = 100
K = 50


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def year(c: dict) -> int:
    return int(c["event_date"][:4])


def f1_parts(train: list[dict], seed: int = SEED, frac: float = TUNE_FRAC) -> dict[str, list[dict]]:
    """F1：訓練＝2015 年以前（含 2014 下半年）扣掉調參；調參＝2015 年依 dup_group 抽 frac；評估＝2016。"""
    y15 = [c for c in train if year(c) == 2015]
    groups = sorted({c.get("dup_group") or c["case_id"] for c in y15})
    random.Random(seed).shuffle(groups)
    tune_g = set(groups[:math.ceil(frac * len(groups))])
    tune = [c for c in y15 if (c.get("dup_group") or c["case_id"]) in tune_g]
    tr = [c for c in train if year(c) <= 2015 and (c.get("dup_group") or c["case_id"]) not in tune_g]
    ev = [c for c in train if year(c) == 2016]
    return {"train": tr, "tune": tune, "eval": ev}


def emb_subset(cases: list[dict], out_dir: Path, name: str) -> None:
    """既有句向量（train、val_tune、calib）中取出這些案件的列 → cases_<name>.npy／_ids.json。"""
    rows, ids = [], []
    pools = {}
    for sp in ("train", "val_tune", "calib"):
        pids = json.loads((EMB / f"cases_{sp}_ids.json").read_text(encoding="utf-8"))
        pools[sp] = (np.load(EMB / f"cases_{sp}.npy"), {c: i for i, c in enumerate(pids)})
    for c in cases:
        hit = [(M, idx[c["case_id"]]) for M, idx in pools.values() if c["case_id"] in idx]
        if not hit:
            raise SystemExit(f"{c['case_id']} 沒有句向量")
        rows.append(hit[0][0][hit[0][1]])
        ids.append(c["case_id"])
    out_dir.mkdir(parents=True, exist_ok=True)
    np.save(out_dir / f"cases_{name}.npy", np.stack(rows))
    (out_dir / f"cases_{name}_ids.json").write_text(json.dumps(ids, ensure_ascii=False), encoding="utf-8")


def candidates(split_name: str, cases: list[dict], train_cases: list[dict], cv: bool, emb_dir: Path):
    """與 retrieve.py main 同一格式的候選列＋φ（RRF 前 50 ∪ gold）＋R@50。"""
    from retrieve import Scorer, phi_features
    sc_ = Scorer(split_name, cases=cases, emb_dir=emb_dir, train_cases=train_cases, cv=cv)
    rows, phis, rec = [], [], []
    for c in cases:
        U, sc, rk, fr, order = sc_.score_case(c)
        si = {m: dict(zip(U, sc[m])) for m in sc_.methods}
        top = order[:TOP]
        rows.append({"case_id": c["case_id"], "combo_id": sc_.u.combo_id(c["event_date"]), "n_universe": len(U),
                     "methods": sc_.fused, "ranked": top,
                     "detail": [{"id": a, "rrf": round(fr[a], 6), "rank_rrf": rk["RRF"][a],
                                 **{f"{m}_score": round(float(si[m][a]), 6) for m in sc_.methods},
                                 **{f"{m}_rank": rk[m][a] for m in sc_.methods}} for a in top]})
        f = phi_features(U, sc, rk)
        need = set(order[:K]) | set(c["gold_specific"])
        phis.append({"case_id": c["case_id"], "phi": {a: [round(v, 6) for v in f[a]] for a in sorted(need) if a in f}})
        g = set(c["gold_specific"])
        rec.append(len(g & set(order[:K])) / len(g) if g else 0.0)
    return rows, phis, sum(rec) / len(rec)


def build_fold(name: str, parts: dict[str, list[dict]], check_against: dict[str, str] | None = None) -> dict:
    d = OUT / name
    (d / "cand").mkdir(parents=True, exist_ok=True)
    (d / "phi").mkdir(parents=True, exist_ok=True)
    splits = {p: [c["case_id"] for c in cs] for p, cs in parts.items()}
    allids = [i for v in splits.values() for i in v]
    if len(allids) != len(set(allids)):
        raise SystemExit(f"{name}：部分之間有重疊")
    groups = {p: {c.get("dup_group") or c["case_id"] for c in cs} for p, cs in parts.items()}
    if groups["train"] & (groups["tune"] | groups["eval"]) or groups["tune"] & groups["eval"]:
        raise SystemExit(f"{name}：dup_group 跨部分")
    (d / "splits.json").write_text(json.dumps({"fold": name, "seed": SEED, "splits": splits}, ensure_ascii=False, indent=1),
                                   encoding="utf-8")
    summ = {"fold": name, "parts": {}}
    for p, cs in parts.items():
        (d / f"{p}.jsonl").write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cs), encoding="utf-8")
        sname = f"{name}_{p}"
        emb_subset(cs, d / "emb", sname)
        rows, phis, r50 = candidates(sname, cs, parts["train"], cv=(p == "train"), emb_dir=d / "emb")
        txt = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
        (d / "cand" / f"candidates_{sname}.jsonl").write_text(txt, encoding="utf-8")
        (d / "phi" / f"phi_{sname}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in phis), encoding="utf-8")
        same = None
        if check_against and p in check_against:
            same = txt == (CAND / f"candidates_{check_against[p]}.jsonl").read_text(encoding="utf-8")
            if not same:
                raise SystemExit(f"{name}/{p}：與 data/interim/cand/candidates_{check_against[p]}.jsonl 不同（Scorer 的覆寫改變了行為）")
        summ["parts"][p] = {"n": len(cs), "years": dict(sorted(Counter(year(c) for c in cs).items())),
                            "sources": dict(Counter(c["source"] for c in cs)), "rrf_recall_at_50": round(r50, 4),
                            "identical_to_v1_candidates": same}
        print(name, p, summ["parts"][p])
    return summ


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--folds", nargs="+", default=["F1", "F2"], choices=["F1", "F2"])
    a = ap.parse_args()
    train = load_jsonl(V1 / "train.jsonl")
    out = {"what": "T1 滾動驗證的 fold 定義與候選（74 §2.9；71 §1）；不含 test", "seed": SEED, "tune_frac_F1": TUNE_FRAC, "folds": {}}
    if "F1" in a.folds:
        out["folds"]["F1"] = build_fold("F1", f1_parts(train))
    if "F2" in a.folds:
        parts = {"train": train, "tune": load_jsonl(V1 / "val_tune.jsonl"), "eval": load_jsonl(V1 / "calib.jsonl")}
        out["folds"]["F2"] = build_fold("F2", parts, check_against={"train": "train", "tune": "val_tune", "eval": "calib"})
    RES.mkdir(parents=True, exist_ok=True)
    f = RES / "folds_summary.json"
    old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"folds": {}}
    old["folds"].update(out["folds"])
    out["folds"] = old["folds"]
    f.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

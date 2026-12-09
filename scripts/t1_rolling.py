"""第二階段 T1 穩健性：滾動驗證上的訓練與評估（75 §2.3；71 §1、§2、§7；W-10、W-15）。**不碰 test**。

fold（rolling_folds.py 已產生 data/interim/rolling/<F>/）：
| fold | 訓練 | 調參（early stop、選 k、CRC 校準） | 評估 |
| F1 | 2014H2–2015（扣調參） | 2015 年依 dup_group 抽 20% | 2016 |
| F2 | train | val_tune | calib |

實驗：
- p0（表 10a，公平的盒子 vs 點）：BOX＋φ d=64／128 vs A1＋φ d=128／256；F1、F2；種子 20261127、1、2。
  φ、聚合、負例、損失權重都沿用第一階段各自的最佳訓練設定（box2_phi_a_b_c、a1_2_phi_neg），只改 d 與種子。
- p1（表 10b，種子變異）：F2 上 BOX＋φ（d64）、A1＋φ（d256）、A15＋φ、B5 各 3 個種子（BOX、A1 與 p0 共用 run）。
指標（每個 run）：調參部分選 k（ex-F1，k∈1..10）→ 評估部分的 top-k ex-F1、tail-F1；
CRC：Platt 與 λ̂ 都在調參部分求（α＝0.1，不可行改 0.2；C7），套用到評估部分 → 平均集合大小與實際 FNR。
tail：評估部分的 gold 條文中，fold 訓練部分 concept 頻率的後 50%（metrics.tail_labels）。
baselines（B0、B1、B2、RRF）：同一組 RRF 前 50 候選、各自原始分數（不需訓練）。

run 目錄：runs/t1r_<F>_<設定>_s<種子>/（可續跑；已完成跳過）。逐案結果 data/interim/rolling/per_case/<run>.jsonl；
統計 results/p2/rolling/<exp>.json（只有統計，V-14）。
重現檢查：F2 的訓練／調參／評估＝原本的 train／val_tune／calib，BOX d64 與 A1 d256 在種子 20261127 下應重現第一階段
t1_box2_phi_a_b_c_val、t1_a1_2_phi_neg_val 的逐 epoch val ex-F1（--check-repro 會比對並寫進結果）。

用法：python scripts/t1_rolling.py --exp p0 [--folds F1 F2] [--seeds 20261127 1 2]
      python scripts/t1_rolling.py --exp p1
      python scripts/t1_rolling.py --summarize p0 p1
"""
from __future__ import annotations
import argparse, copy, json, math, random, sys, time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from kggse.metrics import tail_labels  # noqa: E402
from kggse.retrieval import concept_freq  # noqa: E402
from kggse.t1 import choose_k, crc_sets, set_metrics, topk_set  # noqa: E402

ROLL = ROOT / "data" / "interim" / "rolling"
RES = ROOT / "results" / "p2" / "rolling"
SEEDS = (20261127, 1, 2)
FOLDS = ("F1", "F2")
BASE_CFG = {"box": "configs/t1/box2_phi_a_b_c.yaml", "point": "configs/t1/a1_2_phi_neg.yaml",
            "a15": "configs/t1/a15_2_phi_a_c.yaml", "b5": "configs/t1/b5_linear.yaml"}
# 設定名 → (基礎設定, d)；d＝None 表示沿用基礎設定
SETTINGS = {"box_d64": ("box", 64), "box_d128": ("box", 128), "point_d128": ("point", 128), "point_d256": ("point", 256),
            "a15": ("a15", None), "b5": ("b5", None)}
EXPS = {"p0": {"settings": ["box_d64", "box_d128", "point_d128", "point_d256"], "folds": FOLDS},
        "p1": {"settings": ["box_d64", "point_d256", "a15", "b5"], "folds": ("F2",)}}
REPRO = {"box_d64": "t1_box2_phi_a_b_c_val", "point_d256": "t1_a1_2_phi_neg_val"}
BASELINES = {"B0": "B0_score", "B1": "B1_score", "B2": "B2_score", "RRF": "rrf"}
K = 50
PREFIX = "t1r"            # run_id 前綴；X_hard（t1_p2_extra.py）改成 "t1rx"、ROLL 改成 data/interim/rolling_xhard


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def run_id(fold: str, setting: str, seed: int) -> str:
    return f"{PREFIX}_{fold}_{setting}_s{seed}"


def fold_parts(fold: str) -> dict[str, list[dict]]:
    return {p: load_jsonl(ROLL / fold / f"{p}.jsonl") for p in ("train", "tune", "eval")}


def split_names(fold: str) -> tuple[str, str, str]:
    return (f"{fold}_train", f"{fold}_tune", f"{fold}_eval")


def make_cfg(setting: str, fold: str, seed: int) -> dict:
    from train_t1 import load_config
    base, d = SETTINGS[setting]
    cfg = load_config(str(ROOT / BASE_CFG[base]))
    cfg = copy.deepcopy(cfg)
    if d is not None:
        cfg["model"]["d"] = d
    cfg["seed"] = seed
    cfg["run_id"] = run_id(fold, setting, seed)
    cfg["split"] = f"{fold}_tune"
    cfg["rolling"] = {"fold": fold, "setting": setting, "base_config": BASE_CFG[base], "base_sha256": cfg["_sha256"]}
    return cfg


_DATA: dict = {}


def fold_data(fold: str, depth: int, phi: bool, K_: int = K):
    """同一個 fold／depth／phi 的 Data 在同一個程序中只建一次（φ 重算約 1 分鐘）。"""
    from train_t1 import Data
    key = (fold, depth, phi, K_)
    if key not in _DATA:
        parts = fold_parts(fold)
        tr, tu, ev = split_names(fold)
        files = {tr: ROLL / fold / "train.jsonl", tu: ROLL / fold / "tune.jsonl", ev: ROLL / fold / "eval.jsonl"}
        skw = {tr: {"train_cases": parts["train"], "cv": True}, tu: {"train_cases": parts["train"], "cv": False},
               ev: {"train_cases": parts["train"], "cv": False}}
        _DATA[key] = Data(depth, K=K_, phi=phi, splits=(tr, tu, ev), cand_dir=ROLL / fold / "cand",
                          emb_dir=ROLL / fold / "emb", case_files=files, scorer_kw=skw)
    return _DATA[key]


def train(setting: str, fold: str, seed: int, device: str, model_hook=None, tag: str | None = None,
          cfg_patch=None) -> Path:
    import torch
    from kggse.stages.common import close_run, open_run, runs_root
    from train_t1 import fit
    cfg = make_cfg(setting, fold, seed)
    if tag:
        cfg["run_id"] = run_id(fold, tag, seed)
        cfg["rolling"]["setting"] = tag
    if cfg_patch:
        cfg_patch(cfg)
    run = runs_root() / cfg["run_id"]
    if (run / "meta.json").exists() and json.loads((run / "meta.json").read_text(encoding="utf-8")).get("status") == "done":
        print(f"{cfg['run_id']} 已完成，跳過", flush=True)
        return run
    run = open_run(cfg, f"{fold}_tune", n_cases=None)
    use_phi = bool(cfg["model"].get("phi", False)) or cfg["model"]["type"] == "linear"
    data = fold_data(fold, cfg["model"].get("depth", 1), use_phi, cfg["retrieval"]["K"])
    torch.manual_seed(seed); random.seed(seed); np.random.seed(seed)
    t0 = time.time()
    try:
        fit(cfg, data, run, device, t0, split_names=split_names(fold), model_hook=model_hook)
    except BaseException:
        close_run(run, "crashed")
        raise
    return run


def fold_tail(fold: str) -> tuple[set, dict]:
    from build_candidates_universe import load_universe
    concepts = load_universe().idx.concepts

    def concept_of(a):
        vid, k = a.rsplit("/", 1)
        return concepts.get(vid, {}).get(k)
    parts = fold_parts(fold)
    labels = [a for c in parts["eval"] for a in c["gold_specific"]]
    return tail_labels(concept_freq(parts["train"]), labels, {a: concept_of(a) for a in labels})


def evaluate_scores(s_tune: dict, s_eval: dict, fold: str, tail: set, alpha: float = 0.1) -> tuple[dict, list[dict]]:
    """調參部分選 k、校準 CRC → 評估部分的指標與逐案結果。"""
    parts = fold_parts(fold)
    tu, ev = parts["tune"], parts["eval"]
    gt = [set(c["gold_specific"]) for c in tu]
    ge = [set(c["gold_specific"]) for c in ev]
    st_ = [s_tune[c["case_id"]] for c in tu]
    se_ = [s_eval[c["case_id"]] for c in ev]
    k, fk = choose_k(st_, gt)
    topk = [topk_set(s, k) for s in se_]
    crc = crc_sets(st_, gt, se_, alpha=alpha)
    tk = set_metrics(topk, ge, tail)
    cr = set_metrics(crc["eval_sets"], ge, tail)
    per = [{"case_id": c["case_id"], "source": c.get("source"), "event_date": c["event_date"], "gold": sorted(g),
            "topk": sorted(p), "crc": sorted(q)} for c, g, p, q in zip(ev, ge, topk, crc["eval_sets"])]
    return {"k": k, "tune_ex_f1_by_k": fk, "topk": tk, "crc": cr,
            "crc_info": {x: crc[x] for x in ("platt", "lambda", "alpha", "feasible", "fallback_used")}}, per


def evaluate_run(rid: str, fold: str, tail: set) -> dict:
    from kggse.stages.common import runs_root
    d = runs_root() / rid
    tr, tu, ev = split_names(fold)
    s_tune = {r["case_id"]: r["scores"] for r in load_jsonl(d / f"scores_{tu}.jsonl")}
    s_eval = {r["case_id"]: r["scores"] for r in load_jsonl(d / f"scores_{ev}.jsonl")}
    m, per = evaluate_scores(s_tune, s_eval, fold, tail)
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    m.update(best_epoch=meta.get("best_epoch"), epochs_run=meta.get("epochs_run"), seconds=meta.get("seconds"),
             tune_ex_f1_topk=meta.get("val_ex_f1_topk"))
    pdir = ROLL / "per_case"
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / f"{rid}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in per), encoding="utf-8")
    return m


def baseline_scores(fold: str, part: str, key: str) -> dict:
    out = {}
    for r in load_jsonl(ROLL / fold / "cand" / f"candidates_{fold}_{part}.jsonl"):
        out[r["case_id"]] = {d["id"]: d[key] - d["rank_rrf"] * 1e-9 for d in r["detail"][:K]}
    return out


def repro_check(setting: str) -> dict | None:
    """F2、種子 20261127 的逐 epoch val ex-F1 是否與第一階段的 val run 相同。"""
    from kggse.stages.common import runs_root
    ref = REPRO.get(setting)
    if not ref:
        return None
    a = runs_root() / run_id("F2", setting, SEEDS[0]) / "history.json"
    b = runs_root() / ref / "history.json"
    if not (a.exists() and b.exists()):
        return {"reference": ref, "available": False}
    ha = [h["val_ex_f1"] for h in json.loads(a.read_text(encoding="utf-8"))]
    hb = [h["val_ex_f1"] for h in json.loads(b.read_text(encoding="utf-8"))]
    n = min(len(ha), len(hb))
    return {"reference": ref, "available": True, "epochs": [len(ha), len(hb)], "identical": ha == hb,
            "max_abs_diff_common": max((abs(x - y) for x, y in zip(ha[:n], hb[:n])), default=None)}


def summarize(exp: str) -> dict:
    spec = EXPS[exp]
    out = {"exp": exp, "seeds": list(SEEDS), "folds": {}, "repro": {}}
    for fold in spec["folds"]:
        tail, tinfo = fold_tail(fold)
        fo = {"tail_info": tinfo, "n_eval": len(fold_parts(fold)["eval"]), "settings": {}, "baselines": {}}
        for b, key in BASELINES.items():
            m, per = evaluate_scores(baseline_scores(fold, "tune", key), baseline_scores(fold, "eval", key), fold, tail)
            (ROLL / "per_case").mkdir(parents=True, exist_ok=True)
            (ROLL / "per_case" / f"t1r_{fold}_{b}.jsonl").write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in per), encoding="utf-8")
            fo["baselines"][b] = m
        for s in spec["settings"]:
            runs = {}
            for seed in SEEDS:
                rid = run_id(fold, s, seed)
                from kggse.stages.common import runs_root
                if (runs_root() / rid / f"scores_{fold}_eval.jsonl").exists():
                    runs[seed] = evaluate_run(rid, fold, tail)
            fo["settings"][s] = {"runs": {str(k): v for k, v in runs.items()}, "agg": aggregate(list(runs.values()))}
        out["folds"][fold] = fo
    for s in spec["settings"]:
        r = repro_check(s)
        if r:
            out["repro"][s] = r
    RES.mkdir(parents=True, exist_ok=True)
    (RES / f"{exp}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    return out


METRICS = (("topk", "ex_f1"), ("topk", "tail_f1"), ("topk", "macro_f1"), ("crc", "avg_size"), ("crc", "fnr"),
           ("crc", "ex_f1"), ("crc", "tail_f1"))


def aggregate(runs: list[dict]) -> dict:
    agg = {"n_seeds": len(runs)}
    for part, m in METRICS:
        xs = [r[part][m] for r in runs if r[part][m] is not None and not (isinstance(r[part][m], float) and math.isnan(r[part][m]))]
        agg[f"{part}_{m}"] = {"mean": float(np.mean(xs)) if xs else None, "sd": float(np.std(xs, ddof=1)) if len(xs) > 1 else None,
                              "min": min(xs) if xs else None, "max": max(xs) if xs else None}
    return agg


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", choices=sorted(EXPS))
    ap.add_argument("--folds", nargs="+", default=None)
    ap.add_argument("--seeds", nargs="+", type=int, default=list(SEEDS))
    ap.add_argument("--settings", nargs="+", default=None)
    ap.add_argument("--device", default=None)
    ap.add_argument("--summarize", nargs="*", default=None)
    a = ap.parse_args()
    import torch
    dev = a.device or ("cuda" if torch.cuda.is_available() else "cpu")
    if a.exp:
        spec = EXPS[a.exp]
        for fold in a.folds or spec["folds"]:
            for s in a.settings or spec["settings"]:
                for seed in a.seeds:
                    train(s, fold, seed, dev)
    if a.summarize is not None:
        for e in a.summarize or ([a.exp] if a.exp else list(EXPS)):
            o = summarize(e)
            print(json.dumps({"exp": e, "repro": o["repro"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""G1v2 的 q_end 主規則 t*（74 §2.2；W-03、W-04）：只讀 val_tune 的 T1 輸出，與 test 無關。

q＝本方法（configs/final/t1_box_phi.yaml）在 val_tune 上的 Platt q（與 make_t3_inputs.py 的 val 路徑同一算法：
訓練 run 的 scores_val_tune.jsonl＋final 設定的 Platt a、b；檢查 checkpoint 雜湊）。
對 t ∈ {0.05, 0.10, …, 0.95}：Ŷ_t(x)＝{c : q(c) ≥ t}；空集合 → 取 q 最高的 1 條（對應 min_k＝1）。
計算 val_tune 全部案件的 example-F1，取最大者為 t*；同分取較大的 t。

輸出：results/p2/qend_calibration.json（t*、每個 t 的 ex-F1、平均集合大小、補 1 條的案數）。只有統計，沒有案件文字。
用法：python scripts/calibrate_qend.py
"""
from __future__ import annotations
import argparse, hashlib, json, sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.t1 import platt_q  # noqa: E402
from kggse.t3 import load_jsonl  # noqa: E402

GRID = [round(0.05 * i, 2) for i in range(1, 20)]


def ex_f1(pred: set, gold: set) -> float:
    if not pred and not gold:
        return 1.0
    return 2 * len(pred & gold) / (len(pred) + len(gold))


def sets_at(q: dict[str, float], t: float) -> tuple[set, bool]:
    """門檻 t 以上全選；空集合 → q 最高的 1 條（同分取 id 字典序較小者，確定性）。回傳 (集合, 是否補位)。"""
    s = {c for c, v in q.items() if v >= t}
    if s or not q:
        return s, False
    return {min(q, key=lambda c: (-q[c], c))}, True


def calibrate(qs: list[dict[str, float]], golds: list[set], grid=GRID) -> dict:
    rows = []
    for t in grid:
        preds = [sets_at(q, t) for q in qs]
        rows.append({"t": t, "ex_f1": sum(ex_f1(p, g) for (p, _), g in zip(preds, golds)) / len(golds),
                     "avg_size": sum(len(p) for p, _ in preds) / len(preds), "n_filled_top1": sum(f for _, f in preds)})
    best = max(rows, key=lambda r: (round(r["ex_f1"], 12), r["t"]))     # 同分取較大的 t
    return {"t_star": best["t"], "best_ex_f1": best["ex_f1"], "grid": rows}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--final", default=str(ROOT / "configs" / "final" / "t1_box_phi.yaml"))
    ap.add_argument("--out", default=str(ROOT / "results" / "p2" / "qend_calibration.json"))
    a = ap.parse_args()
    fin = yaml.safe_load(Path(a.final).read_text(encoding="utf-8"))
    ck = ROOT / fin["checkpoint"]
    if hashlib.sha256(ck.read_bytes()).hexdigest() != fin["checkpoint_sha256"]:
        raise SystemExit("t1_box_phi 的 checkpoint 雜湊與 final 設定不符")
    sc = {r["case_id"]: r["scores"] for r in load_jsonl(ck.parent / "scores_val_tune.jsonl")}
    cases = load_jsonl(ROOT / "data" / "processed" / "v1" / "val_tune.jsonl")
    miss = [c["case_id"] for c in cases if c["case_id"] not in sc]
    if miss:
        raise SystemExit(f"{len(miss)} 案沒有 val_tune 分數：{miss[:3]}")
    qs = [platt_q(sc[c["case_id"]], fin["platt"]["a"], fin["platt"]["b"]) for c in cases]
    golds = [set(c["gold_specific"]) for c in cases]
    res = calibrate(qs, golds)
    out = {"what": "G1v2 q_end 主規則 t*（74 §2.2；W-04）：val_tune 上 T1 Platt q「門檻以上全選、空集合補 q 最高 1 條」的 example-F1",
           "source": {"final": str(Path(a.final).relative_to(ROOT)), "scores": str((ck.parent / "scores_val_tune.jsonl").relative_to(ROOT)),
                      "platt": fin["platt"], "split": "val_tune", "n_cases": len(cases)},
           "tie_rule": "ex-F1 同分取較大的 t", **res}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"t_star": res["t_star"], "best_ex_f1": round(res["best_ex_f1"], 4),
                      "grid": [(r["t"], round(r["ex_f1"], 4), round(r["avg_size"], 2)) for r in res["grid"]]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

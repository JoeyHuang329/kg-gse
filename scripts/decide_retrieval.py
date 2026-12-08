"""4-2b 召回定案（事前規則，不調；CC-20）：讀 data/interim/cand/recall_val_tune.json → configs/retrieval.yaml。

- K：val_tune 上 RRF 的 Recall@K（全部 gold 為分母、全部案件）在 K ∈ {30, 50} 中較高者；相差 < 1 個百分點時取 30。
- CRC 的 α：所選 K 的 RRF Recall@K < 0.9 → α＝0.2，否則 0.1（C7）。
RRF 必須含 B2（B1＋B2＋共現）；recall 檔沒有 B2 時拒絕（先跑 embed.py 與 retrieve.py）。

用法：python scripts/decide_retrieval.py [--dry-run]
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REC = ROOT / "data" / "interim" / "cand" / "recall_val_tune.json"
OUT = ROOT / "configs" / "retrieval.yaml"


def decide(r30: float, r50: float) -> dict:
    k = 50 if (r50 - r30) >= 0.01 else 30
    rk = r50 if k == 50 else r30
    return {"K": k, "alpha": 0.2 if rk < 0.9 else 0.1, "rrf_recall_at_K": rk}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    d = json.loads(REC.read_text(encoding="utf-8"))
    if "B2" not in d["fused"]:
        raise SystemExit("recall_val_tune.json 的 RRF 沒有 B2（句向量）；先跑 embed.py 與 retrieve.py --split val_tune")
    rr = d["recall"]["all"]["all_gold"]["RRF"]
    dec = decide(rr["R@30"], rr["R@50"])
    text = (f"# 召回定案（CC-20；scripts/decide_retrieval.py 依事前規則產生，不手改）\n"
            f"rrf: {{k: {d['rrf_k']}, fused: {d['fused']}}}\n"
            f"cooc: {{alpha: {d['alpha']}}}\n"
            f"K: {dec['K']}            # val_tune RRF R@30={rr['R@30']}、R@50={rr['R@50']}；差 < 1 個百分點取 30\n"
            f"crc: {{alpha: {dec['alpha']}}}   # R@K={dec['rrf_recall_at_K']}；< 0.9 → 0.2，否則 0.1（C7）\n")
    print(text)
    if not args.dry_run:
        OUT.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

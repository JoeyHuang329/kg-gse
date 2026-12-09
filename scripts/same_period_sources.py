"""V-09 同期來源比較（62 §8）：train＋val（val_tune、calib）中事故日在民國 104–107 年（2015-01-01～2018-12-31）的
taichung vs osha：B2 Recall@50（另附 B1、RRF）、平均 gold 條文數、平均敘述長度（X_main 字數）。不碰 test。

    python scripts/same_period_sources.py      # → results/same_period_sources.json、results/tables/t7_same_period_sources.md

格子 n < 10 只報 n 與點估計（62 §8）。train 的共現／B0 用 5 折（CC-25），與定稿候選相同；B2 不受折數影響。
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

SPLITS = ("train", "val_tune", "calib")
LO, HI = "2015-01-01", "2018-12-31"          # 民國 104–107 年
METHODS = ("B2", "B1", "RRF")
K = 50
MIN_N_CI = 10


def in_period(c: dict) -> bool:
    return LO <= c["event_date"] <= HI


def case_hits(rk: dict, gold: set, k: int = K) -> dict:
    """每個方法在前 k 名中命中的 gold 數。rk：{方法: {條文: 名次}}。"""
    return {m: sum(1 for a in gold if rk[m].get(a, 10 ** 9) <= k) for m in METHODS}


def summarize(rows: list[dict]) -> dict:
    """rows：每案 {source, n_gold, len, hits:{m:int}}。Recall 以 gold 條文為單位（micro）。"""
    out = {}
    for src in sorted({r["source"] for r in rows}):
        rs = [r for r in rows if r["source"] == src]
        ng = sum(r["n_gold"] for r in rs)
        d = {"n_cases": len(rs), "n_gold": ng,
             "avg_gold": round(ng / len(rs), 3),
             "avg_len": round(statistics.mean(r["len"] for r in rs), 1),
             "median_len": statistics.median(r["len"] for r in rs),
             "by_split": {s: sum(1 for r in rs if r["split"] == s) for s in SPLITS}}
        for m in METHODS:
            d[f"{m}_R@{K}"] = round(sum(r["hits"][m] for r in rs) / ng, 4) if ng else None
        d["ci_reported"] = len(rs) >= MIN_N_CI
        out[src] = d
    return out


def main() -> int:
    from retrieve import Scorer, load_jsonl, V1
    rows = []
    for split in SPLITS:
        cases = [c for c in load_jsonl(V1 / f"{split}.jsonl") if in_period(c)]
        sc = Scorer(split, cases=cases)
        if not sc.dense:
            raise SystemExit("需要句向量（B2）")
        for c in cases:
            _, _, rk, _, _ = sc.score_case(c)
            gold = set(c["gold_specific"])
            rows.append({"case_id": c["case_id"], "split": split, "source": c["source"], "n_gold": len(gold),
                         "len": len(c["X_main"]), "hits": case_hits(rk, gold)})
    res = {"rule": "V-09／62 §8：train＋val（val_tune、calib），事故日 2015-01-01～2018-12-31（民國 104–107）；不含 test",
           "k": K, "by_source": summarize(rows),
           "note": "taichung 只有 train 中少數案件（val 沒有臺中市），n < 10 時只報 n 與點估計，不做檢定"}
    (ROOT / "results" / "same_period_sources.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    bs = res["by_source"]
    lines = ["# 表 7 同期來源比較（V-09；train＋val，事故日民國 104–107 年；不含 test）", "",
             f"| 來源 | n 案（train／val_tune／calib） | B2 R@{K} | B1 R@{K} | RRF R@{K} | 平均 gold 條數 | 平均敘述長度（中位數） |",
             "|---|---|---|---|---|---|---|"]
    for src, d in bs.items():
        sp = "／".join(str(d["by_split"][s]) for s in SPLITS)
        lines.append(f"| {src} | {d['n_cases']}（{sp}） | {d[f'B2_R@{K}']:.3f} | {d[f'B1_R@{K}']:.3f} | {d[f'RRF_R@{K}']:.3f} | "
                     f"{d['avg_gold']:.2f} | {d['avg_len']:.0f}（{d['median_len']:.0f}） |")
    lines += ["", f"- Recall 以 gold 條文為分母（micro）；候選全集內排序，與 T1 召回相同（train 的共現用 5 折，CC-25）。",
              f"- 格子 n < {MIN_N_CI} 只報 n 與點估計，不報 CI、不做檢定（62 §8）；臺中市同期案件很少，只能作為方向參考。",
              "- 敘述長度＝X_main 字元數（遮蔽條號後）。", "",
              "<!-- 由 scripts/same_period_sources.py 產生；不要手改 -->", ""]
    (ROOT / "results" / "tables" / "t7_same_period_sources.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""h3_40 評分回收後的合併（V-06；61 §7.4）：key.csv × 評分者 csv → 各方法三類判定的計數、「真的誤用」比例的 Wilson 95% CI；
兩位評分者時算 Cohen's κ（共同評完的項目）。主結果用第一位評分者（--rater1：法律系同學）。

輸出：data/interim/human_eval/h3_merged.json（只有計數與統計，沒有原文；make_tables 的表 5 讀它）。

用法：python scripts/merge_h3.py --rater1 data/interim/human_eval/h3_40_rater1.csv [--rater2 data/interim/human_eval/h3_40_rater2.csv]
"""
from __future__ import annotations
import argparse, csv, json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.metrics import cohen_kappa, wilson_ci  # noqa: E402

CATS = {"真的誤用": "misuse", "可辯護的合理引用": "defensible", "無法判斷": "unknown"}


def read_key_omission(p: Path) -> dict[str, bool]:
    """選填欄 key_omission（CC-36）：判「可辯護」時評分者認為是原報告漏列的關鍵條文＝「是」。沒有此欄就回傳空 dict。"""
    with p.open(encoding="utf-8-sig") as f:
        return {r["item_id"]: (r.get("key_omission") or "").strip() == "是" for r in csv.DictReader(f)}


def read(p: Path) -> dict[str, str]:
    with p.open(encoding="utf-8-sig") as f:
        out = {}
        for r in csv.DictReader(f):
            j = (r.get("judgment") or "").strip()
            if j and j not in CATS:
                raise SystemExit(f"{p.name} {r['item_id']}：判定「{j}」不是三類之一（{list(CATS)}）")
            out[r["item_id"]] = j
        return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", default=str(ROOT / "data" / "interim" / "human_eval" / "key.csv"))
    ap.add_argument("--rater1", required=True)
    ap.add_argument("--rater2", default=None)
    ap.add_argument("--out", default=str(ROOT / "data" / "interim" / "human_eval" / "h3_merged.json"))
    ap.add_argument("--g1-sampled", type=int, default=None, help="預設取 results/h3_sample_summary.json")
    a = ap.parse_args()
    with Path(a.key).open(encoding="utf-8-sig") as f:
        key = {r["item_id"]: r["method"] for r in csv.DictReader(f)}
    r1 = read(Path(a.rater1))
    ko = read_key_omission(Path(a.rater1))
    missing = [i for i in key if not r1.get(i)]
    by = {}
    for m in sorted(set(key.values())):
        js = Counter(CATS[r1[i]] for i, mm in key.items() if mm == m and r1.get(i))
        n = sum(js.values())
        lo, hi = wilson_ci(js["misuse"], n)
        by[m] = {"n": n, "misuse": js["misuse"], "defensible": js["defensible"], "unknown": js["unknown"],
                 "misuse_rate": js["misuse"] / n if n else None, "misuse_ci": [lo, hi],
                 "defensible_key_omission": sum(1 for i, mm in key.items()
                                                if mm == m and r1.get(i) and CATS[r1[i]] == "defensible" and ko.get(i))}
    res = {"by_method": by, "n_unrated_rater1": len(missing), "kappa": None, "kappa_n": 0}
    if a.rater2:
        r2 = read(Path(a.rater2))
        both = [i for i in key if r1.get(i) and r2.get(i)]
        if both:
            res["kappa"] = cohen_kappa([r1[i] for i in both], [r2[i] for i in both])
            res["kappa_n"] = len(both)
    s = ROOT / "results" / "h3_sample_summary.json"
    res["g1_sampled"] = a.g1_sampled if a.g1_sampled is not None else (json.loads(s.read_text(encoding="utf-8"))["g1_sampled"]
                                                                        if s.exists() else None)
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""表 9 的統計（75 §3.2；U-3 正式裁定完成後）。只讀本機檔，不呼叫 API。

輸入：
- data/interim/p2/judge/judge_rest.jsonl（裁定器輸出：case_id、items[{code, article_id, label}]）；
- data/interim/p2/judge/judge_key_rest.jsonl（代號 ↔ 條文 ↔ 引用它的方法；裁定器看不到）；
- data/interim/p2/per_case/<run_id>.jsonl（score_t3 逐案：pred、gold；B8C／B12C 為集合過濾後＝方法輸出）；
- results/p2/judge_validation.json（U-1：κ）。
定義（以條次為單位，只算有效預測，與表 8 的引用 P 同分母）：
  gold 精確率＝|pred ∩ gold| ／ |pred|；
  裁定後精確率＝（|pred ∩ gold|＋判為 defensible 的非 gold 條次）／ |pred|（undecidable 不算可辯護；另報把 undecidable 也算進去的上界）；
  誤用率＝判為 misuse 的非 gold 條次 ／ |pred|。
CI：案件層級 bootstrap（比例型，evaluate.ratio_ci），10,000 次、seed 20261127。
子樣本代表性：裁定依 eval_p2 的固定順序逐案進行、預算用完即停；報告「已裁定的 n 案」與「全部 218 案」的 gold 精確率差距。
  若所有含非 gold 引用的案件都已裁定，裁定後精確率在全部 218 案上也有定義（其餘案件沒有非 gold 引用），兩者並列。
輸出：results/p2/judge_eval.json（只有統計）。

用法：python scripts/judge_eval_p2.py
"""
from __future__ import annotations
import json, sys
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from kggse.t3 import load_jsonl  # noqa: E402
from evaluate import ratio_ci  # noqa: E402

JD = ROOT / "data" / "interim" / "p2" / "judge"
PC = ROOT / "data" / "interim" / "p2" / "per_case"
EVAL = ROOT / "configs" / "final_p2" / "eval_p2.yaml"


def labels_by_case() -> dict[str, dict[str, str]]:
    """case → article_id → label；以代號對回條文，並檢查代號與條文一致。"""
    key = {r["case_id"]: {it["code"]: it["article_id"] for it in r["items"]} for r in load_jsonl(JD / "judge_key_rest.jsonl")}
    out: dict[str, dict[str, str]] = {}
    for r in load_jsonl(JD / "judge_rest.jsonl"):
        k = key[r["case_id"]]
        lab = {}
        for it in r["items"]:
            aid = k.get(it["code"])
            if aid is None or (it.get("article_id") and it["article_id"] != aid):
                raise SystemExit(f"{r['case_id']} 的 {it['code']} 與對照表不一致")
            lab[aid] = it["label"]
        out[r["case_id"]] = lab
    return out


def method_stats(rows: list[dict], labs: dict[str, dict[str, str]], n_boot: int, seed: int) -> dict:
    num_g, num_a, num_au, num_m, den = [], [], [], [], []
    missing = 0
    for r in rows:
        pred, gold = set(r["pred"]), set(r["gold"])
        tp = len(pred & gold)
        lab = labs.get(r["case_id"], {})
        ng = pred - gold
        d = sum(lab.get(a) == "defensible" for a in ng)
        u = sum(lab.get(a) == "undecidable" for a in ng)
        m = sum(lab.get(a) == "misuse" for a in ng)
        missing += sum(a not in lab for a in ng)
        num_g.append(tp); num_a.append(tp + d); num_au.append(tp + d + u); num_m.append(m); den.append(len(pred))
    return {"n_cases": len(rows), "n_pred": sum(den), "n_not_in_gold": sum(den) - sum(num_g), "n_unjudged_not_in_gold": missing,
            "n_defensible": sum(num_a) - sum(num_g), "n_undecidable": sum(num_au) - sum(num_a), "n_misuse": sum(num_m),
            "gold_precision": ratio_ci(num_g, den, n_boot, seed), "adjudicated_precision": ratio_ci(num_a, den, n_boot, seed),
            "adjudicated_precision_upper": ratio_ci(num_au, den, n_boot, seed), "misuse_rate": ratio_ci(num_m, den, n_boot, seed)}


def main() -> int:
    ev = yaml.safe_load(EVAL.read_text(encoding="utf-8"))
    nb, seed = int(ev["n_boot"]), int(ev["seed"])
    labs = labels_by_case()
    judged = set(labs)
    order = json.loads((ROOT / "data" / "processed" / "v1_p2" / "splits_p2.json").read_text(encoding="utf-8"))[ev["eval_set"]]["case_ids"]
    key_cases = {r["case_id"] for r in load_jsonl(JD / "judge_key_rest.jsonl")}
    res = {"n_cases_eval_set": len(order), "n_cases_with_items": len(key_cases), "n_cases_judged": len(judged),
           "all_item_cases_judged": key_cases <= judged,
           "n_items": sum(len(v) for v in labs.values()),
           "label_dist": {k: sum(v == k for l in labs.values() for v in l.values()) for k in ("defensible", "misuse", "undecidable")},
           "validation": {k: v for k, v in json.loads((ROOT / "results" / "p2" / "judge_validation.json").read_text(encoding="utf-8")).items()
                          if k in ("n_compared", "agreement_3", "kappa_3", "kappa_binary", "judge_dist", "rater1_dist")},
           "kappa_main": ev["judge"]["kappa_main"], "kappa_run_min": ev["judge"]["kappa_run_min"], "methods": {}}
    k3 = res["validation"]["kappa_3"]
    res["placement"] = "主欄" if k3 >= float(ev["judge"]["kappa_main"]) else ("附錄" if k3 >= float(ev["judge"]["kappa_run_min"]) else "不做")
    for meth, rid in ev["judge"]["runs"].items():
        f = PC / f"{rid}.jsonl"
        if not f.exists():
            res["methods"][meth] = {"status": "未執行"}
            continue
        rows = load_jsonl(f)
        sub = [r for r in rows if r["case_id"] in judged]
        res["methods"][meth] = {"judged": method_stats(sub, labs, nb, seed), "all": method_stats(rows, labs, nb, seed)}
    out = ROOT / "results" / "p2" / "judge_eval.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for m, d in res["methods"].items():
        a, j = d["all"], d["judged"]
        print(f"{m:14s} goldP 218={a['gold_precision']['value']:.3f} 192={j['gold_precision']['value']:.3f} "
              f"adjP={a['adjudicated_precision']['value']:.3f} upper={a['adjudicated_precision_upper']['value']:.3f} "
              f"misuse={a['misuse_rate']['value']:.3f} unjudged={a['n_unjudged_not_in_gold']}")
    print({k: res[k] for k in ("n_cases_with_items", "n_cases_judged", "all_item_cases_judged", "n_items", "label_dist", "placement")})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

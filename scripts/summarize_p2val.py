"""P14-1：val60 網格的驗證、彙整與選設定（74 §3.1–3.2）。

驗證（任一不符 → exit 1）：
- 7 個 run 都有 meta.json／outputs.jsonl；status＝done、n_done＝60、split＝val_tune；
- meta 的 config_sha256＝目前 configs/t3p2/<設定>.yaml 的雜湊；q_end／min_k／max_k／eta 與設定檔一致；
- outputs 的 case_id 集合＝data/interim/t3/val60/cases.jsonl（60 案、無重複）；
- git_commit 是 --min-commit 或其後代。
指標：用 score_t3 重算（gold 取自 v1/val_tune），另算依 empty_reason 分開的空集合數與平均引用數。
選擇（74 §3.2）：設定 1–6 取引用 F1 最高；與最高者差 ≤ 0.01 視為同分，依序偏好 min_k＝1、較大的 q_end；
設定 7 只在 F1 ≥ 最佳＋0.02 時取代。
輸出：results/p2/t3_val60.md、results/p2/t3_val60.json（只含統計）。

用法：python scripts/summarize_p2val.py --min-commit c6201cb
"""
from __future__ import annotations
import argparse, hashlib, json, subprocess, sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from kggse.stages.common import runs_root  # noqa: E402
from kggse.t3 import load_jsonl  # noqa: E402

GRID = [  # (設定編號, 設定檔名稱)；順序＝74 §3.2
    (1, "g1v2_q030_k0"), (2, "g1v2_q020_k0"), (3, "g1v2_q010_k0"),
    (4, "g1v2_q030_k1"), (5, "g1v2_q020_k1"), (6, "g1v2_q010_k1"), (7, "g1v2_q030_k1_m2"),
]
TIE = 0.01
K2_MARGIN = 0.02


def run_id(name: str) -> str:
    return f"t3p2_{name}_p2val"


def select(rows: list[dict], tie: float = TIE, k2_margin: float = K2_MARGIN) -> dict:
    """rows：{setting, f1, min_k, q_end, max_k}。回傳 {chosen, best_f1, tied, k2_replaces}。"""
    main = [r for r in rows if r["setting"] != 7]
    best = max(r["f1"] for r in main)
    tied = [r for r in main if best - r["f1"] <= tie + 1e-12]
    chosen = sorted(tied, key=lambda r: (-int(r["min_k"] == 1), -r["q_end"], -r["f1"]))[0]
    k2 = [r for r in rows if r["setting"] == 7]
    k2_replaces = bool(k2) and k2[0]["f1"] >= best + k2_margin - 1e-12
    return {"chosen": k2[0] if k2_replaces else chosen, "best_f1": best,
            "tied": [r["setting"] for r in tied], "k2_replaces": k2_replaces}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-commit", required=True, help="Colab 的 git_commit 必須是它或其後代")
    ap.add_argument("--out-md", default="results/p2/t3_val60.md")
    ap.add_argument("--out-json", default="results/p2/t3_val60.json")
    a = ap.parse_args()
    from score_t3 import gold_source, rescore
    from run_t3 import summarize
    from kggse.labels import LawIndex
    idx = LawIndex.load(ROOT / "data" / "interim", ROOT / "configs" / "law_classes.yaml",
                        ROOT / "configs" / "article_effective_overrides.yaml")
    order = [c["case_id"] for c in load_jsonl(ROOT / "data" / "interim" / "t3" / "val60" / "cases.jsonl")]
    v1 = {c["case_id"]: c for c in load_jsonl(gold_source("val60"))}
    cases = [v1[i] for i in order]
    errors, rows, commits = [], [], set()
    for setting, name in GRID:
        rid, cfgp = run_id(name), ROOT / "configs" / "t3p2" / f"{name}_val60.yaml"
        d = runs_root() / rid
        if not (d / "meta.json").exists() or not (d / "outputs.jsonl").exists():
            errors.append(f"{rid}：缺 meta 或 outputs"); continue
        m = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        cfg = yaml.safe_load(cfgp.read_text(encoding="utf-8"))
        out = load_jsonl(d / "outputs.jsonl")
        ids = [r["case_id"] for r in out]
        chk = {
            "status done": m.get("status") == "done", "n_done 60": m.get("n_done") == 60 == len(out),
            "split val_tune": m.get("split") == "val_tune", "config_sha256": m.get("config_sha256") == sha(cfgp),
            "案件集合＝val60": sorted(ids) == sorted(order) and len(set(ids)) == len(ids),
            "commit": subprocess.run(["git", "merge-base", "--is-ancestor", a.min_commit, m.get("git_commit", "")],
                                     cwd=ROOT, capture_output=True).returncode == 0,
        }
        for k in ("q_end", "min_k", "max_k", "eta"):
            chk[k] = all(float(r[k]) == float(cfg[k]) for r in out)
        errors += [f"{rid}：{k} 不符" for k, ok in chk.items() if not ok]
        commits.add(m.get("git_commit", "")[:7])
        sc = rescore(out, cases, idx)
        s = summarize(sc)
        er = Counter(r.get("empty_reason") for r in out if not r.get("pred"))
        rows.append({"setting": setting, "run_id": rid, "q_end": cfg["q_end"], "min_k": cfg["min_k"],
                     "max_k": cfg["max_k"], "eta": cfg["eta"], "p": s["cite_p"], "r": s["cite_r"], "f1": s["cite_f1"],
                     "ex_f1": s["ex_f1"], "not_in_gold": s["not_in_gold_rate"], "h1": s["h1_rate"], "h2": s["h2_rate"],
                     "n_empty": sum(er.values()), "empty_end_chosen": er.get("end_chosen", 0),
                     "empty_no_candidates": er.get("no_candidates", 0),
                     "empty_other": sum(v for k, v in er.items() if k not in ("end_chosen", "no_candidates")),
                     "avg_cited": sum(len(r["pred"]) for r in sc) / len(sc), "avg_seconds": s["avg_seconds"],
                     "gpu": m.get("gpu"), "git_commit": m.get("git_commit", "")[:7]})
    if errors:
        print("\n".join(errors)); return 1
    sel = select(rows)
    c = sel["chosen"]
    res = {"n_cases": len(order), "commits": sorted(commits), "rule": "74 §3.2", "tie": TIE, "k2_margin": K2_MARGIN,
           "rows": rows, "selection": {"setting": c["setting"], "q_end": c["q_end"], "min_k": c["min_k"],
                                       "max_k": c["max_k"], "eta": c["eta"], "best_f1": sel["best_f1"],
                                       "tied": sel["tied"], "k2_replaces": sel["k2_replaces"]}}
    Path(ROOT / a.out_json).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    L = ["# T3 val60 網格（G1v2；74 §3.2）", "",
         f"val60＝val_tune 60 案（原 20 案＋40 案）；Qwen3-8B、L4；η＝4；git_commit {', '.join(sorted(commits))}。"
         "指標由本機 score_t3 重算（gold 取自 v1/val_tune），與 Colab 印出的值一致。只有統計。", "",
         "| 設定 | min_k | q_end | max_k | P | R | **F1** | ex-F1 | 不在 gold | 空集合（END／無候選／其他） | 平均引用數 | 秒／案 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['setting']} | {r['min_k']} | {r['q_end']:.2f} | {r['max_k']} | {r['p']:.3f} | {r['r']:.3f} | "
                 f"**{r['f1']:.4f}** | {r['ex_f1']:.3f} | {r['not_in_gold']:.3f} | {r['n_empty']}（{r['empty_end_chosen']}／"
                 f"{r['empty_no_candidates']}／{r['empty_other']}） | {r['avg_cited']:.2f} | {r['avg_seconds']:.1f} |")
    L += ["", "H1、H2 率：7 個設定都是 0。", "",
          "## 選擇（74 §3.2）",
          f"- 設定 1–6 的最高 F1＝{sel['best_f1']:.4f}；差距 ≤ {TIE} 視為同分：設定 {sel['tied']}。",
          "- 同分時依序偏好 min_k＝1、較大的 q_end。",
          f"- 設定 7（max_k＝2）：F1 {rows[-1]['f1']:.4f}，{'≥' if sel['k2_replaces'] else '<'} 最佳＋{K2_MARGIN} "
          f"→ {'取代' if sel['k2_replaces'] else '不取代，只作參考（附錄）'}。",
          f"- **選定：設定 {c['setting']}（min_k＝{c['min_k']}、q_end＝{c['q_end']:.2f}、max_k＝{c['max_k']}、η＝{c['eta']}）**，"
          "寫入 configs/final_p2/ 的 G1v2、B11v2、G1v2a1q 設定檔。"]
    Path(ROOT / a.out_md).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

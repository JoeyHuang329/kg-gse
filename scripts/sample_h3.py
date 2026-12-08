"""h3_40 盲化人工抽查表（V-06；CC-33；eval.yaml t3.h3_40）。

來源：score_t3.py --per-case-dir 的逐案檔（已依 V-12 判定的樣本、已用本機 gold 判定）。
- 從 G1 與 B8 各自的「不在 gold」有效引用（pred − gold）中抽樣：B8 以 seed 20261127 抽 20 筆；
  G1 不足 20 筆就全部取用（CC-33），並記錄實際筆數。抽樣單位＝（案件, 條文）。
- 合併後以同一 seed 打亂順序，item_id H01…，**不顯示方法名稱**；方法對照另存 key.csv（評分完才合併）。
- 每筆附：事故日、案情摘要（T3 輸入的 X_main，已遮蔽姓名）、被評引用的條文全文、gold 條文全文。
輸出（不進 git；V-14）：data/interim/human_eval/h3_40.csv、key.csv、README_評分說明.md（複製 docs/human_eval/）；
摘要（只有筆數）：results/t3_h3_sample.json（--summary 可改路徑）。

用法：python scripts/sample_h3.py --per-case-dir data/interim/t3_scores/test --g1 t3_g1_test --b8 t3_b8_test --split test_t3_150
"""
from __future__ import annotations
import argparse, csv, json, random, shutil, sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.t3 import build_cards, load_jsonl  # noqa: E402


def not_in_gold(rows: list[dict]) -> list[tuple[str, str]]:
    return [(r["case_id"], x) for r in rows for x in sorted(set(r["pred"]) - set(r["gold"]))]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-case-dir", required=True)
    ap.add_argument("--g1", required=True)
    ap.add_argument("--b8", required=True)
    ap.add_argument("--split", default="test_t3_150")
    ap.add_argument("--out-dir", default=str(ROOT / "data" / "interim" / "human_eval"))
    ap.add_argument("--summary", default=str(ROOT / "results" / "t3_h3_sample.json"))
    a = ap.parse_args()
    rule = yaml.safe_load((ROOT / "configs" / "final" / "eval.yaml").read_text(encoding="utf-8"))["t3"]["h3_40"]
    seed, per = int(rule["seed"]), 20
    pc = Path(a.per_case_dir)
    g1, b8 = not_in_gold(load_jsonl(pc / f"{a.g1}.jsonl")), not_in_gold(load_jsonl(pc / f"{a.b8}.jsonl"))
    rng = random.Random(seed)
    g1s = g1 if len(g1) <= per else rng.sample(g1, per)                  # CC-33：不足 20 筆全取
    b8s = b8 if len(b8) <= per else random.Random(seed + 1).sample(b8, per)
    items = [("G1", c, x) for c, x in g1s] + [("B8", c, x) for c, x in b8s]
    random.Random(seed).shuffle(items)
    cases = {c["case_id"]: c for c in load_jsonl(ROOT / "data" / "interim" / "t3" / a.split / "cases.jsonl")}
    gold = {r["case_id"]: r["gold"] for r in load_jsonl(pc / f"{a.g1}.jsonl")}
    need = {x for _, _, x in items} | {g for _, c, _ in items for g in gold.get(c, [])}
    nodes = load_jsonl(ROOT / "data" / "interim" / "kg" / "legal_nodes.jsonl")
    cards = build_cards(nodes, need, 300)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "h3_40.csv").open("w", encoding="utf-8-sig", newline="") as f, \
         (out / "key.csv").open("w", encoding="utf-8-sig", newline="") as k:
        w = csv.writer(f)
        kw = csv.writer(k)
        w.writerow(["item_id", "event_date", "case_summary", "cited_article", "gold_articles", "judgment", "note"])
        kw.writerow(["item_id", "method", "case_id", "cited_id"])
        for i, (m, c, x) in enumerate(items, 1):
            iid = f"H{i:02d}"
            w.writerow([iid, cases[c]["event_date"], cases[c]["X_main"], cards[x],
                        "\n\n".join(cards[g] for g in gold.get(c, [])), "", ""])
            kw.writerow([iid, m, c, x])
    src = ROOT / "docs" / "human_eval" / "README_評分說明.md"
    shutil.copy(src, out / src.name)
    summ = {"seed": seed, "per_method_target": per, "g1_available": len(g1), "g1_sampled": len(g1s), "b8_available": len(b8),
            "b8_sampled": len(b8s), "n_items": len(items), "rule": "CC-33：G1 不足 20 筆全取；B8 以 seed 抽 20",
            "runs": {"g1": a.g1, "b8": a.b8}}
    Path(a.summary).parent.mkdir(parents=True, exist_ok=True)
    Path(a.summary).write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""資料集 v1 的彙總統計 → results/data_summary_v1.json（進 git；只有計數，沒有案件 ID 或文字）。

用途：DATA_CARD.md 在 data/processed/v1/（不進 git，因為含個別案件的核對紀錄）；
報告中來自資料卡的少數數字（收錄 1,410、去重後 1,245、gold 2,956、test concept 覆蓋 94.2% 等），
第三方在沒有原始資料時也要能以 scripts/check_report_numbers.py 找到來源。計算方式與 scripts/make_datacard.py 相同。

輸入：data/interim/cases/label_stats.json、splits_report.json；data/processed/v1/{train,val_tune,calib,test}.jsonl
用法：python scripts/export_data_summary.py
"""
from __future__ import annotations
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "data" / "interim" / "cases"
V1 = ROOT / "data" / "processed" / "v1"
OUT = ROOT / "results" / "data_summary_v1.json"
SPLITS = ("train", "val_tune", "calib", "test")


def load_split(s: str) -> list[dict]:
    return [json.loads(l) for l in (V1 / f"{s}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


def summary() -> dict:
    ls = json.loads((CASES / "label_stats.json").read_text(encoding="utf-8"))
    sr = json.loads((CASES / "splits_report.json").read_text(encoding="utf-8"))
    sp = {s: load_split(s) for s in SPLITS}
    train_c = {x["concepts"].get(a) for x in sp["train"] for a in x["gold_specific"]} - {None}
    te = [(a, x["concepts"].get(a)) for x in sp["test"] for a in x["gold_specific"]]
    seen = sum(1 for _, c in te if c in train_c)
    train_ids = {a for x in sp["train"] for a in x["gold_specific"]}
    return {
        "note": "資料集 v1 的彙總統計（與 DATA_CARD.md 同一計算）；只有計數",
        "n_cases_collected": ls["n_cases"],
        "n_cases_with_resolvable_specific": ls["n_included"],
        "n_cases_after_dedup": sr["n_pool_included"],
        "split_sizes": {s: len(v) for s, v in sp.items()},
        "n_gold_specific": ls["n_gold_specific"],
        "n_gold_specific_with_paragraph_or_subparagraph": ls["articles_with_fine"],
        "test_gold_n": len(te),
        "test_gold_concept_seen_in_train": seen,
        "test_gold_concept_seen_in_train_share": seen / len(te),
        "test_gold_same_concept_other_version": sum(1 for a, c in te if c in train_c and a not in train_ids),
    }


def main() -> int:
    s = summary()
    OUT.write_text(json.dumps(s, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(s, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

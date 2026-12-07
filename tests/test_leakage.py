"""洩漏與個資測試（docs/context/03 §7、61 §1.6）。沒有對應的資料檔時 skip。
3-1c：人名遮蔽。3-2 起會再加入切分互斥、X_main 無條號、5-gram Jaccard、統計只用 train、雜湊一致等。"""
import csv, json
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "data" / "interim" / "cases"
PROCESSED = ROOT / "data" / "processed"
YES = {"y", "yes", "是", "1", "v", "✓", "ok"}


def _name_rows():
    f = CASES / "name_scan.csv"
    if not f.exists():
        pytest.skip("沒有 name_scan.csv（先跑 scripts/parse_cases.py）")
    with f.open(encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def _texts(paths):
    for p in paths:
        if p.is_file() and p.suffix in (".jsonl", ".json", ".csv", ".md", ".txt"):
            yield p, p.read_text(encoding="utf-8", errors="ignore")


def test_masked_names_absent_from_cases_raw():
    """parse_cases 遮蔽過的姓名（action=MASKED）不得留在 cases_raw.jsonl 的任何欄位。"""
    rows = [r for r in _name_rows() if r["action"] == "MASKED"]
    f = CASES / "cases_raw.jsonl"
    if not rows or not f.exists():
        pytest.skip("沒有被遮蔽的姓名或 cases_raw.jsonl")
    text = f.read_text(encoding="utf-8")
    left = sorted({r["name"] for r in rows if r["name"] in text})
    assert not left, f"cases_raw 中仍有已遮蔽的姓名：{left[:10]}"


def test_confirmed_names_absent_from_processed():
    """name_scan.csv 中使用者確認為姓名（confirmed? = y／是）者，不得出現在 data/processed/ 的任何檔案。"""
    names = sorted({r["name"] for r in _name_rows() if (r.get("confirmed?") or "").strip().lower() in YES})
    files = list(PROCESSED.rglob("*")) if PROCESSED.exists() else []
    if not names or not files:
        pytest.skip("沒有已確認的姓名或尚無 data/processed/")
    hits = [(p.relative_to(ROOT).as_posix(), n) for p, t in _texts(files) for n in names if n in t]
    assert not hits, f"processed 中含已確認的姓名：{hits[:10]}"

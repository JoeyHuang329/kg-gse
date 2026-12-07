"""人工核對檔（review50、suspect20）的保存與重跑：已填的判定不被重跑覆蓋。

原則：使用者判定的是「當時顯示的內容」，所以已判定的列整列凍結（含當時的解析結果），
重跑只在 *_rerun 欄寫入目前程式的結果，並以 changed_since_review 標出不同之處。
舊欄名（3-2 第一版）→ 新欄名（docs/plans/65）在讀取時對應。
"""
from __future__ import annotations
import csv
from pathlib import Path

RENAME = {"正確?": "ok?", "roles": "role", "bound_ids": "version_id",
          "cited_article": "cited_id", "alt_article": "alt_id",
          "判定（確實不一致／其實一致／無法判斷）": "判定"}
EXCEPTION_COLS = ["file", "case_id", "row", "exception_type", "detail"]


def read_rows(path: Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [{RENAME.get(k, k): (v or "") for k, v in r.items()} for r in csv.DictReader(f)]


def judged(rows: list[dict], cols: tuple[str, ...]) -> bool:
    """任何一列的判定欄有值 → 視為已判定（不重抽）。"""
    return any(any((r.get(c) or "").strip() for c in cols) for r in rows)


def write_rows(path: Path, cols: list[str], rows: list[dict]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    extra = [k for r in rows for k in r if k not in cols]
    cols = cols + list(dict.fromkeys(extra))
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})


def ensure_exceptions(path: Path) -> bool:
    """建立只有標題列的 annotation_exceptions.csv；已存在（可能已填）就不動。回傳是否新建。"""
    path = Path(path)
    if path.exists():
        return False
    write_rows(path, list(EXCEPTION_COLS), [])
    return True

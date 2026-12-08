"""CC-23：把 M4 會讀的圖譜與對齊產物的 SHA256 寫進 data/interim/frozen_aux/kg-v1.SHA256SUMS（不寫進 data/processed/v1/）。

用法：python scripts/freeze_kg_snapshot.py [--force]
"""
from __future__ import annotations
import argparse, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.frozen_aux import MANIFEST, verify, write_manifest  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    files = write_manifest(force=args.force)
    n, bad = verify()
    print(f"{MANIFEST.relative_to(ROOT)}：{len(files)} 檔；verify 問題 {len(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())

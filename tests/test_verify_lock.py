"""tools/verify_lock.py：鎖定紀錄與設定檔的核對（不需要原始資料）。"""
from __future__ import annotations
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import verify_lock as V  # noqa: E402


def test_repo_configs_match_lock():
    lock = json.loads((ROOT / "results" / "TEST_LOCK.json").read_text(encoding="utf-8"))
    assert len(lock["configs"]) == 29
    assert V.check_configs(lock) == []


def test_tampered_hash_is_reported(tmp_path):
    lock = json.loads((ROOT / "results" / "TEST_LOCK.json").read_text(encoding="utf-8"))
    lock["configs"]["eval_p2.yaml"] = "0" * 64
    lock["configs"]["no_such.yaml"] = "0" * 64
    probs = V.check_configs(lock)
    assert any("eval_p2.yaml" in p for p in probs) and any("no_such.yaml" in p for p in probs)
    p = tmp_path / "lock.json"
    p.write_text(json.dumps({**lock, "stages": []}), encoding="utf-8")
    assert V.main(["--lock", str(p)]) == 1

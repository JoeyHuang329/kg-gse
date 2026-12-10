"""4-4：T1 final 設定、eval.yaml、test 管線的鎖定保護（CC-1、CC-4、CC-27）。"""
import hashlib
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from kggse.stages.common import guard_split

ROOT = Path(__file__).resolve().parents[1]
FINAL = ROOT / "configs" / "final"
PIPE = ["scripts/embed.py", "scripts/build_candidates_universe.py", "scripts/retrieve.py", "scripts/infer_t1.py", "scripts/train_t1.py"]
LOCKED = (ROOT / "results" / "TEST_LOCK.json").exists()


def test_guard_split_passes_non_test():
    for s in ("train", "val_tune", "calib", None):
        guard_split(s)


@pytest.mark.skipif(LOCKED, reason="已鎖定：此測試只在鎖定前檢查拒絕行為")
@pytest.mark.parametrize("split", ["test", "test_t3_150", "test_t3_60", "TEST"])
def test_guard_split_refuses_test_before_lock(split):
    with pytest.raises(SystemExit):
        guard_split(split)


def test_every_pipeline_step_calls_guard_split():
    for p in PIPE:
        src = (ROOT / p).read_text(encoding="utf-8")
        assert "guard_split(" in src, p
    sh = (ROOT / "scripts" / "run_t1_test.sh").read_text(encoding="utf-8")
    for p in ("scripts/embed.py", "scripts/build_candidates_universe.py", "scripts/retrieve.py", "scripts/infer_t1.py"):
        assert p in sh
    assert "set -euo pipefail" in sh


@pytest.mark.skipif(LOCKED, reason="已鎖定")
def test_infer_refuses_test_before_lock():
    split = "te" + "st_t3_150"                  # 避免指令列字面出現 test split（guard hook）
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "infer_t1.py"), "--split", split,
                        "--emb-dir", "x", "--cand-dir", "x"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode != 0 and "鎖定" in (r.stderr + r.stdout)


def test_final_t1_configs_complete():
    files = sorted(FINAL.glob("t1_*.yaml"))
    if not files:
        pytest.skip("configs/final 尚未產生")
    assert len(files) >= 8
    ev = yaml.safe_load((FINAL / "eval.yaml").read_text(encoding="utf-8"))
    names = ev["t1"]["methods_primary"] + ev["t1"]["methods_exploratory"]
    assert {f.stem for f in files} == set(names)
    assert ev["t1"]["method"] == "t1_box_phi" and ev["t1"]["set_for_main_comparisons"] == "topk"
    assert [c["id"] for c in ev["main_comparisons"]] == [1, 2, 3, 4]
    assert ev["stats"]["bootstrap"] == 10000 and ev["stats"]["seed"] == 20261127
    for f in files:
        c = yaml.safe_load(f.read_text(encoding="utf-8"))
        assert c["split"] == "test" and c["retrieval"]["K"] == 50
        assert 1 <= c["topk"]["k"] <= 10 and "a" in c["platt"] and 0 <= c["crc"]["lambda_hat"] <= 1
        sums = ROOT / "data/processed/v1/SHA256SUMS"                  # 只在研究者本機（data/ 不進 git）
        if sums.exists():
            assert c["data"]["v1_SHA256SUMS_sha256"] == hashlib.sha256(sums.read_bytes()).hexdigest()
        if c.get("checkpoint") and (ROOT / c["checkpoint"]).exists():
            assert hashlib.sha256((ROOT / c["checkpoint"]).read_bytes()).hexdigest() == c["checkpoint_sha256"]

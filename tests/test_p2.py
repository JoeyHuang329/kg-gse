"""第二階段（P14；docs/plans/74）的單元測試：q_end 校準、run_t3 的 G1 系列參數、切分、過濾、裁定器、鎖定。"""
from __future__ import annotations
import json, sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


# ---- 2.2 q_end 校準 ----
def test_calibrate_qend_rule_and_ties():
    import calibrate_qend as cq
    qs = [{"a": 0.9, "b": 0.4, "c": 0.1}, {"a": 0.2, "b": 0.15}]
    golds = [{"a", "b"}, {"a"}]
    s, filled = cq.sets_at(qs[1], 0.5)
    assert s == {"a"} and filled                       # 空集合 → q 最高的 1 條
    res = cq.calibrate(qs, golds, grid=[0.1, 0.3, 0.35, 0.5])
    f = {r["t"]: r["ex_f1"] for r in res["grid"]}
    assert f[0.1] == pytest.approx((0.8 + 2 / 3) / 2)
    assert f[0.3] == pytest.approx(1.0) and f[0.35] == pytest.approx(1.0)
    assert f[0.5] == pytest.approx((2 / 3 + 1.0) / 2)
    assert res["t_star"] == 0.35                        # 同分（0.3、0.35）取較大的 t
    assert 0 < res["t_star"] < 1


def test_qend_calibration_file_committed():
    f = ROOT / "results" / "p2" / "qend_calibration.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    assert 0 < d["t_star"] < 1 and len(d["grid"]) == 19 and d["source"]["split"] == "val_tune"


# ---- 2.2 run_t3 的 G1 系列參數 ----
def test_run_t3_g1_params_and_empty_reason():
    import run_t3 as R
    com = {"g1": {"q_end": 0.5, "max_k": 8}}
    assert R.g1_params({}, com) == {"q_end": 0.5, "min_k": 0, "max_k": 8}          # 第一階段：沿用 common
    assert R.g1_params({"q_end": 0.3, "min_k": 1, "max_k": 2}, com) == {"q_end": 0.3, "min_k": 1, "max_k": 2}
    with pytest.raises(SystemExit):
        R.g1_params({"q_end": "TBD"}, com)                                          # 74 §2.7：TBD 不能執行
    assert R.empty_reason([], [], []) == "no_candidates"
    assert R.empty_reason([], [{"pick": None, "empty_reason": "end_chosen"}], ["x"]) == "end_chosen"
    assert R.empty_reason(["x"], [{"pick": "x"}], ["x"]) is None

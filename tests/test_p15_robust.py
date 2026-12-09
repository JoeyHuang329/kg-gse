"""第二階段 T1 穩健性（P15-0；75 §2.3）的單元測試。"""
from __future__ import annotations
import json, random, sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))


# ---- 加權 CRC ----
def _toy(n=60, seed=0):
    rng = random.Random(seed)
    qs, gs = [], []
    for _ in range(n):
        q = {f"a{j}": rng.random() for j in range(8)}
        g = {max(q, key=q.get)} if rng.random() < 0.8 else {"a0"}
        qs.append(q); gs.append(g)
    return qs, gs


def test_weighted_crc_equals_unweighted_with_unit_weights():
    from kggse.conformal import crc_lambda, crc_lambda_weighted
    qs, gs = _toy()
    for alpha in (0.1, 0.2, 0.3):
        lam, ok = crc_lambda(qs, gs, alpha)
        lw, okw = crc_lambda_weighted(qs, gs, np.ones(len(qs)), np.ones(5), alpha)
        assert np.allclose(lw, lam) and bool(okw.all()) == ok


def test_weighted_crc_heavier_target_weight_is_more_conservative():
    from kggse.conformal import crc_lambda_weighted
    qs, gs = _toy()
    lw, _ = crc_lambda_weighted(qs, gs, np.ones(len(qs)), np.array([0.5, 1.0, 5.0]), 0.3)
    assert lw[0] <= lw[1] <= lw[2]                      # 目標點權重越大，B·w(x) 項越大 → λ 不會變小
    # 把權重集中在「難」的校準點 → λ 變大
    hard = np.array([0.0 if max(q, key=q.get) in g else 1.0 for q, g in zip(qs, gs)])
    l_eq, _ = crc_lambda_weighted(qs, gs, np.ones(len(qs)), np.ones(1), 0.3)
    l_hard, _ = crc_lambda_weighted(qs, gs, 1 + 4 * hard, np.ones(1), 0.3)
    assert l_hard[0] >= l_eq[0]


def test_shift_weights_detects_shift_and_prior_correction():
    import t1_weighted_crc as W
    rng = np.random.default_rng(0)
    X = np.vstack([rng.normal(0, 1, (80, 3)), rng.normal(1.5, 1, (40, 3))])
    is_t = np.array([False] * 80 + [True] * 40)
    w, auc = W.shift_weights(X, is_t)
    assert auc > 0.75 and w[is_t].mean() > w[~is_t].mean()
    X0 = rng.normal(0, 1, (120, 3))
    w0, auc0 = W.shift_weights(X0, is_t)
    assert 0.3 < auc0 < 0.7 and 0.5 < np.median(w0) < 2.0          # 沒有轉移 → 權重約為 1


# ---- 滾動驗證 ----
def test_rolling_settings_and_run_ids():
    import t1_rolling as R
    assert R.EXPS["p0"]["settings"] == ["box_d64", "box_d128", "point_d128", "point_d256"]
    assert R.SETTINGS["box_d64"] == ("box", 64) and R.SETTINGS["point_d256"] == ("point", 256)
    assert R.run_id("F2", "box_d64", 1) == "t1r_F2_box_d64_s1"
    assert set(R.SEEDS) == {20261127, 1, 2}
    assert R.REPRO == {"box_d64": "t1_box2_phi_a_b_c_val", "point_d256": "t1_a1_2_phi_neg_val"}


def test_rolling_cfg_only_changes_d_seed():
    import t1_rolling as R
    from train_t1 import load_config
    for s, (base, d) in R.SETTINGS.items():
        cfg = R.make_cfg(s, "F1", 1)
        ref = load_config(str(ROOT / R.BASE_CFG[base]))
        assert cfg["seed"] == 1 and cfg["run_id"] == f"t1r_F1_{s}_s1"
        assert cfg["model"]["d"] == (d if d is not None else ref["model"]["d"])
        assert cfg["loss"] == ref["loss"] and cfg["train"] == ref["train"]
        assert {k: v for k, v in cfg["model"].items() if k != "d"} == {k: v for k, v in ref["model"].items() if k != "d"}


def test_rolling_evaluate_scores_toy(monkeypatch):
    import t1_rolling as R
    tune = [{"case_id": f"t{i}", "event_date": "2015-05-01", "gold_specific": ["a"]} for i in range(20)]
    ev = [{"case_id": f"e{i}", "event_date": "2016-05-01", "gold_specific": ["a", "b"] if i % 2 else ["b"], "source": "osha"}
          for i in range(10)]
    monkeypatch.setattr(R, "fold_parts", lambda f: {"train": [], "tune": tune, "eval": ev})
    st = {c["case_id"]: {"a": 2.0, "b": 0.0, "c": -1.0} for c in tune}
    se = {c["case_id"]: {"a": 1.0, "b": 1.5, "c": -1.0} for c in ev}
    m, per = R.evaluate_scores(st, se, "F9", tail={"b"})
    assert m["k"] == 1 and len(per) == 10
    assert m["topk"]["ex_f1"] == pytest.approx(np.mean([2 / 3 if i % 2 else 1.0 for i in range(10)]))
    assert m["topk"]["tail_f1"] == pytest.approx(1.0)
    assert 0 <= m["crc"]["fnr"] <= 1 and m["crc"]["avg_size"] >= 1


def test_train_t1_fit_is_shared_and_defaults_unchanged():
    import inspect, train_t1
    src = inspect.getsource(train_t1.main)
    assert "return fit(cfg, data, run, args.device, t0)" in src
    sig = inspect.signature(train_t1.fit)
    assert sig.parameters["split_names"].default == train_t1.SPLITS == ("train", "val_tune", "calib")
    dsig = inspect.signature(train_t1.Data.__init__)
    assert dsig.parameters["case_files"].default is None and dsig.parameters["scorer_kw"].default is None


def test_rolling_repro_recorded_if_available():
    """F2、種子 20261127 的 BOX d64 應逐 epoch 重現第一階段（若結果檔已產生就檢查）。"""
    f = ROOT / "results" / "p2" / "rolling" / "p0.json"
    if not f.exists():
        pytest.skip("p0.json 尚未產生")
    d = json.loads(f.read_text(encoding="utf-8"))
    r = d["repro"].get("box_d64")
    if r and r.get("available"):
        assert r["identical"] is True


# ---- P2：X_hard 與結構盒子 ----
def test_x_hard_drops_only_cause_section():
    import t1_p2_extra as E
    x = "案名：a\n行業：b\n災害類型：c（代碼 1）\n媒介物：d\n發生經過：e\n原因分析：f"
    assert E.x_hard(x) == "案名：a\n行業：b\n災害類型：c（代碼 1）\n媒介物：d\n發生經過：e"
    assert E.x_hard("案名：a\n發生經過：e") == "案名：a\n發生經過：e"


def test_struct_chapter_key():
    import t1_p2_extra as E
    assert E.chapter_of({"chapter": "第二章 結構部分 / 第二節 容許應力"}) == "第二章 結構部分"
    assert E.chapter_of({"chapter": ""}) == "" and E.chapter_of({}) == ""

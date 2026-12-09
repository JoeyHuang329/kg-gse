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


# ---- 2.3 切分、匯出 guard、輸入 ----
P2 = ROOT / "data" / "processed" / "v1_p2"
need_p2 = pytest.mark.skipif(not (P2 / "splits_p2.json").exists(), reason="本機沒有 v1_p2（make_splits_p2.py）")


def test_split_order_rules():
    import make_splits_p2 as M
    test = [f"c{i:03d}" for i in range(10)]
    rest = M.rest_order(test, ["c001", "c005"], seed=7)
    assert sorted(rest) == sorted(set(test) - {"c001", "c005"}) and rest == M.rest_order(list(reversed(test)), ["c005", "c001"], seed=7)
    v = M.val60_order(test, ["c009", "c002"], n=5, seed=7)
    assert v[:2] == ["c009", "c002"] and len(v) == 5 and len(set(v)) == 5
    with pytest.raises(SystemExit):
        M.val60_order(test, ["zzz"], n=5)


@need_p2
def test_p2_split_files():
    from kggse.t3 import load_jsonl
    sp = json.loads((P2 / "splits_p2.json").read_text(encoding="utf-8"))
    rest = sp["test_rest_218"]["case_ids"]
    t150 = {c["case_id"] for c in load_jsonl(ROOT / "data" / "processed" / "v1" / "test_t3_150.jsonl")}
    test = {c["case_id"] for c in load_jsonl(ROOT / "data" / "processed" / "v1" / "test.jsonl")}
    assert len(rest) == 218 == len(set(rest)) and not set(rest) & t150 and set(rest) | t150 == test
    assert [c["case_id"] for c in load_jsonl(P2 / "test_rest_218.jsonl")] == rest
    import yaml
    com = yaml.safe_load((ROOT / "configs" / "t3" / "common.yaml").read_text(encoding="utf-8"))
    com2 = yaml.safe_load((ROOT / "configs" / "t3" / "common_p2.yaml").read_text(encoding="utf-8"))
    assert com2["val60_ids"] == sp["val60"]["case_ids"] and com2["val60_ids"][:20] == com["val_cases_ids"]
    assert {k: v for k, v in com2.items() if k != "val60_ids"} == com          # 其餘設定與第一階段相同


def test_export_only_guard(monkeypatch, tmp_path):
    from kggse.stages import common as CM
    lock = {"stages": [{"stage": "t1"}], "run_ids": {"t1": "t1_test"}}
    monkeypatch.setattr(CM, "read_lock", lambda: lock)
    monkeypatch.setattr(CM, "verify_aux_manifests", lambda l, s=None: [])
    monkeypatch.setattr(CM, "ROOT", tmp_path)
    (tmp_path / "runs" / "t1_test").mkdir(parents=True)
    (tmp_path / "runs" / "t1_test" / "meta.json").write_text('{"status": "done"}', encoding="utf-8")
    CM.guard_split("test", run_id="t1_export_p2")                                   # 通過
    for split, limit in (("test_t3_150", None), ("test", 3)):
        with pytest.raises(SystemExit):
            CM.guard_split(split, limit, run_id="t1_export_p2")
    lock["stages"].append({"stage": "p2"})
    with pytest.raises(SystemExit, match="p2 已鎖定"):
        CM.guard_split("test", run_id="t1_export_p2")
    lock["stages"].pop()
    (tmp_path / "runs" / "t1_test" / "meta.json").write_text('{"status": "running"}', encoding="utf-8")
    with pytest.raises(SystemExit, match="尚未完成"):
        CM.guard_split("test", run_id="t1_export_p2")
    with pytest.raises((SystemExit, OSError)):                                    # 其他 run_id 走一般 guard（這裡的假 ROOT 沒有設定檔）
        CM.guard_split("test", run_id="t1_export_other")


def test_make_t3_inputs_p2_refuses_t150(monkeypatch):
    import make_t3_inputs as MI
    monkeypatch.setattr(MI, "read_lock", lambda: {"stages": [{"stage": "t1"}, {"stage": "t3"}]})
    with pytest.raises(SystemExit, match="不重寫"):
        MI.check_p2_test("test_t3_150")
    monkeypatch.setattr(MI, "read_lock", lambda: {"stages": [{"stage": "t1"}, {"stage": "t3"}, {"stage": "p2"}]})
    with pytest.raises(SystemExit, match="p2 已鎖定"):
        MI.check_p2_test("test_rest_218")


@pytest.mark.skipif(not (ROOT / "data" / "interim" / "frozen_aux" / "t3p2_inputs.SHA256SUMS").exists(), reason="沒有 t3p2 清單")
def test_t3p2_manifests_verify_and_no_gold():
    from kggse.frozen_aux import read_manifest, verify_list
    fa = ROOT / "data" / "interim" / "frozen_aux"
    for m in ("t3p2_inputs.SHA256SUMS", "t3p2_sources.SHA256SUMS", "t3_inputs.SHA256SUMS"):
        n, bad = verify_list(fa / m, ROOT)
        assert n and not bad, (m, bad[:3])
    files = read_manifest(fa / "t3p2_inputs.SHA256SUMS")
    assert "configs/t3/common.yaml" not in files and "configs/t3/common_p2.yaml" in files
    assert all(f in files for f in read_manifest(fa / "t3_inputs.SHA256SUMS") if f != "configs/t3/common.yaml")
    rows = [json.loads(l) for l in (ROOT / "data/interim/t3/test_rest_218/cases.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 218 and not any(k.startswith("gold") for r in rows for k in r)
    g1 = [json.loads(l)["case_id"] for l in (ROOT / "data/interim/t3/test_rest_218/cand_g1.jsonl").read_text(encoding="utf-8").splitlines()]
    assert g1 == [r["case_id"] for r in rows]


# ---- 2.4 事後過濾、B8C／B12C ----
def _judged():
    return {"citations": [{"raw": "a", "status": "VALID", "id": "X/a1", "in_gold": True},
                          {"raw": "b", "status": "VALID", "id": "X/a2", "in_gold": False},
                          {"raw": "c", "status": "H1", "why": "ARTICLE_NOT_IN_ANY_VERSION"},
                          {"raw": "d", "status": "H2", "why": "x"}, {"raw": "e", "status": "OUT_OF_SCOPE"}],
            "n_cited": 5, "n_valid": 2, "n_h1": 1, "n_h2": 1, "n_out_of_scope": 1, "n_not_in_gold": 1,
            "pred": ["X/a1", "X/a2"], "parse_failure": False}


def test_filter_citations_modes():
    from kggse.t3 import filter_citations
    j = _judged()
    n = filter_citations(j, "none")
    assert {k: n[k] for k in ("n_cited", "n_h1", "n_h2", "pred", "n_not_in_gold")} == \
        {"n_cited": 5, "n_h1": 1, "n_h2": 1, "pred": ["X/a1", "X/a2"], "n_not_in_gold": 1} and n["n_filtered"] == 0
    u = filter_citations(j, "universe")
    assert u["n_h1"] == u["n_h2"] == u["n_out_of_scope"] == 0 and u["n_cited"] == 2 and u["n_filtered"] == 3
    assert u["pred"] == j["pred"] and u["n_not_in_gold"] == j["n_not_in_gold"]          # P／R／F1 與不在 gold 不變
    assert (u["pre_n_h1"], u["pre_n_h2"]) == (1, 1) and {d["raw"] for d in u["dropped"]} == {"c", "d", "e"}
    s = filter_citations(j, "set", {"X/a2"})
    assert s["pred"] == ["X/a2"] and s["n_h1"] == s["n_h2"] == 0 and s["n_filtered"] == 4 and s["n_not_in_gold"] == 1
    e = filter_citations(j, "set", set())
    assert e["pred"] == [] and e["parse_failure"] is False                            # 全部丟掉＝空集合，不是解析失敗
    with pytest.raises(ValueError):
        filter_citations(j, "set")


def test_card_fn_b8c_top15_by_q():
    import run_t3 as R
    g1c = {"c": [{"id": f"a{i}", "q": i / 100} for i in range(20)]}
    f = R.make_card_fn("b12c", g1c, {"c": ["r1", "r2"]})
    ids = f({"case_id": "c"})
    assert len(ids) == 15 and ids[0] == "a19" and ids[-1] == "a5"
    assert R.make_card_fn("b8", g1c, {"c": ["r1", "r2"]})({"case_id": "c"}) == ["r1", "r2"]
    assert R.make_card_fn("b8c", {"c": []}, {})({"case_id": "c"}) == []


T3S = ROOT / "data" / "interim" / "t3_scores" / "test"


@pytest.mark.skipif(not (T3S / "t3_b8_test.jsonl").exists() or not (ROOT / "runs" / "t3_b8_test").exists(), reason="沒有第一階段的逐案檔")
def test_score_t3_filter_none_regression_and_universe(tmp_path):
    import subprocess
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "score_t3.py"), "--runs", "t3_b8_test", "t3_b12_test",
                        "--gold-split", "test_t3_150", "--first", "150", "--per-case-dir", str(tmp_path)],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-500:]
    for rid in ("t3_b8_test", "t3_b12_test"):                                          # none＝第一階段表 4 的逐案檔（逐位元）
        assert (tmp_path / f"{rid}.jsonl").read_bytes() == (T3S / f"{rid}.jsonl").read_bytes()
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "score_t3.py"), "--runs", "t3_b8_test", "--gold-split",
                        "test_t3_150", "--first", "150", "--filter", "universe", "--per-case-dir", str(tmp_path),
                        "--out", str(tmp_path / "f.json")], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-500:]
    f = json.loads((tmp_path / "f.json").read_text(encoding="utf-8"))["t3_b8_test_F"]
    assert f["h1_rate"] == 0 and f["h2_rate"] == 0 and f["pre_h1"] == 9
    rows = [json.loads(l) for l in (tmp_path / "t3_b8_test_F.jsonl").read_text(encoding="utf-8").splitlines()]
    assert all(x["n_h1"] == 0 and x["n_h2"] == 0 for x in rows)


# ---- 2.5 零成本事後結果 ----
def test_posthoc_helpers():
    import p2_posthoc as P
    qs = [{"a": 0.9, "b": 0.2}, {"a": 0.5, "c": 0.05}]
    golds = [{"a", "b"}, {"c"}]
    t = P.match_threshold(qs, golds, target=0.5)
    fnr, size = P.fnr_size(qs, golds, t)
    assert sum(fnr) / 2 <= 0.5 and t == 0.2                     # t＝0.2：第 1 案全中、第 2 案漏 c → 平均 0.5
    assert [P.group_of(x) for x in (0, 1, 2, 3, 10, 11)] == ["0", "1–2", "1–2", "3–10", "3–10", ">10"]
    pt, c = P.boot_ratio([1, 0, 1], [2, 1, 1], 200)
    assert pt == 0.5 and c[0] <= 0.5 <= c[1]


@pytest.mark.skipif(not (ROOT / "results" / "p2" / "posthoc_summary.json").exists(), reason="尚未產生")
def test_posthoc_outputs_marked_and_consistent():
    d = json.loads((ROOT / "results" / "p2" / "posthoc_summary.json").read_text(encoding="utf-8"))
    for f in ("t4f_posthoc_filter.md", "error_decomp.md", "matched_coverage.md", "tail_recall.md", "version_shift_recall.md"):
        txt = (ROOT / "results" / "p2" / f).read_text(encoding="utf-8")
        assert "事後" in txt and "來源" in txt
    t = d["t4f"]
    for k in ("P", "R", "F1", "not_in_gold"):                     # 過濾不改變引用品質的數字
        assert t["B8F"][k] == t["B8"][k] and t["B12F"][k] == t["B12"][k]
    assert t["B8F"]["h1"] == 0 and t["B8F"]["pre_h1"] == 9
    for m, e in d["error_decomp"].items():
        assert e["hit"] + e["s1_not_rrf50"] + e["s2_not_crc"] + e["s3_not_selected"] == e["n_gold"]
    assert d["version_shift"]["n_shift"] == 279
    mc = d["matched_coverage"]["t1_box_phi"]
    assert abs(mc["crc_test_size"] - 10.682) < 0.01 and abs(mc["crc_test_fnr"] - 0.119) < 0.001   # 與表 2 相同

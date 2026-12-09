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


# ---- 2.6 LLM 裁定器（假 provider，不呼叫 API） ----
def _judge_client(tmp_path, script, cap=1.0):
    from kggse.llm_client import LLMClient, Provider, Ledger

    class T:
        def __init__(self):
            self.calls = []

        def __call__(self, url, headers, body, timeout=120):
            self.calls.append(body)
            return script(body)
    t = T()
    p = Provider(name="claude_sonnet", kind="anthropic", base_url="https://x", model="m", api_key_env="K_JUDGE",
                 price_in=2.0, price_out=10.0, paid=True, omit_temperature=True)
    return LLMClient([p], Ledger(tmp_path / "l.jsonl"), tmp_path / "cache", cap_usd=cap, transport=t, sleep=lambda s: None), t


def _answer(body):
    import re as _re
    codes = _re.findall(r"\[(C\d+)\]", body["messages"][0]["content"])
    arr = [{"article_id": c, "label": "defensible" if i % 2 else "misuse", "reason": "x"} for i, c in enumerate(codes)]
    return 200, {}, {"content": [{"type": "text", "text": "答：" + json.dumps(arr, ensure_ascii=False)}],
                     "usage": {"input_tokens": 1000, "output_tokens": 100}}


def test_judge_blinding_dedup_and_order():
    import judge_citations as J
    items = [("A/a2", "條文二"), ("A/a1", "條文一"), ("A/a2", "條文二")]          # 跨方法重複
    b1 = J.blind_items("case-1", items)
    assert [x["code"] for x in b1] == ["C1", "C2"] and sorted(x["article_id"] for x in b1) == ["A/a1", "A/a2"]
    assert b1 == J.blind_items("case-1", list(reversed(items)))                     # 與輸入順序無關（確定性）
    u = J.build_user("案情文字", "gold 文字", b1)
    for name in ("G1", "B8", "B12", "g1v2", "b8c", "b12c", "method", "方法"):
        assert name not in u                                                         # 盲化：提示中沒有方法名
    assert "A/a1" not in u                                                           # 只給代號與條文文字


def test_judge_parse_labels():
    import judge_citations as J
    t = '前言 [{"article_id": "C1", "label": "Misuse", "reason": "r"}, {"article_id": "C9", "label": "misuse"},' \
        ' {"article_id": "C2", "label": "bogus"}] 後記'
    assert J.parse_labels(t, ["C1", "C2"]) == {"C1": {"label": "misuse", "reason": "r"}}
    assert J.parse_labels("沒有 JSON", ["C1"]) == {}


def test_judge_budget_stop_and_resume(monkeypatch, tmp_path):
    import judge_citations as J
    monkeypatch.setenv("K_JUDGE", "k")
    units = [{"case_id": f"c{i}", "user": J.build_user(f"案{i}", "g", J.blind_items(f"c{i}", [(f"A/a{i}", "t"), ("B/a1", "u")])),
              "blinded": J.blind_items(f"c{i}", [(f"A/a{i}", "t"), ("B/a1", "u")])} for i in range(5)]
    cl, t = _judge_client(tmp_path, _answer, cap=0.02)                              # 實付每次 0.003；預檢以 max_tokens 上限估 0.015 → 只夠前 2 案
    out = tmp_path / "o.jsonl"
    st = J.run_units(cl, "sys", units, out, True, "judge_test")
    assert st["stopped"] and 0 < st["n_done"] < 5                                   # 預算用完即停，已完成的照寫
    rows = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines()]
    assert [r["case_id"] for r in rows] == [f"c{i}" for i in range(len(rows))]    # 依固定順序
    assert all(x["label"] in ("misuse", "defensible") for r in rows for x in r["items"])
    n_calls = len(t.calls)
    cl.cap_usd = 10.0
    st2 = J.run_units(cl, "sys", units, out, True, "judge_test")                    # 續跑：只跑剩下的
    assert st2["n_done"] == 5 and not st2["stopped"] and len(t.calls) == n_calls + (5 - len(rows))


def test_judge_validation_stats():
    import judge_citations as J
    r1 = {"H1": "misuse", "H2": "defensible", "H3": "defensible", "H4": "undecidable"}
    judge = {"H1": "misuse", "H2": "defensible", "H3": "misuse", "H4": None}
    s = J.validation_stats(judge, r1, None)
    assert s["n_compared"] == 3 and s["n_judge_missing"] == 1 and abs(s["agreement_3"] - 2 / 3) < 1e-9
    assert "rater2" not in s and s["kappa_binary"] is not None
    assert J.gate_text(0.65).startswith("κ ≥") and "附錄" in J.gate_text(0.5) and "不做" in J.gate_text(0.2)


# ---- 2.7 p2 鎖定機制 ----
FP2 = ROOT / "configs" / "final_p2"


def test_lock_final_p2_dry_run_refuses_tbd():
    import subprocess
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "lock_final.py"), "--stage", "p2", "--dry-run"],
                       capture_output=True, text=True, cwd=ROOT)
    txt = (ROOT / "configs" / "final_p2" / "t3p2_g1v2_rest.yaml").read_text(encoding="utf-8")
    if "TBD" in txt:
        assert r.returncode != 0 and "TBD" in (r.stderr + r.stdout)


@pytest.mark.skipif(not (ROOT / "results" / "TEST_LOCK.json").exists()
                    or not (ROOT / "data" / "interim" / "frozen_aux" / "t3p2_inputs.SHA256SUMS").exists(), reason="沒有鎖定檔或 p2 清單")
def test_lock_final_p2_build_keeps_t1_t3(tmp_path, monkeypatch):
    import shutil
    import lock_final as LF
    d = tmp_path / "final_p2"
    d.mkdir()
    for f in FP2.glob("*.yaml"):
        shutil.copy(f, d / f.name)
    for f in d.glob("*.yaml"):                                       # 模擬階段 1 填好 TBD
        f.write_text(f.read_text(encoding="utf-8").replace("q_end: TBD", "q_end: 0.3").replace("min_k: TBD", "min_k: 1")
                     .replace("max_k: TBD", "max_k: 8"), encoding="utf-8")
    monkeypatch.setitem(LF.STAGES, "p2", {**LF.STAGES["p2"], "dir": str(d)})
    before = json.loads(LF.LOCK.read_text(encoding="utf-8"))
    if any(s.get("stage") == "p2" for s in before.get("stages", [])):
        pytest.skip("p2 已鎖定")
    L = LF.build("p2")
    for k in ("configs", "run_ids", "aux_manifests"):
        assert all(L[k].get(kk) == vv for kk, vv in before[k].items())          # t1、t3 的項目不變
    assert L["stages"][:len(before["stages"])] == before["stages"] and L["stages"][-1]["stage"] == "p2"
    assert L["locked_at"] == before["locked_at"]
    assert set(L["stages"][-1]["run_ids"].values()) == {(__import__("yaml").safe_load(f.read_text(encoding="utf-8")))["run_id"]
                                                        for f in d.glob("t3p2_*.yaml")}
    assert "eval_p2.yaml" in L["stages"][-1]["configs"]
    (d / "t3p2_g1_rest.yaml").write_text((d / "t3p2_g1_rest.yaml").read_text(encoding="utf-8").replace(
        "lock_stage: p2_g1_rest", "lock_stage: p2_b8_rest"), encoding="utf-8")
    with pytest.raises(SystemExit, match="不對應"):
        LF.build("p2")


@pytest.mark.skipif(not (ROOT / "results" / "TEST_LOCK.json").exists(), reason="沒有 TEST_LOCK")
def test_p2_test_runs_refused_before_p2_lock():
    from kggse.stages.common import guard_split, read_lock
    if any(s.get("stage") == "p2" for s in (read_lock() or {}).get("stages", [])):
        pytest.skip("p2 已鎖定")
    import yaml
    for f in sorted(FP2.glob("t3p2_*.yaml")):
        y = yaml.safe_load(f.read_text(encoding="utf-8"))
        with pytest.raises(SystemExit):
            guard_split(y["split"], None, lock_config=f"configs/final_p2/{f.name}", stage=y["lock_stage"], run_id=y["run_id"],
                        mode="resume")


def test_final_p2_configs_consistent():
    import yaml
    ev = yaml.safe_load((FP2 / "eval_p2.yaml").read_text(encoding="utf-8"))
    cfgs = {yaml.safe_load(f.read_text(encoding="utf-8"))["run_id"]: yaml.safe_load(f.read_text(encoding="utf-8"))
            for f in FP2.glob("t3p2_*.yaml")}
    for w, m in ev["run_ids"].items():
        for meth, rid in m.items():
            assert rid in cfgs and cfgs[rid]["method"] == meth.replace("t3p2_", "")
            assert cfgs[rid]["split"] == ("test_rest_218" if w == "rest" else "test_t3_150")
            assert cfgs[rid]["common"] == "configs/t3/common_p2.yaml"
    for rid, c in cfgs.items():
        if c["method"] in ("g1v2", "b11v2", "g1v2a1q"):
            assert c["eta"] == (0 if c["method"] == "b11v2" else 4)
    assert ev["judge"]["kappa_main"] == 0.6 and ev["judge"]["kappa_run_min"] == 0.4
    assert [c["id"] for c in ev["main_comparisons"]] == ["P1", "P2", "P3"] and ev["main_comparisons"][2]["margin"] == 0.05


# ---- 2.8 Colab P2 ----
def test_val60_grid_configs_match_74():
    import yaml
    t = json.loads((ROOT / "results" / "p2" / "qend_calibration.json").read_text(encoding="utf-8"))["t_star"]
    cfgs = [yaml.safe_load(f.read_text(encoding="utf-8")) for f in sorted((ROOT / "configs" / "t3p2").glob("g1v2_*_val60.yaml"))]
    got = sorted((c["grid_setting"], c["min_k"], c["q_end"], c["max_k"]) for c in cfgs)
    qs = [t, 0.2, 0.3]
    qs = sorted({*qs}, reverse=True) if len(set(qs)) == 3 else [t] + [q for q in (0.2, 0.3, 0.1) if q != t][:2]
    want = sorted([(i + 1, 0, q, 8) for i, q in enumerate(sorted(set(qs), reverse=True))] +
                  [(i + 4, 1, q, 8) for i, q in enumerate(sorted(set(qs), reverse=True))] + [(7, 1, t, 2)])
    assert got == want
    for c in cfgs:
        assert c["split"] == "val_tune" and c["inputs"] == "data/interim/t3/val60" and c["eta"] == 4 and c["method"] == "g1v2"
        assert c["run_id"].startswith("t3p2_g1v2_") and c["run_id"].endswith("_p2val")
    nb = (ROOT / "notebooks" / "colab_t3.md").read_text(encoding="utf-8")
    for c in cfgs:
        assert c["run_id"] in nb                                                    # 打包的預期清單
        assert f"'{c['run_id'][5:-6]}'" in nb                                       # P2-3 的設定名（configs/t3p2/<名>_val60.yaml）
        assert (ROOT / "configs" / "t3p2" / f"{c['run_id'][5:-6]}_val60.yaml").exists()
    m68 = (ROOT / "docs" / "plans" / "68_Colab時期執行手冊_val到test交付.md").read_text(encoding="utf-8")
    order_nb = [nb.index(k) for k in ("**P2-1：", "**P2-2：", "**P2-3：", "**P2-4：", "**P2-5／")]
    order_68 = [m68.index(k) for k in ("P2-1", "P2-2", "P2-3", "P2-5")]
    assert order_nb == sorted(order_nb) and order_68 == sorted(order_68) and "附錄 C" in m68


# ---- 2.9 滾動驗證準備 ----
def test_rolling_f1_parts_rule():
    import rolling_folds as RF
    cs = ([{"case_id": f"a{i}", "event_date": "2014-09-01", "dup_group": f"a{i}"} for i in range(3)] +
          [{"case_id": f"b{i}", "event_date": "2015-05-01", "dup_group": f"g{i // 2}"} for i in range(10)] +
          [{"case_id": f"c{i}", "event_date": "2016-03-01", "dup_group": f"c{i}"} for i in range(4)])
    p = RF.f1_parts(cs, seed=1, frac=0.2)
    assert {c["case_id"] for c in p["eval"]} == {f"c{i}" for i in range(4)}
    assert all(c["event_date"].startswith("2015") for c in p["tune"]) and len({c["dup_group"] for c in p["tune"]}) == 1   # 5 組的 20%
    assert not {c["dup_group"] for c in p["tune"]} & {c["dup_group"] for c in p["train"]}
    assert len(p["train"]) + len(p["tune"]) + len(p["eval"]) == len(cs)
    assert p == RF.f1_parts(list(reversed(cs)), seed=1, frac=0.2) or \
        {k: sorted(c["case_id"] for c in v) for k, v in p.items()} == \
        {k: sorted(c["case_id"] for c in v) for k, v in RF.f1_parts(list(reversed(cs)), seed=1, frac=0.2).items()}


@pytest.mark.skipif(not (ROOT / "results" / "p2" / "rolling" / "folds_summary.json").exists(), reason="尚未產生")
def test_rolling_summary_no_test_and_f2_identical():
    d = json.loads((ROOT / "results" / "p2" / "rolling" / "folds_summary.json").read_text(encoding="utf-8"))
    f2 = d["folds"]["F2"]["parts"]
    assert all(f2[p]["identical_to_v1_candidates"] for p in ("train", "tune", "eval"))   # Scorer 覆寫不改變原本行為
    f1 = d["folds"]["F1"]["parts"]
    assert set(f1["eval"]["years"]) == {"2016"} and set(f1["tune"]["years"]) == {"2015"}
    assert max(int(y) for p in f1.values() for y in p["years"]) <= 2016                       # 不含 val／calib／test


# ---- P14-1 val60 選擇規則（74 §3.2）----
def test_p2val_select_rule():
    import summarize_p2val as SV
    mk = lambda s, f, k, q, m=8: {"setting": s, "f1": f, "min_k": k, "q_end": q, "max_k": m}
    rows = [mk(1, .5308, 0, .3), mk(2, .6160, 0, .2), mk(3, .6164, 0, .1), mk(4, .5625, 1, .3),
            mk(5, .6091, 1, .2), mk(6, .6122, 1, .1), mk(7, .5662, 1, .3, 2)]
    sel = SV.select(rows)
    assert sel["tied"] == [2, 3, 5, 6] and sel["chosen"]["setting"] == 5 and not sel["k2_replaces"]
    rows[-1]["f1"] = .6364                                                     # 最佳＋0.02 → 設定 7 取代
    assert SV.select(rows)["chosen"]["setting"] == 7
    rows[-1]["f1"] = .62
    rows[4]["f1"] = .60                                                        # 差 0.0164 > 0.01 → 設定 5 出局
    assert SV.select(rows)["chosen"]["setting"] == 6


def test_score_t3_gold_source_val60():
    import score_t3 as ST
    assert ST.gold_source("val60").name == "val_tune.jsonl" and ST.gold_source("val60").parent.name == "v1"
    assert ST.gold_source("test_rest_218").parent.name == "v1_p2"
    assert ST.gold_source("test_t3_150").name == "test_t3_150.jsonl"


def test_final_p2_selected_params_and_notebook_guard():
    import yaml
    for f in ("t3p2_g1v2_rest", "t3p2_g1v2_t150", "t3p2_b11v2_rest", "t3p2_b11v2_t150", "t3p2_g1v2a1q_rest"):
        c = yaml.safe_load((ROOT / "configs" / "final_p2" / f"{f}.yaml").read_text(encoding="utf-8"))
        assert (c["q_end"], c["min_k"], c["max_k"]) == (0.2, 1, 8)
        assert c["eta"] == (0 if "b11v2" in f else 4)                            # B11v2＝η 0 的消融
    nb = (ROOT / "notebooks" / "colab_t3.md").read_text(encoding="utf-8")
    assert "**P2-0：" in nb and nb.index("**P2-0：") < nb.index("**P2-3：")
    assert nb.count("os.path.islink('/content/kg-gse/runs')") >= 3              # P2-0、P2-3、P2-4

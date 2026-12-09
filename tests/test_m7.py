"""M7 統計管線（evaluate.py、make_tables 用到的 CI 函式）：合成資料上的方向、Holm、比例型比較、2×2 的 n < 10 規則。"""
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import evaluate as E  # noqa: E402

EV = yaml.safe_load((ROOT / "configs" / "final" / "eval.yaml").read_text(encoding="utf-8"))


def write(d: Path, m: str, s: str, rows):
    (d / f"per_case_{m}_{s}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def rows(f1, tail, src="osha", per="le2018", n=40):
    return [{"case_id": str(i), "f1": f1 if i % 4 else f1 / 2, "fnr": 0.1, "size": 3, "tail_tp": tail, "tail_fp": 1, "tail_fn": 1,
             "f1_consistent": f1, "source": src if i % 10 else "taichung", "period": per if i % 10 else "ge2019"} for i in range(n)]


def test_main_comparisons_direction_holm_and_ratio(tmp_path):
    good = {"t1_box_phi": (0.8, 2), "t1_b1": (0.3, 0), "t1_a15_phi": (0.4, 0), "t1_a1_phi": (0.5, 0)}
    for m in EV["t1"]["methods_primary"] + EV["t1"]["methods_exploratory"]:
        f1, tl = good.get(m, (0.2, 0))
        for s in ("topk", "crc"):
            write(tmp_path, m, s, rows(f1, tl))
    g1 = [{"case_id": str(i), "n_not_in_gold": 0, "n_valid": (1 if i % 3 else 0)} for i in range(40)]
    b8 = [{"case_id": str(i), "n_not_in_gold": 2, "n_valid": 3} for i in range(40)]
    r = E.main_comparisons(EV, tmp_path, {"t3_g1": g1, "t3_b8": b8}, 500, 1)["comparisons"]
    assert all(v["holm_reject"] and v["direction_as_hypothesized"] for v in r.values())
    assert r["3"]["a"] == 0 and abs(r["3"]["b"] - 2 / 3) < 1e-9 and r["3"]["n_cases_a_no_valid_citation"] == 14
    ex = E.exploratory(EV, tmp_path, 200, 1)
    cell = ex["c"]["t1_box_phi"]["topk"]
    assert cell["taichung×ge2019"]["n"] == 4 and not cell["taichung×ge2019"]["ci_reported"]      # n < 10：不報 CI
    assert cell["taichung×ge2019"]["ex_f1"]["ci"] is None and cell["osha×le2018"]["ci_reported"]


def test_t3_missing_comparison_reported_not_crash(tmp_path):
    for m in EV["t1"]["methods_primary"] + EV["t1"]["methods_exploratory"]:
        for s in ("topk", "crc"):
            write(tmp_path, m, s, rows(0.5, 1))
    r = E.main_comparisons(EV, tmp_path, {}, 200, 1)["comparisons"]
    assert r["3"]["status"] == "T3 結果未提供" and r["1"]["p"] is not None


def test_ratio_ci_skips_zero_denominators():
    out = E.ratio_ci([0, 1, 0], [0, 2, 0], 300, 1)
    assert out["value"] == 0.5 and out["n_valid_boot"] <= 300


def test_merge_h3_counts_wilson_kappa(tmp_path):
    import csv, subprocess
    key = tmp_path / "key.csv"
    with key.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f); w.writerow(["item_id", "method", "case_id", "cited_id"])
        for i, m in enumerate(["G1", "G1", "B8", "B8"], 1):
            w.writerow([f"H{i:02d}", m, "c", "x"])
    def rater(p, js):
        with p.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f); w.writerow(["item_id", "judgment"])
            for i, j in enumerate(js, 1):
                w.writerow([f"H{i:02d}", j])
    rater(tmp_path / "r1.csv", ["真的誤用", "可辯護的合理引用", "真的誤用", "真的誤用"])
    rater(tmp_path / "r2.csv", ["真的誤用", "可辯護的合理引用", "真的誤用", "無法判斷"])
    out = tmp_path / "m.json"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "merge_h3.py"), "--key", str(key), "--rater1", str(tmp_path / "r1.csv"),
                    "--rater2", str(tmp_path / "r2.csv"), "--out", str(out), "--g1-sampled", "2"], check=True, capture_output=True)
    m = json.loads(out.read_text(encoding="utf-8"))
    assert m["by_method"]["B8"]["misuse"] == 2 and m["by_method"]["G1"]["defensible"] == 1 and m["kappa_n"] == 4
    assert 0 < m["kappa"] < 1 and m["by_method"]["B8"]["misuse_ci"][1] == 1.0
    assert m["by_method"]["G1"]["defensible_key_omission"] == 0
    with (tmp_path / "r3.csv").open("w", encoding="utf-8-sig", newline="") as f:      # 選填欄 key_omission（CC-36）
        w = csv.writer(f); w.writerow(["item_id", "judgment", "key_omission"])
        w.writerows([["H01", "可辯護的合理引用", "是"], ["H02", "可辯護的合理引用", "否"], ["H03", "真的誤用", "是"], ["H04", "可辯護的合理引用", ""]])
    subprocess.run([sys.executable, str(ROOT / "scripts" / "merge_h3.py"), "--key", str(key), "--rater1", str(tmp_path / "r3.csv"),
                    "--out", str(out), "--g1-sampled", "2"], check=True, capture_output=True)
    m = json.loads(out.read_text(encoding="utf-8"))
    assert m["by_method"]["G1"]["defensible_key_omission"] == 1 and m["by_method"]["B8"]["defensible_key_omission"] == 0
    assert m["kappa"] is None
    rater(tmp_path / "bad.csv", ["錯"])
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "merge_h3.py"), "--key", str(key), "--rater1", str(tmp_path / "bad.csv"),
                        "--out", str(out)], capture_output=True, text=True)
    assert r.returncode != 0


def test_qual3_pick_rule():
    import make_qual3
    g1 = {"a": {"pred": ["x"], "gold": ["y"]}, "b": {"pred": ["y"], "gold": ["y"]}, "c": {"pred": ["z"], "gold": ["z"]},
          "d": {"pred": ["w"], "gold": ["w"]}, "e": {"pred": ["v"], "gold": ["v"]}}
    qual = {k: {} for k in "abcde" if k != "c"}
    assert make_qual3.pick(list("abcde"), g1, qual) == ["b", "d", "e"]      # 依固定順序；需 G1 選對且有理由


def test_sample_h3_not_in_gold():
    import sample_h3
    assert sample_h3.not_in_gold([{"case_id": "a", "pred": ["x", "y"], "gold": ["y"]}, {"case_id": "b", "pred": [], "gold": ["z"]}]) \
        == [("a", "x")]


def test_representativeness_mapping_from_data():
    import representativeness as R
    cases = ([{"accident_code": 1, "accident_type": "墜落、滾落"}] * 3 + [{"accident_code": 1, "accident_type": "墜落"}] * 2
             + [{"accident_code": 21, "accident_type": "公路交通事故"}] * 2 + [{"accident_code": 418, "accident_type": "跌倒"}]
             + [{"accident_code": 9, "accident_type": "踏穿"}, {"accident_code": 9, "accident_type": "踩踏(踏穿)"}])
    m = R.build_mapping(cases)
    assert m["code_name"][1] == "墜落、滾落"            # 最常見名稱
    assert m["code_name"][21] == "公路交通事故"          # 資料為準，與標準表不同
    assert m["invalid_codes"] == [418]
    assert m["ties"] == {9: ["踏穿", "踩踏"]} and m["code_name"][9] == "踩踏"   # 同票取標準表一致者
    assert R.canon("墜落", None, m) == "墜落、滾落"      # 無代碼：名稱變體
    assert R.canon("跌倒", 418, m) == "未對應"           # 無效代碼改用名稱；資料中沒有「跌倒」的有效代碼
    assert {"code": 21, "data": "公路交通事故", "standard": "鐵路交通事故"} in R.mapping_vs_standard(m)


def test_same_period_hits_and_summary():
    import same_period_sources as S
    rk = {"B2": {"a": 3, "b": 60}, "B1": {"a": 70}, "RRF": {"a": 1, "b": 2}}
    h = S.case_hits(rk, {"a", "b"})
    assert h == {"B2": 1, "B1": 0, "RRF": 2}
    rows = [{"source": "osha", "split": "train", "n_gold": 2, "len": 100, "hits": h},
            {"source": "taichung", "split": "train", "n_gold": 1, "len": 50, "hits": {"B2": 1, "B1": 1, "RRF": 1}}]
    s = S.summarize(rows)
    assert s["osha"]["B2_R@50"] == 0.5 and s["osha"]["RRF_R@50"] == 1.0
    assert s["taichung"]["ci_reported"] is False
    assert S.in_period({"event_date": "2015-01-01"}) and not S.in_period({"event_date": "2014-12-31"})


def test_paired_prf_and_t3_strata():
    a = [{"case_id": "x", "pred": ["p1"], "gold": ["p1", "p2"], "n_not_in_gold": 0, "n_valid": 1, "source": "osha", "period": "le2018"},
         {"case_id": "y", "pred": [], "gold": ["p3"], "n_not_in_gold": 0, "n_valid": 0, "source": "taichung", "period": "ge2019"}]
    b = [{"case_id": "x", "pred": ["p9"], "gold": ["p1", "p2"], "n_not_in_gold": 1, "n_valid": 1, "source": "osha", "period": "le2018"},
         {"case_id": "y", "pred": ["p3"], "gold": ["p3"], "n_not_in_gold": 0, "n_valid": 1, "source": "taichung", "period": "ge2019"}]
    P, R, F = E.prf(a)
    assert (P, R) == (1.0, 1 / 3)
    e = E.paired_prf(a, b, 200, 1)
    assert e["n"] == 2 and e["empty_a"] == 1 and e["empty_b"] == 0
    assert abs(e["p"]["diff"] - 0.5) < 1e-9 and e["p"]["ci"][0] <= e["p"]["ci"][1]
    st = E.t3_strata({"g": a}, 100, 1)
    assert st["g"]["osha×le2018"]["n"] == 1 and st["g"]["osha×ge2019"] == {"n": 0}
    assert st["g"]["taichung×ge2019"]["ci_reported"] is False and st["g"]["taichung×ge2019"]["not_in_gold"]["ci"] is None

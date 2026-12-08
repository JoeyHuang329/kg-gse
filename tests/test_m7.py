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

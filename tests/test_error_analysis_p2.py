"""P16-6（86 §3）：事後描述分析的單元測試（合成資料；不讀測試集）。"""
from __future__ import annotations
import json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import error_analysis_p2 as E  # noqa: E402


def _nodes(tmp_path):
    rows = [
        {"node_id": "L@2014", "type": "LawVersion", "law": "L", "version": "L@2014", "valid_from": "2014-07-01"},
        {"node_id": "L@2020", "type": "LawVersion", "law": "L", "version": "L@2020", "valid_from": "2020-01-01"},
    ]
    def art(v, k, c, deleted=False, text="雇主應設置護欄。"):
        return {"node_id": f"{v}/{k}", "type": "Article", "law": "L", "version": v, "key": k,
                "concept_id": c, "deleted": deleted, "text": text}
    rows += [art("L@2014", "a1", "c1", text="雇主應設置護欄，\n並加以維護。"), art("L@2014", "a2", "c2"),
             art("L@2014", "a3", "c3"), art("L@2014", "a4", "c4"), art("L@2014", "a5", "c5", text="雇主應設置護欄。"),
             art("L@2020", "a1", "c1", text="1   雇主應設置護欄並加以維護"),   # (a) 只差項次編號、標點與換行 → 內容相同
             art("L@2020", "a5", "c5", text="雇主應設置護欄及安全網。"),        # (a) 內容已修正
             art("L@2020", "a2", "c9"),             # (b) 條號在、概念不同（c2 改號到別處）
             art("L@2020", "a4", "c4", True)]       # (c) 已刪除；a3 不存在 → (c)
    p = tmp_path / "nodes.jsonl"
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    return p


def test_counterfactual_latest_categories(tmp_path):
    cases = [{"case_id": "x", "gold_specific": ["L@2014/a1", "L@2014/a2", "L@2014/a3"]},
             {"case_id": "y", "gold_specific": ["L@2014/a4", "L@2020/a1", "L@2014/a5"]}]
    cf = E.counterfactual_latest(cases, _nodes(tmp_path))
    assert (cf["a_same"], cf["b_other_concept"], cf["c_absent"]) == (3, 1, 2)
    assert cf["n_gold"] == 6 and cf["gold_already_latest"] == 1
    assert abs(cf["share_b_plus_c"] - 3 / 6) < 1e-12
    assert cf["a_same_text_amended"] == 1 and abs(cf["share_a_text_amended"] - 1 / 6) < 1e-12


def test_norm_text_ignores_paragraph_numbers_space_and_punctuation():
    assert E.norm_text("1   雇主對於\n前項，應…。\n2   但書（略）") == E.norm_text("雇主對於前項應但書略")
    assert E.norm_text("一．五公尺") == E.norm_text("一.五公尺") == "一五公尺"
    assert E.norm_text("第 12 條") == "第12條"                              # 行中的數字不是項次編號


def test_by_law_segments_match_error_decomposition():
    rows = [{"case_id": "x", "pred": ["A@1/a1"], "gold": ["A@1/a1", "A@1/a2", "B@1/a1", "B@1/a2"]}]
    rrf = {"x": ["A@1/a1", "A@1/a2", "B@1/a1"]}                      # B/a2 不在前 50
    crc = {"x": {"A@1/a1", "A@1/a2"}}                                # B/a1 在前 50、不在 CRC；A/a2 在 CRC 沒被選
    out = {r["law"]: r for r in E.by_law(rows, rrf, crc)}
    assert out["A"]["recall"] == 0.5 and out["A"]["in_crc_not_selected"] == 0.5
    assert out["B"]["not_in_top50"] == 0.5 and out["B"]["in_top50_not_in_crc"] == 0.5
    tot = out["全部"]
    assert tot["n_gold"] == 4 and abs(tot["recall"] + tot["in_crc_not_selected"] + tot["not_in_top50"]
                                       + tot["in_top50_not_in_crc"] - 1) < 1e-12


def test_by_type_groups_small_types_into_other():
    mk = lambda cid, pred, gold: {"case_id": cid, "pred": pred, "gold": gold, "n_cited": len(pred), "n_valid": len(pred),
                                  "n_not_in_gold": len(set(pred) - set(gold)), "n_h1": 0, "n_h2": 0,
                                  "parse_failure": False, "seconds": 0.0}
    rows = [mk(f"c{i}", ["g"], ["g"]) for i in range(16)] + [mk("s0", ["h"], ["g"])]
    ctype = {**{f"c{i}": "墜落、滾落" for i in range(16)}, "s0": "感電"}
    out = {r["type"]: r for r in E.by_type({"M": rows}, ctype)}
    assert set(out) == {"墜落、滾落", "其他", "全部"}
    assert out["墜落、滾落"]["n_cases"] == 16 and out["墜落、滾落"]["M"]["cite_f1"] == 1.0
    assert out["其他"]["n_cases"] == 1 and out["其他"]["M"]["not_in_gold_rate"] == 1.0
    assert out["全部"]["n_cases"] == 17

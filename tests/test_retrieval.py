"""4-2a：候選全集、BM25、共現、RRF、句向量 CLI 的 test 保護（合成資料）。"""
import importlib.util
import math
from pathlib import Path

import pytest

from kggse.candidates import Universe, parent_role_excluded
from kggse.labels import LawIndex
from kggse.retrieval import BM25, Cooccurrence, rank, recall_at, rrf
from kggse.versions import VersionInfo, VersionRegistry

ROOT = Path(__file__).resolve().parents[1]


def vi(law, eff):
    return VersionInfo(law=law, effective_from=eff)


def make_index():
    reg = VersionRegistry()
    for v in (vi("設施規則", "2014-07-01"), vi("設施規則", "2020-03-02"), vi("職業安全衛生法", "2013-07-03"),
              vi("管理辦法", "2014-06-26")):
        reg.add(v)
    arts = {"設施規則@2014-07-01": {"a1": False, "a2": False, "a3": False},
            "設施規則@2020-03-02": {"a1": False, "a2": True, "a4": False},       # a2 刪除、a3 不存在、新增 a4
            "職業安全衛生法@2013-07-03": {"a6": False, "a23": False, "a26": False, "a45": False, "a6-1": False},
            "管理辦法@2014-06-26": {"a1": False}}
    lc = {"設施規則": "obligation", "職業安全衛生法": "parent", "管理辦法": "management"}
    eff = {"設施規則@2020-03-02": {"version": None, "articles": {"a4": "2021-01-01"}, "paragraphs": {}}}
    return LawIndex(reg, arts, {}, lc, eff)


def test_universe_filters_by_event_date_class_role():
    u = Universe(make_index())
    old = set(u.at("2018-05-01"))
    assert old == {"設施規則@2014-07-01/a1", "設施規則@2014-07-01/a2", "設施規則@2014-07-01/a3",
                   "職業安全衛生法@2013-07-03/a26", "職業安全衛生法@2013-07-03/a6-1"}   # a6 BASIS、a23 MANAGEMENT、a45 PENALTY 排除；管理辦法排除
    new = set(u.at("2020-06-01"))
    assert "設施規則@2020-03-02/a1" in new and not any(a.startswith("設施規則@2014") for a in new if a.endswith(("a1",)))
    assert "設施規則@2020-03-02/a2" not in new                     # 已刪除
    assert not any(a.endswith("/a4") for a in new)                 # CC-9：a4 2021-01-01 才施行、前一版本也沒有
    assert "設施規則@2020-03-02/a4" in set(u.at("2021-02-01"))
    assert u.why_not("設施規則@2014-07-01/a1", "2020-06-01") == "VERSION_MISMATCH"
    assert u.why_not("職業安全衛生法@2013-07-03/a23", "2018-01-01") == "PARENT_ROLE_MANAGEMENT"
    assert u.why_not("管理辦法@2014-06-26/a1", "2018-01-01") == "LAW_CLASS_management"
    assert u.combo_id("2018-05-01") == u.combo_id("2019-01-01") != u.combo_id("2020-06-01")
    assert parent_role_excluded("職業安全衛生法", "a51") == "BASIS" and parent_role_excluded("職業安全衛生法", "a6-1") is None


def test_bm25_ranks_matching_doc_first():
    ids = ["d1", "d2", "d3"]
    texts = ["雇主對於高度二公尺以上之開口應設置護欄", "雇主對於電氣設備應設置漏電斷路器", "雇主應使勞工戴用安全帽"]
    bm = BM25(ids, texts)
    s = bm.scores("勞工自開口墜落，未設置護欄")
    assert int(s.argmax()) == 0 and s[0] > s[1]
    s2 = bm.scores("漏電")
    assert int(s2.argmax()) == 1
    assert bm.scores("無關字串xyz").sum() == 0


def test_rrf_formula_and_rank_ties():
    r = rank(["b", "a", "c"], [1.0, 1.0, 0.5])
    assert r == {"a": 1, "b": 2, "c": 3}                          # 同分依 ID
    f = rrf({"m1": {"x": 1, "y": 2}, "m2": {"y": 1}}, k=60)
    assert math.isclose(f["x"], 1 / 61) and math.isclose(f["y"], 1 / 62 + 1 / 61)
    assert recall_at(["x", "y", "z"], {"y", "q"}, 2) == 0.5


def test_cooccurrence_uses_concepts_and_alpha():
    train = [{"gold_specific": ["L@1/a1"], "concepts": {"L@1/a1": "c1"}, "accident_code": 1, "agent_code": 411},
             {"gold_specific": ["L@1/a1"], "concepts": {"L@1/a1": "c1"}, "accident_code": 1, "agent_code": 411},
             {"gold_specific": ["L@1/a2"], "concepts": {"L@1/a2": "c2"}, "accident_code": 6, "agent_code": 999}]
    co = Cooccurrence(train, alpha=5)
    assert co.score("c1", 1, 411) > co.score("c2", 1, 411)
    pi = co.prior("c1")
    assert math.isclose(pi, (2 + 0.5) / (3 + 0.5 * 2))
    assert math.isclose(co.score("c1", 1, 411), 2 * math.log((2 + 5 * pi) / (2 + 5)))
    assert math.isfinite(co.score("c_new", None, None))            # train 沒出現的 concept、缺代碼也有限


def test_embed_refuses_test_splits():
    spec = importlib.util.spec_from_file_location("embed", ROOT / "scripts" / "embed.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    for s in ("test", "test_t3_60", "test_t3_150"):
        with pytest.raises(SystemExit):
            m.refuse_test(s)
    m.refuse_test("val_tune")
    assert m.QUERY_PREFIX.startswith("Instruct: 根據職業災害案情") and m.QUERY_PREFIX.endswith("Query: ")


def test_stratified_recall_and_decision_rule():
    from kggse.retrieval import stratified_recall
    rk = {"M": {"c1": ["a", "b", "c"], "c2": ["x", "y"]}}
    g = {"c1": {"a", "c"}, "c2": {"z"}}
    out = stratified_recall(rk, g, (1, 3))
    assert out["M"]["R@1"] == round((0.5 + 0) / 2, 4) and out["M"]["R@3"] == 0.5 and out["M"]["n_cases"] == 2
    tail_only = stratified_recall(rk, g, (3,), keep=lambda a: a == "c")
    assert tail_only["M"] == {"R@3": 1.0, "n_cases": 1}               # c2 在這層沒有 gold → 不計
    spec = importlib.util.spec_from_file_location("decide_retrieval", ROOT / "scripts" / "decide_retrieval.py")
    d = importlib.util.module_from_spec(spec); spec.loader.exec_module(d)
    assert d.decide(0.95, 0.955) == {"K": 30, "alpha": 0.1, "rrf_recall_at_K": 0.95}     # 差 < 1 點 → 30
    assert d.decide(0.88, 0.93) == {"K": 50, "alpha": 0.1, "rrf_recall_at_K": 0.93}
    assert d.decide(0.80, 0.85)["alpha"] == 0.2

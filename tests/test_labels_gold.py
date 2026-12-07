"""3-2：四層標籤（labels.build_gold）、B5 未涵蓋角色、引用核對（verify_case／summarize／門檻）。"""
import pytest
from kggse.citations import parse_citation_block
from kggse.labels import LawIndex, build_gold, resolve_ref, role_undecided
from kggse.versions import VersionRegistry, VersionInfo
from kggse.citation_verify import ArticleMatcher, verify_case, summarize, verify_thresholds, STATUSES

SET = "職業安全衛生設施規則"
PAR = "職業安全衛生法"


def _idx():
    reg = VersionRegistry()
    for law, eff in [(SET, "2014-07-01"), (SET, "2019-04-30"), (PAR, "2014-07-03"), ("營造安全衛生設施標準", "2014-06-26"),
                     ("職業安全衛生法施行細則", "2014-07-03")]:
        reg.add(VersionInfo(law=law, effective_from=eff, amended_on=eff, source_file=""))
    arts = {f"{SET}@2014-07-01": {"a21": False, "a224": False, "a281": False, "a9": True},
            f"{SET}@2019-04-30": {"a21": False, "a224": False, "a281": False, "a21-1": False},
            f"{PAR}@2014-07-03": {f"a{i}": False for i in range(1, 55)},
            "營造安全衛生設施標準@2014-06-26": {"a19": False, "a11-1": False},
            "職業安全衛生法施行細則@2014-07-03": {"a31": False}}
    concepts = {f"{SET}@2014-07-01": {"a281": "設施#c281"}, f"{SET}@2019-04-30": {"a281": "設施#c281"}}
    return LawIndex(reg, arts, concepts, {SET: "obligation", "營造安全衛生設施標準": "obligation", PAR: "parent",
                                          "職業安全衛生法施行細則": "parent", "勞工健康保護規則": "management"})


def refs(*blocks):
    return [r for b in blocks for r in parse_citation_block(b)]


def test_four_layers_and_version_binding():
    rs = refs("(職業安全衛生設施規則第281條第1項暨職業安全衛生法第6條第1項第5款)", "(營造安全衛生設施標準第19條)")
    g = build_gold(rs, "2018-05-01", _idx())
    assert g["gold_specific"] == sorted([f"{SET}@2014-07-01/a281", "營造安全衛生設施標準@2014-06-26/a19"])
    assert g["gold_specific_fine"] == [f"{SET}@2014-07-01/a281/p1"]
    assert g["gold_basis"] == [f"{PAR}@2014-07-03/a6/p1/s5"]
    assert g["concepts"][f"{SET}@2014-07-01/a281"] == "設施#c281" and g["unresolved"] == []
    g2 = build_gold(rs, "2020-01-01", _idx())                     # 事故日在新版之後 → 綁新版
    assert f"{SET}@2019-04-30/a281" in g2["gold_specific"]


def test_consistent_layer_only_from_verify_status():
    rs = refs("(職業安全衛生設施規則第281條)", "(職業安全衛生設施規則第224條)")
    a281, a224 = f"{SET}@2014-07-01/a281", f"{SET}@2014-07-01/a224"
    g = build_gold(rs, "2018-05-01", _idx(), {a281: ["SUSPECT_NUMBER", "CONSISTENT"], a224: ["SUSPECT_NUMBER"]})
    assert g["gold_specific"] == [a224, a281] and g["gold_specific_consistent"] == [a281]   # gold_specific 不受影響


@pytest.mark.parametrize("block, date, why", [
    ("(職業安全衛生設施規則第21條之1)", "2018-05-01", "ARTICLE_NOT_IN_VERSION"),   # 21-1 只在 2019 版
    ("(職業安全衛生設施規則第9條)", "2018-05-01", "ARTICLE_DELETED"),
    ("(勞工安全衛生設施規則第281條)", "2018-05-01", "OLD_NAME"),
    ("(勞動基準法第59條)", "2018-05-01", "OUT_OF_SCOPE_LAW"),
    ("(勞工保險條例第14條)", "2018-05-01", "LAW_UNKNOWN_NAME"),
    ("(第14條)", "2018-05-01", "LAW_MISSING"),
    ("(職業安全衛生設施規則第281條)", "2014-01-01", "NO_VERSION_AT_DATE"),
])
def test_unresolved_reasons(block, date, why):
    g = build_gold(refs(block), date, _idx())
    assert g["gold_specific"] == [] and [w for _, w in g["unresolved"]] == [why]


def test_article_sub_forms_bind_to_same_id():
    for b in ("(營造安全衛生設施標準第11之1條)", "(營造安全衛生設施標準第11條之1)"):
        assert build_gold(refs(b), "2018-05-01", _idx())["gold_specific"] == ["營造安全衛生設施標準@2014-06-26/a11-1"]


@pytest.mark.parametrize("block, why", [
    ("(職業安全衛生法第25條第1項)", "B5_PARENT_ARTICLE_25"),
    ("(職業安全衛生法第24條)", "B5_PARENT_ARTICLE_24"),
    ("(職業安全衛生法施行細則第31條)", "B5_ENFORCEMENT_RULES"),
])
def test_role_undecided_not_in_gold(block, why):
    g = build_gold(refs(block), "2018-05-01", _idx())
    assert g["gold_specific"] == [] and g["role_undecided"] == [(refs(block)[0].raw, why)]
    assert ("ROLE_UNDECIDED" in [w for _, w in g["unresolved"]])


def test_b5_covered_roles():
    idx = _idx()
    for b, role in [("(職業安全衛生法第27條)", "SPECIFIC"), ("(職業安全衛生法第37條第2項)", "SPECIFIC"),
                    ("(職業安全衛生法第34條第1項)", "MANAGEMENT"), ("(職業安全衛生法第6條第1項)", "BASIS")]:
        r = refs(b)[0]
        assert r.role == role and role_undecided(r, idx.law_class) is None
    g = build_gold(refs("(職業安全衛生法第27條第1項第1款)", "(職業安全衛生法第34條第1項)"), "2018-05-01", idx)
    assert g["gold_specific"] == [f"{PAR}@2014-07-03/a27"] and g["other_roles"]["MANAGEMENT"] == [f"{PAR}@2014-07-03/a34/p1"]


def test_resolve_ref_returns_article_id():
    r = refs("(職業安全衛生設施規則第281條第1項)")[0]
    assert resolve_ref(r, "2018-05-01", _idx()) == (f"{SET}@2014-07-01/a281", None)


# ---------------- 引用核對 ----------------
CORPUS = {f"{SET}@2014-07-01": {"a224": "雇主對於高度在二公尺以上之工作場所邊緣及開口部分，勞工有遭受墜落危險之虞者，應設有適當強度之護欄、護蓋等防護設備。",
                                "a281": "雇主對於在高度二公尺以上之高處作業，勞工有墜落之虞者，應使勞工確實使用安全帶、安全帽及其他必要之防護具。"}}


def test_verify_case_and_summarize_sum_to_pairs():
    m = ArticleMatcher(CORPUS)
    case = {"case_id": "x-1", "source": "osha", "period": "le2018",
            "measures_raw": "(一)雇主對於在高度二公尺以上之高處作業,勞工有墜落之虞者,應使勞工確實使用安全帶。(職業安全衛生設施規則第281條)"
                            "(二)雇主對於高度二公尺以上之開口部分,應設有適當強度之護欄、護蓋。(職業安全衛生設施規則第281條)"
                            "(三)應注意。(職業安全衛生設施規則第224條)"}

    def gold_refs(block):
        return [(r, f"{SET}@2014-07-01/a{r.article}") for r in parse_citation_block(block)]
    rows = verify_case(case, gold_refs, m, thresholds={"tau_ok": 0.30, "margin": 0.12})
    st = [r["status"] for r in rows]
    assert st[0] == "CONSISTENT" and st[1] == "SUSPECT_NUMBER" and rows[1]["best_alt"].endswith("/a224")
    assert all(s in STATUSES for s in st)
    table = summarize(rows)
    total = [l for l in table.splitlines() if l.startswith("| 合計")][0]
    n = int(total.split("|")[3])
    counts = [int(c.split("(")[0]) for c in total.split("|")[4:-1]]
    assert n == len(rows) == sum(counts)


def test_verify_thresholds_from_config():
    assert verify_thresholds({"verify": {"tau_ok": 0.5, "margin": 0.2}}) == {"tau_ok": 0.5, "margin": 0.2}
    th = verify_thresholds()                         # 預設讀 configs/data.yaml
    assert set(th) == {"tau_ok", "margin"}

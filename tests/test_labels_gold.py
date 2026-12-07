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
            "職業安全衛生法施行細則@2014-07-03": {"a31": False, "a38": False}}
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
    ("(職業安全衛生規則第14條)", "2018-05-01", "LAW_UNKNOWN_NAME"),   # 認不出是哪一部（CC-8）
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
    ("(職業安全衛生法第22條第1項)", "B5_PARENT_ARTICLE_22"),          # B5／B5-ext 都沒列的母法條文
    ("(職業安全衛生法施行細則第38條)", "B5_ENFORCEMENT_RULES_NO_JI"),  # 施行細則沒有「暨」（第 31 條另有預設，CC-11）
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
    assert set(th) == {"tau_ok", "margin", "pair_min", "coverage_ok", "version_text_min_chars"}   # 3-3 修正 2、3；CC-17


# ---------------- B5-ext（2026-12-08 使用者裁決） ----------------
@pytest.mark.parametrize("block, role", [
    ("(職業安全衛生法第16條第1項)", "SPECIFIC"), ("(職業安全衛生法第24條)", "SPECIFIC"),
    ("(職業安全衛生法第25條第1項)", "MANAGEMENT"), ("(職業安全衛生法第51條第1項)", "BASIS"),
    ("(職業安全衛生法第23條第1項)", "MANAGEMENT"), ("(職業安全衛生法第32條第1項)", "MANAGEMENT"),
])
def test_b5_ext_parent_roles(block, role):
    r = refs(block)[0]
    assert r.role == role and role_undecided(r, _idx().law_class) is None


def test_b5_ext_parent_direct_subset():
    g = build_gold(refs("(職業安全衛生法第24條)", "(職業安全衛生設施規則第281條)"), "2018-05-01", _idx())
    assert f"{PAR}@2014-07-03/a24" in g["gold_specific"] and g["parent_direct"] == [f"{PAR}@2014-07-03/a24"]


def test_enforcement_rules_follow_parent_after_ji():
    rs = refs("(職業安全衛生法施行細則第31條暨職業安全衛生法第23條第1項)")
    assert [r.role for r in rs] == ["MANAGEMENT", "BASIS"]            # 細則跟第 23 條的條文表角色；暨後第 23 條仍為 BASIS
    g = build_gold(rs, "2018-05-01", _idx())
    assert g["role_undecided"] == [] and g["other_roles"]["MANAGEMENT"] == ["職業安全衛生法施行細則@2014-07-03/a31"]


def test_out_of_scope_laws_counted_apart_from_unknown():
    for b in ("(勞工保險條例第14條)", "(勞保條例第14條)", "(就業服務法第46條)", "(勞工職業災害保險及保護法第12條第1項)"):
        g = build_gold(refs(b), "2018-05-01", _idx())
        assert [w for _, w in g["unresolved"]] == ["OUT_OF_SCOPE_LAW"], b


# ---------------- CC-11 ----------------
def test_enforcement_rules_art31_defaults_to_management():
    r = refs("(職業安全衛生法施行細則第31條第1項第7款)")[0]
    assert r.role == "MANAGEMENT" and "ROLE_ENFORCEMENT_DEFAULT" in r.flags and role_undecided(r, _idx().law_class) is None


@pytest.mark.parametrize("law", ["屋內線路裝置規則", "勞動基準法施行細則", "就業保險法", "勞動檢查法", "電業法", "用戶用電設備裝置規則"])
def test_cc11_out_of_scope(law):
    assert refs(f"({law}第5條)")[0].role == "OUT_OF_SCOPE"


# ---------------- CC-9：條（項）層級施行日 ----------------
def _idx_eff():
    idx = _idx()
    idx.effective = {f"{SET}@2019-04-30": {"version": "2019-07-01", "articles": {"a21-1": "2020-01-01"}, "paragraphs": {}},
                     "營造安全衛生設施標準@2014-06-26": {"version": "2014-07-03", "articles": {},
                                                    "paragraphs": {("a19", 2): "2015-07-03"}}}
    return idx


def test_cc9_version_level_effective_date_falls_back_to_previous_version():
    idx = _idx_eff()
    assert idx.bind_ref(SET, "2019-05-15", "a281") == (f"{SET}@2014-07-01", None)      # 2019-04-30 版 7/1 才施行
    assert idx.bind_ref(SET, "2019-07-01", "a281") == (f"{SET}@2019-04-30", None)


def test_cc9_article_and_paragraph_level():
    idx = _idx_eff()
    g = build_gold(refs("(職業安全衛生設施規則第21條之1)"), "2019-08-01", idx)          # a21-1 2020 才施行 → 綁 2014 版 → 該版沒有此條
    assert [w for _, w in g["unresolved"]] == ["ARTICLE_NOT_IN_VERSION"]
    g = build_gold(refs("(營造安全衛生設施標準第19條第2項)"), "2015-01-01", idx)        # 第 2 項 2015-07-03 施行、無前一版本
    assert [w for _, w in g["unresolved"]] == ["UNRESOLVED_NO_VERSION"]
    g = build_gold(refs("(營造安全衛生設施標準第19條第1項)"), "2015-01-01", idx)        # 第 1 項不受影響
    assert g["gold_specific"] == ["營造安全衛生設施標準@2014-06-26/a19"]


def test_cc9_overrides_file_loader(tmp_path):
    from kggse.labels import load_effective_overrides
    p = tmp_path / "o.yaml"
    p.write_text("entries:\n- {version: V@1, scope: version, effective_from: '2017-01-01', applied: true}\n"
                 "- {version: V@1, scope: article, article: a6-1, effective_from: '2016-07-01', applied: true}\n"
                 "- {version: V@1, scope: paragraph, article: a18, paragraphs: [2], effective_from: '2015-07-03', applied: true}\n"
                 "- {version: V@1, scope: subpart, article: a2, effective_from: '2018-01-01', applied: false}\n", encoding="utf-8")
    e = load_effective_overrides(p)["V@1"]
    assert e == {"version": "2017-01-01", "articles": {"a6-1": "2016-07-01"}, "paragraphs": {("a18", 2): "2015-07-03"}}


# ---------------- CC-10：逐項逐款比對 ----------------
UNIT_ART = {"key": "a18", "paragraphs": [
    {"num": 1, "text": "雇主使勞工從事屋頂作業時，應指派專人督導，並依下列規定辦理：", "children": [
        {"num": 3, "text": "三、於易踏穿材料構築之屋頂作業時，應先規劃安全通道，於屋架上設置踏板，並於下方裝設安全網。", "children": []}]},
    {"num": 2, "text": "雇主應指派屋頂作業主管於現場辦理下列事項：", "children": [
        {"num": 5, "text": "五、其他為維持作業勞工安全衛生所必要之設備及措施。", "children": []}]}]}


def test_article_units_include_paragraph_head():
    from kggse.citation_verify import article_units
    u = article_units(UNIT_ART)
    assert set(u) == {"p1", "p1/s3", "p2", "p2/s5"} and u["p1/s3"].startswith("雇主使勞工從事屋頂作業時")


def test_verify_units_uses_cited_item_and_dedupes_pair():
    from kggse.citation_verify import article_units
    long_other = {"key": "a41", "paragraphs": [{"num": 1, "text": "雇主對於施工架之組配作業，應指派作業主管辦理下列事項：", "children": [
        {"num": 1, "text": "一、決定作業方法，指揮勞工作業。", "children": []},
        {"num": 2, "text": "二、其他為維持作業勞工安全衛生所必要之設備及措施。", "children": []}]}]}
    V = "營造安全衛生設施標準@2014-06-26"
    units = {V: {"a18": article_units(UNIT_ART), "a41": article_units(long_other)}}
    corpus = {V: {k: "".join(us.values()) for k, us in units[V].items()}}
    m = ArticleMatcher(corpus, units)
    case = {"case_id": "x", "measures_raw": "(一)易踏穿材料構築之屋頂作業時，應先規劃安全通道，於屋架上設置踏板，並於下方裝設安全網。"
                                            "(營造安全衛生設施標準第18條第1項第3款)"}

    def gold_refs(block):
        return [(r, f"{V}/a{r.article}") for r in parse_citation_block(block)]
    rows = verify_case(case, gold_refs, m, thresholds={"tau_ok": 0.30, "margin": 0.12})
    assert len(rows) == 1 and rows[0]["units"] == "p1/s3" and rows[0]["status"] == "CONSISTENT"

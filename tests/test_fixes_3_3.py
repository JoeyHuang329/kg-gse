"""3-3 裁決後的修正：「暨」省略法規名、單句配對／PAIRING_UNCERTAIN、逐字覆蓋率、CC-13 去重規則、CC-14、欄位殘字。"""
import importlib.util
from pathlib import Path

from kggse.cases import _name
from kggse.citation_verify import ArticleMatcher, article_units, char_coverage, pair_candidates, verify_case
from kggse.citations import parse_citation_block

spec = importlib.util.spec_from_file_location("make_splits", Path(__file__).resolve().parents[1] / "scripts" / "make_splits.py")
ms = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ms)


# ---------------------------------------------------------------- 修正 1：「暨第N條」沒寫法規名 → 職安法 BASIS
def test_ji_without_law_name_is_parent_basis():
    refs = parse_citation_block("(職業安全衛生設施規則第33條暨第6條第1項)")
    assert [(r.law, r.article, r.role) for r in refs] == [
        ("職業安全衛生設施規則", 33, "SPECIFIC"), ("職業安全衛生法", 6, "BASIS")]
    assert "LAW_JI_IMPLICIT_PARENT" in refs[1].flags and "LAW_CARRIED" not in refs[1].flags


def test_ji_with_explicit_law_unchanged():
    refs = parse_citation_block("(職業安全衛生設施規則第33條暨職業安全衛生法第6條第1項)")
    assert refs[1].law == "職業安全衛生法" and "LAW_JI_IMPLICIT_PARENT" not in refs[1].flags
    refs = parse_citation_block("(職業安全衛生教育訓練規則第16條第2項暨職業安全衛生法第32條第1項、第51條第2項)")
    assert [r.law for r in refs[1:]] == ["職業安全衛生法"] * 2
    assert not any("LAW_JI_IMPLICIT_PARENT" in r.flags for r in refs)


def test_ji_implicit_parent_enforcement_rules_follow_role():
    refs = parse_citation_block("(職業安全衛生法施行細則第31條暨第23條)")
    assert refs[1].law == "職業安全衛生法" and refs[1].article == 23
    assert refs[0].role == "MANAGEMENT"            # 跟著「暨」後母法第 23 條（MANAGEMENT）


# ---------------------------------------------------------------- 修正 2：單句配對
def test_each_block_pairs_only_with_text_since_previous_block():
    txt = ("工程之設計者,應實施風險評估。(職業安全衛生法第5條第2項)"
           "雇主對於潮濕場所之電動機具,應設置漏電斷路器。(職業安全衛生設施規則第243條第1項)"
           "雇主對於從事電氣工作之勞工,應使其使用電工安全帽。(職業安全衛生設施規則第290條)")
    pairs = pair_candidates(txt)
    assert [len(c) for c, _ in pairs] == [1, 1, 1]
    assert "電工安全帽" in pairs[2][0][0] and "漏電" not in pairs[2][0][0]
    assert "290" in pairs[2][1] and "243" in pairs[1][1]


def test_split_on_blank_line_and_multiple_employer_sentences():
    txt = "雇主對於A作業應設置護欄。雇主對於B作業應使用安全帶。\n\n另應加強教育訓練以維護安全。(職業安全衛生設施規則第281條)"
    (cands, block), = pair_candidates(txt)
    assert cands == ["雇主對於A作業應設置護欄", "雇主對於B作業應使用安全帶", "另應加強教育訓練以維護安全"]


def test_article_items_are_not_split():
    txt = "雇主對於鋼構組配作業,應指派作業主管辦理下列事項:一、決定作業方法。二、其他為維持作業勞工安全衛生所必要之設備及措施。(營造安全衛生設施標準第149條第1項)"
    (cands, _), = pair_candidates(txt)
    assert len(cands) == 1 and "決定作業方法" in cands[0] and "其他為維持" in cands[0]


V = "職業安全衛生設施規則@2014-07-01"
V2 = "職業安全衛生設施規則@2019-04-30"
ART_281 = {"key": "a281", "paragraphs": [{"num": 1, "text": "雇主對於在高度二公尺以上之高處作業，勞工有墜落之虞者，應使勞工確實使用安全帶、安全帽及其他必要之防護具。", "children": []}]}
ART_224 = {"key": "a224", "paragraphs": [{"num": 1, "text": "雇主對於高度在二公尺以上之工作場所邊緣及開口部分，勞工有遭受墜落危險之虞者，應設有適當強度之護欄、護蓋等防護設備。", "children": []}]}
ART_21_OLD = {"key": "a21", "paragraphs": [{"num": 1, "text": "雇主對於勞工工作場所之通道、地板、階梯，應保持不致使勞工跌倒、滑倒、踩傷等之安全狀態，或採取必要之預防措施。", "children": []}]}
ART_21_NEW = {"key": "a21", "paragraphs": [{"num": 1, "text": "雇主對於勞工工作場所之通道、地板、階梯、坡道、工作台或其他勞工踩踏場所，應保持不致使勞工跌倒、滑倒、踩傷、滾落等之安全狀態，或採取必要之預防措施。", "children": []}]}


def _matcher(arts_by_vid):
    units = {v: {a["key"]: article_units(a) for a in arts} for v, arts in arts_by_vid.items()}
    corpus = {v: {k: "".join(us.values()) for k, us in units[v].items()} for v in units}
    return ArticleMatcher(corpus, units)


def _refs(vid):
    return lambda block: [(r, f"{vid}/a{r.article}") for r in parse_citation_block(block) if r.role == "SPECIFIC"]


def test_pairing_uncertain_when_no_candidate_matches_cited():
    m = _matcher({V: [ART_281, ART_224]})
    case = {"case_id": "x", "measures_raw": "應加強巡查與管理。\n\n落實作業前之危害告知與溝通。(職業安全衛生設施規則第281條)"}
    rows = verify_case(case, _refs(V), m, thresholds={"tau_ok": 0.30, "margin": 0.12, "pair_min": 0.15, "coverage_ok": 0.9})
    assert len(rows) == 1 and rows[0]["status"] == "PAIRING_UNCERTAIN"


def test_best_candidate_chosen_among_several():
    m = _matcher({V: [ART_281, ART_224]})
    case = {"case_id": "x", "measures_raw": "應加強巡查與管理。\n\n雇主對於在高度二公尺以上之高處作業,勞工有墜落之虞者,應使勞工確實使用安全帶。"
                                            "(職業安全衛生設施規則第281條)"}
    rows = verify_case(case, _refs(V), m, thresholds={"tau_ok": 0.30, "margin": 0.12, "pair_min": 0.15, "coverage_ok": 0.9})
    assert rows[0]["status"] == "CONSISTENT" and "安全帶" in rows[0]["sentence"]
    assert "N_CANDIDATES=2" in rows[0]["notes"]


# ---------------------------------------------------------------- 修正 3：逐字覆蓋率
def test_char_coverage_ignores_punctuation():
    art = "雇主對於存有易燃液體之蒸氣、可燃性氣體或可燃性粉塵，致有引起爆炸、火災之虞之工作場所，應有通風、換氣、除塵、去除靜電等必要設施。"
    assert char_coverage("雇主對於存有易燃液體之蒸氣,可燃性氣體或可燃性粉塵,致有引起爆炸,火災之虞之工作場所", art) >= 0.99
    assert char_coverage("今天天氣很好適合出門", art) == 0.0


def test_version_text_when_sentence_has_text_only_in_other_version():   # CC-17
    m = _matcher({V: [ART_21_OLD, ART_224], V2: [ART_21_NEW, ART_224]})
    new_sent = "雇主對於勞工工作場所之通道、地板、階梯、坡道、工作台或其他勞工踩踏場所,應保持不致使勞工跌倒、滑倒、踩傷、滾落等之安全狀態"
    r = m.verify_units(new_sent, V, "a21", None, other_vids=[V2], tau_ok=0.3, margin=0.05, version_text_same=0.95)
    assert r.status == "VERSION_TEXT" and r.best_vid == V2 and r.notes[0].startswith("only_in_other=")
    # 句子只用到兩版共有的文字 → 不判 VERSION_TEXT
    old_sent = "雇主對於勞工工作場所之通道、地板、階梯,應保持不致使勞工跌倒、滑倒、踩傷等之安全狀態"
    r = m.verify_units(old_sent, V, "a21", None, other_vids=[V2], tau_ok=0.3, margin=0.0, version_text_same=0.95)
    assert r.status == "CONSISTENT"


def test_verbatim_in_cited_overrides_suspect_number():
    generic = {"key": "a133", "paragraphs": [{"num": 1, "text": "雇主對於模板支撐，應辦理下列事項：", "children": [
        {"num": 1, "text": "一、其他為維持作業勞工安全衛生所必要之措施。", "children": []}]}]}
    other = {"key": "a18", "paragraphs": [{"num": 1, "text": "其他為維持作業勞工安全衛生所必要之設備及措施。", "children": []}]}
    m = _matcher({"營造標準@2014": [generic, other]})
    r = m.verify_units("其他為維持作業勞工安全衛生所必要之措施", "營造標準@2014", "a133", ["p1/s1"], tau_ok=0.3, margin=0.0)
    assert r.status == "CONSISTENT" and "VERBATIM_IN_CITED" in r.notes


# ---------------------------------------------------------------- CC-13／CC-14
def _case(cid, src, date, title, text, typ="墜落", deaths=1, gold=1):
    return {"case_id": cid, "source": src, "event_date": date, "title": title, "accident_type": typ, "deaths": deaths,
            "narrative": text, "cause": "", "labels": {"gold_specific": [f"x/a{i}" for i in range(gold)]}}


BASE = "罹災者於屋頂從事採光浪板更換作業時踩穿浪板自高處墜落地面送醫不治死亡現場未設置安全網亦未使用安全帶" * 2


def test_same_date_same_title_merges_across_blocks():
    a = _case("osha-1", "osha", "2018-03-09", "從事冷氣機管路維修作業發生墜落致死重大職業災害", BASE, typ="墜落")
    b = _case("taichung-1", "taichung", "2018-03-09", "從事冷氣機管路維修作業發生墜落致死重大職業災害",
              BASE[:60] + "另據目擊者表示當時並無其他人員在場協助作業亦未設置警示標誌", typ="墜落、滾落")
    groups, _, review, pairs = ms.dedup([a, b], 0.8, (0.5, 0.8), same_title_min=0.3)
    assert len(groups) == 1 and pairs[0][3] == "same_date_title" and not review


def test_manual_same_and_different():
    a = _case("osha-1", "osha", "2014-12-08", "從事鋼構吊裝作業因發生物體飛落發生撞擊致死災害", BASE)
    b = _case("osha-2", "osha", "2014-12-08", "從事鋼構吊裝作業發生物體飛落撞擊致死災害", BASE[:50] + "完全不同的後半段文字描述" * 4)
    groups, _, review, pairs = ms.dedup([a, b], 0.8, (0.0, 0.8), 0.5, manual_same=[("osha-2", "osha-1")])
    assert len(groups) == 1 and pairs[0][3] == "manual_same" and not review
    groups, _, review, _ = ms.dedup([a, b], 0.8, (0.0, 0.8), 0.5, manual_different=[("osha-1", "osha-2")])
    assert len(groups) == 2 and not review


def test_norm_title_ignores_punctuation_and_suffix():
    assert ms.norm_title("從事屋頂作業發生墜落致4 傷重大職業災害案例") == ms.norm_title("從事屋頂作業發生墜落致4傷重大職業災害")


def test_val_accepted_removes_flag():
    by_year = {2015: 290, 2016: 210, 2017: 201, 2018: 296}
    tot = sum(by_year.values())
    _, vy, diag = ms.choose_boundaries(by_year, tot, (0.25, 0.30), (0.15, 0.20))
    assert vy == 2017 and any(d.get("flag") == "VAL_FRAC_OUTSIDE_RANGE" for d in diag)
    _, vy, diag = ms.choose_boundaries(by_year, tot, (0.25, 0.30), (0.15, 0.20), {"val_from_year": 2017, "ref": "CC-14"})
    assert vy == 2017 and not any("flag" in d for d in diag) and any(d.get("accepted") == "CC-14" for d in diag)


# ---------------------------------------------------------------- 欄位殘字（3-3 發現：影響去重區塊鍵與 test_t3 分層）
def test_field_name_strips_heading_residue():
    assert _name("災害類型災害類型災害類型:墜落、滾落") == "墜落、滾落"
    assert _name("災害類型(分類號碼):被夾、被捲") == "被夾、被捲"
    assert _name("墜落、滾落。(含分類號碼)") == "墜落、滾落"
    assert _name("跌倒三’媒介物:營建物") == "跌倒"
    assert _name("樑。四;罹災情形:死亡1人") == "樑"
    assert _name("其他媒介物(耐壓管)") == "其他媒介物(耐壓管)"


# ---------------------------------------------------------------- 3-4：漏寫「條」（osha-107-003-161）
def test_missing_article_char_is_block_and_dot_list():
    from kggse.citations import find_blocks
    b = "(職業安全衛生法第25第1.2項)"
    assert find_blocks("原事業單位負連帶責任。" + b + "事業單位以其事業交付承攬時") == ["(職業安全衛生法第25條第1.2項)"]   # 回傳正規化後的區塊
    assert [(r.law, r.article, r.paragraph) for r in parse_citation_block(b)] == [
        ("職業安全衛生法", 25, 1), ("職業安全衛生法", 25, 2)]
    assert [r.paragraph for r in parse_citation_block("(職業安全衛生法第25條第1項第2款)")] == [1]   # 正常寫法不受影響


def test_missing_article_char_splits_sentences():
    txt = ("事業單位以其事業招人承攬時,其承攬人負雇主之責任。(職業安全衛生法第25第1.2項)"
           "事業單位以其事業之全部或一部分交付承攬時,應於事前告知該承攬人有關其事業工作環境。(職業安全衛生法第26條第1項)")
    pairs = pair_candidates(txt)
    assert len(pairs) == 2 and "告知" in pairs[1][0][0] and "承攬人負雇主" not in pairs[1][0][0]


def test_version_text_ignores_identical_versions_and_short_overlap():
    m = _matcher({V: [ART_21_OLD], V2: [ART_21_OLD]})          # 兩版相同 → 不檢查
    s = "雇主對於勞工工作場所之通道、地板、階梯,應保持不致使勞工跌倒、滑倒、踩傷等之安全狀態"
    assert m.verify_units(s, V, "a21", None, other_vids=[V2], tau_ok=0.3, margin=0.12).status == "CONSISTENT"
    m = _matcher({V: [ART_21_OLD], V2: [ART_21_NEW]})
    s2 = "雇主對於勞工工作場所之通道、地板、階梯,應保持不致使勞工跌倒、滑倒、踩傷等之安全狀態,坡道"   # 只多 2 字（< 4 字片段）
    assert m.verify_units(s2, V, "a21", None, other_vids=[V2], tau_ok=0.3, margin=0.12).status == "CONSISTENT"


# ---------------------------------------------------------------- CC-15
def test_type_stratum_uses_code_then_name_then_other():
    cases = [{"accident_type": "墜落、滾落", "accident_code": 1}, {"accident_type": "墜落、滾落", "accident_code": 1},
             {"accident_type": "被撞", "accident_code": 6}]
    m = ms.type_code_map(cases)
    assert ms.type_stratum({"accident_type": "墜落", "accident_code": "01"}, m) == "1"
    assert ms.type_stratum({"accident_type": "墜落、滾落。", "accident_code": None}, m) == "1"
    assert ms.type_stratum({"accident_type": "不明類型", "accident_code": None}, m) == "其他"


def test_report_cutoff_excludes_later_versions():
    import importlib.util
    sp = importlib.util.spec_from_file_location("vc", Path(__file__).resolve().parents[1] / "scripts" / "verify_citations.py")
    vc = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(vc)
    assert vc.report_cutoff("osha-106-003-17") == "2018-12-31"
    assert vc.report_cutoff("taichung-108-002-01") == "2020-12-31"


def test_t3_first_n_is_proportional_within_period():
    import random as _r
    rnd = _r.Random(0)
    test = [{"case_id": f"c{i:03d}", "period": "ge2019" if i < 100 else "le2018",
             "accident_type": "墜落" if i % 2 == 0 else ("感電" if i % 10 == 1 else "被夾"),
             "accident_code": 1 if i % 2 == 0 else (11 if i % 10 == 1 else 9)} for i in range(370)]
    order, info = ms.sample_t3(test, 150, 60, 30, 20261127, ms.type_code_map(test))
    first = order[:60]
    assert info["ge2019_in_first"] >= 30 and len(set(c["case_id"] for c in order)) == 150
    for per in ("ge2019", "le2018"):
        f = [c for c in first if c["period"] == per]
        share = sum(1 for c in f if c["accident_code"] == 1) / len(f)
        assert 0.4 <= share <= 0.6          # 墜落佔一半 → 前 60 也約一半（不是各類型平均）

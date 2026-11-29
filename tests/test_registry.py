"""版本登錄：沿革列、overrides 優先序、NOT_YET_EFFECTIVE（版本與條文層級）、缺版本、別名表。全部合成資料。"""
import csv
import io

from kggse.versions import (VersionRegistry, VersionInfo, parse_history_rows, read_manifest_history, resolve_effective_from,
                            load_overrides, HistoryEntry)
from kggse.enactment import parse_enactment, article_effective, date_to_iso, DATE_RE, add_months


def test_parse_history_rows_new_and_legacy_and_bad():
    text = ("file,law_name,doc_type\n"
            "# 沿革,示範規則,2014-06-27,2014-06-27,2014-07-03,第一次\n"
            "# 沿革,示範規則,2019-04-30,,,\n"
            "# 沿革,舊格式法,2014-07-01;2020-03-02\n"
            "# 沿革,壞日期法,民國108年,,\n"
            "# 範例：不是沿革列,x\n"
            "a.pdf,示範規則,law_text\n")
    h = parse_history_rows(list(csv.reader(io.StringIO(text))))
    assert [x.amended_on for x in h["示範規則"]] == ["2014-06-27", "2019-04-30"]
    assert h["示範規則"][0] == HistoryEntry("示範規則", "2014-06-27", "2014-06-27", "2014-07-03", "第一次")
    assert h["示範規則"][1].effective_from is None and h["示範規則"][1].promulgated_on is None
    assert [x.amended_on for x in h["舊格式法"]] == ["2014-07-01", "2020-03-02"]
    assert "壞日期法" not in h and h["__bad__"][0].law == "壞日期法"


def test_read_manifest_history_from_file_and_empty_manifest(tmp_path):
    p = tmp_path / "manifest_laws.csv"
    p.write_text("file,law_name,doc_type,amended_on\n# 範例（會被忽略）：x.pdf,甲法,law_text,2014-01-01\n# 沿革,甲法,2015-01-01,,2015-02-01\n", encoding="utf-8")
    h = read_manifest_history(p)
    assert h["甲法"][0].effective_from == "2015-02-01"
    assert read_manifest_history(tmp_path / "nope.csv") == {}
    q = tmp_path / "empty.csv"
    q.write_text("file,law_name,doc_type,amended_on\n", encoding="utf-8")
    assert read_manifest_history(q) == {}


def test_effective_from_priority():
    mrow_eff = {"effective_from": "2020-01-01", "amended_on": "2019-12-01"}
    mrow_am = {"amended_on": "2019-12-01"}
    ov = {"effective_from": "2013-07-03", "flags": ["EFFECTIVE_FROM_PROMULGATION"]}
    # manifest.effective_from > override > manifest.amended_on > PDF 表頭施行 > PDF 表頭修正
    assert resolve_effective_from(mrow_eff, ov, "2021-01-01", "2018-01-01")[:2] == ("2020-01-01", "manifest.effective_from")
    eff, src, fl = resolve_effective_from(mrow_am, ov, "2021-01-01", "2018-01-01")
    assert (eff, src) == ("2013-07-03", "version_overrides") and "EFFECTIVE_FROM_PROMULGATION" in fl and "EFFECTIVE_FROM_OVERRIDE" in fl
    eff, src, fl = resolve_effective_from(mrow_am, None, "2021-01-01", "2018-01-01")
    assert (eff, src) == ("2019-12-01", "manifest.amended_on") and fl == ["EFFECTIVE_DATE_ASSUMED"]
    assert resolve_effective_from({}, None, "2021-01-01", "2018-01-01") == ("2021-01-01", "pdf_header.施行日期", ["EFFECTIVE_FROM_PDF_HEADER"])
    assert resolve_effective_from({}, None, None, "2018-01-01") == ("2018-01-01", "pdf_header.修正日期", ["EFFECTIVE_DATE_ASSUMED"])


def test_load_overrides_yaml(tmp_path):
    p = tmp_path / "ov.yaml"
    p.write_text("overrides:\n  - file: 職業安全衛生法_102年修正.pdf\n    effective_from: '2013-07-03'\n    flags: [EFFECTIVE_FROM_PROMULGATION]\n", encoding="utf-8")
    ov = load_overrides(p)
    assert ov["職業安全衛生法_102年修正.pdf"]["effective_from"] == "2013-07-03"
    assert load_overrides(tmp_path / "none.yaml") == {}


def _reg():
    return VersionRegistry.from_version_dicts([
        {"law": "甲規則", "effective_from": "2014-06-27", "amended_on": "2014-06-27", "flags": []},
        {"law": "甲規則", "effective_from": "2020-03-02", "amended_on": "2020-03-02", "flags": []},
        {"law": "甲規則", "effective_from": "2027-01-01", "amended_on": "2026-12-01", "flags": []},
    ], as_of="2026-11-29")


def test_not_yet_effective_version_uses_as_of_parameter():
    reg = _reg()
    assert [v.vid for v in reg.versions() if "NOT_YET_EFFECTIVE" in v.flags] == ["甲規則@2027-01-01"]
    reg.mark_not_yet_effective("2028-01-01")       # as_of 是參數：換日期，旗標跟著變
    assert not any("NOT_YET_EFFECTIVE" in v.flags for v in reg.versions())
    assert reg.version_at("甲規則", "2026-11-29").effective_from == "2020-03-02"


def test_missing_versions_scope_and_unprovided_history():
    reg = _reg()
    assert reg.laws_without_history({}) == ["甲規則"]                       # 沿革未提供 ≠ 沒有缺
    assert reg.missing_versions({}) == []
    hist = {"甲規則": [HistoryEntry("甲規則", "2010-01-01"), HistoryEntry("甲規則", "2014-06-27", None, "2014-07-03"),
                       HistoryEntry("甲規則", "2017-05-05"), HistoryEntry("甲規則", "2020-03-02"),
                       HistoryEntry("甲規則", "2026-12-01", None, "2027-01-01")]}
    miss = reg.missing_versions(hist)
    assert [m["amended_on"] for m in miss] == ["2017-05-05"]               # 2010 在範圍外（2014-07-03 有效的是 2014-06-27 那版）
    # 範圍內「2014-07-03 當天有效」的那一版也要有：沿革有 2014-06-01，但版本檔最早是 2014-06-27
    hist2 = {"甲規則": [HistoryEntry("甲規則", "2014-06-01"), HistoryEntry("甲規則", "2014-06-27")]}
    assert [m for m in reg.missing_versions(hist2) if "version" not in m] == []      # 沒有「缺版本」（只有「版本有、沿革沒寫」的提示）
    # 版本有、沿革沒有 → 另一類問題
    hist3 = {"甲規則": [HistoryEntry("甲規則", "2014-06-27")]}
    assert any("沿革沒有" in m["reason"] for m in reg.missing_versions(hist3))
    # 沿革施行日 2014-07-03 之前最後一筆缺版本檔
    reg2 = VersionRegistry.from_version_dicts([{"law": "乙法", "effective_from": "2020-01-01", "amended_on": "2020-01-01", "flags": []}])
    miss2 = reg2.missing_versions({"乙法": [HistoryEntry("乙法", "2013-06-01"), HistoryEntry("乙法", "2020-01-01")]})
    assert [m["amended_on"] for m in miss2] == ["2013-06-01"]


def test_registry_scope_and_json_roundtrip():
    reg = _reg()
    assert [reg.in_scope(v) for v in reg.by_law["甲規則"]] == [True, True, True]
    r2 = VersionRegistry.from_version_dicts([{"law": "丙", "effective_from": "2013-06-28", "amended_on": "2013-06-28", "flags": []},
                                             {"law": "丙", "effective_from": "2014-06-27", "amended_on": "2014-06-27", "flags": []}])
    assert [r2.in_scope(v) for v in r2.by_law["丙"]] == [False, True]
    back = VersionRegistry.from_json(reg.to_json())
    assert [v.vid for v in back.versions()] == [v.vid for v in reg.versions()] and back.as_of == "2026-11-29"
    assert "NOT_YET_EFFECTIVE" in back.get("甲規則@2027-01-01").flags


# ---------------------------------------------------------------- 施行條（條文層級）
def A(key, text="x", paras=None):
    if paras and text == "x":
        text = "".join(p["text"] for p in paras)
    return {"key": key, "text": text, "text_flat": text, "paragraphs": paras or [{"num": 1, "text": text, "children": [], "id": "p1"}], "deleted": False}


ARTS = [A(f"a{i}") for i in range(1, 8)] + [A("a7-1")] + [A(f"a{i}") for i in range(8, 14)]


def test_enactment_generic_clause_with_exceptions():
    last = A("a14", "本規則除第五條、第六條第二項至第四項、第十三條第三項自中華民國一百十六年七月一日施行，及第二條附表一、第十一條自一百十七年一月一日施行外，自一百十五年七月一日施行。")
    e = parse_enactment(ARTS + [last], "2026-06-26")
    assert e["found"] and e["basis"] == "generic"
    assert e["base"] == {"kind": "date", "date": "2026-07-01", "expr": "一百十五年七月一日"}
    ad = e["article_dates"]
    assert ad["a5"]["effective_from"] == "2027-07-01" and not ad["a5"]["partial"]
    assert ad["a6"]["effective_from"] == "2027-07-01" and ad["a6"]["partial"]       # 只有第二項至第四項
    assert ad["a13"]["partial"] and ad["a2"]["effective_from"] == "2028-01-01" and ad["a2"]["partial"] and not ad["a11"]["partial"]
    r = article_effective(e, "a5", "2026-06-26", "2026-11-29")
    assert r["not_yet_effective"] and r["source"] == "enact_clause_article" and r["effective_from"] == "2027-07-01"
    r = article_effective(e, "a3", "2026-06-26", "2026-11-29")
    assert not r["not_yet_effective"] and r["source"] == "version"
    # as_of 是參數：到了 2027-07-02 之後 a5 就不是 NOT_YET
    assert not article_effective(e, "a5", "2026-06-26", "2027-08-01")["not_yet_effective"]


def test_enactment_own_clause_among_dated_clauses_and_relative_dates():
    last = A("a14", paras=[
        {"num": 1, "text": "本規則自發布日施行。但第九條規定，自本規則發布後一年施行。", "children": [], "id": "p1"},
        {"num": 2, "text": "本規則修正條文，除中華民國一百零三年六月二十七日修正發布之條文，自一百零三年七月三日施行；"
                           "一百十四年十二月二十三日修正發布之第三條、第十九條、第七條之一，自發布後一年施行外，自發布日施行。",
         "children": [], "id": "p2"}])
    arts = ARTS + [A("a19")] + [last]
    e = parse_enactment(arts, "2025-12-23")
    assert e["basis"] == "dated" and e["found"]
    assert set(e["article_dates"]) == {"a3", "a19", "a7-1"}
    assert e["article_dates"]["a3"]["effective_from"] == "2026-12-23"          # 修正發布日 + 一年
    assert e["base"]["kind"] == "promulgation" and e["base"]["date"] == "2025-12-23"
    # 本版本修正日不在任何帶日期的子句 → found=False，不套用別的修正的子句
    e2 = parse_enactment(arts, "2019-01-01")
    assert not e2["found"] and e2["article_dates"] == {}


def test_enactment_range_ambiguous_and_missing_article():
    last = A("a14", "本規則自發布日施行，第十條至第十二條自一百十六年一月一日施行，第七條之一至第八條自發布後六個月施行；第九十九條自一百十六年一月一日施行。")
    e = parse_enactment(ARTS + [last], "2026-06-30")
    assert {"a10", "a11", "a12"} <= set(e["article_dates"])
    assert any("a99" in a["reason"] for a in e["ambiguous"])                       # 條文不在本版本
    assert any("基準" in a["reason"] for a in e["ambiguous"])                      # 「發布後六個月」沒有修正日當基準 → 不猜
    assert "a8" not in e["article_dates"]
    no = parse_enactment(ARTS, "2026-06-30")
    assert not no["found"] and no["note"] == "找不到施行條"


def test_enactment_date_helpers():
    assert date_to_iso(DATE_RE.search("自中華民國一百零三年七月三日施行")) == "2014-07-03"
    assert date_to_iso(DATE_RE.search("115年7月1日")) == "2026-07-01"
    assert date_to_iso(DATE_RE.search("一百二十年十二月二十一日")) == "2031-12-21"
    assert add_months("2025-12-31", 2) == "2026-02-28"


# ---------------------------------------------------------------- 別名表與 citations
def test_aliases_build_and_citations_longest_match():
    from kggse.aliases import build_aliases
    from kggse import citations
    versions = [
        {"law": "船舶清艙解體職業安全規則", "law_name_at_version": "船舶清艙解體勞工安全規則", "law_name_in_filename": "船舶清艙解體職業安全規則"},
        {"law": "船舶清艙解體職業安全規則", "law_name_at_version": "船舶清艙解體職業安全規則", "law_name_in_filename": "船舶清艙解體職業安全規則"},
        {"law": "妊娠與分娩後女性及未滿十八歲勞工禁止從事危險性或有害性工作認定標準", "law_name_at_version": "妊娠與分娩後女性及未滿十八歲勞工禁止從事危險性或有害性工作認定標準",
         "law_name_in_filename": "妊娠與分娩後女性及未滿十八歲勞工禁止從事危險性或有害"},
        {"law": "職業安全衛生法", "law_name_at_version": "職業安全衛生法", "law_name_in_filename": "職業安全衛生法"},
        {"law": "職業安全衛生法施行細則", "law_name_at_version": "職業安全衛生法施行細則", "law_name_in_filename": "職業安全衛生法施行細則"},
    ]
    lc = {"old_names": {"船舶清艙解體勞工安全規則": "船舶清艙解體職業安全規則"},
          "aliases": {"妊娠與分娩後女性及未滿十八歲勞工禁止從事危險性或有害": "妊娠與分娩後女性及未滿十八歲勞工禁止從事危險性或有害性工作認定標準"}}
    t = build_aliases(versions, lc, citations.BUILTIN_ALIASES)
    e = t["entries"]
    assert e["船舶清艙解體勞工安全規則"]["flags"] == ["OLD_NAME"] and e["船舶清艙解體勞工安全規則"]["canonical"] == "船舶清艙解體職業安全規則"
    assert "TRUNCATED_FILENAME" in e["妊娠與分娩後女性及未滿十八歲勞工禁止從事危險性或有害"]["flags"]
    assert e["職安法"]["flags"] == ["ABBREV"] and "builtin" in e["職安法"]["sources"]
    assert e["勞工安全衛生法"]["flags"] == ["OLD_NAME", "RENUMBER_CHECK"]
    try:
        citations.use_aliases({a: (x["canonical"], x["flags"]) for a, x in e.items()})
        r = citations.parse_citation_block("船舶清艙解體勞工安全規則第5條暨職業安全衛生法施行細則第3條暨職業安全衛生法第6條第1項")
        assert [(x.canonical_id(), "OLD_NAME" in x.flags) for x in r][:2] == [("船舶清艙解體職業安全規則/a5", True), ("職業安全衛生法施行細則/a3", False)]
        assert r[2].canonical_id() == "職業安全衛生法/a6/p1"                  # 最長匹配：施行細則不被吃成職業安全衛生法
    finally:
        citations.use_aliases()                                                # 還原（檔案或內建表）


def test_resolve_law_name_old_name_decision_r4_8():
    from kggse.stages.parse_laws import resolve_law_name
    old = {"船舶清艙解體勞工安全規則": "船舶清艙解體職業安全規則"}
    assert resolve_law_name("船舶清艙解體職業安全規則", "船舶清艙解體勞工安全規則", {}, old) == ("船舶清艙解體職業安全規則", ["OLD_NAME_AT_VERSION"])
    assert resolve_law_name("船舶清艙解體職業安全規則", "船舶清艙解體職業安全規則", {}, old) == ("船舶清艙解體職業安全規則", [])
    # 沒有裁決的改名仍然維持舊行為（以檔名為正規名並旗標）
    assert resolve_law_name("甲規則", "乙規則", {}, old)[1] == ["NAME_DIFFERS_FILE_VS_HEADER"]


def test_text_corrections_apply_and_wildcard():
    from kggse.text_corrections import apply_corrections
    art = {"key": "a3", "text": "┌──┐\n│粒狀物以mg/m、石綿│\n└──┘", "text_flat": "〔表格〕",
           "paragraphs": [{"id": "p1", "text": "x", "children": []}],
           "tables": [{"rows": [["備註"], ["粒狀物以mg/m、石綿"]], "markdown": "| 備註 |\\n| 粒狀物以mg/m、石綿 |", "cells": [{"text": "粒狀物以mg/m、石綿"}]}]}
    corr = [{"version_id": "勞工作業場所容許暴露標準@*", "article": "a3", "from": "mg/m、", "to": "mg/m³、", "reason": "上標"}]
    r = apply_corrections("勞工作業場所容許暴露標準@2025-04-11", art, corr)
    assert "mg/m³、" in r["text_norm"] and "mg/m、" in art["text"]                  # 原文不動
    assert r["tables_norm"][0]["rows"][1][0] == "粒狀物以mg/m³、石綿" and "mg/m³、" in r["tables_norm"][0]["markdown"]
    assert r["applied"][0]["count"] == 1
    assert apply_corrections("其他法@2025-04-11", art, corr)["applied"] == []          # 版本不符 → 不套用
    art2 = dict(art, text="沒有這個字串")
    r2 = apply_corrections("勞工作業場所容許暴露標準@2014-06-27", art2, corr)
    assert r2["applied"] == [] and r2["unmatched"] and r2["text_norm"] == "沒有這個字串"

from kggse.citations import parse_citation_block, find_blocks, cn2int

def ids(refs): return [(r.canonical_id(), r.role) for r in refs]

def test_ji_two_roles_with_linebreak():
    r = parse_citation_block("（職業安全衛生管理辦法第 12 條之 1 暨職業安全衛生法第 23 條第\n   1 項）")
    assert ids(r) == [("職業安全衛生管理辦法/a12-1", "MANAGEMENT"), ("職業安全衛生法/a23/p1", "BASIS")]

def test_old_names_and_kuan_list():
    r = parse_citation_block("（勞工安全衛生設施規則第 128條之 1第 1、5、6、7款暨勞工安全衛生法第 5條第 1項）")
    assert [x.canonical_id() for x in r[:4]] == [f"職業安全衛生設施規則/a128-1/s{k}" for k in (1, 5, 6, 7)]
    assert all("OLD_NAME" in x.flags for x in r)
    assert r[-1].role == "BASIS" and "OLD_PARENT_ARTICLE" in r[-1].flags

def test_specific_plus_basis():
    r = parse_citation_block("（職業安全衛生設施規則第 228條暨職業安全衛生法第 6條第 1項）")
    assert ids(r) == [("職業安全衛生設施規則/a228", "SPECIFIC"), ("職業安全衛生法/a6/p1", "BASIS")]

def test_compressed_list():
    r = parse_citation_block("營造安全衛生設施標準第133條第1項第1.3.4款")
    assert [x.subparagraph for x in r] == [1, 3, 4] and "COMPRESSED_LIST" in r[0].flags

def test_kaohsiung_basis_only():
    r = parse_citation_block("職業安全衛生法第6條第1項第3、5款")
    assert ids(r) == [("職業安全衛生法/a6/p1/s3", "BASIS"), ("職業安全衛生法/a6/p1/s5", "BASIS")]

def test_typo_and_out_of_scope():
    assert parse_citation_block("職業安全衛生第6條第1項")[0].flags == ["TYPO_MISSING_FA"]
    assert parse_citation_block("（勞動基準法第 59條第 4款）")[0].role == "OUT_OF_SCOPE"

def test_law_carry_over_and_chinese_numerals():
    r = parse_citation_block("職業安全衛生設施規則第二百二十四條第一項、第二百八十一條第一項")
    assert [x.canonical_id() for x in r] == ["職業安全衛生設施規則/a224/p1", "職業安全衛生設施規則/a281/p1"]
    assert "LAW_CARRIED" in r[1].flags and cn2int("一百二十八") == 128

def test_find_blocks_in_report_text():
    txt = "雇主應…實施。（職業安全衛生教育訓練規則第 17 條第 2 項暨職業安全衛生法第 32條第 1項）\n(十二)雇主應…"
    assert len(find_blocks(txt)) == 1


# ---- 3-2：之在條前、連字號、只從原因＋對策抽引用 ----
import pytest
from kggse.citations import parse_citation_block, find_blocks_in_sections


@pytest.mark.parametrize("blk", ["(營造安全衛生設施標準第11之1條暨職業安全衛生法第6條第1項)",
                                 "(營造安全衛生設施標準第11條之1暨職業安全衛生法第6條第1項)",
                                 "(營造安全衛生設施標準第11-1條暨職業安全衛生法第6條第1項)",
                                 "(營造安全衛生設施標準第十一條之一暨職業安全衛生法第6條第1項)"])
def test_article_sub_forms(blk):
    r = parse_citation_block(blk)[0]
    assert (r.law, r.article, r.article_sub) == ("營造安全衛生設施標準", 11, 1)
    assert r.canonical_id() == "營造安全衛生設施標準/a11-1"


def test_article_sub_before_tiao_with_paragraph():
    r = parse_citation_block("(職業安全衛生教育訓練規則第17之1條第1項第5款)")[0]
    assert (r.article, r.article_sub, r.paragraph, r.subparagraph) == (17, 1, 1, 5)


def test_find_blocks_only_cause_and_measures():
    case = {"narrative": "罹災者依(職業安全衛生設施規則第281條)規定作業",
            "cause": "未設護欄(營造安全衛生設施標準第19條)",
            "measures_raw": "應使用安全帶。(職業安全衛生設施規則第281條第1項暨職業安全衛生法第6條第1項)",
            "fields": {"photos": "(職業安全衛生法第37條)"}}
    got = find_blocks_in_sections(case)
    assert [s for s, _ in got] == ["cause", "measures_raw"]
    assert all("第37條" not in b for _, b in got) and "依(職業" not in "".join(b for _, b in got)


def test_unknown_law_name_does_not_inherit_previous_law():
    refs = parse_citation_block("(職業安全衛生設施規則第21條及職業安全衛生規則第14條第1項)")
    assert [(r.law, r.article) for r in refs] == [("職業安全衛生設施規則", 21), (None, 14)]
    assert "LAW_UNKNOWN_NAME" in refs[1].flags
    # 已知法規名之後的「及第N條」仍承接
    refs2 = parse_citation_block("(職業安全衛生設施規則第21條及第224條)")
    assert [(r.law, r.article) for r in refs2] == [("職業安全衛生設施規則", 21), ("職業安全衛生設施規則", 224)]
    assert "LAW_CARRIED" in refs2[1].flags


def test_same_law_reference_still_carries():
    refs = parse_citation_block("(職業安全衛生設施規則第21條及同規則第224條)")
    assert [(r.law, r.article) for r in refs] == [("職業安全衛生設施規則", 21), ("職業安全衛生設施規則", 224)]


# ---------------- 3-2 裁決：項款分寫列舉與範圍（review50 MISSING）、錯字別名（CC-8） ----------------
@pytest.mark.parametrize("block, ids", [
    ("(職業安全衛生設施規則第57條第1項及第2項)", ["職業安全衛生設施規則/a57/p1", "職業安全衛生設施規則/a57/p2"]),
    ("(職業安全衛生設施規則第225條第1項、第2項)", ["職業安全衛生設施規則/a225/p1", "職業安全衛生設施規則/a225/p2"]),
    ("(職業安全衛生法第27條第1項第1款至第3款)", [f"職業安全衛生法/a27/p1/s{i}" for i in (1, 2, 3)]),
    ("(職業安全衛生法第27條第1項第1至3款)", [f"職業安全衛生法/a27/p1/s{i}" for i in (1, 2, 3)]),
    ("(職業安全衛生法第6條第1項第1款及第5款)", ["職業安全衛生法/a6/p1/s1", "職業安全衛生法/a6/p1/s5"]),
])
def test_split_enumeration_and_ranges(block, ids):
    assert [r.canonical_id() for r in parse_citation_block(block)] == ids


def test_typo_aliases_from_law_classes():
    from kggse.aliases import build_aliases
    from kggse.citations import BUILTIN_ALIASES, use_aliases
    import yaml
    from pathlib import Path
    lc = yaml.safe_load((Path(__file__).resolve().parents[1] / "configs" / "law_classes.yaml").read_text(encoding="utf-8"))
    t = build_aliases([], lc, BUILTIN_ALIASES)
    use_aliases({a: (e["canonical"], e["flags"]) for a, e in t["entries"].items()})
    try:
        for raw, law in [("職業安全管理辦法第3條", "職業安全衛生管理辦法"), ("職業安全衛生管理辨法第3條", "職業安全衛生管理辦法"),
                         ("職業安全衛生管理辦法第辦法第8條第2項", "職業安全衛生管理辦法"),
                         ("營造業安全衛生設施標準第19條", "營造安全衛生設施標準"),
                         ("營造安全衛生設施規則第18條", "營造安全衛生設施標準"),        # 不能被「設施規則」簡稱吃掉
                         ("勞工安全健康保護規則第10條", "勞工健康保護規則"),
                         ("職業全衛生法第6條", "職業安全衛生法"),
                         ("固定式起重機安全構造標準第5條", "固定式起重機安全檢查構造標準")]:
            r = parse_citation_block(f"({raw})")[0]
            assert r.law == law and "TYPO_ALIAS" in r.flags, raw
        assert parse_citation_block("(職業安全衛生規則第5條)")[0].law is None     # 維持無法解析
    finally:
        use_aliases()


@pytest.mark.parametrize("block, ids", [
    ("(營造安全衛生設施標準第18條第1項第3款、第2項)", ["營造安全衛生設施標準/a18/p1/s3", "營造安全衛生設施標準/a18/p2"]),
    ("(營造安全衛生設施標準第18條第1項第1、3款及第2項)",
     ["營造安全衛生設施標準/a18/p1/s1", "營造安全衛生設施標準/a18/p1/s3", "營造安全衛生設施標準/a18/p2"]),
    ("(職業安全衛生設施規則第224條第1項、第225條第2項)", ["職業安全衛生設施規則/a224/p1", "職業安全衛生設施規則/a225/p2"]),
])
def test_paragraph_continuation_after_item(block, ids):
    """suspect20_dev 發現：款之後再接「、第2項」原本被丟掉。"""
    assert [r.canonical_id() for r in parse_citation_block(block)] == ids

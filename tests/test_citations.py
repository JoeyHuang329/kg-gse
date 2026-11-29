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

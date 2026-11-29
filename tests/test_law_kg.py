from kggse.law_kg import extract_numbers, cn_number, extract_definitions, extract_formulas, extract_refs, extract_exceptions

def test_cn_number():
    assert cn_number("二") == 2 and cn_number("四十") == 40 and cn_number("○．一七") == 0.17 and cn_number("1.5") == 1.5

def test_numbers_with_ops_and_units():
    ns = extract_numbers("雇主對於高度二公尺以上之工作場所，工作臺寬度應在四十公分以上，未滿十八歲者不得從事")
    keys = {(n.dim, round(n.value, 4), n.op) for n in ns}
    assert ("length", 2.0, ">=") in keys and ("length", 0.4, ">=") in keys and ("age", 18.0, "<") in keys
    # 阿拉伯數字（改寫句常見）與國字換算後相同
    assert {n.key() for n in extract_numbers("高度2公尺以上")} == {n.key() for n in extract_numbers("高度二公尺以上")}

def test_definitions():
    t = "本標準用詞定義如下：\n一、升降路：指以牆壁或圍護物圍護，供作搬器升降之通路者。\n二、攀登梯：專供升降機操作、維護\n、檢點等人員使用之梯子。"
    d = dict(extract_definitions(t))
    assert d["升降路"].startswith("以牆壁") and "檢點" in d["攀登梯"]

def test_formula_and_lookup():
    t = "受壓縮之結構部分，其容許應力計算如下：\nσk = σa / ω\n式中，σk：容許挫曲應力值\nω：挫曲係數如附表規定\nσa：容許壓縮應力值"
    f = extract_formulas(t)[0]
    assert "σk" in f.expr and f.variables["ω"].startswith("挫曲係數") and f.lookups == {"ω": "附表"}

def test_refs_and_exceptions():
    t = "依前條規定設置之護欄，應符合第十九條第一項規定；本標準依職業安全衛生法第六條第三項規定訂定之。數值如附表一。但經中央主管機關認可者，不在此限。"
    r = extract_refs(t)
    kinds = [x["kind"] for x in r]
    assert "relative" in kinds and "appendix" in kinds
    assert any(x["kind"] == "internal" and x["article"] == 19 and x["paragraph"] == 1 for x in r)
    assert any(x["kind"] == "external" and x["article"] == 6 for x in r)
    assert extract_exceptions(t) == ["經中央主管機關認可"]

def test_stacked_fraction_formula_from_moj_pdf():
    t = "應依下式計算：\nλ＜20  時，σk ＝σca\n                      1\n20≦λ≦200 時，σk ＝─σca\n                      ω\n式中之σk、σca、ω 及λ 分別代表下列之值：\nσk ：容許挫曲應力。\nω：挫曲係數如附表規定。\nλ：有效細長比。"
    fs = extract_formulas(t)
    assert any("(1)/(ω)" in f.expr and "STACKED_FRACTION" in f.expr for f in fs)
    assert fs[0].lookups == {"ω": "附表"} and "λ" in fs[0].variables


def test_numbers_comparative_prefix():
    ops = {n.raw: n.op for n in extract_numbers("設置高度應大於三點八公尺，間距小於十公尺，不得小於二公尺")}
    assert ops["大於三點八公尺"] == ">"
    assert ops["小於十公尺"] == "<"
    assert ops["不得小於二公尺"] == ">="


KNOWN = {"職業安全衛生法", "職業安全衛生設施規則", "危險性機械及設備安全檢查規則", "營造安全衛生設施標準"}


def test_refs_ben_fa_in_subordinate_law():
    """子法中的「本法」＝母法：external＋target_law；「本標準／本規則／本辦法」與無前綴「第N條」才是 internal。"""
    parent = "職業安全衛生法"
    t = ("本標準依據職業安全衛生法（以下簡稱本法）第十六條第三項及規費法第十條訂定之。"
         "依本法第十一條規定；本標準第三條、本規則第四條、本辦法第五條及第六條；"
         "依職業安全衛生設施規則第二百十條、危險性機械及設備安全檢查規則第九十條辦理；同法第七條。")
    r = [x for x in extract_refs(t, self_law="危險性機械及設備檢查費收費標準", parent_law=parent, known_laws=KNOWN) if x["kind"] in ("internal", "external")]
    by = {(x["article"]): x for x in r}
    assert by[16]["kind"] == "external" and by[16]["target_law"] == parent and by[16]["via"] == "本法" and by[16]["paragraph"] == 3
    assert by[10]["kind"] == "external" and by[10]["target_law"] is None and by[10]["target_text"] == "規費法"
    assert by[11]["kind"] == "external" and by[11]["target_law"] == parent
    assert by[6]["kind"] == "internal"   # 「本辦法第五條及第六條」→ 第六條接在「及」後面，無前綴 → internal
    assert by[3]["kind"] == "internal" and by[3]["via"] == "本標準"
    assert by[4]["kind"] == "internal" and by[5]["kind"] == "internal"
    assert by[210]["kind"] == "external" and by[210]["target_law"] == "職業安全衛生設施規則"
    assert by[7]["kind"] == "external" and by[7]["target_law"] is None and by[7]["via"] == "同法"
    # 內部參照與外部參照的目標不可混：「危險性機械及設備安全檢查規則第五條」是外部，且名稱含「及」不被截斷
    ext5 = [x for x in r if x["kind"] == "external" and x["article"] == 90]
    assert ext5 and ext5[0]["target_law"] == "危險性機械及設備安全檢查規則"


def test_refs_ben_fa_in_parent_law_itself_and_unresolved():
    t = "雇主依本法第六條第一項規定辦理；本法第十條。"
    r = extract_refs(t, self_law="職業安全衛生法", parent_law="職業安全衛生法", known_laws=KNOWN)
    assert [x["kind"] for x in r] == ["internal", "internal"] and r[0]["via"] == "本法"
    r2 = extract_refs(t, self_law="某子法規則", parent_law=None, known_laws=KNOWN)
    assert [x["kind"] for x in r2] == ["external", "external"] and r2[0]["target_law"] is None and r2[0]["via"] == "本法"


def test_refs_ben_gui_ze_is_internal_even_without_context():
    r = extract_refs("本規則第五條及本標準第三條規定")
    assert [x["kind"] for x in r] == ["internal", "internal"]


def test_resolve_parent_law():
    from kggse.law_kg import resolve_parent_law
    a1 = "本標準依據職業安全衛生法（以下簡稱本法）第十六條第三項及規費法第十條訂定之。"
    assert resolve_parent_law("危險性機械及設備檢查費收費標準", a1, KNOWN) == ("職業安全衛生法", "ABBREV_CLAUSE")
    a1b = "本規則依職業安全衛生法第六條第三項及勞動檢查法第十八條訂定之。"
    assert resolve_parent_law("某規則", a1b, KNOWN) == ("職業安全衛生法", "FIRST_NAMED_AMBIGUOUS")
    a1c = "本規則依職業安全衛生法第六條第三項規定訂定之。"
    assert resolve_parent_law("某規則", a1c, KNOWN) == ("職業安全衛生法", "ONLY_NAMED")
    assert resolve_parent_law("職業安全衛生法", "為防止職業災害，特制定本法。", KNOWN) == ("職業安全衛生法", "SELF")
    assert resolve_parent_law("某規則", "本規則訂定之。", KNOWN) == (None, "UNRESOLVED")


def test_parent_name_excludes_banfa_and_ben_fa_shixing_xize():
    from kggse.law_kg import resolve_parent_law
    assert resolve_parent_law("優先管理化學品之指定及運作管理辦法", "本辦法依職業安全衛生法（以下簡稱本法）第十四條第三項規定訂定之。", KNOWN | {"職業安全衛生法施行細則"}) == ("職業安全衛生法", "ABBREV_CLAUSE")
    k = KNOWN | {"職業安全衛生法施行細則"}
    r = extract_refs("依本法施行細則第三十條；指勞動檢查法第十八條", self_law="某規則", parent_law="職業安全衛生法", known_laws=k)
    assert r[0]["target_law"] == "職業安全衛生法施行細則" and r[0]["via"].startswith("本法")
    assert r[1]["target_text"] == "勞動檢查法"


def test_resolve_parent_law_yixia_cheng():
    from kggse.law_kg import resolve_parent_law
    assert resolve_parent_law("危險性機械及設備安全檢查規則", "本規則依職業安全衛生法（以下稱本法）第十六條第四項規定訂定之。", KNOWN) == ("職業安全衛生法", "ABBREV_CLAUSE")

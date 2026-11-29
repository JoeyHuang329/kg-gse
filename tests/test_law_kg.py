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
    # 變數歸屬在「式」層級：第一式（λ＜20）沒有 ω；合併後的分數式才有 ω，且只有它帶 LOOKUP（附表）
    assert fs[0].lookups == {} and set(fs[0].variables) == {"λ", "σk"}
    stk = next(f for f in fs if "STACKED_FRACTION" in f.expr)
    assert stk.lookups == {"ω": "附表"} and set(stk.variables) == {"λ", "σk", "ω"}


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


def test_variable_definition_keeps_numbered_subitems():
    """吊籠標準 §9：「Ｆ：取下列之任一較小值者：」後面的 1. 2. 子項要併入變數說明（原本只抓到第一行）。"""
    t = ("吊籠工作台底板使用鋁合金材料之容許彎曲應力值，應依下式計算：\nσba＝Ｆ／1.7，式中之σba 及Ｆ分別表示下列之值：\n"
         "σba：容許彎曲應力。\nＦ：取下列之任一較小值者：\n    1.降伏強度。\n    2.抗拉強度除以 1.2。")
    f = extract_formulas(t)[0]
    assert f.variables["σba"] == "容許彎曲應力"
    assert f.variables["F"].startswith("取下列之任一較小值者")
    assert "降伏強度" in f.variables["F"] and "抗拉強度除以1.2" in f.variables["F"].replace(" ", "")


def test_refs_carry_law_over_je_connector():
    """「本法第二十九條第一項第三款及第三十條第一項第五款」：第二個條號沿用前一個的法規（原本被當成 internal，會連到同版本的別條）。"""
    parent = "職業安全衛生法"
    t = "本標準依本法第二十九條第二項及第三十條第四項規定訂定之；依職業安全衛生設施規則第三條、第五條辦理；本標準第七條及第八條。"
    r = extract_refs(t, self_law="某標準", parent_law=parent, known_laws=KNOWN)
    by = {x["article"]: x for x in r}
    assert by[29]["kind"] == "external" and by[30]["kind"] == "external" and by[30]["target_law"] == parent and by[30].get("carried")
    assert by[5]["kind"] == "external" and by[5]["target_law"] == "職業安全衛生設施規則"
    assert by[7]["kind"] == "internal" and by[8]["kind"] == "internal"
    # 前項、前條之後的「及第N條」不承接（前一個條號參照不緊鄰）
    r2 = extract_refs("依本法第六條規定，前項及第五條所定", self_law="某標準", parent_law=parent, known_laws=KNOWN)
    assert [x["kind"] for x in r2 if "article" in x] == ["external", "internal"]


def test_stacked_fraction_drops_raw_half_line():
    t = "應依下式計算：\n20≦λ≦200 時，σk ＝─σca\n                      ω\n式中之σk、ω 分別代表下列之值：\nω：挫曲係數如附表規定。"
    t = t.replace("：\n20", "：\n                      1\n20")
    fs = extract_formulas(t)
    assert not any(f.expr.strip().endswith("─σca") for f in fs)
    assert any("STACKED_FRACTION" in f.expr for f in fs)


def test_variable_definition_wrapped_subitems_and_stop_at_next_paragraph():
    """吊籠 §5：子項有折行（「1.…，」＋「以下均同。」＋「2.…」）；§9：子項之後是下一項（`2   …`）不可併入。"""
    t5 = ("應依下列各式計算：\nσta＝F/1.7\n式中之 F、σta 分別表示下列之值：\nF ：取下列任一較小值者：\n"
          "    1.降伏強度或降伏點。單位：牛頓／平方公厘（公斤／平方公分），\n    以下均同。\n    2.抗拉強度除以 1.2。\nσta：容許抗拉應力。")
    f = extract_formulas(t5)[0]
    assert f.expr == "σta=F/1.7" and f.variables["σta"] == "容許抗拉應力"
    assert "以下均同" in f.variables["F"] and "抗拉強度除以1.2" in f.variables["F"]
    t9 = "σba＝Ｆ／1.7，式中之σba 及Ｆ分別表示下列之值：\nσba：容許彎曲應力。\nＦ：取下列之任一較小值者：\n    1.降伏強度。\n    2.抗拉強度除以 1.2。\n2   工作台底板使用木材時，其纖維方向之應力值，應為下表規定之值以下："
    f9 = extract_formulas(t9)[0]
    assert f9.expr == "σba=F/1.7"                                  # 算式行尾端的「式中…」不算算式
    assert f9.variables["F"].endswith("抗拉強度除以1.2。") and "工作台" not in f9.variables["F"]


A13 = ("1   風荷重應依下式計算：\nＷ＝qCA\n式中之 W、q、C  及 A  分別表示下列之值：\nW ：風荷重。單位：牛頓。\nq ：速度壓。單位：牛頓／平方公尺。\n"
       "C ：風力係數。\nA ：受風面積。單位：平方公尺。\n2   前項之速度壓應依下式計算：\nｑ＝83 √h\n式中之 h  為自地面起算之受風面高度值（公尺）。\n"
       "4   受風面積應依下式計算：\nＡ＝A1＋Am＋An\n式中之 A、A1、Am  及 An 分別表示下列之值：\nA ：總受風面積（平方公尺）。\n"
       "A1：第一受風面之投影面積（平方公尺）。\nAm：第二受風面以後各面與前一面未重疊部分投影面積之和（平方公尺）\n    。\n"
       "An：第二受風面以後各面與前一面重疊部分投影面積乘以對應於各該面依\n    附表二所示之減低率，所得面積之和（平方公尺）。")


def test_formula_variables_are_attributed_per_formula_and_wrapped_defs_are_complete():
    """移動式起重機 §13：W＝qCA 只收 W、q、C、A（說明取自它自己的「式中」區塊）；A＝A1＋Am＋An 才有 A1、Am、An，且 A 的說明是「總受風面積」。"""
    fs = {f.expr: f for f in extract_formulas(A13)}
    w = fs["W=qCA"]
    assert set(w.variables) == {"W", "q", "C", "A"} and w.variables["A"] == "受風面積"
    a = fs["A=A1+Am+An"]
    assert set(a.variables) == {"A", "A1", "Am", "An"} and a.variables["A"] == "總受風面積(平方公尺)"
    assert a.variables["Am"].endswith("之和(平方公尺)") and a.variables["Am"].count("。") == 0
    assert a.variables["An"].startswith("第二受風面以後各面與前一面重疊部分") and a.variables["An"].endswith("之和(平方公尺)")
    assert "附表二" in a.variables["An"] and a.lookups == {"An": "附表二"}


def test_symbols_in_prefers_longest_and_allows_juxtaposition():
    from kggse.law_kg import symbols_in
    assert symbols_in("W=qCA", {"W", "q", "C", "A", "A1"}) == {"W", "q", "C", "A"}
    assert symbols_in("A=A1+Am+An", {"A", "A1", "Am", "An"}) == {"A", "A1", "Am", "An"}
    assert symbols_in("σk =σca", {"σk", "σca", "ω"}) == {"σk", "σca"}


def test_refs_range_articles_paragraphs_and_kuan():
    parent = "職業安全衛生法"
    r = extract_refs("第五條至第八條；本法第三條至第五條；第七條至前條；", self_law="某標準", parent_law=parent, known_laws=KNOWN)
    assert r[0]["range_to"] == {"article": 8, "sub": None} and r[1]["range_end"] and r[1]["article"] == 8
    assert r[2]["kind"] == "external" and r[2]["range_to"]["article"] == 5 and r[3]["kind"] == "external" and r[3]["range_end"]   # 終點承接前綴
    assert r[4]["range_to"] == "前條" and r[5]["kind"] == "relative" and r[5]["range_end"]
    r = extract_refs("第三條第二項至第四項；第六條第一項第二款至第四款", self_law="某標準", known_laws=KNOWN)
    assert r[0]["paragraph"] == 2 and r[0]["paragraph_to"] == 4 and r[0]["raw"] == "第三條第二項至第四項"
    assert r[1]["paragraph"] == 1 and r[1]["kuan"] == 2 and r[1]["kuan_to"] == 4


def test_refs_bare_paragraph_and_kuan_inherit_previous_article():
    parent = "職業安全衛生法"
    r = extract_refs("依本法第十八條第二項及第三項規定；第六條第一項第二款及第三款、第五款；第十二條第三項及第十六條第四項。", self_law="某標準", parent_law=parent, known_laws=KNOWN)
    d = [x for x in r if x.get("detail")]
    assert (d[0]["article"], d[0]["paragraph"], d[0]["kuan"], d[0]["kind"], d[0]["target_law"]) == (18, 3, None, "external", parent)
    assert [(x["article"], x["paragraph"], x["kuan"]) for x in d[1:]] == [(6, 1, 3), (6, 1, 5)]       # 款沿用前一個條與項
    last = [x for x in r if x["article"] == 16][0]
    assert not last.get("detail") and last["paragraph"] == 4                                          # 有條號者不是承接的項
    # 承接的是「最近的」條號：「第六條第一項、第七條、第三項」的第三項屬於第七條，不是第六條
    r2 = extract_refs("第六條第一項、第七條、第三項規定", self_law="某標準", known_laws=KNOWN)
    assert [(x["article"], x["paragraph"]) for x in r2 if x.get("detail")] == [(7, 3)]
    # 沒有前一個條號 → 不承接
    assert not [x for x in extract_refs("依第三項及第四項規定", self_law="某標準", known_laws=KNOWN) if x.get("detail")]


def test_refs_relative_with_details():
    r = extract_refs("前項第二款、前條第一項及本條第二項規定", self_law="某標準", known_laws=KNOWN)
    assert [(x["target"], x.get("paragraph"), x.get("kuan")) for x in r if x["kind"] == "relative" and not x.get("detail")] == \
        [("前項", None, 2), ("前條", 1, None), ("本條", 2, None)]

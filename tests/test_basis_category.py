"""母法款別（職安法第 6 條第 1 項各款）：抽取、版本間款層級對齊、basis_category_at。全部合成資料。"""
from kggse.basis_category import extract_basis_categories, align_basis, build_basis_table, basis_category_at
from kggse.versions import VersionRegistry


def ver(eff, kuan_texts, extra_paras=True):
    vid = f"職業安全衛生法@{eff}"
    p1 = {"num": 1, "text": "雇主對下列事項應有符合規定之必要安全衛生設備及措施：", "id": "p1",
          "children": [{"num": i + 1, "text": t, "children": [], "id": f"p1/s{i + 1}"} for i, t in enumerate(kuan_texts)]}
    paras = [p1] + ([{"num": 2, "text": "前項設備之標準，由中央主管機關定之。", "children": [{"num": 1, "text": "一、不是款別", "children": [], "id": "p2/s1"}], "id": "p2"}] if extra_paras else [])
    return {"version_id": vid, "law": "職業安全衛生法", "law_name_at_version": "職業安全衛生法", "effective_from": eff, "amended_on": eff,
            "flags": [], "articles": [{"key": "a5", "paragraphs": [], "text": ""}, {"key": "a6", "paragraphs": paras, "text": ""}]}


V1 = ver("2013-07-03", ["一、防止機械、設備或器具等引起之危害。", "二、防止爆炸性或發火性等物質引起之危害。", "三、防止水患或火災等引起之危害。"])
V2 = ver("2019-06-15", ["一、防止機械、設備或器具等引起之危害。", "二、防止爆炸性或發火性等物質引起之危害。", "三、防止水患、風災或火災等引起之危害。"])
V3 = ver("2026-07-01", ["一、防止機械、設備或器具等引起之危害。", "二、新增之款。", "三、防止爆炸性或發火性等物質引起之危害。", "四、防止水患、風災或火災等引起之危害。"])


def test_extract_only_paragraph_1_kuan_from_pdf_text():
    cats = extract_basis_categories(V1)
    assert [c["id"] for c in cats] == [f"職業安全衛生法@2013-07-03/a6/p1/s{k}" for k in (1, 2, 3)]
    assert cats[2]["text"] == "三、防止水患或火災等引起之危害。" and cats[2]["text_body"] == "防止水患或火災等引起之危害。"
    assert extract_basis_categories({"version_id": "x", "articles": []}) == []


def test_align_basis_kinds():
    a, b, c = (extract_basis_categories(v) for v in (V1, V2, V3))
    ab = {r["old"]: r for r in align_basis(a, b)}
    assert ab[1]["kind"] == ab[2]["kind"] == "SAME" and ab[3]["kind"] == "MODIFIED" and 0.8 < ab[3]["score"] < 1
    bc = align_basis(b, c)
    kinds = {(r["old"], r["new"]): r["kind"] for r in bc}
    assert kinds[(1, 1)] == "SAME"
    assert kinds[(2, 3)] == "MOVED"             # 第 2 款文字出現在新版第 3 款（增款造成移位）→ 人工確認
    assert kinds[(None, 2)] == "ADDED"
    assert kinds[(3, 4)] == "MOVED"


def test_basis_table_and_basis_category_at():
    reg = VersionRegistry.from_version_dicts([V1, V2, V3])
    table = build_basis_table({v["version_id"]: v for v in (V1, V2, V3)}, reg)
    assert [b["n"] for b in table["versions"]] == [3, 3, 4]
    assert len(table["alignment"]) == 2
    assert table["versions"][0]["categories"][0]["valid_to"] == "2019-06-15"
    at = basis_category_at("2020-01-01", reg, table)
    assert len(at) == 3 and at[2]["text"].startswith("三、防止水患、風災")
    assert len(basis_category_at("2026-11-29", reg, table)) == 4
    assert basis_category_at("2013-01-01", reg, table) == []     # 早於最早版本 → 空（呼叫端報缺版本，不用其他版本代替）

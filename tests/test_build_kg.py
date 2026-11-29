"""知識圖譜建構（kggse.kg_builder）：合成的三部法規（母法職業安全衛生法、子法乙標準、另一子法丙規則），不使用真實 PDF。"""
import pytest

from kggse.aliases import build_aliases
from kggse.kg_builder import KGBuilder
from kggse.versions import VersionRegistry


def _paras(items):
    """items: [str | (str, [child str])] → parse_laws 格式的 paragraphs（含 id）。"""
    out = []
    for i, it in enumerate(items, 1):
        text, kids = (it, []) if isinstance(it, str) else it
        out.append({"num": i, "text": text, "flags": [], "id": f"p{i}",
                    "children": [{"num": j, "text": k, "flags": [], "children": [], "id": f"p{i}/s{j}"} for j, k in enumerate(kids, 1)]})
    return out


def art(vid, key, items, chapter="第一章 總則", text=None, tables=None, tokens=None):
    paras = _paras(items if isinstance(items, list) else [items])
    flat = text or "\n".join((f"{p['num']}   " if len(paras) > 1 else "") + p["text"] + "".join("\n" + c["text"] for c in p["children"]) for p in paras)
    m = key[1:].split("-")
    return {"node_id": f"{vid}/{key}", "key": key, "article": int(m[0]), "article_sub": int(m[1]) if len(m) > 1 else None,
            "chapter": chapter, "page": 1, "deleted": False, "flags": [], "text": flat, "text_flat": flat, "paragraphs": paras,
            "tables": tables or [], "appendix_tokens": tokens if tokens is not None else []}


def ver(law, eff, arts, parent=None, basis="ONLY_NAMED"):
    vid = f"{law}@{eff}"
    return {"version_id": vid, "law": law, "law_name_at_version": law, "effective_from": eff, "amended_on": eff, "promulgated_on": None,
            "effective_from_source": "test", "flags": [], "parent_law": parent, "parent_law_basis": basis, "source_file": f"{law}_{eff}.pdf",
            "source_sha256": "0" * 8, "articles": [art(f"{law}@{eff}", *a[:2], **(a[2] if len(a) > 2 else {})) for a in arts]}


DEF2 = "本標準用詞，定義如下：\n一、升降路：供搬器升降之通路。"
STK = ("應依下式計算：\n                      1\n20≦λ≦200 時，σk ＝─σca\n                      ω\n"
       "式中之σk、ω 分別代表下列之值：\nσk：容許應力。\nω：係數如附表一規定。")
KUAN = ["一、防止機械引起之危害。", "二、防止爆炸性物質引起之危害。"]

JIA1 = ver("職業安全衛生法", "2019-01-01", [("a1", "為保護勞工，制定本法。"),
                                  ("a2", "本法用詞，定義如下：\n一、勞工：指受僱從事工作獲致工資者。\n二、雇主：指事業主或事業之經營負責人。"),
                                  ("a3", "雇主應設置護欄。"), ("a4", "違反第三條規定者，處罰鍰。"),
                                  ("a6", [("雇主對下列事項應有必要設備：", KUAN), "前項標準，由中央主管機關定之。"])], parent="職業安全衛生法", basis="SELF")
JIA2 = ver("職業安全衛生法", "2021-06-01", [("a1", "為保護勞工，制定本法。"), ("a2", "本法用詞，定義如下：\n一、勞工：指受僱從事工作獲致工資者。"),
                                  ("a3", "雇主應設置護欄及安全網。")], parent="職業安全衛生法", basis="SELF")
YI1 = ver("乙標準", "2020-01-01", [
    ("a1", "本標準依職業安全衛生法第三條及第四條規定訂定之。"),
    ("a2", DEF2),
    ("a3", ["雇主設置之升降路，其高度應在二公尺以上。", "前項高度，依前條規定；依職業安全衛生法第三條及勞動基準法第三條、規費法第十條辦理。但經核准者，不在此限。"]),
    ("a4", STK, {"text": STK}),
    ("a5", "引用附表一及附表二。", {"tokens": ["附表一", "附表二"]}),
    ("a6", "本標準自發布日施行。")], parent="職業安全衛生法")
YI2 = ver("乙標準", "2022-01-01", [
    ("a1", "本標準依職業安全衛生法第三條規定訂定之。"), ("a2", "本標準適用於升降路。"),
    ("a3", "雇主設置之升降路，應有護欄。第五條所定附表一，準用之。"), ("a5", "引用附表一。", {"tokens": ["附表一"]}),
    ("a7", "吊籠使用鋁合金材枓。"), ("a8", "本標準第九十九條不存在。"), ("a9", "依勞工安全衛生法第八條辦理。")], parent="職業安全衛生法")
BING1 = ver("丙規則", "2020-01-01", [("a1", "本規則依職業安全衛生法第三條訂定之。"), ("a2", "雇主設置升降路時，應通知勞工。")], parent="職業安全衛生法")
BING0 = ver("丙規則", "2018-06-01", [("a1", "本規則依職業安全衛生法第三條訂定之。")], parent="職業安全衛生法")
ALL = [JIA1, JIA2, YI1, YI2, BING1, BING0]

APPX = [{"appendix_id": "乙標準@2022-01-01/appendix/附表一", "law": "乙標準", "appendix_no": "附表一", "title": "附表一挫曲係數", "kind": "lookup",
         "kind_basis": "by_filename", "n_tables": 1, "n_pages": 1, "scanned": False, "flags": ["APPENDIX_VERSION_ASSUMED"], "file": "x.PDF",
         "bound_version": "乙標準@2022-01-01", "tables": [{"markdown": "| λ | 0 |\n|---|---|\n| 20 | 1.0 |", "rows": [["λ", "0"], ["20", "1.0"]]}]},
        {"appendix_id": "乙標準@2022-01-01/appendix/附表三", "law": "乙標準", "appendix_no": "附表三", "title": "附表三空氣中有害物容許濃度", "kind": "threshold",
         "kind_basis": "by_filename", "n_tables": 1, "n_pages": 1, "scanned": False, "flags": [], "file": "y.PDF", "bound_version": "乙標準@2022-01-01",
         "tables": [{"markdown": "", "rows": [["編號", "中文名稱", "容許濃度 ppm", "mg/m3"], ["1", "乙醛", "100", "180"], ["2", "醋酸", "10", "25"]]}]}]


def build(versions=ALL, **kw):
    reg = VersionRegistry.from_version_dicts(versions, as_of="2026-11-29")
    reg.enact["乙標準@2022-01-01"] = {"article_dates": {"a3": {"effective_from": "2027-01-01", "partial": True, "clause": "第三條自…"}}, "base": {}}
    aliases = build_aliases(versions, {}, {"勞動基準法": ("勞動基準法", []), "勞工安全衛生法": ("職業安全衛生法", ["OLD_NAME", "RENUMBER_CHECK"])})
    b = KGBuilder({v["version_id"]: v for v in versions}, reg, kw.pop("appendices", APPX), kw.pop("concepts", None), kw.pop("align_pairs", None),
                  None, kw.pop("corrections", []), aliases, {"職業安全衛生法": "parent"}, **kw)
    b.build()
    nodes, edges, unres = b.output()
    return b, {n["node_id"]: n for n in nodes}, edges, unres


def E(edges, rel, src=None, dst=None):
    return [e for e in edges if e["rel"] == rel and (src is None or e["src"] == src) and (dst is None or e["dst"] == dst)]


@pytest.fixture(scope="module")
def kg():
    return build(corrections=[{"version_id": "乙標準@*", "article": "a7", "from": "材枓", "to": "材料", "reason": "錯字"}])


def test_node_types_and_forbidden_edges(kg):
    b, N, edges, _ = kg
    types = {n["type"] for n in N.values()}
    assert {"Law", "LawVersion", "Article", "Paragraph", "Term", "NumericConstraint", "Formula", "Variable", "Appendix",
            "AppendixRow", "Exception", "BasisCategory"} <= types
    assert not {e["rel"] for e in edges} & {"BASIS_CATEGORY", "CO_CITED", "BASIS_OF"}      # 只能用 train 統計（P5 之後）
    assert N["乙標準@2020-01-01"]["valid_to"] == "2022-01-01" and N["乙標準@2022-01-01"]["valid_to"] is None


def test_refers_to_internal_relative_and_paragraph(kg):
    _, N, edges, _ = kg
    a3 = "乙標準@2020-01-01/a3"
    rel = E(edges, "REFERS_TO", a3, f"{a3}/p1")
    assert rel and rel[0]["ref_kind"] == "relative" and rel[0]["src_paragraph"] == "p2"       # 前項 → 第 1 項
    assert E(edges, "REFERS_TO", a3, "乙標準@2020-01-01/a2")                                      # 前條 → 第 2 條
    a3b = "乙標準@2022-01-01/a3"
    r = E(edges, "REFERS_TO", a3b, "乙標準@2022-01-01/a5")
    assert r and r[0]["ref_kind"] == "internal" and "【第五條】" in r[0]["ctx"]


def test_external_resolves_to_version_valid_at_source_effective_from(kg):
    _, N, edges, unres = kg
    assert E(edges, "REFERS_TO", "乙標準@2020-01-01/a3", "職業安全衛生法@2019-01-01/a3")                   # 2020-01-01 當時有效的是 2019 版
    d = [e for e in edges if e["rel"] == "DELEGATED_BY"]
    assert {(e["src"], e["dst"]) for e in d} >= {("乙標準@2020-01-01/a1", "職業安全衛生法@2019-01-01/a3"), ("乙標準@2020-01-01/a1", "職業安全衛生法@2019-01-01/a4"),
                                                 ("乙標準@2022-01-01/a1", "職業安全衛生法@2021-06-01/a3"), ("丙規則@2020-01-01/a1", "職業安全衛生法@2019-01-01/a3")}
    reasons = {(u["rel"], u["reason"], u.get("target_text")) for u in unres}
    assert ("REFERS_TO", "EXTERNAL_LAW_NOT_IN_CORPUS", "勞動基準法") in reasons               # 語料外的法規 → 不連邊、計數
    assert any(u["rel"] == "REFERS_TO" and u.get("target_text") == "規費法" for u in unres)
    assert ("DELEGATED_BY", "NO_TARGET_VERSION_AT_DATE", "職業安全衛生法") in reasons                    # 丙規則@2018 比職業安全衛生法最早版本早
    # 目標條不存在：不亂連
    assert any(u["reason"] == "TARGET_ARTICLE_MISSING" and u["src"] == "乙標準@2022-01-01/a8" for u in unres)
    assert not E(edges, "REFERS_TO", "乙標準@2022-01-01/a8")


def test_terms_scope_candidates_and_context(kg):
    b, N, edges, _ = kg
    t = "乙標準@2020-01-01/term:升降路"
    assert N[t]["definition"].startswith("供搬器升降") and E(edges, "DEFINES", "乙標準@2020-01-01/a2", t)
    assert E(edges, "USES_TERM", "乙標準@2020-01-01/a3", t)
    ctx = N["乙標準@2020-01-01/a3"]["text_with_context"]
    assert "【用詞定義】" in ctx and "升降路：供搬器升降之通路" in ctx and ctx.startswith("乙標準｜第一章 總則｜第3條")
    # R4-13：新版沒有定義條 → 不跨版本套用，只標記
    assert not E(edges, "USES_TERM", "乙標準@2022-01-01/a3")
    assert "DEFINITIONS_IN_OTHER_VERSION_ONLY" in N["乙標準@2022-01-01"]["flags"]
    assert "【用詞定義】" not in N["乙標準@2022-01-01/a3"]["text_with_context"]
    # 跨法規同詞 → 只建 CANDIDATE，不進 text_with_context
    a = "丙規則@2020-01-01/a2"
    assert E(edges, "USES_TERM_CANDIDATE", a, t) and not E(edges, "USES_TERM", a, t)
    assert "供搬器升降之通路" not in N[a]["text_with_context"] and "【用詞定義】" not in N[a]["text_with_context"]
    # 母法的用詞也只是候選（雇主）
    assert E(edges, "USES_TERM_CANDIDATE", "乙標準@2020-01-01/a3", "職業安全衛生法@2019-01-01/term:雇主")
    assert not [e for e in edges if e["rel"] == "USES_TERM" and e["src"].startswith("乙標準") and "職業安全衛生法" in e["dst"]]


def test_text_corrections_keep_original_and_flag(kg):
    _, N, _, _ = kg
    n = N["乙標準@2022-01-01/a7"]
    assert "材枓" in n["text"] and "材料" in n["text_norm"] and "SOURCE_CORRECTED" in n["flags"] and "材料" in n["text_with_context"]
    p = N["乙標準@2022-01-01/a7/p1"]
    assert "材枓" in p["text"] and "材料" in p["text_norm"] and "SOURCE_CORRECTED" in p["flags"]
    assert "SOURCE_CORRECTED" not in N["乙標準@2022-01-01/a3"]["flags"] and N["乙標準@2022-01-01/a3"]["text_norm"] == N["乙標準@2022-01-01/a3"]["text"]


def test_not_yet_effective_article_level(kg):
    _, N, _, _ = kg
    a = N["乙標準@2022-01-01/a3"]
    assert "NOT_YET_EFFECTIVE" in a["flags"] and a["effective_from"] == "2027-01-01" and "EFFECTIVE_PARTIAL_SCOPE" in a["flags"]
    b = N["乙標準@2022-01-01/a5"]
    assert "NOT_YET_EFFECTIVE" not in b["flags"] and b["effective_from"] == "2022-01-01"


def test_formula_stacked_fraction_and_lookup_in(kg):
    _, N, edges, _ = kg
    f = [n for n in N.values() if n["type"] == "Formula" and n["node_id"].startswith("乙標準@2020-01-01/a4")]
    assert f and any("(1)/(ω)" in n["expr"] and "STACKED_FRACTION" in n["flags"] for n in f)
    lk = E(edges, "LOOKUP_IN", "乙標準@2020-01-01/a4/var:ω")
    assert lk and lk[0]["dst"] == "乙標準@2022-01-01/appendix/附表一"                           # 附表綁最新版本
    assert "APPENDIX_VERSION_ASSUMED" in lk[0]["flags"]                                        # 舊版本引用 → 版本是假設的
    assert E(edges, "VARIABLE_OF", "乙標準@2020-01-01/a4/var:ω")


def test_appendix_missing_rows_and_thresholds(kg):
    _, N, edges, _ = kg
    miss = N["乙標準@2022-01-01/appendix/附表二"]
    assert miss["type"] == "Appendix" and "APPENDIX_FILE_MISSING" in miss["flags"]              # R4-12：建節點並標缺檔
    assert E(edges, "CITES_APPENDIX", "乙標準@2020-01-01/a5", "乙標準@2022-01-01/appendix/附表二")
    assert E(edges, "CITES_APPENDIX", "乙標準@2022-01-01/a5", "乙標準@2022-01-01/appendix/附表一")
    assert not E(edges, "CITES_APPENDIX", "乙標準@2022-01-01/a5", "乙標準@2022-01-01/appendix/附表二")
    rows = [n for n in N.values() if n["type"] == "AppendixRow"]
    assert [r["cells"][1] for r in rows] == ["乙醛", "醋酸"]
    th = {e["dst"] for e in edges if e["rel"] == "HAS_THRESHOLD" and e["src"].endswith("/row0")}
    assert "num:ppm=100.0" in th and "num:mass_conc=180.0" in th


def test_basis_category_nodes_and_numbers(kg):
    _, N, edges, _ = kg
    s1 = "職業安全衛生法@2019-01-01/a6/p1/s1"
    assert N[s1]["type"] == "BasisCategory" and N[s1]["level"] == "subparagraph" and N[s1]["text"].startswith("一、")
    assert E(edges, "HAS_PART", "職業安全衛生法@2019-01-01/a6/p1", s1)
    assert "職業安全衛生法@2019-01-01/a6/p2/s1" not in N or N["職業安全衛生法@2019-01-01/a6/p2/s1"]["type"] != "BasisCategory"
    n = N["num:length>=2.0"]
    assert n["type"] == "NumericConstraint" and E(edges, "HAS_THRESHOLD", "乙標準@2020-01-01/a3/p1", "num:length>=2.0")


def test_exceptions_and_concepts_and_next_version():
    pairs = [{"old": "乙標準@2020-01-01", "new": "乙標準@2022-01-01",
              "rows": [{"old_key": "a3", "new_key": "a3", "kind": "MODIFIED", "score": 0.6}, {"old_key": "a2", "new_key": None, "kind": "DELETED", "score": 0.0}]}]
    b, N, edges, _ = build(concepts={"乙標準@2020-01-01": {"a3": "乙標準#c2"}, "乙標準@2022-01-01": {"a3": "乙標準#c2"}}, align_pairs=pairs)
    exc = [n for n in N.values() if n["type"] == "Exception"]
    assert exc and exc[0]["text"] == "經核准" and E(edges, "HAS_EXCEPTION", "乙標準@2020-01-01/a3/p2", exc[0]["node_id"])
    assert N["乙標準@2020-01-01/a3"]["concept_id"] == "乙標準#c2" and N["乙標準#c2"]["n_members"] == 2
    assert E(edges, "SAME_CONCEPT", "乙標準@2022-01-01/a3", "乙標準#c2")
    assert E(edges, "NEXT_VERSION", "乙標準@2020-01-01/a3", "乙標準@2022-01-01/a3")[0]["align_kind"] == "MODIFIED"
    assert E(edges, "NEXT_VERSION", "乙標準@2020-01-01", "乙標準@2022-01-01")
    assert not E(edges, "NEXT_VERSION", "乙標準@2020-01-01/a2")                                  # DELETED 不連


def test_text_with_context_length_cap():
    b, N, _, _ = build(context_max_chars=40)
    a = N["乙標準@2020-01-01/a3"]
    assert len(a["text_with_context"]) <= 40 and "CONTEXT_TRUNCATED" in a["flags"] and a["text_with_context"].endswith("…")


def test_carry_over_refs_in_delegation_text():
    # 「職業安全衛生法第三條及第四條」：第四條沿用職業安全衛生法（原本會被當成同版本的 internal，連到乙標準自己的第 4 條）
    _, N, edges, _ = build()
    assert not [e for e in edges if e["rel"] == "REFERS_TO" and e["src"] == "乙標準@2020-01-01/a1" and e["dst"] == "乙標準@2020-01-01/a4"]
    assert E(edges, "REFERS_TO", "乙標準@2020-01-01/a1", "職業安全衛生法@2019-01-01/a4")


def test_old_name_with_renumber_check_is_not_linked(kg):
    # 「勞工安全衛生法第八條」＝改名前的法規；舊條號是否等價是法律判斷 → 不自動連（列 unresolved，原因碼 OLD_NAME_RENUMBER_CHECK）
    _, N, edges, unres = kg
    assert any(u["reason"] == "OLD_NAME_RENUMBER_CHECK" and u["src"] == "乙標準@2022-01-01/a9" for u in unres)
    assert not E(edges, "REFERS_TO", "乙標準@2022-01-01/a9")


# ---------------------------------------------------------------- 範圍、承接的項／款、相對參照的細項
DING = ver("丁標準", "2020-01-01", [
    ("a1", "本標準第三條至第六條，及職業安全衛生法第三條至第四條規定。"),
    ("a2", [("依第三條第二項及第三項辦理；第三條第一項第二款及第三款規定。", []), "第三條第二項至第三項規定。"]),
    ("a3", [("雇主應：", ["一、設置護欄。", "二、設置安全網。"]), "第二項之規定。", "第三項之規定。"]),
    ("a4", [("下列規定：", ["一、甲。", "二、乙。"]), "前項第二款規定；", "前項第三款規定。"]),
    ("a4-1", "本條之一。"),
    ("a5", ["前條第一項規定。", "本條第一項規定；本條第二項規定。"]),
    ("a6", "（刪除）"),
    ("a7", "第五條至前條規定。"),
], parent="職業安全衛生法")
DING["articles"][5]["deleted"] = False
DING["articles"][6]["deleted"] = True            # a6 是刪除條


def build_ding(**kw):
    return build(ALL + [DING], **kw)


def refs_from(edges, src, **match):
    return [e for e in edges if e["rel"] == "REFERS_TO" and e["src"] == src and all(e.get(k) == v for k, v in match.items())]


def test_article_range_expands_to_existing_articles_in_version_order_including_deleted():
    _, N, edges, _ = build_ding()
    d = "丁標準@2020-01-01"
    rng = refs_from(edges, f"{d}/a1", via="RANGE", ref_kind="internal")
    assert sorted(e["dst"] for e in rng) == sorted(f"{d}/{k}" for k in ["a3", "a4", "a4-1", "a5", "a6"])        # 含「之一」條與刪除條
    assert [e for e in rng if e["dst"].endswith("/a6")][0]["target_deleted"] is True
    # 外部法規的範圍：終點承接前綴，兩條都連到職安法版本（2020 當時有效的是 2019-06-15 版）
    ext = refs_from(edges, f"{d}/a1", via="RANGE", ref_kind="external")
    assert sorted(e["dst"] for e in ext) == ["職業安全衛生法@2019-01-01/a3", "職業安全衛生法@2019-01-01/a4"]
    # 「第五條至前條」：前條＝a6（刪除條也算）
    assert sorted(e["dst"] for e in refs_from(edges, f"{d}/a7", via="RANGE")) == [f"{d}/a5", f"{d}/a6"]
    assert not refs_from(edges, f"{d}/a1", via="direct")                                                         # 終點不重複用 direct 連


def test_range_too_long_links_only_endpoints_and_logs_unresolved():
    _, N, edges, unres = build_ding(range_max_articles=3)
    d = "丁標準@2020-01-01"
    rng = refs_from(edges, f"{d}/a1", ref_kind="internal")
    assert sorted(e["dst"] for e in rng) == [f"{d}/a3", f"{d}/a6"] and all("RANGE_TOO_LONG" in e["flags"] for e in rng)
    assert any(u["reason"] == "RANGE_TOO_LONG" and u["src"] == f"{d}/a1" for u in unres)


def test_bare_paragraph_and_kuan_inherit_article_and_missing_structure_is_unresolved():
    _, N, edges, unres = build_ding()
    d = "丁標準@2020-01-01"
    a2 = refs_from(edges, f"{d}/a2", src_paragraph="p1")
    by = {(e["dst"], e["via"]) for e in a2}
    assert (f"{d}/a3/p2", "direct") in by and (f"{d}/a3/p3", "carried") in by          # 「第三條第二項及第三項」→ 第三項沿用第三條
    assert (f"{d}/a3/p1/s2", "direct") in by                                             # 款：連到最細的存在節點
    assert not [e for e in a2 if e["dst"].endswith("/p1/s3")]                           # 第三款不存在 → 不亂連
    assert any(u["reason"] == "DETAIL_NOT_FOUND" and u["src"] == f"{d}/a2" and u["mode"] == "carried" for u in unres)
    # 項範圍：第二項至第三項 → 兩項都連，via=RANGE
    # （同一對 src→dst 由多種機制產生時合成一條邊，via 記第一個、vias 記全部）
    rng = [e for e in edges if e["rel"] == "REFERS_TO" and e["src"] == f"{d}/a2" and "RANGE" in ([e["via"]] + e.get("vias", []))]
    assert sorted(e["dst"] for e in rng) == [f"{d}/a3/p2", f"{d}/a3/p3"]


def test_relative_references_resolve_to_finest_existing_node():
    _, N, edges, unres = build_ding()
    d = "丁標準@2020-01-01"
    assert refs_from(edges, f"{d}/a4", src_paragraph="p2")[0]["dst"] == f"{d}/a4/p1/s2"          # 前項第二款 → p1/s2（不停在項）
    e = refs_from(edges, f"{d}/a4", src_paragraph="p3")[0]
    assert e["dst"] == f"{d}/a4/p2" and e["kuan_missing"] == 3                                    # 前項第三款：p2 沒有款 → 停在存在的最細節點並標記
    assert refs_from(edges, f"{d}/a5", src_paragraph="p1")[0]["dst"] == f"{d}/a4-1/p1"           # 前條第一項（前條＝a4-1）
    p2 = refs_from(edges, f"{d}/a5", src_paragraph="p2")
    assert {e["dst"] for e in p2} == {f"{d}/a5/p1"}                                                 # 本條第一項→p1；本條第二項＝自己，略過
    assert all(e["via"] == "relative" for e in p2)


def test_variables_are_attributed_per_formula():
    a13 = ("1   風荷重應依下式計算：\nＷ＝qCA\n式中之 W、q、C  及 A  分別表示下列之值：\nW ：風荷重。\nq ：速度壓。\nC ：風力係數。\nA ：受風面積。\n"
           "2   受風面積應依下式計算：\nＡ＝A1＋Am＋An\n式中之 A、A1、Am  及 An 分別表示下列之值：\nA ：總受風面積。\nA1：第一面。\nAm：第二面以後之和\n    。\nAn：附表一所示之面積和。")
    v = ver("戊標準", "2020-01-01", [("a1", [a13], {"text": a13})], parent="職業安全衛生法")
    _, N, edges, _ = build(ALL + [v])
    d = "戊標準@2020-01-01/a1"
    fw = next(n["node_id"] for n in N.values() if n["type"] == "Formula" and n["node_id"].startswith(d) and n["expr"] == "W=qCA")
    fa = next(n["node_id"] for n in N.values() if n["type"] == "Formula" and n["node_id"].startswith(d) and n["expr"] == "A=A1+Am+An")
    vars_of = lambda f: sorted(N[e["src"]]["symbol"] for e in edges if e["rel"] == "VARIABLE_OF" and e["dst"] == f)
    assert vars_of(fw) == ["A", "C", "W", "q"] and vars_of(fa) == ["A", "A1", "Am", "An"]
    va = [e["src"] for e in edges if e["rel"] == "VARIABLE_OF" and e["dst"] == fa and N[e["src"]]["symbol"] == "A"][0]
    vw = [e["src"] for e in edges if e["rel"] == "VARIABLE_OF" and e["dst"] == fw and N[e["src"]]["symbol"] == "A"][0]
    assert va != vw and N[vw]["description"] == "受風面積" and N[va]["description"] == "總受風面積"     # 同符號、說明不同 → 兩個變數節點
    assert N[[e["src"] for e in edges if e["rel"] == "VARIABLE_OF" and e["dst"] == fa and N[e["src"]]["symbol"] == "Am"][0]]["description"] == "第二面以後之和"


def test_kuan_range_without_structure_falls_back_for_base_ref_but_not_for_inherited():
    # 「前條第一項第二款至第四款」，前條（a4-1）只有一項且沒有款：基準參照停在存在的最細節點並標 kuan_missing；承接的「第七款至第九款」不亂連 → unresolved
    v = ver("己標準", "2020-01-01", [("a1", [("本條：", ["一、甲。"])]), ("a1-1", "只有一項。"),
                                    ("a2", "前條第一項第二款至第四款及第七款至第九款規定。")], parent="職業安全衛生法")
    _, N, edges, unres = build(ALL + [v])
    d = "己標準@2020-01-01"
    e = [x for x in edges if x["rel"] == "REFERS_TO" and x["src"] == f"{d}/a2"]
    assert [(x["dst"], x.get("kuan_missing")) for x in e] == [(f"{d}/a1-1/p1", 2)]
    assert any(u["reason"] == "DETAIL_NOT_FOUND" and u["src"] == f"{d}/a2" and u["raw"] == "第七款至第九款" for u in unres)


def test_relative_kuan_range_expands_under_previous_paragraph():
    v = ver("庚標準", "2020-01-01", [("a1", [("雇主應：", ["一、甲。", "二、乙。", "三、丙。", "四、丁。"]), "前項第二款至第四款規定。"])], parent="職業安全衛生法")
    _, N, edges, _ = build(ALL + [v])
    d = "庚標準@2020-01-01/a1"
    got = sorted(e["dst"] for e in edges if e["rel"] == "REFERS_TO" and e["src"] == d)
    assert got == [f"{d}/p1/s2", f"{d}/p1/s3", f"{d}/p1/s4"]

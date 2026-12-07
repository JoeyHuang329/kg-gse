"""CC-18：refers_check10 發現的三件事（合成法規，不讀真實 PDF）。
a) 只有一項的條，款節點 ID＝<條>/p1/s<k>，且有文字；「前條第二款」連到這個節點。
b) 列舉沿用：「前條第二款、第三款」「第六條第一項、第二項」後面的款／項沿用前面的條號，另外產生邊。
c) 跨法規參照依「來源條的施行日」（CC-9 覆寫）選目標版本；目標版本本身也要已施行。"""
from test_build_kg import E, JIA1, JIA2, build, ver

DING = ver("丁規則", "2020-01-01", [
    ("a1", "本規則依職業安全衛生法第六條訂定之。"),
    ("a5", [("雇主應辦理下列事項：", ["一、設置護欄。", "二、設置安全網。", "三、使用安全帶。"])]),
    ("a6", ["未依前條第二款、第三款辦理者，應停止作業。", "前項停止作業，應予紀錄。"]),
    ("a7", "違反第六條第一項、第二項規定者，依職業安全衛生法第三條處理。"),
], parent="職業安全衛生法")
VERS = [JIA1, JIA2, DING]


def test_a_single_paragraph_kuan_node_id_and_text():
    _, N, edges, _ = build(VERS, appendices=[])
    sid = "丁規則@2020-01-01/a5/p1/s2"
    assert N[sid]["type"] == "Subparagraph" and "安全網" in N[sid]["text"]
    assert E(edges, "REFERS_TO", "丁規則@2020-01-01/a6", sid)


def test_b_enumeration_carries_article():
    _, _, edges, _ = build(VERS, appendices=[])
    dsts = {e["dst"] for e in E(edges, "REFERS_TO", "丁規則@2020-01-01/a6")}
    assert {"丁規則@2020-01-01/a5/p1/s2", "丁規則@2020-01-01/a5/p1/s3"} <= dsts
    dsts = {e["dst"] for e in E(edges, "REFERS_TO", "丁規則@2020-01-01/a7")}
    assert {"丁規則@2020-01-01/a6/p1", "丁規則@2020-01-01/a6/p2"} <= dsts


def _ext_target(**kw):
    _, _, edges, _ = build(VERS, appendices=[], **kw)
    return {e["dst"] for e in E(edges, "REFERS_TO", "丁規則@2020-01-01/a7") if e["dst"].startswith("職業安全衛生法")}


def test_c_external_target_by_header_date_without_override():
    assert _ext_target() == {"職業安全衛生法@2019-01-01/a3"}


def test_c_external_target_follows_source_effective_date():
    # 丁規則 2020-01-01 版的施行條：自 2021-06-01 施行 → 當時有效的職安法是 2021-06-01 版
    ovr = {"丁規則@2020-01-01": {"version": "2021-06-01", "articles": {}, "paragraphs": {}}}
    assert _ext_target(effective_overrides=ovr) == {"職業安全衛生法@2021-06-01/a3"}


def test_c_target_version_must_be_in_force():
    # 來源 2021-06-01 施行，但職安法 2021-06-01 版的第三條要到 2022-01-01 才施行 → 仍用 2019 版
    ovr = {"丁規則@2020-01-01": {"version": "2021-06-01", "articles": {}, "paragraphs": {}},
           "職業安全衛生法@2021-06-01": {"version": None, "articles": {"a3": "2022-01-01"}, "paragraphs": {}}}
    assert _ext_target(effective_overrides=ovr) == {"職業安全衛生法@2019-01-01/a3"}

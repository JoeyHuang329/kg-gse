from kggse.citation_verify import ArticleMatcher, pair_sentences_with_blocks

V1 = "設施規則@2014-07-03"; V0 = "設施規則@2009-01-01"
CORPUS = {V1: {"a281": "雇主對於在高度二公尺以上之高處作業，勞工有墜落之虞者，應使勞工確實使用安全帶、安全帽及其他必要之防護具。",
               "a224": "雇主對於高度在二公尺以上之工作場所邊緣及開口部分，勞工有遭受墜落危險之虞者，應設有適當強度之護欄、護蓋等防護設備。",
               "a128": "雇主對於使用之局限空間作業場所，應於作業場所入口顯而易見處所公告注意事項。"},
          V0: {"a281": "雇主對於鍋爐房應設置二個以上之出入口。"}}

def test_pairing():
    txt = "（一）雇主對於在高度 2 公尺以上之高處作業，勞工有墜落之虞者，應使勞工確實使用安全帶。（職業安全衛生設施規則第 281 條第 1 項暨職業安全衛生法第 6 條第 1 項）（二）雇主應訂定計畫。"
    pairs = pair_sentences_with_blocks(txt)
    assert pairs[0][1] is not None and "281" in pairs[0][1] and pairs[1][1] is None

def test_verify_consistent_wrong_number_and_silver():
    m = ArticleMatcher(CORPUS)
    s = "雇主對於在高度2公尺以上之高處作業，勞工有墜落之虞者，應使勞工確實使用安全帶、安全帽"
    assert m.verify(s, V1, "a281").status == "CONSISTENT"
    r = m.verify(s, V1, "a224")
    assert r.status == "SUSPECT_NUMBER" and r.best_key == "a281"
    assert m.infer_silver(s, [V1])[1] == "a281"
    assert m.infer_silver("今天天氣很好", [V1]) is None

def test_verify_version_mismatch():
    m = ArticleMatcher(CORPUS)
    r = m.verify("雇主對於鍋爐房應設置二個以上之出入口", V1, "a281", other_vids=[V0])
    assert r.status == "SUSPECT_VERSION" and r.best_vid == V0
